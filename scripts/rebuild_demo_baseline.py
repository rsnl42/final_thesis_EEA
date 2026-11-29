#!/usr/bin/env python3
"""
rebuild_demo_baseline.py
========================
Reads the 800 synthetic Kobo submissions (teacher/provider/expert) from
data/demo/kobo/ and builds:

  1. data/processed/survey_dashboard_demo.json
     - Full aggregate in the shape process_kobo_surveys.py would emit
       for a live batch (elecByLocation, internetDist, connectionSourceDist,
       workloadDist, offlineDist, deviceDist, dataPaymentDist, evidenceDist,
       decisionDriverDist, donorExitDist, systemConstraintDist, etc.)

  2. data/processed/survey_country_signals.json
     - Per-country teacher signals for the Discrepancy Matrix KPIs

  3. Regenerates the inline SURVEY_BASELINE blob inside index.html
     - teachers section gets all distribution fields (not just elecByLocation)
     - internetDist, connectionSourceDist, workloadDist added
     - Format is a plain list (matches JS .forEach() calls)

Usage:
  python3 scripts/rebuild_demo_baseline.py
"""

import json, re, math
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO / "data" / "demo" / "kobo"
PROC_DIR = REPO / "data" / "processed"
INDEX_HTML = REPO / "index.html"

SUPPRESSION = 5

# ── Option label maps ─────────────────────────────────────────────────────────
ELEC_LABELS = {
    "reliable_mains":  "Always reliable",
    "mains_cuts":      "Unreliable (frequent cuts)",
    "solar_generator": "Solar / generator only",
    "none":            "No electricity",
    "dont_know":       "Don't know",
}
INTERNET_LABELS = {
    "no_access":       "No access",
    "unreliable":      "Unreliable",
    "mostly_reliable": "Mostly reliable",
    "fully_reliable":  "Fully reliable",
}
CONN_SOURCE_LABELS = {
    "no_internet":      "No internet available",
    "school_provided":  "School-provided connection",
    "teacher_hotspot":  "Teacher personal hotspot (own cost)",
    "students_own":     "Students' own devices/data",
    "other":            "Other arrangement",
}
WORKLOAD_LABELS = {
    "reduce_it_a_lot":   "Reduces workload a lot",
    "reduce_it_a_little":"Reduces workload a little",
    "no_difference":     "No difference",
    "add_a_little":      "Adds a little workload",
    "add_a_lot":         "Adds a lot of workload",
}
OFFLINE_LABELS = {
    "fully_offline":     "Fully offline",
    "partly":            "Partly offline",
    "needs_connection":  "Needs a connection",
}
DEVICE_LABELS = {
    "basic_phone":        "Basic phone",
    "low_cost_smartphone":"Low-cost smartphone",
    "tablet_computer":    "Tablet or computer",
    "supplied_device":    "Dedicated device (supplied)",
    "no_personal_device": "No personal device required",
}
DATA_PAYER_LABELS = {
    "users_pay":       "Users pay (personal data cost)",
    "zero_rated":      "Zero-rated for users",
    "we_or_programme": "Provider / programme pays",
    "not_applicable":  "Not applicable",
}
EVIDENCE_LABELS = {
    "usage_data":           "Usage & engagement data",
    "user_feedback":        "User feedback / surveys",
    "own_outcome_study":    "Provider's own outcome study",
    "independent_evaluation":"Independent evaluation",
    "rct_comparison":       "RCT / comparison-group study",
    "none_yet":             "None yet",
    "other":                "Other",
}
DECISION_DRIVER_LABELS = {
    "ministry":          "Ministry / national agency",
    "other_gov":         "Other government bodies",
    "regional_local_gov":"Regional or local government",
    "schools_heads":     "Schools and head teachers",
    "donors":            "Donors and development agencies",
    "ngos":              "NGOs and implementing orgs",
    "edtech_companies":  "EdTech companies",
    "mno_bigtech":       "MNOs / large tech companies",
    "parents":           "Parents and households",
    "other":             "Other",
}
POST_PILOT_LABELS = {
    "sustained":     "Absorbed and sustained",
    "reduced":       "Significantly reduced",
    "stops":         "Programme stops / collapses",
    "taken_over":    "Taken over by another body",
    "varies_widely": "Varies widely",
    "no_view":       "No view / insufficient experience",
}
CONSTRAINT_LABELS = {
    "no_funding":              "Insufficient funding",
    "no_mandate":              "No clear mandate",
    "no_body":                 "No responsible body",
    "no_expertise":            "Lack of technical expertise",
    "language_capacity":       "Language / localisation gaps",
    "changes_government_staff":"Frequent staff turnover",
    "not_priority":            "Not a political priority",
    "info_abroad":             "Evidence stuck abroad / inaccessible",
    "other":                   "Other",
}

