#!/usr/bin/env python3
"""Build per-country <ISO3>_schools.json files from OSM + Ookla connectivity CSV.

Reads data/schools/schools_connectivity.csv and spatial-joins each school to its
Admin-1 region in out/dashboard/<ISO3>.geojson so the Regional Explorer can
render real OSM school locations with Ookla area-level speed proxies without
modifying or deleting the existing synthetic placeholder files in out/dashboard/.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd

HISTORY_RE = re.compile(r"^ookla_school_tiles_(fixed|mobile)_(\d{4}Q[1-4])\.parquet$")

ISO2_TO_ISO3 = {
    "KE": "KEN",
    "RW": "RWA",
    "TZ": "TZA",
    "GH": "GHA",
    "NG": "NGA",
    "ZM": "ZMB",
    "MU": "MUS",
}


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    x1, y1 = ring[0][0], ring[0][1]
    for i in range(1, n + 1):
        x2, y2 = ring[i % n][0], ring[i % n][1]
        if (y1 > lat) != (y2 > lat):
            x_intersect = (x2 - x1) * (lat - y1) / (y2 - y1) + x1
            if lon < x_intersect:
                inside = not inside
        x1, y1 = x2, y2
    return inside


def _point_in_polygon(lon: float, lat: float, rings: list[list[list[float]]]) -> bool:
    if not rings or not _point_in_ring(lon, lat, rings[0]):
        return False
    return not any(_point_in_ring(lon, lat, hole) for hole in rings[1:])


def _load_regions(geojson_path: Path) -> list[tuple[str, str, tuple[float, float, float, float], list]]:
    geo = json.loads(geojson_path.read_text(encoding="utf-8"))
    regions = []
    for feat in geo.get("features", []):
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        polys = [coords] if gtype == "Polygon" else coords if gtype == "MultiPolygon" else []
        if not polys:
            continue
        xs = [pt[0] for poly in polys for ring in poly for pt in ring]
        ys = [pt[1] for poly in polys for ring in poly for pt in ring]
        if not xs or not ys:
            continue
        bbox = (min(xs), min(ys), max(xs), max(ys))
        regions.append((props.get("shapeID", ""), props.get("shapeName", ""), bbox, polys))
    return regions


def _find_region(lon: float, lat: float, regions: list) -> tuple[str | None, str | None]:
    for shape_id, shape_name, (minx, miny, maxx, maxy), polys in regions:
        if minx <= lon <= maxx and miny <= lat <= maxy:
            if any(_point_in_polygon(lon, lat, poly) for poly in polys):
                return shape_id, shape_name
    return None, None


def _clean_num(val, decimals: int = 2) -> float | None:
    if pd.isna(val):
        return None
    return round(float(val), decimals)


def _clean_int(val) -> int | None:
    if pd.isna(val):
        return None
    return int(round(float(val)))


def _clean_str(val) -> str | None:
    if pd.isna(val):
        return None
    s = str(val).strip()
    return s if s else None


def load_history_tiles(history_dir: Path) -> tuple[list[str], dict[str, dict[str, dict[str, list]]]]:
    """Dynamically discover all cached quarterly school Ookla parquet files.

    Returns (sorted_quarters, {kind: {quadkey: {quarter: [d_mbps, lat_ms, tests, devices]}}}).
    Works automatically for any future quarter file (e.g. 2026Q4, 2027Q1).
    """
    if not history_dir.exists():
        return [], {"fixed": {}, "mobile": {}}
    quarters: set[str] = set()
    by_kind: dict[str, dict[str, dict[str, list]]] = {"fixed": {}, "mobile": {}}
    for p in sorted(history_dir.glob("ookla_school_tiles_*.parquet")):
        m = HISTORY_RE.match(p.name)
        if not m:
            continue
        kind, qlabel = m.group(1), m.group(2)
        tdf = pd.read_parquet(p, columns=["quadkey", "avg_d_kbps", "avg_lat_ms", "tests", "devices"])
        if tdf.empty:
            continue
        quarters.add(qlabel)
        tdf = tdf.drop_duplicates("quadkey")
        store = by_kind[kind]
        for qk, dk, lat, tst, dev in zip(
            tdf["quadkey"].astype(str),
            tdf["avg_d_kbps"],
            tdf["avg_lat_ms"],
            tdf["tests"],
            tdf["devices"],
        ):
            rec = [
                round(float(dk) / 1000.0, 2) if pd.notna(dk) else None,
                round(float(lat), 1) if pd.notna(lat) else None,
                int(tst) if pd.notna(tst) else None,
                int(dev) if pd.notna(dev) else None,
            ]
            store.setdefault(qk, {})[qlabel] = rec
    return sorted(quarters), by_kind


def build_country_json(
    df: pd.DataFrame,
    iso2: str,
    iso3: str,
    geojson_path: Path,
    meta: dict,
    max_points: int,
) -> dict:
    regions = _load_regions(geojson_path)
    sub = df[df["country"] == iso2].copy()
    sub = sub.dropna(subset=["lat", "lon"])

    # Spatial join to Admin-1
    admin_ids, admin_names = [], []
    for lon, lat in zip(sub["lon"], sub["lat"]):
        sid, sname = _find_region(float(lon), float(lat), regions)
        admin_ids.append(sid)
        admin_names.append(sname)
    sub["admin1_id"] = admin_ids
    sub["admin1_boundary"] = admin_names
    sub = sub[sub["admin1_id"].notna()].copy()

    n_total = len(sub)
    if n_total > max_points:
        # Prioritize Ookla-matched and named schools, then deterministically stride-sample
        sub["_has_name"] = sub["name"].notna() & (sub["name"].astype(str).str.strip() != "")
        sub["_matched"] = sub["ookla_matched"].fillna(False).astype(bool)
        sub = sub.sort_values(
            ["_matched", "_has_name", "osm_id"],
            ascending=[False, False, True],
        ).reset_index(drop=True)
        matched_df = sub[sub["_matched"]]
        unmatched_df = sub[~sub["_matched"]]
        if len(matched_df) >= max_points:
            step = max(1, len(matched_df) // max_points)
            sub = matched_df.iloc[::step].head(max_points)
        else:
            need = max_points - len(matched_df)
            step = max(1, len(unmatched_df) // need) if need > 0 and len(unmatched_df) > 0 else 1
            sub = pd.concat([matched_df, unmatched_df.iloc[::step].head(need)], ignore_index=True)

    rows = []
    for _, r in sub.iterrows():
        name = _clean_str(r.get("name")) or f"OSM School ({r['osm_type']}/{r['osm_id']})"
        edu = _clean_str(r.get("isced_level")) or _clean_str(r.get("school"))
        rows.append({
            "school_name": name,
            "longitude": round(float(r["lon"]), 5),
            "latitude": round(float(r["lat"]), 5),
            "admin1_id": r["admin1_id"],
            "admin1_boundary": r["admin1_boundary"],
            "quadkey": (_clean_str(r.get("quadkey")) or "").zfill(16) if _clean_str(r.get("quadkey")) else None,
            "education_level": edu,
            "internet_access": _clean_str(r.get("internet_access")),
            "ookla_matched": bool(r.get("ookla_matched")),
            "fixed_avg_d_mbps": _clean_num(r.get("fixed_avg_d_mbps"), 2),
            "mobile_avg_d_mbps": _clean_num(r.get("mobile_avg_d_mbps"), 2),
            "fixed_avg_lat_ms": _clean_num(r.get("fixed_avg_lat_ms"), 1),
            "mobile_avg_lat_ms": _clean_num(r.get("mobile_avg_lat_ms"), 1),
            "fixed_tests": _clean_int(r.get("fixed_tests")),
            "fixed_devices": _clean_int(r.get("fixed_devices")),
            "mobile_tests": _clean_int(r.get("mobile_tests")),
            "mobile_devices": _clean_int(r.get("mobile_devices")),
            "synthetic": False,
        })

    periods = meta.get("ookla_periods") or {}
    period_label = periods.get("fixed") or periods.get("mobile") or "latest"
    return {
        "synthetic": False,
        "source": "osm_ookla_proxy",
        "asOf": period_label,
        "retrieved": meta.get("retrieved"),
        "schools_source": meta.get("schools_source"),
        "speed_source": meta.get("speed_source"),
        "status": meta.get("status"),
        "n_total": int(n_total),
        "n_shown": len(rows),
        "rows": rows,
    }


def build_country_history(
    rows: list[dict],
    quarters: list[str],
    history_by_kind: dict[str, dict[str, dict[str, list]]],
) -> dict:
    qks = sorted({r["quadkey"] for r in rows if r.get("quadkey")})
    tiles: dict[str, dict[str, list]] = {}
    for qk in qks:
        f_map = history_by_kind["fixed"].get(qk)
        m_map = history_by_kind["mobile"].get(qk)
        if not f_map and not m_map:
            continue
        entry: dict[str, list] = {}
        if f_map:
            entry["f"] = [f_map.get(q) for q in quarters]
        if m_map:
            entry["m"] = [m_map.get(q) for q in quarters]
        tiles[qk] = entry
    return {"quarters": quarters, "tiles": tiles}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", default="data/schools/schools_connectivity.csv")
    ap.add_argument("--meta", default="data/schools/schools_connectivity_meta.json")
    ap.add_argument("--geojson-dir", default="out/dashboard")
    ap.add_argument("--history-dir", default="data/schools/history")
    ap.add_argument("--outdir", default="data/schools")
    ap.add_argument("--max-points", type=int, default=5000)
    args = ap.parse_args()

    df = pd.read_csv(args.csv, low_memory=False, dtype={"quadkey": str})
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    geo_dir = Path(args.geojson_dir)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    quarters, history_by_kind = load_history_tiles(Path(args.history_dir))
    if quarters:
        print(f"Loaded Ookla history for {len(quarters)} quarters: {quarters[0]} .. {quarters[-1]}")

    for iso2, iso3 in ISO2_TO_ISO3.items():
        geo_path = geo_dir / f"{iso3}.geojson"
        if not geo_path.exists():
            print(f"  {iso3}: missing {geo_path}, skipping")
            continue
        payload = build_country_json(df, iso2, iso3, geo_path, meta, args.max_points)
        if quarters:
            payload["history_quarters"] = quarters
            payload["history_file"] = f"{iso3}_ookla_history.json"
        out_path = outdir / f"{iso3}_schools.json"
        out_path.write_text(
            json.dumps(payload, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
        hist_msg = ""
        if quarters:
            hist_payload = build_country_history(payload["rows"], quarters, history_by_kind)
            hist_path = outdir / f"{iso3}_ookla_history.json"
            hist_path.write_text(
                json.dumps(hist_payload, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )
            hist_msg = f" + history ({len(hist_payload['tiles'])} tiles)"
        print(f"  {iso3}: wrote {payload['n_shown']} / {payload['n_total']} schools -> {out_path}{hist_msg}")


if __name__ == "__main__":
    main()
