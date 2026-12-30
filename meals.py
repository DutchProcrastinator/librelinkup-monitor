#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""CLI and storage helpers for logging custom meals to meals.jsonl."""

from __future__ import annotations

import argparse
import json
import math
import os
import stat
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from dashboard import (
    NUTRIENT_FIELDS,
    GlucoseReading,
    parse_glucose_jsonl,
    parse_nutrients,
    resolve_glucose_file,
)

DEFAULT_MEALS_PATH = Path.home() / "Documents" / ".librelink" / "meals.jsonl"

# Serializes writers within one process (the dashboard server is threaded).
_WRITE_LOCK = threading.Lock()


@dataclass(frozen=True)
class CustomMeal:
    """A user-logged custom meal with closest glucose context."""

    timestamp: datetime
    food: str
    carbs_grams: float
    closest_glucose_mmol: float | None = None
    closest_glucose_timestamp: datetime | None = None
    closest_glucose_delta_minutes: float | None = None
    items: tuple[dict[str, Any], ...] = ()  # parts of a combined meal (2 or more)
    nutrients: dict[str, float] = field(default_factory=dict)  # NUTRIENT_FIELDS that are known

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        record: dict[str, Any] = {
            "timestamp": self.timestamp.isoformat(),
            "food": self.food,
            "carbs_grams": self.carbs_grams,
            "closest_glucose_mmol": self.closest_glucose_mmol,
            "closest_glucose_timestamp": (
                self.closest_glucose_timestamp.isoformat()
                if self.closest_glucose_timestamp is not None
                else None
            ),
            "closest_glucose_delta_minutes": self.closest_glucose_delta_minutes,
        }
        record.update(self.nutrients)
        if self.items:
            record["items"] = list(self.items)
        return record


# (food, carbs_grams) with optional nutrient values as a third element.
MealItem = tuple[str, float] | tuple[str, float, dict[str, float]]


def combine_items(items: list[MealItem]) -> tuple[str, float, tuple[dict[str, Any], ...], dict[str, float]]:
    """Validate meal items; return joined food name, total carbs, parts to store and nutrient totals.

    A single item is a plain meal, so no parts are returned for it. A nutrient is
    only totalled when every item has it, so a total is never silently too low.
    """
    if not items:
        raise ValueError("A meal needs at least one item.")
    parts: list[dict[str, Any]] = []
    for food, carbs_grams, *extra in items:
        if not food.strip():
            raise ValueError("Food description cannot be empty.")
        if not math.isfinite(carbs_grams) or carbs_grams < 0:
            raise ValueError("Carbs in grams must be zero or more.")
        nutrients = {key: round(value, 1) for key, value in parse_nutrients(extra[0] if extra else {}).items()}
        parts.append({"food": food.strip(), "carbs_grams": round(float(carbs_grams), 1), **nutrients})
    totals = {
        key: round(sum(p[key] for p in parts), 1)
        for key in NUTRIENT_FIELDS
        if all(key in p for p in parts)
    }
    return (
        " + ".join(p["food"] for p in parts),
        round(sum(p["carbs_grams"] for p in parts), 1),
        tuple(parts) if len(parts) > 1 else (),
        totals,
    )


def parse_meal_time(raw: str | None) -> datetime:
    """Parse a meal timestamp string or 'now'/'right now' into a timezone-aware datetime."""
    if raw is None or raw.strip().lower() in ("", "now", "right now"):
        return datetime.now().astimezone()

    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        dt = None
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M", "%Y/%m/%d %H:%M"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            raise ValueError(
                f"Unrecognized date/time format: {raw!r}. "
                "Use ISO format, 'YYYY-MM-DD HH:MM', or 'now'."
            )

    if dt.tzinfo is None:
        dt = dt.astimezone()  # local time, with the DST offset of that date
    return dt


def find_closest_glucose(
    target_ts: datetime,
    readings: list[GlucoseReading],
) -> tuple[GlucoseReading | None, float | None]:
    """Return the GlucoseReading closest to target_ts and the absolute delta in minutes."""
    if not readings:
        return None, None

    closest = min(readings, key=lambda r: abs((r.timestamp - target_ts).total_seconds()))
    delta_min = round(abs((closest.timestamp - target_ts).total_seconds()) / 60.0, 1)
    return closest, delta_min


