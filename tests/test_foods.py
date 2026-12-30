# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the Open Food Facts lookup and product cache (no network)."""

from __future__ import annotations

import urllib.error

import pytest

import foods

RAW = {
    "code": "123",
    "product_name": "Brood &amp;amp; boter",
    "brands": "Test",
    "serving_quantity": "35",
    "nutriments": {"carbohydrates_100g": 40, "fat_100g": "nan"},
}


def test_parse_product_cleans_fields() -> None:
    product = foods.parse_product(RAW)
    assert product is not None
    assert product["name"] == "Brood & boter"
    assert product["serving_g"] == 35.0
    assert product["carbs_100g"] == 40.0
    assert product["fat_100g"] is None
    assert foods.parse_product({"product_name": "no code"}) is None


def test_search_online_retries_and_caches(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_fetch(url):
        calls.append(url)
        if len(calls) == 1:
            raise urllib.error.URLError("503")
        return {"products": [RAW]}

    monkeypatch.setattr(foods, "_fetch", fake_fetch)
    monkeypatch.setattr(foods.time, "sleep", lambda _: None)
    path = tmp_path / "foods.jsonl"

    assert len(foods.search_online("brood", path)) == 1
    foods.search_online("brood", path)
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1
    assert foods.search_cache("BOTER test", path)[0]["code"] == "123"
    assert foods.search_cache("kaas", path) == []


def test_search_online_gives_up(tmp_path, monkeypatch) -> None:
    def fail(url):
        raise urllib.error.URLError("503")

    monkeypatch.setattr(foods, "_fetch", fail)
    monkeypatch.setattr(foods.time, "sleep", lambda _: None)
    with pytest.raises(urllib.error.URLError):
        foods.search_online("brood", tmp_path / "foods.jsonl")


def test_rank_drops_unknown_carbs_and_puts_logged_first() -> None:
    def product(name, carbs, brands="Merk"):
        return {"code": name, "name": name, "brands": brands, "carbs_100g": carbs}

    ranked = foods.rank(
        [product("Appel", 12.0), product("Peer", None), product("Skyr", 4.0), product("Skyr", 4.0)],
        ["Skyr (Merk) 150 g"],
    )
    assert [item["label"] for item in ranked] == ["Skyr (Merk)", "Appel (Merk)"]


def test_aliases_find_dutch_dishes(tmp_path) -> None:
    path = tmp_path / "foods.jsonl"
    foods.cache_products(
        [
            {"code": "1", "name": "Hutspot rookworst", "brands": ""},
            {"code": "2", "name": "Stamppot boerenkool", "brands": ""},
        ],
        path,
    )
    for query in ("peenstamp", "Wortelstamppot", "hutspot"):
        assert [p["code"] for p in foods.search_cache(query, path)] == ["1"]
    assert [p["code"] for p in foods.search_cache("stamp", path)] == ["2"]
