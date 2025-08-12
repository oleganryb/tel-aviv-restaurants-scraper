#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Restaurant Scraper — Tel Aviv (OSM / Overpass API)

Usage examples:
    # по названию города (если area найдётся)
    python restaurant_scraper.py --city "Tel Aviv-Yafo" --out data/restaurants.csv

    # по bbox — гарантированно сработает
    python restaurant_scraper.py --bbox "32.03,34.73,32.15,34.87" --out data/restaurants.csv

Notes:
- Pulls restaurants (amenity=restaurant) from OpenStreetMap via Overpass API.
- Fields: name, cuisine, address, phone, website, opening_hours, lat, lon, osm_type, osm_id
- Safe for portfolio: open data, no captchas, ODbL attribution required.
"""

import argparse
import csv
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.ru/api/interpreter",
]

# Default: Tel Aviv-Yafo
DEFAULT_CITY = "Tel Aviv-Yafo"


def build_query(city_name: str) -> str:
    """
    Build an Overpass QL query that:
      1) Finds an administrative boundary area by city name (any language if available).
      2) Fetches nodes/ways/relations with amenity=restaurant within that area.
      3) Outputs tags + center (for ways/relations).
    """
    name_filters = [
        f'["name"="{city_name}"]',
        f'["name:en"="{city_name}"]',
        f'["name:he"="{city_name}"]',
    ]
    area_selector = "\n  ".join(
        [f'area{nf}["boundary"="administrative"];' for nf in name_filters]
    )

    q = f"""
    [out:json][timeout:180];
    (
      {area_selector}
    )->.a;
    (
      node["amenity"="restaurant"](area.a);
      way["amenity"="restaurant"](area.a);
      relation["amenity"="restaurant"](area.a);
    );
    out tags center;
    """
    return q


def build_query_bbox(south: float, west: float, north: float, east: float) -> str:
    """Build Overpass QL query by bounding box (south,west,north,east)."""
    return f"""
    [out:json][timeout:180];
    (
      node["amenity"="restaurant"]({south},{west},{north},{east});
      way["amenity"="restaurant"]({south},{west},{north},{east});
      relation["amenity"="restaurant"]({south},{west},{north},{east});
    );
    out tags center;
    """


def parse_bbox(bbox_str: str) -> Tuple[float, float, float, float]:
    parts = [p.strip() for p in bbox_str.split(",")]
    if len(parts) != 4:
        raise ValueError('BBOX format must be "south,west,north,east" (e.g. "32.03,34.73,32.15,34.87")')
    return tuple(map(float, parts))  # type: ignore[return-value]


def request_overpass(query: str, max_retries: int = 3, sleep_sec: int = 5) -> Dict[str, Any]:
    last_err: Optional[Exception] = None
    for _ in range(max_retries):
        for url in OVERPASS_ENDPOINTS:
            try:
                resp = requests.post(url, data={"data": query}, timeout=180)
                if resp.status_code == 429:
                    time.sleep(sleep_sec)
                    continue
                resp.raise_for_status()
                data = resp.json()
                if "elements" in data:
                    return data
                last_err = RuntimeError(f"No 'elements' in Overpass response from {url}")
            except Exception as e:
                last_err = e
                time.sleep(sleep_sec)
        time.sleep(sleep_sec)
    raise RuntimeError(f"Overpass request failed after retries: {last_err}")


def get_first(*values) -> Optional[str]:
    for v in values:
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def normalize_address(tags: Dict[str, str]) -> str:
    if "addr:full" in tags and tags["addr:full"].strip():
        return tags["addr:full"].strip()
    parts: List[str] = []
    for key in ["addr:housenumber", "addr:street", "addr:city", "addr:postcode"]:
        val = tags.get(key)
        if val:
            parts.append(str(val).strip())
    return ", ".join(parts)


def extract_point(el: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    if el.get("type") == "node":
        return el.get("lat"), el.get("lon")
    center = el.get("center") or {}
    return center.get("lat"), center.get("lon")


def element_to_row(el: Dict[str, Any]) -> Dict[str, Any]:
    tags = el.get("tags", {}) or {}

    lat, lon = extract_point(el)
    name = get_first(tags.get("name"), tags.get("name:en"), tags.get("name:he"))
    cuisine = tags.get("cuisine")
    opening_hours = tags.get("opening_hours")
    phone = get_first(tags.get("phone"), tags.get("contact:phone"))
    website = get_first(tags.get("website"), tags.get("contact:website"), tags.get("url"))
    address = normalize_address(tags)

    return {
        "name": name,
        "cuisine": cuisine,
        "address": address,
        "phone": phone,
        "website": website,
        "opening_hours": opening_hours,
        "lat": lat,
        "lon": lon,
        "osm_type": el.get("type"),
        "osm_id": el.get("id"),
    }


def to_dataframe(elements: List[Dict[str, Any]]) -> pd.DataFrame:
    rows = [element_to_row(el) for el in elements]
    df = pd.DataFrame(rows)
    # Deduplicate by name + address + coordinates when available
    subset_cols = [c for c in ["name", "address", "lat", "lon"] if c in df.columns]
    if subset_cols:
        df = df.drop_duplicates(subset=subset_cols, keep="first")
    # Sort for nicer output
    sort_cols = [c for c in ["name", "address"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols, na_position="last").reset_index(drop=True)
    return df


def main():
    ap = argparse.ArgumentParser(description="Scrape restaurants from OSM via Overpass API.")
    ap.add_argument("--city", default=DEFAULT_CITY, help='City/municipality name (default: "Tel Aviv-Yafo")')
    ap.add_argument("--out", default="data/restaurants.csv", help="Output CSV path")
    ap.add_argument("--limit", type=int, default=None, help="Optional limit for number of rows (for quick tests)")
    ap.add_argument(
        "--bbox",
        type=str,
        default=None,
        help='Bounding box "south,west,north,east" (e.g. "32.03,34.73,32.15,34.87")',
    )
    args = ap.parse_args()

    # Build query (bbox has priority for determinism)
    if args.bbox:
        s, w, n, e = parse_bbox(args.bbox)
        query = build_query_bbox(s, w, n, e)
    else:
        query = build_query(args.city)

    data = request_overpass(query)
    elements = data.get("elements", [])

    if not elements:
        print(
            "No elements returned. Try a bbox (e.g., --bbox \"32.03,34.73,32.15,34.87\") "
            "or another city name (--city \"Tel Aviv\" / --city \"תל אביב-יפו\").",
            file=sys.stderr,
        )
        sys.exit(2)

    df = to_dataframe(elements)
    if args.limit:
        df = df.head(args.limit)

    out_dir = os.path.dirname(args.out)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # Save CSV with UTF-8 BOM for Excel compatibility
    df.to_csv(args.out, index=False, quoting=csv.QUOTE_MINIMAL, encoding="utf-8-sig")

    print(f"Saved {len(df)} rows → {args.out}")
    print("Columns:", ", ".join(df.columns))


if __name__ == "__main__":
    main()