def add_custom_meal(
    food: str,
    carbs_grams: float,
    meal_time: datetime,
    meals_path: Path = DEFAULT_MEALS_PATH,
    glucose_path: Path | None = None,
    items: list[MealItem] | None = None,
) -> CustomMeal:
    """Find closest glucose reading, append meal to meals_path, and return the CustomMeal.

    If items are given, they replace food and carbs_grams.
    """
    meal = _build_meal(food, carbs_grams, meal_time, glucose_path, items)

    meals_path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK, meals_path.open("a+b") as handle:
        # A hand-edited file may lack the final newline; do not merge two records.
        if handle.seek(0, os.SEEK_END):
            handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                handle.write(b"\n")
        handle.write((json.dumps(meal.to_dict(), ensure_ascii=False) + "\n").encode("utf-8"))

    return meal


def _build_meal(
    food: str,
    carbs_grams: float,
    meal_time: datetime,
    glucose_path: Path | None,
    items: list[MealItem] | None = None,
) -> CustomMeal:
    """Validate input and attach the closest glucose reading."""
    parts: tuple[dict[str, Any], ...] = ()
    nutrients: dict[str, float] = {}
    if items is not None:
        food, carbs_grams, parts, nutrients = combine_items(items)
    food_clean = food.strip()
    if not food_clean:
        raise ValueError("Food description cannot be empty.")
    if not math.isfinite(carbs_grams) or carbs_grams < 0:
        raise ValueError("Carbs in grams must be zero or more.")

    readings: list[GlucoseReading] = []
    resolved_glucose, _ = resolve_glucose_file(glucose_path)
    if resolved_glucose is not None:
        readings, _ = parse_glucose_jsonl(resolved_glucose)

    closest, delta_min = find_closest_glucose(meal_time, readings)
    return CustomMeal(
        timestamp=meal_time,
        food=food_clean,
        carbs_grams=round(float(carbs_grams), 1),
        closest_glucose_mmol=closest.mmol if closest is not None else None,
        closest_glucose_timestamp=closest.timestamp if closest is not None else None,
        closest_glucose_delta_minutes=delta_min,
        items=parts,
        nutrients=nutrients,
    )


def _rewrite_meal(
    meals_path: Path,
    timestamp: str,
    food: str,
    replacement: CustomMeal | None,
) -> None:
    """Replace (or drop) every line matching timestamp and food; keep other lines as they are.

    Raises LookupError if nothing matches.
    """
    with _WRITE_LOCK:
        lines = meals_path.read_text(encoding="utf-8").split("\n") if meals_path.exists() else []
        kept: list[str] = []
        found = False
        for line in lines:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                rec = None
            if (
                isinstance(rec, dict)
                and rec.get("timestamp") == timestamp
                and str(rec.get("food") or "").strip() == food
            ):
                if not found and replacement is not None:
                    kept.append(json.dumps(replacement.to_dict(), ensure_ascii=False))
                found = True
                continue
            kept.append(line)
        if not found:
            raise LookupError("Meal not found (already changed or removed?)")

        tmp_path = meals_path.with_name(meals_path.name + ".tmp")
        tmp_path.write_text("\n".join(kept), encoding="utf-8")
        _copy_owner_and_mode(meals_path, tmp_path)
        os.replace(tmp_path, meals_path)


def _copy_owner_and_mode(source: Path, target: Path) -> None:
    """Keep the replaced file's permissions; the server may run as another user."""
    info = source.stat()
    os.chmod(target, stat.S_IMODE(info.st_mode))
    try:
        os.chown(target, info.st_uid, info.st_gid)
    except PermissionError:
        pass