LOCATION_LABELS = {
    "major_city":   "A major city",
    "smaller_town": "A smaller town",
    "rural":        "A rural area",
}

# ── Helpers ───────────────────────────────────────────────────────────────────
def pct(n, total):
    return round(n / total * 100, 1) if total else 0.0

def make_dist(counter, label_map, total=None, top_n=None):
    """Return sorted list of {name, count, percentage}."""
    if total is None:
        total = sum(counter.values())
    items = []
    for code, label in label_map.items():
        count = counter.get(code, 0)
        items.append({"name": label, "count": count, "percentage": pct(count, total)})
    items.sort(key=lambda x: -x["count"])
    if top_n:
        items = items[:top_n]
    return items

def make_multi_dist(raw_list, label_map, top_n=None):
    """Space-separated multi-select field → flattened counter."""
    counter = Counter()
    for val in raw_list:
        if not val:
            continue
        for code in val.split():
            if code in label_map:
                counter[code] += 1
    items = []
    total_responses = len([v for v in raw_list if v])
    for code, label in label_map.items():
        count = counter.get(code, 0)
        items.append({"name": label, "count": count, "percentage": pct(count, total_responses)})
    items.sort(key=lambda x: -x["count"])
    if top_n:
        items = items[:top_n]
    return items, counter

def suppressed_dist(items, n, threshold=SUPPRESSION):
    return {"n": n, "suppressed": n < threshold, "items": items if n >= threshold else []}

# ── Load submissions ──────────────────────────────────────────────────────────
def load_json(path):
    with open(path) as f:
        d = json.load(f)
    return d if isinstance(d, list) else d.get("results", [])

teachers  = load_json(DEMO_DIR / "kobo_teacher_submissions.json")
providers = load_json(DEMO_DIR / "kobo_provider_submissions.json")
experts   = load_json(DEMO_DIR / "kobo_expert_submissions.json")

print(f"Loaded: {len(teachers)} teachers, {len(providers)} providers, {len(experts)} experts")

# ══════════════════════════════════════════════════════════════════════════════
# A. TEACHER AGGREGATES
# ══════════════════════════════════════════════════════════════════════════════
T = len(teachers)

# A1: Electricity by location (stacked bar)
loc_elec = defaultdict(lambda: Counter())
loc_counts = Counter()
for t in teachers:
    loc = t.get("A9_location", "")
    elec = t.get("B6_electricity", "")
    if loc and elec:
        loc_elec[loc][elec] += 1
        loc_counts[loc] += 1

elec_by_location = []
for loc_code in ["major_city", "smaller_town", "rural"]:
    loc_label = LOCATION_LABELS.get(loc_code, loc_code)
    ec = loc_elec.get(loc_code, Counter())
    n_loc = loc_counts.get(loc_code, 0)
    if n_loc == 0:
        continue
    always  = pct(ec.get("reliable_mains", 0), n_loc)
    mostly  = pct(ec.get("mains_cuts", 0), n_loc)      # treated as "mostly" for stacked bar
    solar   = pct(ec.get("solar_generator", 0), n_loc)
    none_   = pct(ec.get("none", 0), n_loc)
    dk      = pct(ec.get("dont_know", 0), n_loc)
    unreliable = round(mostly + solar, 1)               # combine cuts + solar as "unreliable"
    elec_by_location.append({
        "location": loc_label,
        "always":     always,
        "mostly":     round(mostly, 1),
        "solar":      solar,
        "unreliable": unreliable,
        "none":       none_,
        "dont_know":  dk,
        "n":          n_loc,
    })

