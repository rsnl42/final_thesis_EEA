"""
Template: school locations (OpenStreetMap via Overpass) joined to Ookla Open
Data performance tiles, as an AREA-LEVEL connectivity proxy.

Countries are passed as ISO 3166-1 alpha-2 codes; nothing is hardcoded:

    python schools_ookla_join.py --countries KE,RW,TZ
    python schools_ookla_join.py --countries <your 7 codes> --types fixed,mobile
    python schools_ookla_join.py --countries KE --period 2026-2 --refresh

How it works
1. Schools: one Overpass query per country (amenity=school), cached as JSON in
   data/cache/ so reruns don't hit the public servers. Cache expires after
   --max-age-days (default 30); --refresh forces a re-download.
2. Join: Ookla tiles are zoom-16 web-mercator tiles identified by `quadkey`.
   Each school is converted to its zoom-16 quadkey and joined on that key, so no
   polygon geometry or geopandas is needed. Only the needed rows/columns are
   read from the remote parquet file.
3. Output (data/schools/): schools_connectivity.csv, summary_by_country.csv,
   schools_connectivity_meta.json (provenance).

Evidence status: the speeds are the median of Speedtest users in the ~600 m
tile around the school, NOT measured at the school. Label them "proxy".

Licences / attribution (verify current terms):
- OSM data: ODbL, credit "(c) OpenStreetMap contributors".
- Ookla Open Data: CC BY-NC-SA 4.0, credit "Speedtest by Ookla".

Requires: pandas, requests, pyarrow.
"""
import argparse
import json
import math
import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.fs as pafs
import pyarrow.parquet as pq
import requests

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "edtech-observatory-research/0.1 (contact: add-your-email)"
OOKLA_BUCKET_PATH = "ookla-open-data/parquet/performance"
ZOOM = 16  # Ookla tiles are zoom level 16
KEEP_TAGS = ["name", "operator", "school", "isced:level", "internet_access", "website"]


# ---------------------------------------------------------------- schools
def overpass_query(iso2: str) -> str:
    return (
        f'[out:json][timeout:300];\n'
        f'area["ISO3166-1"="{iso2}"][admin_level=2]->.a;\n'
        f'nwr["amenity"="school"](area.a);\n'
        f'out center tags;'
    )


def fetch_schools_raw(iso2: str) -> dict:
    """POST the query, trying each endpoint with backoff on 429/5xx."""
    query = overpass_query(iso2)
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        for attempt in range(1, 4):
            try:
                r = requests.post(
                    endpoint, data={"data": query},
                    headers={"User-Agent": USER_AGENT}, timeout=400,
                )
                if r.status_code in (429, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                return r.json()
            except (requests.RequestException, ValueError) as exc:
                last_err = exc
                wait = 10 * attempt
                print(f"  {iso2}: {endpoint} attempt {attempt} failed ({exc}); sleeping {wait}s")
                time.sleep(wait)
    raise RuntimeError(f"Overpass failed for {iso2}: {last_err}")


def load_schools(iso2: str, cache_dir: Path, max_age_days: int, refresh: bool) -> pd.DataFrame:
    cache = cache_dir / f"overpass_schools_{iso2}.json"
    fresh = (
        cache.exists()
        and (time.time() - cache.stat().st_mtime) < max_age_days * 86400
    )
    if fresh and not refresh:
        print(f"  {iso2}: using cache {cache.name}")
        raw = json.loads(cache.read_text())
    else:
        print(f"  {iso2}: querying Overpass")
        raw = fetch_schools_raw(iso2)
        cache.write_text(json.dumps(raw))
        time.sleep(5)  # be polite between countries

    rows = []
    for el in raw.get("elements", []):
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue
        tags = el.get("tags", {})
        row = {
            "country": iso2,
            "osm_type": el["type"],
            "osm_id": el["id"],
            "lat": lat,
            "lon": lon,
        }
        row.update({t.replace(":", "_"): tags.get(t) for t in KEEP_TAGS})
        rows.append(row)
    return pd.DataFrame(rows)


# --------------------------------------------------------------- quadkeys
def latlon_to_quadkey(lat: float, lon: float, zoom: int = ZOOM) -> str:
    lat = max(min(lat, 85.05112878), -85.05112878)
    n = 2 ** zoom
    x = (lon + 180.0) / 360.0
    s = math.sin(math.radians(lat))
    y = 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)
    tx = min(max(int(x * n), 0), n - 1)
    ty = min(max(int(y * n), 0), n - 1)
    digits = []
    for i in range(zoom, 0, -1):
        mask = 1 << (i - 1)
        digits.append(str((1 if tx & mask else 0) + (2 if ty & mask else 0)))
    return "".join(digits)


# ----------------------------------------------------------------- Ookla
def ookla_path(kind: str, year: int, quarter: int) -> str:
    month = (quarter - 1) * 3 + 1
    return (
        f"{OOKLA_BUCKET_PATH}/type={kind}/year={year}/quarter={quarter}/"
        f"{year}-{month:02d}-01_performance_{kind}_tiles.parquet"
    )


