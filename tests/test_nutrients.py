"""Calories, fat and protein on logged meals."""

from __future__ import annotations

from datetime import datetime, timezone

from dashboard import parse_custom_meals_jsonl
from meals import add_custom_meal

NOON = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def _log(tmp_path, items):
    path = tmp_path / "meals.jsonl"
    glucose = tmp_path / "glucose.jsonl"
    glucose.touch()
    add_custom_meal("", 0, NOON, path, glucose, items=items)
    return parse_custom_meals_jsonl(path)[0]


def test_single_item_nutrients_round_trip(tmp_path) -> None:
    meal = _log(tmp_path, [("Toast", 20, {"kcal": 120, "fat_grams": 2.25, "protein_grams": 0})])
    assert meal.nutrients == {"kcal": 120.0, "fat_grams": 2.2, "protein_grams": 0.0}


def test_combined_total_needs_every_item(tmp_path) -> None:
    meal = _log(tmp_path, [("Bread", 30, {"kcal": 150, "fat_grams": 2}), ("Milk", 12, {"kcal": 100})])
    assert meal.nutrients == {"kcal": 250.0}
    assert meal.items[0]["fat_grams"] == 2.0
    assert "fat_grams" not in meal.items[1]


def test_meal_without_nutrients(tmp_path) -> None:
    assert _log(tmp_path, [("Apple", 14)]).nutrients == {}