# A2: Internet reliability distribution
internet_counter = Counter(t.get("B7_internet","") for t in teachers if t.get("B7_internet"))
internet_items = make_dist(internet_counter, INTERNET_LABELS, total=T)
internet_dist_list = internet_items  # plain list for JS .forEach()

# A3: Internet connection modality (new!)
conn_source_vals = [t.get("B7_connection_source","") for t in teachers]
conn_source_counter = Counter(v for v in conn_source_vals if v)
conn_source_items = make_dist(conn_source_counter, CONN_SOURCE_LABELS, total=T)
connection_source_dist = conn_source_items  # plain list

# A4: Workload impact
workload_counter = Counter()
for t in teachers:
    # D3_workload_effect is the net-impact field (add_a_lot, add_a_little, no_difference, etc.)
    v = t.get("D3_workload_effect", "")
    if v:
        workload_counter[v] += 1

# Try direct field names from the 800 generator
wl_total = sum(workload_counter.values())
workload_items = make_dist(workload_counter, WORKLOAD_LABELS, total=max(wl_total, 1))

# A5: Personal data spend (% paying out of pocket)
# B7_connection_source includes 'teacher_hotspot' as personal cost
personal_data_count = conn_source_counter.get("teacher_hotspot", 0)
personal_data_pct = pct(personal_data_count, T)

# A6: AI use (E1_ai_use)
ai_use_counter = Counter(t.get("E1_ai_use","") for t in teachers if t.get("E1_ai_use"))

# ══════════════════════════════════════════════════════════════════════════════
# B. PROVIDER AGGREGATES
# ══════════════════════════════════════════════════════════════════════════════
P = len(providers)

offline_counter = Counter(p.get("C2_offline","") for p in providers if p.get("C2_offline"))
offline_items = make_dist(offline_counter, OFFLINE_LABELS, total=P)

device_counter = Counter(p.get("C3_min_device","") for p in providers if p.get("C3_min_device"))
device_items = make_dist(device_counter, DEVICE_LABELS, total=P)
handset_pct = pct(device_counter.get("basic_phone",0) + device_counter.get("low_cost_smartphone",0), P)

data_payer_counter = Counter(p.get("C4_data_payer","") for p in providers if p.get("C4_data_payer"))
data_payer_items = make_dist(data_payer_counter, DATA_PAYER_LABELS, total=P)

evidence_vals = [p.get("G1_evidence","") for p in providers]
evidence_items, evidence_counter = make_multi_dist(evidence_vals, EVIDENCE_LABELS)

# ══════════════════════════════════════════════════════════════════════════════
# C. EXPERT AGGREGATES
# ══════════════════════════════════════════════════════════════════════════════
E = len(experts)

decision_vals = [e.get("B2_decision_drivers_1","") or e.get("B2_decision_drivers","") for e in experts]
decision_items, decision_counter = make_multi_dist(decision_vals, DECISION_DRIVER_LABELS)

donor_exit_counter = Counter(e.get("B3_after_pilots","") for e in experts if e.get("B3_after_pilots"))
donor_exit_items = make_dist(donor_exit_counter, POST_PILOT_LABELS, total=E)

constraint_vals = [e.get("D3_constraints","") or e.get("D3_most_urgent","") for e in experts]
constraint_items, constraint_counter = make_multi_dist(constraint_vals, CONSTRAINT_LABELS)

post_grant_risk_count = donor_exit_counter.get("stops",0) + donor_exit_counter.get("reduced",0)