def candidate_periods(n: int = 8):
    """Most recent quarters first, starting from the current one."""
    today = date.today()
    year, q = today.year, (today.month - 1) // 3 + 1
    for _ in range(n):
        yield year, q
        q -= 1
        if q == 0:
            year, q = year - 1, 4


def read_tiles(kind: str, quadkeys: list[str], period: str | None):
    """Read only the matching tiles and needed columns from the remote parquet."""
    fs = pafs.S3FileSystem(anonymous=True, region="us-west-2")  # public bucket, no credentials
    periods = [tuple(map(int, period.split("-")))] if period else list(candidate_periods())
    for year, q in periods:
        path = ookla_path(kind, year, q)
        try:
            table = pq.read_table(
                path, filesystem=fs,
                columns=["quadkey", "avg_d_kbps", "avg_u_kbps", "avg_lat_ms", "tests", "devices"],
                filters=[("quadkey", "in", quadkeys)],
            )
            print(f"  Ookla {kind}: using {year} Q{q} ({table.num_rows} matching tiles)")
            return table.to_pandas(), f"{year}-Q{q}"
        except (FileNotFoundError, OSError) as exc:
            print(f"  Ookla {kind}: {year} Q{q} not available ({type(exc).__name__}); trying earlier")
    raise SystemExit(f"No Ookla {kind} file found; check the path pattern in ookla_path().")


def join_tiles(schools: pd.DataFrame, kinds: list[str], period: str | None):
    schools = schools.copy()
    schools["quadkey"] = [latlon_to_quadkey(a, b) for a, b in zip(schools["lat"], schools["lon"])]
    used = {}
    for kind in kinds:
        tiles, label = read_tiles(kind, schools["quadkey"].unique().tolist(), period)
        used[kind] = label
        tiles["avg_d_mbps"] = tiles.pop("avg_d_kbps") / 1000.0
        tiles["avg_u_mbps"] = tiles.pop("avg_u_kbps") / 1000.0
        tiles = tiles.drop_duplicates("quadkey").add_prefix(f"{kind}_").rename(
            columns={f"{kind}_quadkey": "quadkey"}
        )
        schools = schools.merge(tiles, on="quadkey", how="left")
    return schools, used


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--countries", required=True, help="Comma-separated ISO2 codes")
    ap.add_argument("--types", default="fixed,mobile", help="fixed, mobile, or both")
    ap.add_argument("--period", help="e.g. 2026-2 for 2026 Q2; default: latest available")
    ap.add_argument("--max-age-days", type=int, default=30)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--outdir", default="data/schools")
    args = ap.parse_args()

    countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    bad = [c for c in countries if not re.fullmatch(r"[A-Z]{2}", c)]
    if bad:
        raise SystemExit(f"Not ISO2 codes: {bad}")
    kinds = [k.strip() for k in args.types.split(",") if k.strip()]

    outdir = Path(args.outdir)
    cache_dir = outdir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    frames = []
    for iso2 in countries:
        df = load_schools(iso2, cache_dir, args.max_age_days, args.refresh)
        print(f"  {iso2}: {len(df)} schools with coordinates")
        if df.empty:
            print(f"  WARNING: no schools returned for {iso2}")
        frames.append(df)
    schools = pd.concat(frames, ignore_index=True)
    if schools.empty:
        raise SystemExit("No schools found for any country.")

    joined, used = join_tiles(schools, kinds, args.period)
    speed_cols = [f"{k}_avg_d_mbps" for k in kinds]
    joined["ookla_matched"] = joined[speed_cols].notna().any(axis=1)
    joined["evidence_status"] = "proxy: area-level Ookla tile median (not measured at school)"
    joined["location_source"] = "OpenStreetMap contributors (ODbL)"

    joined.to_csv(outdir / "schools_connectivity.csv", index=False)

    summary = joined.groupby("country").agg(
        schools=("osm_id", "size"),
        matched_share=("ookla_matched", "mean"),
        **{f"median_{c}": (c, "median") for c in speed_cols},
    ).reset_index()
    summary.to_csv(outdir / "summary_by_country.csv", index=False)
    print("\n" + summary.to_string(index=False))

    meta = {
        "retrieved": pd.Timestamp.now("UTC").isoformat(),
        "countries": countries,
        "ookla_periods": used,
        "schools_source": "OpenStreetMap via Overpass API (amenity=school)",
        "speed_source": "Speedtest by Ookla Open Data (CC BY-NC-SA 4.0)",
        "status": "locations: crowdsourced, incomplete; speeds: area-level proxy",
    }
    (outdir / "schools_connectivity_meta.json").write_text(json.dumps(meta, indent=2))
    print(f"\nWrote outputs to {outdir}/")


if __name__ == "__main__":
    main()
