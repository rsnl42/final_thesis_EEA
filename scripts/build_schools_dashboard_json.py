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
from pathlib import Path

import pandas as pd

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


def _clean_str(val) -> str | None:
    if pd.isna(val):
        return None
    s = str(val).strip()
    return s if s else None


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
            "education_level": edu,
            "internet_access": _clean_str(r.get("internet_access")),
            "ookla_matched": bool(r.get("ookla_matched")),
            "fixed_avg_d_mbps": _clean_num(r.get("fixed_avg_d_mbps"), 2),
            "mobile_avg_d_mbps": _clean_num(r.get("mobile_avg_d_mbps"), 2),
            "fixed_avg_lat_ms": _clean_num(r.get("fixed_avg_lat_ms"), 1),
            "mobile_avg_lat_ms": _clean_num(r.get("mobile_avg_lat_ms"), 1),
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", default="data/schools/schools_connectivity.csv")
    ap.add_argument("--meta", default="data/schools/schools_connectivity_meta.json")
    ap.add_argument("--geojson-dir", default="out/dashboard")
    ap.add_argument("--outdir", default="data/schools")
    ap.add_argument("--max-points", type=int, default=3000)
    args = ap.parse_args()

    df = pd.read_csv(args.csv, low_memory=False)
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    geo_dir = Path(args.geojson_dir)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    for iso2, iso3 in ISO2_TO_ISO3.items():
        geo_path = geo_dir / f"{iso3}.geojson"
        if not geo_path.exists():
            print(f"  {iso3}: missing {geo_path}, skipping")
            continue
        payload = build_country_json(df, iso2, iso3, geo_path, meta, args.max_points)
        out_path = outdir / f"{iso3}_schools.json"
        out_path.write_text(
            json.dumps(payload, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"  {iso3}: wrote {payload['n_shown']} / {payload['n_total']} schools -> {out_path}")


if __name__ == "__main__":
    main()
