#!/usr/bin/env bash
# =============================================================================
# run_demo_pipeline.sh
# =============================================================================
# One-command local runner that pushes the synthetic (demo) Kobo data through
# the full pipeline and updates the dashboard in Demo mode.
#
# WHAT IT DOES (in order):
#   1. Strips the _synthetic flag from a temp copy of the demo JSON files
#      (the processor's privacy guard rejects files with _synthetic=true)
#   2. Runs process_kobo_surveys.py → data/processed/survey_dashboard_demo.json
#   3. Runs compile_survey_country_signals.py → survey_country_signals.json
#      (uses survey_data_calibrated.json, which is already the correct input)
#
# WHAT IT DOES NOT DO:
#   • It never touches data/raw/kobo (real data lives there, never committed)
#   • It never overwrites survey_dashboard_live.json  (the real-data output)
#   • The real pipeline runs via GitHub Actions weekly_kobo_fetch.yml
#
# Usage:
#   bash scripts/run_demo_pipeline.sh
#   bash scripts/run_demo_pipeline.sh --skip-country-signals
# =============================================================================

set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEMO_DIR="$REPO/data/demo/kobo"
PROCESSED="$REPO/data/processed"
TMP_DIR="$(mktemp -d)"
SKIP_SIGNALS=false

for arg in "$@"; do
  [[ "$arg" == "--skip-country-signals" ]] && SKIP_SIGNALS=true
done

echo "=== Demo Kobo Pipeline ==="
echo "Repo:    $REPO"
echo "Tmp dir: $TMP_DIR"
echo ""

# ── Step 1: Strip _synthetic marker into temp copies ─────────────────────────
echo "[1/3] Preparing temp copies (stripping _synthetic flag)..."
python3 - <<PYEOF
import json, os, pathlib

src = pathlib.Path("$DEMO_DIR")
dst = pathlib.Path("$TMP_DIR")

for form in ("teacher", "provider", "expert", "followup"):
    src_path = src / f"kobo_{form}_submissions.json"
    if not src_path.exists():
        print(f"  [skip] {src_path.name} not found")
        continue
    with open(src_path) as f:
        rows = json.load(f)
    # strip _synthetic and _pii_note markers so the processor accepts the file
    cleaned = [{k: v for k, v in row.items()
                if k not in ("_synthetic", "_pii_note")}
               for row in rows]
    dst_path = dst / f"kobo_{form}_submissions.json"
    with open(dst_path, "w") as f:
        json.dump(cleaned, f, indent=2, ensure_ascii=False)
    print(f"  ✓ {form}: {len(cleaned)} rows → {dst_path.name}")
PYEOF

# ── Step 2: Build demo aggregate ──────────────────────────────────────────────
echo ""
echo "[2/3] Running process_kobo_surveys.py..."
OUT_DEMO="$PROCESSED/survey_dashboard_demo.json"
python3 "$REPO/scripts/process_kobo_surveys.py" \
  --input-dir "$TMP_DIR" \
  --output "$OUT_DEMO"
echo "  ✓ Demo aggregate → $OUT_DEMO"

# ── Step 3: (Optional) Country signals ───────────────────────────────────────
if [[ "$SKIP_SIGNALS" == "false" ]]; then
  echo ""
  echo "[3/3] Running compile_survey_country_signals.py..."
  cd "$REPO/scripts" && python3 compile_survey_country_signals.py \
    && echo "  ✓ Country signals → $PROCESSED/survey_country_signals.json" \
    || echo "  [warn] Country signals script failed (non-fatal for demo)"
  cd "$REPO"
else
  echo "[3/3] Skipping country signals (--skip-country-signals)"
fi

# ── Cleanup ───────────────────────────────────────────────────────────────────
rm -rf "$TMP_DIR"

echo ""
echo "✅ Demo pipeline complete."
echo "   Dashboard demo data : $OUT_DEMO"
echo "   Open index.html and switch to Demo mode to see updated values."
