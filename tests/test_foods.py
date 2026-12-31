# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the Open Food Facts lookup and product cache (no network)."""

from __future__ import annotations

import urllib.error
import urllib.parse
import zipfile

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
        return {"hits": [RAW]}

    monkeypatch.setattr(foods, "_fetch", fake_fetch)
    monkeypatch.setattr(foods.time, "sleep", lambda _: None)
    path = tmp_path / "foods.jsonl"

    assert len(foods.search_online("brood", path)) == 1
    foods.search_online("brood", path)
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1
    assert foods.search_cache("BOTER test", path)[0]["code"] == "123"
    assert foods.search_cache("kaas", path) == []


def test_search_online_quotes_words_and_reads_brand_list(tmp_path, monkeypatch) -> None:
    calls = []

    def fake_fetch(url):
        calls.append(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query))
        return {"hits": [{**RAW, "brands": ["xx:AH", "xx:albert-heijn"]}]}

    monkeypatch.setattr(foods, "_fetch", fake_fetch)
    [product] = foods.search_online('Peenstamp "AND"', tmp_path / "foods.jsonl")

    assert calls[0]["q"] == ['"hutspot" "and" countries:"en:netherlands"']
    assert product["brands"] == "AH, Albert Heijn"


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


def test_search_nevo_reads_zip_next_to_cache(tmp_path) -> None:
    header = (
        "NEVO-versie/NEVO-version|NEVO-code|Voedingsmiddelnaam/Dutch food name|"
        "Engelse naam/Food name|Synoniem|CHO (g)"
    )
    row = "NEVO-Online 2025 9.0|1485|Stamppot wortel/ui|Hotchpotch|Hutspot bereid|9,5"
    with zipfile.ZipFile(tmp_path / "NEVO2025_v9.0.zip", "w") as bundle:
        bundle.writestr("NEVO2025_v9.0.csv", f"{header}\n{row}\n")
    path = tmp_path / "foods.jsonl"

    (item,) = foods.search_cache("peenstamp", path)
    assert item["carbs_100g"] == 9.5
    assert item["quantity"] == "Hutspot bereid · NEVO 2025/9.0"
    assert foods.rank([item], [])[0]["label"] == "Stamppot wortel/ui"
    assert foods.search_nevo("kaas", path) == []


def test_search_nevo_ignores_broken_zip(tmp_path) -> None:
    (tmp_path / "NEVO2025_v9.0.zip").write_bytes(b"not a zip")
    assert foods.search_nevo("hutspot", tmp_path / "foods.jsonl") == []
