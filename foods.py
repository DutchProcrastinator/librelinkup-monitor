#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Search Dutch foods: NEVO dishes and ingredients, and Open Food Facts products.

Every Open Food Facts product seen is cached. NEVO is read from the RIVM download
(NEVO*.zip) placed next to the cache file.

Product data: Open Food Facts contributors, Open Database License (ODbL);
NEVO-online, RIVM, Bilthoven.
"""

from __future__ import annotations

import argparse
import csv
import functools
import html
import io
import http.client
import json
import logging
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_FOODS_PATH = Path.home() / "Documents" / ".librelink" / "foods.jsonl"
SEARCH_URL = "https://search.openfoodfacts.org/search"
USER_AGENT = "LibreLinkUp-Monitor/1.0"
# Open Food Facts allows 10 searches per minute and is not always reachable.
RETRY_DELAYS = (2.0,)
# Seconds per attempt, so someone waiting on the meal form gets an answer.
TIMEOUT = 10
NUTRIENTS = {
    "carbs_100g": "carbohydrates_100g",
    "sugars_100g": "sugars_100g",
    "kcal_100g": "energy-kcal_100g",
    "fat_100g": "fat_100g",
    "protein_100g": "proteins_100g",
    "fiber_100g": "fiber_100g",
}

NEVO_COLUMNS = {
    "carbs_100g": "CHO (g)",
    "sugars_100g": "SUGAR (g)",
    "kcal_100g": "ENERCC (kcal)",
    "fat_100g": "FAT (g)",
    "protein_100g": "PROT (g)",
    "fiber_100g": "FIBT (g)",
}
# Generic foods are listed first; this keeps room for packaged products.
NEVO_LIMIT = 10
# Regional or short names, mapped to the word product names use.
ALIASES = {
    "peenstamp": "hutspot",
    "wortelstamp": "hutspot",
    "wortelstamppot": "hutspot",
    "stamp": "stamppot",
}

Product = dict[str, Any]
logger = logging.getLogger(__name__)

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


def _brand(tag: str) -> str:
    """Turn a tag such as "xx:albert-heijn" into "Albert Heijn"."""
    name = tag.removeprefix("xx:")
    return name.replace("-", " ").title() if name.islower() else name


def parse_product(raw: dict[str, Any]) -> Product | None:
    """Reduce an API product to the cached fields; None without a code and name."""
    code, name = _text(raw.get("code")), _text(raw.get("product_name"))
    if not code or not name:
        return None
    nutriments = raw.get("nutriments") or {}
    brands = raw.get("brands")
    if isinstance(brands, list):  # Tagged with a language, e.g. "xx:Lidl".
        brands = [_brand(str(brand)) for brand in brands]
    return {
        "code": code,
        "name": name,
        "brands": _text(brands),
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


def parse_nevo(row: dict[str, str]) -> Product:
    """Turn a NEVO CSV row (pipe-separated, decimal commas) into a product."""
    name, synonym = row["Voedingsmiddelnaam/Dutch food name"], row["Synoniem"]
    version = row["NEVO-versie/NEVO-version"].split()
    source = f"NEVO {version[-2]}/{version[-1]}" if len(version) > 1 else "NEVO"
    return {
        "code": f"nevo:{row['NEVO-code']}",
        "name": name,
        "brands": "",
        # Shown under the name in the meal form, so the source travels with the value.
        "quantity": " · ".join(part for part in (synonym, source) if part),
        "serving_g": None,
        **{
            key: _number((row.get(column) or "").replace(",", "."))
            for key, column in NEVO_COLUMNS.items()
        },
        "search": f"{name} {synonym} {row['Engelse naam/Food name']}".casefold(),
    }


@functools.lru_cache(maxsize=1)
def _read_nevo(archive: Path, mtime_ns: int) -> tuple[Product, ...]:
    """Parse the main table inside the NEVO zip; mtime_ns refreshes the cache."""
    with zipfile.ZipFile(archive) as bundle:
        member = next(
            name for name in bundle.namelist() if re.fullmatch(r"NEVO\d+_v[\d.]+\.csv", name)
        )
        text = bundle.read(member).decode("utf-8-sig")
    return tuple(parse_nevo(row) for row in csv.DictReader(io.StringIO(text), delimiter="|"))


def search_nevo(query: str, path: Path = DEFAULT_FOODS_PATH) -> list[Product]:
    """Return NEVO foods matching every word of query, shortest names first."""
    words = query.casefold().split()
    archives = sorted(path.parent.glob("NEVO*.zip"))
    if not words or not archives:
        return []
    try:
        entries = _read_nevo(archives[-1], archives[-1].stat().st_mtime_ns)
    except (OSError, zipfile.BadZipFile, StopIteration, KeyError, ValueError, csv.Error) as exc:
        logger.warning("Cannot read %s: %s", archives[-1], exc)
        return []
    found = [item for item in entries if _matches(words, item["search"])]
    return sorted(found, key=lambda item: len(item["name"]))[:NEVO_LIMIT]


def search_cache(query: str, path: Path = DEFAULT_FOODS_PATH) -> list[Product]:
    """Return NEVO foods, then cached products, containing every word (or alias) of query."""
    words = query.casefold().split()
    if not words:
        return []
    return search_nevo(query, path) + [
        product
        for product in load_cache(path).values()
        if _matches(words, f"{product['name']} {product['brands']}".casefold())
    ]


def _matches(words: list[str], text: str) -> bool:
    return all(word in text or ALIASES.get(word, word) in text for word in words)


def _fetch(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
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
    """Search products sold in the Netherlands, best matches first, and cache them all."""
    # Each word is quoted so that it is never read as query syntax.
    words = [ALIASES.get(word, word) for word in query.casefold().replace('"', " ").split()]
    if not words:
        return []
    terms = [json.dumps(word, ensure_ascii=False) for word in words]
    params = {
        "q": " ".join((*terms, 'countries:"en:netherlands"')),
        "langs": "nl,en",
        "page_size": 100,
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
    products = [item for raw in data.get("hits", []) if (item := parse_product(raw))]
    cache_products(products, path)
    return products


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Look up food products and their carbs")
    parser.add_argument("query", help="Product name, e.g. 'volkoren brood'")
    parser.add_argument("--offline", action="store_true", help="Search only the local cache")
    parser.add_argument("--foods-file", type=Path, default=DEFAULT_FOODS_PATH)
    args = parser.parse_args(argv)

    try:
        if args.offline:
            products = search_cache(args.query, args.foods_file)
        else:
            products = search_nevo(args.query, args.foods_file)
            products += search_online(args.query, args.foods_file)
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
