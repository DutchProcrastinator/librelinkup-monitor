#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Search Open Food Facts for Dutch products and cache every product seen.

Product data: Open Food Facts contributors, Open Database License (ODbL).
"""

from __future__ import annotations

import argparse
import html
import http.client
import json
import math
import os
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_FOODS_PATH = Path.home() / "Documents" / ".librelink" / "foods.jsonl"
SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"
USER_AGENT = "LibreLinkUp-Monitor/1.0"
# Open Food Facts allows 10 searches per minute and often answers 503.
RETRY_DELAYS = (7.0, 20.0, 40.0)
NUTRIENTS = {
    "carbs_100g": "carbohydrates_100g",
    "sugars_100g": "sugars_100g",
    "kcal_100g": "energy-kcal_100g",
    "fat_100g": "fat_100g",
    "protein_100g": "proteins_100g",
    "fiber_100g": "fiber_100g",
}

# Regional or short names, mapped to the word product names use.
ALIASES = {
    "peenstamp": "hutspot",
    "wortelstamp": "hutspot",
    "wortelstamppot": "hutspot",
    "stamp": "stamppot",
}

Product = dict[str, Any]

# Everything a failed request can raise (URLError and timeouts are OSErrors).
FETCH_ERRORS = (OSError, http.client.HTTPException, ValueError)
# Serializes cache writes; the dashboard server is threaded.
_CACHE_LOCK = threading.Lock()


def _number(value: Any) -> float | None:
    """Return value as a finite, non-negative float, or None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 2) if math.isfinite(number) and number >= 0 else None


def _text(value: Any) -> str:
    """Flatten a field to plain text; some names arrive HTML-escaped more than once."""
    if isinstance(value, list):
        value = ", ".join(str(item) for item in value)
    text = str(value or "")
    while (plain := html.unescape(text)) != text:
        text = plain
    return text.strip()


def parse_product(raw: dict[str, Any]) -> Product | None:
    """Reduce an API product to the cached fields; None without a code and name."""
    code, name = _text(raw.get("code")), _text(raw.get("product_name"))
    if not code or not name:
        return None
    nutriments = raw.get("nutriments") or {}
    return {
        "code": code,
        "name": name,
        "brands": _text(raw.get("brands")),
        "quantity": _text(raw.get("quantity")),
        "serving_g": _number(raw.get("serving_quantity")),
        **{key: _number(nutriments.get(source)) for key, source in NUTRIENTS.items()},
    }


def load_cache(path: Path = DEFAULT_FOODS_PATH) -> dict[str, Product]:
    """Read cached products by barcode, skipping unreadable lines."""
    products: dict[str, Product] = {}
    if not path.exists():
        return products
    for line in path.read_text(encoding="utf-8").split("\n"):
        try:
            product = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(product, dict) and product.get("code"):
            products[str(product["code"])] = product
    return products


def cache_products(products: list[Product], path: Path = DEFAULT_FOODS_PATH) -> None:
    """Add or refresh products in the cache file."""
    if not products:
        return
    with _CACHE_LOCK:
        cached = load_cache(path)
        cached.update({product["code"]: product for product in products})
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(path.name + ".tmp")
        tmp_path.write_text(
            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in cached.values()),
            encoding="utf-8",
        )
        if path.exists():
            from meals import _copy_owner_and_mode  # meals imports dashboard, which imports us

            _copy_owner_and_mode(path, tmp_path)
        os.replace(tmp_path, path)


def search_cache(query: str, path: Path = DEFAULT_FOODS_PATH) -> list[Product]:
    """Return cached products whose name or brand contains every word (or alias) of query."""
    words = query.casefold().split()
    if not words:
        return []
    return [
        product
        for product in load_cache(path).values()
        if _matches(words, f"{product['name']} {product['brands']}".casefold())
    ]


def _matches(words: list[str], text: str) -> bool:
    return all(word in text or ALIASES.get(word, word) in text for word in words)


def _fetch(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def label(product: Product) -> str:
    """Name plus brand, as written into a logged meal."""
    name, brand = product["name"], product["brands"].split(",")[0].strip()
    return f"{name} ({brand})" if brand and brand.casefold() not in name.casefold() else name


def rank(products: list[Product], logged: list[str], limit: int = 20) -> list[Product]:
    """Keep products with a carb value, previously logged ones first, each with its label."""
    seen: set[tuple[str, float]] = set()
    usable: list[Product] = []
    for product in products:
        if product["carbs_100g"] is None:
            continue
        item = {**product, "label": label(product)}
        key = (item["label"].casefold(), item["carbs_100g"])
        if key not in seen:
            seen.add(key)
            usable.append(item)
    usable.sort(key=lambda item: not any(text.startswith(item["label"]) for text in logged))
    return usable[:limit]


def search_online(
    query: str,
    path: Path = DEFAULT_FOODS_PATH,
    retry_delays: tuple[float, ...] = RETRY_DELAYS,
) -> list[Product]:
    """Search products sold in the Netherlands, most scanned first, and cache them all."""
    params = {
        "search_terms": " ".join(ALIASES.get(word, word) for word in query.casefold().split()),
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 100,
        "tagtype_0": "countries",
        "tag_contains_0": "contains",
        "tag_0": "netherlands",
        "sort_by": "unique_scans_n",
        "fields": "code,product_name,brands,quantity,serving_quantity,nutriments",
    }
    url = f"{SEARCH_URL}?{urllib.parse.urlencode(params)}"
    for delay in (*retry_delays, None):
        try:
            data = _fetch(url)
            break
        except FETCH_ERRORS:
            if delay is None:
                raise
            time.sleep(delay)
    products = [item for raw in data.get("products", []) if (item := parse_product(raw))]
    cache_products(products, path)
    return products


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Look up food products and their carbs")
    parser.add_argument("query", help="Product name, e.g. 'volkoren brood'")
    parser.add_argument("--offline", action="store_true", help="Search only the local cache")
    parser.add_argument("--foods-file", type=Path, default=DEFAULT_FOODS_PATH)
    args = parser.parse_args(argv)

    search = search_cache if args.offline else search_online
    try:
        products = search(args.query, args.foods_file)
    except FETCH_ERRORS as exc:
        parser.exit(1, f"Open Food Facts is unavailable: {exc}\n")
    if not products:
        print("No products found.")
    for product in products[:15]:
        carbs = product["carbs_100g"]
        print(
            f"{'?' if carbs is None else carbs:>6} g/100g  {product['name']}"
            f"  ({product['brands'] or '-'})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
