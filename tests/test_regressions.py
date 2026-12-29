"""Regression tests for parsing, storage and serving bugs."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from dashboard import (
    EventMarker,
    _parse_timestamp,
    compute_stats,
    parse_custom_meals_jsonl,
    parse_glucose_jsonl,
    render_dashboard_html,
)
from export import main as export_main
from labworks import parse_lab_glucose
from meals import add_custom_meal, load_custom_meals, parse_meal_time

ROOT = Path(__file__).resolve().parent.parent


def _write(path: Path, records: list[dict]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


@pytest.fixture
def amsterdam(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TZ", "Europe/Amsterdam")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_naive_times_use_the_dst_offset_of_their_own_date(amsterdam) -> None:
    assert _parse_timestamp({"timestamp": "2026-07-01 12:00:00"}).isoformat().endswith("+02:00")
    assert parse_meal_time("2026-01-01T12:00").isoformat().endswith("+01:00")


def test_readings_are_not_deduplicated_away(tmp_path: Path) -> None:
    am_pm = _write(tmp_path / "a.jsonl", [
        {"Timestamp": "12/15/2026 10:00:00 AM", "Value": 5},
        {"Timestamp": "12/15/2026 10:00:00 PM", "Value": 6},
    ])
    date_key = _write(tmp_path / "b.jsonl", [
        {"date": "2026-12-15 10:00:00", "value": 5},
        {"date": "2026-12-15 11:00:00", "value": 6},
    ])
    assert len(parse_glucose_jsonl(am_pm)[0]) == 2
    assert len(parse_glucose_jsonl(date_key)[0]) == 2


def test_unusable_values_are_skipped(tmp_path: Path) -> None:
    glucose = _write(tmp_path / "g.jsonl", [{"timestamp": "2026-12-15 10:00:00", "type": 0, "value": "HI"}])
    meals = _write(tmp_path / "m.jsonl", [{"timestamp": "2026-12-15 10:00:00", "food": "x", "carbs_grams": ""}])
    lab = tmp_path / "l.jsonl"
    lab.write_text('{"timestamp": "2026-01-01", "value": 5}\n{"trunc', encoding="utf-8")
    assert parse_glucose_jsonl(glucose) == ([], [])
    assert parse_custom_meals_jsonl(meals)[0].carbs_grams is None
    assert len(parse_lab_glucose(lab)) == 1


def test_meal_append_and_validation(tmp_path: Path) -> None:
    meals = tmp_path / "meals.jsonl"
    meals.write_text('{"food": "a"}', encoding="utf-8")
    empty = _write(tmp_path / "g.jsonl", [])
    add_custom_meal("b", 1, parse_meal_time("now"), meals, empty)
    assert [r["food"] for r in load_custom_meals(meals)] == ["a", "b"]
    with pytest.raises(ValueError):
        add_custom_meal("c", float("nan"), parse_meal_time("now"), meals, empty)


def test_text_cannot_break_out_of_the_script_tag() -> None:
    meal = EventMarker(timestamp=parse_meal_time("now"), record_type=5, notes="</script><b>x")
    page = render_dashboard_html([], compute_stats([]), "<src>", events=[meal])
    assert "</script><b>x" not in page
    assert "<src>" not in page


def test_export_includes_logged_meals(tmp_path: Path) -> None:
    glucose = _write(tmp_path / "g.jsonl", [])
    meals = _write(tmp_path / "m.jsonl", [{"timestamp": "2026-12-15T10:00:00+01:00", "food": "Toast", "carbs_grams": 20}])
    out = tmp_path / "events.csv"
    export_main(["--input", str(glucose), "--meals-file", str(meals),
                 "--output", str(tmp_path / "o.csv"), "--events-output", str(out)])
    assert "Toast" in out.read_text(encoding="utf-8")


def test_server_serves_only_the_dashboard_and_rejects_simple_posts(tmp_path: Path) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (tmp_path / "private.txt").write_text("secret", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "dashboard.py"), "--demo", "--serve", "--port", str(port),
         "--output", str(tmp_path / "dashboard.html")],
        cwd=tmp_path, env={**os.environ, "HOME": str(tmp_path)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    def status(path: str, **kwargs) -> int:
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", **kwargs)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            return exc.code

    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)
        assert status("/") == status("/dashboard.html?x=1") == 200
        assert status("/private.txt") == status("/private.txt", method="HEAD") == 404
        body = b'{"food": "x", "carbs_grams": 1}'
        assert status("/api/meals", data=body, headers={"Content-Type": "text/plain"}) == 415
        assert status("/api/meals", data=body, headers={"Content-Type": "application/json"}) == 201
    finally:
        server.terminate()
        server.wait(timeout=10)