# ══════════════════════════════════════════════════════════════════════════════
# D. COUNTRY SIGNALS (per-ISO for Discrepancy Matrix KPIs)
# ══════════════════════════════════════════════════════════════════════════════
country_teachers = defaultdict(list)
for t in teachers:
    iso = t.get("A1_country","")
    if iso:
        country_teachers[iso].append(t)

country_providers = defaultdict(list)
for p in providers:
    iso = p.get("A1_country","")
    if iso:
        country_providers[iso].append(p)

country_experts = defaultdict(list)
for e in experts:
    iso = e.get("A1_country","")
    if iso:
        country_experts[iso].append(e)

COUNTRY_NAMES = {
    "AGO":"Angola","BEN":"Benin","BWA":"Botswana","BFA":"Burkina Faso",
    "BDI":"Burundi","CPV":"Cabo Verde","CMR":"Cameroon","CAF":"Central African Republic",
    "TCD":"Chad","COM":"Comoros","COD":"Congo, Dem. Rep.","COG":"Congo, Rep.",
    "CIV":"Cote d'Ivoire","GNQ":"Equatorial Guinea","ERI":"Eritrea","SWZ":"Eswatini",
    "ETH":"Ethiopia","GAB":"Gabon","GMB":"Gambia, The","GHA":"Ghana","GIN":"Guinea",
    "GNB":"Guinea-Bissau","KEN":"Kenya","LSO":"Lesotho","LBR":"Liberia",
    "MDG":"Madagascar","MWI":"Malawi","MLI":"Mali","MRT":"Mauritania","MUS":"Mauritius",
    "MOZ":"Mozambique","NAM":"Namibia","NER":"Niger","NGA":"Nigeria","RWA":"Rwanda",
    "STP":"Sao Tome and Principe","SEN":"Senegal","SYC":"Seychelles","SLE":"Sierra Leone",
    "SOM":"Somalia, Fed. Rep.","ZAF":"South Africa","SSD":"South Sudan","SDN":"Sudan",
    "TZA":"Tanzania","TGO":"Togo","UGA":"Uganda","ZMB":"Zambia","ZWE":"Zimbabwe",
}

signals = {}

for iso, t_list in country_teachers.items():
    n = len(t_list)
    rural_list = [t for t in t_list if t.get("A9_location") == "rural"]
    rural_n = len(rural_list)

    # rural power outage (mains_cuts + none + solar_generator)
    rural_outage = [t for t in rural_list if t.get("B6_electricity") in ("mains_cuts","none","solar_generator")]
    rural_outage_count = len(rural_outage)
    rural_outage_pct = pct(rural_outage_count, rural_n) if rural_n else pct(
        sum(1 for t in t_list if t.get("B6_electricity") in ("mains_cuts","none","solar_generator")), n
    )

    # personal data (teacher_hotspot)
    personal_data_list = [t for t in t_list if t.get("B7_connection_source") == "teacher_hotspot"]
    c_personal_data_count = len(personal_data_list)
    c_personal_data_pct = pct(c_personal_data_count, n)

    # providers in this country
    p_list = country_providers.get(iso, [])
    p_n = len(p_list)
    phone_pct = pct(
        sum(1 for p in p_list if p.get("C3_min_device") in ("basic_phone","low_cost_smartphone")),
        p_n
    ) if p_n else None
    offline_pct = pct(
        sum(1 for p in p_list if p.get("C2_offline") == "fully_offline"),
        p_n
    ) if p_n else None

    # experts in this country
    e_list = country_experts.get(iso, [])
    e_n = len(e_list)
    c_donor_risk_count = sum(
        1 for e in e_list if e.get("B3_after_pilots") in ("stops","reduced")
    )
    donor_risk_pct = pct(c_donor_risk_count, e_n) if e_n else None

    # pct digital use
    digital_use = pct(sum(1 for t in t_list if t.get("B1_use_digital","").lower().startswith("yes")), n)

    signals[iso] = {
        "iso": iso,
        "country": COUNTRY_NAMES.get(iso, iso),
        "n": n,
        "pct": digital_use,
        "teachers_n": n,
        "rural_n": rural_n,
        "rural_outage_count": rural_outage_count,
        "rural_outage_pct": rural_outage_pct,
        "personal_data_count": c_personal_data_count,
        "personal_data_pct": c_personal_data_pct,
        "providers_n": p_n if p_n > 0 else None,
        "phone_pct": phone_pct,
        "offline_pct": offline_pct,
        "experts_n": e_n if e_n > 0 else None,
        "donor_risk_count": c_donor_risk_count if e_n > 0 else None,
        "donor_risk_pct": donor_risk_pct,
    }
    # Also add by country name for JS lookup
    signals[COUNTRY_NAMES.get(iso, iso)] = signals[iso]

