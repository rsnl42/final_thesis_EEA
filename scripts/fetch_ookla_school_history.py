#!/usr/bin/env python3
"""Fetch quarterly Ookla Open Data tiles for our OSM school quadkeys.

Stores one compact parquet file per (type, year, quarter) under
data/schools/history/ and skips quarters already downloaded locally.
Automatically probes future quarters (e.g. 2026Q4, 2027Q1, ...) up to the
current calendar quarter when run with --start 2024-1 (default).

Usage:
    python3 scripts/fetch_ookla_school_history.py
    python3 scripts/fetch_ookla_school_history.py --start 2024-1 --types fixed,mobile
    python3 scripts/fetch_ookla_school_history.py --end 2027-1
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.fs as pafs
import pyarrow.parquet as pq

OOKLA_BUCKET_PATH = "ookla-open-data/parquet/performance"
COLS = ["quadkey", "avg_d_kbps", "avg_u_kbps", "avg_lat_ms", "tests", "devices"]


def ookla_s3_path(kind: str, year: int, quarter: int) -> str:
    month = (quarter - 1) * 3 + 1
    return (
        f"{OOKLA_BUCKET_PATH}/type={kind}/year={year}/quarter={quarter}/"
        f"{year}-{month:02d}-01_performance_{kind}_tiles.parquet"
    )


def iter_quarters(start: tuple[int, int], end: tuple[int, int]):
    y, q = start
    while (y, q) <= end:
        yield y, q
        q += 1
        if q > 4:
            y, q = y + 1, 1


def parse_yq(val: str) -> tuple[int, int]:
    parts = val.upper().replace("Q", "-").split("-")
    return int(parts[0]), int(parts[1])


def current_yq() -> tuple[int, int]:
    today = date.today()
    return today.year, (today.month - 1) // 3 + 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--schools-csv", default="data/schools/schools_connectivity.csv")
    ap.add_argument("--outdir", default="data/schools/history")
    ap.add_argument("--start", default="2024-1", help="First quarter YYYY-Q (default: 2024-1)")
    ap.add_argument("--end", default=None, help="Last quarter YYYY-Q (default: current calendar quarter)")
    ap.add_argument("--types", default="fixed,mobile")
    ap.add_argument("--force", action="store_true", help="Re-download even if cached locally")
    args = ap.parse_args()

    start = parse_yq(args.start)
    end = parse_yq(args.end) if args.end else current_yq()
    kinds = [k.strip() for k in args.types.split(",") if k.strip()]

    df = pd.read_csv(args.schools_csv, usecols=["quadkey"], dtype={"quadkey": str})
    quadkeys = sorted(df["quadkey"].dropna().str.strip().str.zfill(16).unique().tolist())
    print(f"Loaded {len(quadkeys):,} unique school quadkeys from {args.schools_csv}")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    fs = pafs.S3FileSystem(anonymous=True, region="us-west-2")

    fetched_meta: list[dict] = []
    for y, q in iter_quarters(start, end):
        qlabel = f"{y}Q{q}"
        for kind in kinds:
            out_path = outdir / f"ookla_school_tiles_{kind}_{qlabel}.parquet"
            if out_path.exists() and not args.force:
                n = pq.read_metadata(out_path).num_rows
                print(f"  {kind:6s} {qlabel}: cached ({n:,} tiles)")
                fetched_meta.append({"kind": kind, "quarter": qlabel, "rows": n, "status": "cached"})
                continue
            s3_path = ookla_s3_path(kind, y, q)
            try:
                tbl = pq.read_table(
                    s3_path,
                    filesystem=fs,
                    columns=COLS,
                    filters=[("quadkey", "in", quadkeys)],
                )
                pq.write_table(tbl, out_path, compression="snappy")
                print(f"  {kind:6s} {qlabel}: fetched {tbl.num_rows:,} tiles -> {out_path.name}")
                fetched_meta.append({"kind": kind, "quarter": qlabel, "rows": tbl.num_rows, "status": "fetched"})
            except (FileNotFoundError, OSError) as exc:
                print(f"  {kind:6s} {qlabel}: not available on S3 yet ({type(exc).__name__})")
                fetched_meta.append({"kind": kind, "quarter": qlabel, "rows": 0, "status": "unavailable"})

    meta_path = outdir / "manifest.json"
    meta_path.write_text(
        json.dumps(
            {
                "updated": pd.Timestamp.now("UTC").isoformat(),
                "source": "s3://ookla-open-data/parquet/performance/",
                "start": f"{start[0]}Q{start[1]}",
                "end": f"{end[0]}Q{end[1]}",
                "n_school_quadkeys": len(quadkeys),
                "quarters": fetched_meta,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {meta_path}")


if __name__ == "__main__":
    main()