def update_custom_meal(
    original_timestamp: str,
    original_food: str,
    food: str,
    carbs_grams: float,
    meal_time: datetime | None = None,
    meals_path: Path = DEFAULT_MEALS_PATH,
    glucose_path: Path | None = None,
    items: list[MealItem] | None = None,
) -> CustomMeal:
    """Change a logged meal; meal_time=None keeps the original time."""
    if meal_time is None:
        meal_time = parse_meal_time(original_timestamp)
    meal = _build_meal(food, carbs_grams, meal_time, glucose_path, items)
    _rewrite_meal(meals_path, original_timestamp, original_food, meal)
    return meal


def delete_custom_meal(
    original_timestamp: str,
    original_food: str,
    meals_path: Path = DEFAULT_MEALS_PATH,
) -> None:
    """Remove a logged meal."""
    _rewrite_meal(meals_path, original_timestamp, original_food, None)


def load_custom_meals(meals_path: Path = DEFAULT_MEALS_PATH) -> list[dict[str, Any]]:
    """Load raw custom meal records from meals.jsonl."""
    if not meals_path.exists():
        return []
    records: list[dict[str, Any]] = []
    with meals_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            text = line.strip()
            if not text:
                continue
            try:
                rec = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(rec, dict):
                records.append(rec)
    return records


def positive_int(raw: str) -> int:
    """argparse type: a whole number of at least 1."""
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def _prompt_if_missing(value: str | None, prompt_text: str) -> str:
    if value is not None and value.strip():
        return value.strip()
    return input(prompt_text).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Log and inspect custom meals in meals.jsonl")
    parser.add_argument(
        "--meals-file",
        type=Path,
        default=DEFAULT_MEALS_PATH,
        help=f"Path to meals JSONL file (default: {DEFAULT_MEALS_PATH.name})",
    )
    parser.add_argument(
        "--glucose-file",
        type=Path,
        default=None,
        help="Optional path to glucose.jsonl (defaults to auto-discovery)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    add_parser = subparsers.add_parser("add", help="Add a custom meal")
    add_parser.add_argument("--food", type=str, default=None, help="Food description")
    add_parser.add_argument("--carbs", type=float, default=None, help="Carbs in grams")
    add_parser.add_argument(
        "--time",
        type=str,
        default=None,
        help="Meal date/time (e.g. '2026-12-12 12:15', ISO-8601, or 'now')",
    )

    list_parser = subparsers.add_parser("list", help="List recent custom meals")
    list_parser.add_argument("--limit", type=positive_int, default=20, help="Max meals to show")

    args = parser.parse_args(argv)

    if args.command == "add":
        try:
            food = _prompt_if_missing(args.food, "Food: ")
            if args.carbs is not None:
                carbs = args.carbs
            else:
                carbs = float(input("Carbs (g): ").strip().replace(",", "."))
            time_raw = args.time
            if time_raw is None and args.food is None:
                time_raw = input("Time (YYYY-MM-DD HH:MM or 'now' [now]): ").strip() or "now"

            meal = add_custom_meal(
                food=food,
                carbs_grams=carbs,
                meal_time=parse_meal_time(time_raw),
                meals_path=args.meals_file,
                glucose_path=args.glucose_file,
            )
        except (ValueError, FileNotFoundError) as exc:
            parser.error(str(exc))
        glucose_info = (
            f"{meal.closest_glucose_mmol} mmol/L (Δ {meal.closest_glucose_delta_minutes} min)"
            if meal.closest_glucose_mmol is not None
            else "no glucose reading found"
        )
        print(
            f"Saved meal: {meal.food} ({meal.carbs_grams}g carbs) at {meal.timestamp.isoformat()} "
            f"| Closest glucose: {glucose_info}"
        )
        return 0

    if args.command == "list":
        records = load_custom_meals(args.meals_file)
        if not records:
            print("No custom meals recorded yet.")
            return 0
        for rec in records[-args.limit :]:
            ts = rec.get("timestamp", "?")
            food = rec.get("food", "?")
            carbs = rec.get("carbs_grams", "?")
            gluc = rec.get("closest_glucose_mmol")
            delta = rec.get("closest_glucose_delta_minutes")
            gluc_str = f"{gluc} mmol/L (Δ {delta}m)" if gluc is not None else "n/a"
            print(f"{ts} | {food} | {carbs}g carbs | glucose: {gluc_str}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