# SSA Benchmark (_BENCHMARK)
signals["_BENCHMARK"] = {
    "rural_outage_pct":   round(sum(signals[iso].get("rural_outage_pct",0) for iso in COUNTRY_NAMES if iso in signals) / max(len([iso for iso in COUNTRY_NAMES if iso in signals]),1), 1),
    "rural_outage_count": sum(signals[iso].get("rural_outage_count",0) for iso in COUNTRY_NAMES if iso in signals),
    "rural_n":            sum(signals[iso].get("rural_n",0) for iso in COUNTRY_NAMES if iso in signals),
    "personal_data_pct":  round(sum(signals[iso].get("personal_data_pct",0) for iso in COUNTRY_NAMES if iso in signals) / max(len([iso for iso in COUNTRY_NAMES if iso in signals]),1), 1),
    "personal_data_count":sum(signals[iso].get("personal_data_count",0) for iso in COUNTRY_NAMES if iso in signals),
    "teachers_n":         T,
    "phone_pct":          round(pct(device_counter.get("basic_phone",0)+device_counter.get("low_cost_smartphone",0), P), 1),
    "offline_pct":        round(pct(offline_counter.get("fully_offline",0), P), 1),
    "providers_n":        P,
    "donor_risk_pct":     round(pct(post_grant_risk_count, E), 1),
    "donor_risk_count":   post_grant_risk_count,
    "experts_n":          E,
    "macro_rural_elec_pct": 28.4,
    "macro_fixed_bb":       "< 1.2",
}

print(f"Built signals for {len([k for k in signals if len(k)==3])} ISO codes")

# ══════════════════════════════════════════════════════════════════════════════
# E. SAVE AGGREGATED FILES
# ══════════════════════════════════════════════════════════════════════════════
from datetime import datetime, timezone

generated_at = datetime.now(timezone.utc).isoformat()

demo_dashboard = {
    "schemaVersion": "2.1",
    "mode": "demo",
    "status": "ok",
    "generatedAt": generated_at,
    "suppressionThreshold": SUPPRESSION,
    "metadata": {
        "studyTitle": "Sub-Saharan Africa EdTech Landscape Review (Synthetic Demo · N=800)",
        "totalRespondents": T + P + E,
        "summaryStats": {
            "totalRespondents": T + P + E,
            "totalTeachers": T,
            "totalProviders": P,
            "totalExperts": E,
            "countriesRepresented": len([k for k in signals if len(k)==3]),
        },
        "lastUpdated": generated_at,
    },
    "teachers": {
        "total": T,
        "elecByLocation": elec_by_location,
        "internetDist": suppressed_dist(internet_dist_list, T),
        "connectionSourceDist": suppressed_dist(connection_source_dist, T),
        "workloadDist": suppressed_dist(workload_items, wl_total),
        "quotes": [],
    },
    "providers": {
        "total": P,
        "offlineDist": suppressed_dist(offline_items, P),
        "deviceDist": suppressed_dist(device_items, P),
        "handsetPercentage": handset_pct,
        "dataPaymentDist": suppressed_dist(data_payer_items, P),
        "evidenceDist": suppressed_dist(evidence_items, len([v for v in evidence_vals if v])),
    },
    "experts": {
        "total": E,
        "decisionDriverDist": suppressed_dist(decision_items, len([v for v in decision_vals if v])),
        "donorExitDist": suppressed_dist(donor_exit_items, E),
        "systemConstraintDist": suppressed_dist(constraint_items, len([v for v in constraint_vals if v])),
        "postGrantRiskCount": post_grant_risk_count,
    },
    "countrySignals": {iso: signals[iso] for iso in signals if len(str(iso))==3},
    "followup": {"total": 0, "suppressed": True},
}

