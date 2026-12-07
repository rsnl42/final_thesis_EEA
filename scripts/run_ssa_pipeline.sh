#!/usr/bin/env bash
set -euo pipefail

# Unified, replicable SSA data pipeline:
#   1. DHS Program API (all SSA countries, Total/Urban/Rural household access)
#   2. UNESCO UIS Public API (all SSA countries, 2015-present, incremental)
#   3. UNICEF MICS SDMX API (all SSA countries, FLS + Learning Gradient Urban/Rural)
#   4. Macro-fiscal compiler (COFOG >= 2020 recency guard + UIS fallback + IATI)
#   5. 10-year trend bundle for dashboard Option A sparklines & drawer
#   6. Africa map data rebuild

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/6] Fetching DHS household access indicators (all SSA)..."
python3 scripts/fetch_dhs.py --ssa --outdir data/dhs

echo "[2/6] Fetching UNESCO UIS SDG 4 & expenditure indicators (all SSA, 2015+, incremental)..."
python3 scripts/fetch_uis_ssa.py --ssa --start 2015 --incremental --outdir data/uis

echo "[3/6] Fetching UNICEF MICS FLS & Learning Gradient (all SSA)..."
python3 scripts/fetch_unicef_fls.py --flow EDUCATION_FLS --version 1.0 --ssa --indicators ED_FLS_READ,ED_FLS_NUM --outdir data/unicef
python3 scripts/fetch_unicef_fls.py --flow EDUCATION_LG --version 1.0 --ssa --indicators ED_LG_READ_GRD_WTD,ED_LG_NUM_GRD_WTD --outdir data/unicef

echo "[4/6] Compiling macro-fiscal ecosystem (COFOG >= 2020 recency guard + UIS fallback)..."
python3 scripts/compile_macro_fiscal_indicators.py --force-refresh

echo "[5/7] Building 10-year trend bundle (data/processed/trends_data.js)..."
python3 scripts/build_trends_bundle.py

echo "[6/7] Compiling Pillar 6 Access vs. Completion vs. Learning & Data Gaps..."
python3 scripts/compile_pillar6_data_gaps.py

echo "[7/7] Rebuilding SSA map data..."
if [ -f "scripts/build_africa_map_data.py" ]; then
  python3 scripts/build_africa_map_data.py
fi

echo "SSA pipeline complete."