with open(PROC_DIR / "survey_dashboard_demo.json", "w") as f:
    json.dump(demo_dashboard, f, indent=2)
print("Saved: data/processed/survey_dashboard_demo.json")

with open(PROC_DIR / "survey_country_signals.json", "w") as f:
    json.dump(signals, f, indent=2)
print("Saved: data/processed/survey_country_signals.json")

# ══════════════════════════════════════════════════════════════════════════════
# F. PATCH index.html SURVEY_BASELINE
# ══════════════════════════════════════════════════════════════════════════════
# Build the SURVEY_BASELINE teachers section with all distribution fields

# elecByLocation for SURVEY_BASELINE needs the compact {always, mostly, unreliable, none} format
elec_baseline = []
for row in elec_by_location:
    elec_baseline.append({
        "location": row["location"],
        "always": row["always"],
        "mostly": row["mostly"],
        "unreliable": row["unreliable"],
        "none": row["none"],
    })

# internetDist for SURVEY_BASELINE = plain list (JS calls .forEach())
internet_baseline = internet_dist_list  # already a plain list

# connectionSourceDist for SURVEY_BASELINE = plain list
conn_source_baseline = connection_source_dist

# workloadDist for SURVEY_BASELINE = plain list
workload_baseline = workload_items

# Build quotes from records
quotes = []

# Read index.html
html = INDEX_HTML.read_text(encoding="utf-8")

# Find and replace the SURVEY_BASELINE teachers section
# Specifically: replace the existing teachers block (from "elecByLocation" array to "records")
# Pattern: match from start of teachers object to end of teachers block
# We'll replace the entire SURVEY_BASELINE constant

# Build new metadata for SURVEY_BASELINE
meta_stats_n = T + P + E
countries_set = set(COUNTRY_NAMES.get(iso, iso) for iso in signals if len(str(iso))==3)
all_countries = sorted(countries_set)

new_baseline_teachers = {
    "total": T,
    "countries": all_countries,
    "elecByLocation": elec_baseline,
    "internetDist": internet_baseline,
    "connectionSourceDist": conn_source_baseline,
    "workloadDist": workload_baseline,
    "records": [],  # Will keep existing records if present
}

# Build new providers section
new_baseline_providers = {
    "total": P,
    "offlineDist": offline_items,
    "deviceDist": device_items,
    "handsetPercentage": handset_pct,
    "dataPaymentDist": data_payer_items,
    "evidenceDist": evidence_items,
}

# Build new experts section
new_baseline_experts = {
    "total": E,
    "decisionDriverDist": decision_items,
    "donorExitDist": donor_exit_items,
    "systemConstraintDist": constraint_items,
    "postGrantRiskCount": post_grant_risk_count,
}

# Extract existing records from the SURVEY_BASELINE in index.html
records_match = re.search(r'"records":\s*(\[[\s\S]*?\])\s*\}(?=\s*,\s*"providers")', html)
existing_records = []
if records_match:
    try:
        existing_records = json.loads(records_match.group(1))
        print(f"Extracted {len(existing_records)} existing teacher records from index.html")
    except Exception as e:
        print(f"Warning: could not parse existing records: {e}")

new_baseline_teachers["records"] = existing_records[:600]  # keep up to 600

# Build the new SURVEY_BASELINE dict
new_baseline = {
    "metadata": {
        "studyTitle": "Sub-Saharan Africa EdTech Landscape Review (Kobo-Schema Synthetic Baseline · N=800)",
        "initiative": "Global EdTech Alliance of Alliances · UNESCO Global Education Coalition",
        "lastUpdated": generated_at,
        "calibrationStatus": "Generated from latest SSA AoA XLSForm instruments v1; calibrated against WDI 2024, GEM 2023, AfroBench, Briter, and HolonIQ",
        "totalCountries": len(all_countries),
        "allCountries": all_countries,
        "linguisticBlocs": ["All Blocs", "Anglophone", "Francophone", "Lusophone"],
        "regions": ["All Regions", "West Africa", "East Africa", "Southern Africa", "Central Africa"],
        "summaryStats": {
            "totalRespondents": meta_stats_n,
            "totalTeachers": T,
            "totalProviders": P,
            "totalExperts": E,
            "countriesRepresented": len([k for k in signals if len(k)==3]),
            "ruralPercentage": pct(sum(1 for t in teachers if t.get("A9_location")=="rural"), T),
            "donorExitVulnerability": round(pct(post_grant_risk_count, E), 1),
        },
    },
    "teachers": new_baseline_teachers,
    "providers": new_baseline_providers,
    "experts": new_baseline_experts,
}

# Inject into index.html — replace the const SURVEY_BASELINE block
# Match: const SURVEY_BASELINE = { ... }; (up to the next const or the end of the block)
baseline_pattern = re.compile(
    r'([ \t]*const SURVEY_BASELINE\s*=\s*)(\{[\s\S]*?\})\s*;',
    re.MULTILINE
)

baseline_match = baseline_pattern.search(html)
if baseline_match:
    new_json = json.dumps(new_baseline, indent=2, ensure_ascii=False)
    # Indent lines 2..N to match surrounding code (4 spaces), keep opening '{' on same line
    json_lines = new_json.split("\n")
    indented_json = json_lines[0] + "\n" + "\n".join("    " + line if line else line for line in json_lines[1:])
    replacement = baseline_match.group(1).rstrip() + " " + indented_json + ";"
    new_html = html[:baseline_match.start()] + replacement + html[baseline_match.end():]
    print("✓ Patched SURVEY_BASELINE in index.html")
else:
    print("✗ Could not find SURVEY_BASELINE in index.html — skipping patch")
    new_html = html

# ── Also patch SURVEY_COUNTRY_SIGNALS in index.html ──────────────────────────
signals_pattern = re.compile(
    r'([ \t]*const SURVEY_COUNTRY_SIGNALS\s*=\s*)(\{[\s\S]*?\})\s*;',
    re.MULTILINE
)
signals_match = signals_pattern.search(new_html)
if signals_match:
    new_sigs_json = json.dumps(signals, indent=2, ensure_ascii=False)
    sigs_lines = new_sigs_json.split("\n")
    indented_sigs = sigs_lines[0] + "\n" + "\n".join("    " + line if line else line for line in sigs_lines[1:])
    replacement_sigs = signals_match.group(1).rstrip() + " " + indented_sigs + ";"
    new_html = new_html[:signals_match.start()] + replacement_sigs + new_html[signals_match.end():]
    print("✓ Patched SURVEY_COUNTRY_SIGNALS in index.html")
else:
    print("✗ Could not find SURVEY_COUNTRY_SIGNALS in index.html — skipping")

# ── Fix JS: t.internetDist.forEach → t.internetDist.items?.forEach or similar ─
# The renderSurveyDashboard function calls t.internetDist.forEach(item => ...)
# but after our patch, internetDist is now a plain list in SURVEY_BASELINE.
# In survey_dashboard_demo.json it's {n, suppressed, items:[]}
# renderSurveyDashboard uses CURRENT_SURVEY (cloned from SURVEY_BASELINE) → plain list → fine.
# renderRealSurveyDashboard uses CURRENT_SURVEY loaded from live JSON → needs .items
# The fix is to normalize on load. We'll patch the renderSurveyDashboard JS.

# Find the internet dist rendering in renderSurveyDashboard:
old_inet_render = '''      const internetContainer = document.getElementById('chart-internet-dist');
      if (internetContainer && t.internetDist) {
        let htmlInt = '';
        t.internetDist.forEach(item => {'''

new_inet_render = '''      const internetContainer = document.getElementById('chart-internet-dist');
      if (internetContainer && t.internetDist) {
        let htmlInt = '';
        const _internetItems = Array.isArray(t.internetDist) ? t.internetDist : (t.internetDist.items || []);
        _internetItems.forEach(item => {'''

if old_inet_render in new_html:
    new_html = new_html.replace(old_inet_render, new_inet_render, 1)
    print("✓ Patched internetDist.forEach() to handle both list and {items:[]} formats")
else:
    print("✗ Could not find internetDist.forEach() pattern to patch")

# Also patch connectionSourceDist rendering — add it after internetDist rendering
# Find where workload is rendered and insert connectionSourceDist before it
conn_insert_target = "      // A3: Workload Impact List"
conn_insert_code = """
      // A2b: Internet Connection Modality (new!)
      const connSrcContainer = document.getElementById('chart-connection-source');
      if (connSrcContainer) {
        const _connItems = Array.isArray(t.connectionSourceDist) ? t.connectionSourceDist : (t.connectionSourceDist?.items || []);
        if (_connItems.length > 0) {
          let htmlConn = '';
          _connItems.forEach(item => {
            const isOwnCost = item.name.toLowerCase().includes('personal') || item.name.toLowerCase().includes('own cost');
            htmlConn += '<div>';
            htmlConn += '  <div class="flex justify-between text-[11px] mb-0.5"><span class="text-stone-700 truncate pr-2">' + item.name + '</span><span class="font-mono font-bold ' + (isOwnCost ? 'text-amber-800' : 'text-stone-700') + '">' + item.percentage + '%</span></div>';
            htmlConn += '  <div class="w-full bg-stone-200 rounded-full h-2 overflow-hidden">';
            htmlConn += '    <div style="width:' + item.percentage + '%;\" class="h-full ' + (isOwnCost ? 'bg-amber-600' : 'bg-teal-600') + ' rounded-full"></div>';
            htmlConn += '  </div>';
            htmlConn += '</div>';
          });
          connSrcContainer.innerHTML = htmlConn;
        } else {
          connSrcContainer.innerHTML = '<p class="text-xs text-stone-400 italic">Connection modality data not available</p>';
        }
      }

"""
if 'const connSrcContainer' in new_html:
    print("✓ connectionSourceDist rendering already present in renderSurveyDashboard")
elif conn_insert_target in new_html:
    new_html = new_html.replace(conn_insert_target, conn_insert_code + "      // A3: Workload Impact List", 1)
    print("✓ Injected connectionSourceDist rendering into renderSurveyDashboard")
else:
    print("✗ Could not find workload comment anchor to insert connectionSourceDist")

# Write the patched index.html
INDEX_HTML.write_text(new_html, encoding="utf-8")
print(f"\n✓ Wrote updated index.html ({len(new_html):,} chars)")
print("\nSummary of distributions built:")
print(f"  Teachers  : {T} total | elecByLocation({len(elec_by_location)} locs) | internetDist({len(internet_dist_list)} items) | connectionSourceDist({len(connection_source_dist)} items) | workloadDist({len(workload_items)} items)")
print(f"  Providers : {P} total | offlineDist({len(offline_items)}) | deviceDist({len(device_items)}) | dataPaymentDist({len(data_payer_items)}) | evidenceDist({len(evidence_items)})")
print(f"  Experts   : {E} total | decisionDriverDist({len(decision_items)}) | donorExitDist({len(donor_exit_items)}) | systemConstraintDist({len(constraint_items)})")
print(f"  Countries : {len([k for k in signals if len(k)==3])} ISO codes in SURVEY_COUNTRY_SIGNALS")
print(f"\nPersonal data spend (teacher_hotspot): {personal_data_count}/{T} = {personal_data_pct}%")
print(f"Post-grant risk (stops/reduced): {post_grant_risk_count}/{E} = {round(pct(post_grant_risk_count,E),1)}%")
