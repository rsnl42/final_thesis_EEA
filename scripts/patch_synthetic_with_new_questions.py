#!/usr/bin/env python3
"""
patch_synthetic_with_new_questions.py
===============================================================================
Regenerates fully-realistic synthetic Kobo submission files for all four
SSA AoA survey forms:

  expert / provider / teacher   — patch existing 50-row files in-place,
                                   filling gaps with plausibly-missing values
  followup                       — generate fresh synthetic data that
                                   demonstrates how sensitive PII is stored

Design principles
-----------------
  • Missing ≠ broken: optional questions are skipped at empirically-plausible
    rates, mimicking real data-collection dirt (fatigue, skip-logic, refusals).
  • Required fields are always populated.
  • GPS: each form has an opt-in consent question.  ~40 % of respondents say
    "yes"; those submissions get realistic SSA GPS coordinates.
  • _other free-text, long open narrative, and PII fields are left blank in
    main surveys (realistic).
  • Followup: PII is pseudonymised (plausible names / obfuscated emails) so the
    file demonstrates the separate storage pattern without real identifiers.

Inputs  (read-only):
  - AoA survey/xlsform/*.xlsx
  - data/demo/kobo/kobo_*_submissions.json  (expert / provider / teacher)

Outputs:
  - data/demo/kobo/kobo_*_submissions.json        (patched in-place)
  - data/demo/kobo/kobo_*_submissions_BACKUP_<date>.json
  - data/demo/kobo/kobo_followup_submissions.json (new)
  - data/demo/kobo/live_test/kobo_*_live_test.json (10-row uploadable files)

Usage:
  python scripts/patch_synthetic_with_new_questions.py
===============================================================================
"""

import json, os, random, shutil, datetime, math
import openpyxl

random.seed(42)

# ─────────────────────────────────────────────────────────────────────────────
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XLSFORMS = {
    "expert":   os.path.join(REPO_ROOT, "AoA survey/xlsform/SSA_Expert_Consultation_R1_v1_EN_XLSForm.xlsx"),
    "provider": os.path.join(REPO_ROOT, "AoA survey/xlsform/SSA_Provider_Survey_v1_EN_XLSForm.xlsx"),
    "teacher":  os.path.join(REPO_ROOT, "AoA survey/xlsform/SSA_Teacher_Survey_v1_EN_XLSForm.xlsx"),
    "followup": os.path.join(REPO_ROOT, "AoA survey/xlsform/SSA_Followup_Contact_Optin_v1_EN_XLSForm.xlsx"),
}
DEMO_DIR = os.path.join(REPO_ROOT, "data/demo/kobo")
LIVE_DIR = os.path.join(DEMO_DIR, "live_test")
os.makedirs(LIVE_DIR, exist_ok=True)

TODAY = datetime.date.today().isoformat()

# ── Missingness rates per question "tier" ─────────────────────────────────────
# Probability that an optional field is LEFT BLANK (None → omit from JSON)
MISS = {
    "metadata":   0.00,  # start, today, consent – always present
    "required":   0.00,  # XLSForm required=yes – always present
    "core_demo":  0.05,  # section A demographics – nearly always answered
    "substantive":0.18,  # main survey Qs – occasional skip / fatigue
    "follow_up":  0.30,  # later sections – higher fatigue drop-off
    "sensitive":  0.42,  # personal opinion, wellbeing, PII-adjacent
    "open_text":  0.72,  # free narrative – mostly skipped in real surveys
    "other_spec": 1.00,  # _other specify fields – almost never filled
    "gps":        0.00,  # handled separately via consent gate
}

def miss_rate(q_name: str, section: str, is_required: bool) -> float:
    if is_required:
        return MISS["required"]
    if q_name in ("start", "today", "instrument_version", "consent_agreed"):
        return MISS["metadata"]
    if q_name.endswith("_other"):
        return MISS["other_spec"]
    # open-text sentiment / narrative fields
    if any(k in q_name for k in ("comment","anything","suggest","note","example","gaps","agenda","reasons")):
        return MISS["open_text"]
    # sensitive / wellbeing
    if section in ("E","F","G") or any(k in q_name for k in
        ("wellbeing","anxiety","bullying","concentration","spend","private","personal")):
        return MISS["sensitive"]
    # core demographics
    if section == "A":
        return MISS["core_demo"]
    # later follow-up sections
    if section in ("G","H","I","J"):
        return MISS["follow_up"]
    return MISS["substantive"]

def section_of(q_name: str) -> str:
    """Return the letter-section prefix (A, B, C …) from a field name."""
    if q_name and q_name[0].isalpha():
        return q_name[0].upper()
    return "X"

# ── SSA geography ─────────────────────────────────────────────────────────────
SSA_COUNTRIES = [
    "AGO","BEN","BWA","BFA","BDI","CPV","CMR","CAF","TCD","COM","COD","COG",
    "CIV","GNQ","ERI","SWZ","ETH","GAB","GMB","GHA","GIN","GNB","KEN","LSO",
    "LBR","MDG","MWI","MLI","MRT","MUS","MOZ","NAM","NER","NGA","RWA","STP",
    "SEN","SYC","SLE","SOM","ZAF","SSD","SDN","TZA","TGO","UGA","ZMB","ZWE",
]
PILOT_COUNTRIES = ["KEN","RWA","MUS","ZMB","NGA","GHA"]

# Approximate bounding boxes (lat_min, lat_max, lon_min, lon_max) per ISO
GPS_BOXES = {
    "KEN": (-4.7, 4.6, 33.9, 41.9),   "RWA": (-2.8,-1.1, 28.9, 30.9),
    "MUS": (-20.5,-19.9, 57.3, 57.8), "ZMB": (-18.0,-8.2, 21.9, 33.7),
    "NGA": (4.3, 13.9, 2.7, 14.7),   "GHA": (4.7, 11.2, -3.3, 1.2),
    "TZA": (-11.7, -1.0, 29.3, 40.4), "UGA": (-1.5, 4.2, 29.5, 35.0),
    "ZAF": (-34.8,-22.1, 16.5, 32.9), "SEN": (12.3, 16.7,-17.5,-11.4),
    "ETH": (3.4, 14.9, 32.9, 47.9),   "MOZ": (-26.9,-10.5, 32.3, 40.8),
}
DEFAULT_BOX = (-10.0, 10.0, 15.0, 35.0)  # generic SSA

def random_gps(country: str) -> str:
    """Return a 'lat lon alt accuracy' string realistic for the country."""
    box = GPS_BOXES.get(country, DEFAULT_BOX)
    lat = round(random.uniform(box[0], box[1]), 6)
    lon = round(random.uniform(box[2], box[3]), 6)
    alt = round(random.uniform(500, 1800), 1)
    acc = round(random.uniform(3.0, 25.0), 1)
    return f"{lat} {lon} {alt} {acc}"

def pick_country() -> str:
    if random.random() < 0.60:
        return random.choice(PILOT_COUNTRIES)
    return random.choice(SSA_COUNTRIES)

# ── Timestamps ────────────────────────────────────────────────────────────────
def fake_start(days_range: int = 90) -> str:
    days_ago = random.randint(0, days_range)
    dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
        days=days_ago, minutes=random.randint(0, 1440))
    return dt.strftime("%Y-%m-%dT%H:%M:%S")

# ── Pseudonymous PII pools (for followup form) ────────────────────────────────
_FIRST = ["Amara","Kwame","Fatima","Chidi","Naledi","Olusegun","Aisha","Tendai",
          "Miriam","Emeka","Zara","David","Grace","Samuel","Nkechi","Ibrahim"]
_LAST  = ["Mensah","Okafor","Diallo","Mwangi","Dlamini","Traoré","Nkosi",
          "Kamau","Banda","Osei","Nwosu","Touré","Gueye","Kimani","Boateng"]
_DOMAINS = ["edu.example","university.example","ngo.example","edtech.example",
            "research.example","ministry.example"]
_ORGS = ["African EdTech Initiative","Bright Futures Foundation","Digital Learn SSA",
         "EduConnect Africa","LearnLab NGO","Ministry of Education (obs.)","TechBridge Foundation",
         "Ubuntu Schools Network","Vilearn Cooperative","African Schools Alliance"]

def fake_name() -> str:
    return f"{random.choice(_FIRST)} {random.choice(_LAST)}"

def fake_email(name: str) -> str:
    """Generate an obviously-synthetic email from the pseudonymous name."""
    slug = name.lower().replace(" ", ".")
    domain = random.choice(_DOMAINS)
    return f"{slug}@{domain}"

def fake_phone() -> str | None:
    if random.random() < 0.45:   # ~45 % share a phone number
        prefix = random.choice(["+254","+234","+250","+260","+233","+27"])
        num = "".join([str(random.randint(0,9)) for _ in range(9)])
        return f"{prefix}{num}"
    return None

# ── Load XLSForm ──────────────────────────────────────────────────────────────
def load_xlsform(path: str):
    if not os.path.exists(path):
        return [], {}
    wb = openpyxl.load_workbook(path, data_only=True)

    choices: dict[str, list] = {}
    if "choices" in wb.sheetnames:
        ws_c = wb["choices"]
        ch_h = [c.value for c in ws_c[1]]
        try:
            li, vi = ch_h.index("list_name"), ch_h.index("name")
        except ValueError:
            li, vi = 0, 1
        for row in ws_c.iter_rows(min_row=2, values_only=True):
            if row[li] and row[vi]:
                choices.setdefault(str(row[li]), []).append(str(row[vi]))

    ws_s = wb["survey"]
    hdrs = [c.value for c in ws_s[1]]
    get  = lambda h: hdrs.index(h) if h in hdrs else None
    ni, ti, ri = get("name"), get("type"), get("required")

    questions = []
    for row in ws_s.iter_rows(min_row=2, values_only=True):
        qname = row[ni] if ni is not None else None
        qtype = str(row[ti]) if ti is not None and row[ti] else ""
        if not qname or not qtype:
            continue
        if any(qtype.startswith(p) for p in ("begin","end","note","calculate")):
            continue
        req = str(row[ri]).strip() if ri is not None and row[ri] else ""
        list_name = None
        if qtype.startswith("select_one") or qtype.startswith("select_multiple"):
            parts = qtype.split()
            if len(parts) > 1:
                list_name = parts[1]
        questions.append({
            "name":      qname,
            "type":      qtype,
            "required":  req,
            "list_name": list_name,
            "choices":   choices.get(list_name, []) if list_name else [],
        })
    return questions, choices


# ── Core value simulator ──────────────────────────────────────────────────────
def simulate_value(q: dict, country: str = None, gps_consented: bool = False) -> object:
    name    = q["name"]
    qtype   = q["type"]
    choices = q["choices"]
    is_req  = q.get("required", "").lower() in ("yes","true","1")
    section = section_of(name)

    # ── Missingness gate ──────────────────────────────────────────────────────
    p_miss = miss_rate(name, section, is_req)
    if p_miss >= 1.0:
        return None
    if p_miss > 0 and random.random() < p_miss:
        return None          # realistic blank / skip

    # ── Metadata / structural fields ──────────────────────────────────────────
    if name == "start":           return fake_start()
    if name == "today":           return TODAY
    if name == "instrument_version": return "v1"
    if name == "consent_agreed":  return "yes"

    # ── GPS consent + geopoint ────────────────────────────────────────────────
    if "gps_consent" in name or "gps_consent" in name:
        return "yes" if gps_consented else "no"
    if qtype == "geopoint":
        return random_gps(country or "KEN") if gps_consented else None

    # ── Country / geography ───────────────────────────────────────────────────
    if name in ("A1_country", "country"):
        return country or pick_country()
    if name in ("A1_system", "A2_second_system"):
        pool = PILOT_COUNTRIES + ["ZAF","TZA","UGA","SEN","ETH"]
        return random.choice(pool)
    if ("region" in name or "based" in name) and qtype == "text":
        return random.choice(["East Africa","West Africa","Southern Africa","Central Africa"])

    # ── PII fields (main surveys: omit; handled separately for followup) ──────
    if any(k in name.lower() for k in ("email","phone","whatsapp","contact_info",
                                        "full_name","suggested_experts")):
        return None

    # ─────────────────────────────────────────────────────────────────────────
    # select_one
    # ─────────────────────────────────────────────────────────────────────────
    if qtype.startswith("select_one"):
        if not choices:
            return None
        # domain-calibrated distributions
        if "consent" in name:
            return "yes"
        if name in ("A9_location","location"):
            return random.choices(["major_city","smaller_town","rural"],[0.25,0.30,0.45])[0]
        if name == "A2_school_type":
            return random.choices(
                ["public","low_fee_private","other_private","faith_based","community","refugee_displaced"],
                [0.55,0.15,0.10,0.08,0.08,0.04])[0]
        if name == "A5_understand":
            return random.choices(["well","partly","hardly","varies","not_sure"],[0.20,0.35,0.25,0.15,0.05])[0]
        if name == "A6_subject":
            return random.choices(["languages_literacy","maths_science","humanities","all_subjects"],[0.25,0.30,0.15,0.30])[0]
        if name == "A7_experience":
            return random.choices(["lt3","3_10","gt10"],[0.20,0.50,0.30])[0]
        if name == "A10_class_size":
            return random.choices(["lt30","30_50","51_80","gt80"],[0.10,0.35,0.35,0.20])[0]
        if name == "B1_use_digital":
            return random.choices(["yes","no","sometimes"],[0.45,0.25,0.30])[0]
        if name == "B6_electricity":
            # XLSForm codes from SSA_Teacher_Survey_v1
            return random.choices(["reliable_mains","mains_cuts","solar_generator","none","dont_know"],
                                   [0.15,0.30,0.25,0.20,0.10])[0]
        if name == "B7_internet":
            return random.choices(["fully_reliable","mostly_reliable","unreliable","no_access"],
                                   [0.10,0.20,0.40,0.30])[0]
        if name == "D3_workload_effect":
            return random.choices(["reduce_it_a_lot","reduce_it_a_little","no_difference","add_a_little","add_a_lot"],
                                   [0.05,0.15,0.20,0.35,0.25])[0]
        if name == "B1_connectivity":
            return random.choices(["fully_reliable","mostly_reliable","unreliable","no_access"],
                                   [0.08,0.17,0.40,0.35])[0]
        if name == "B2_offline":
            return random.choices(["yes","partial","no"],[0.35,0.40,0.25])[0]
        if name == "D2_curriculum":
            return random.choices(["yes","no","partial"],[0.40,0.30,0.30])[0]
        if name == "E1_cost_per_learner":
            return random.choices(["lt1","1_5","5_15","gt15","unknown"],[0.20,0.30,0.25,0.10,0.15])[0]
        if "ai" in name.lower() and "score" in name.lower():
            return str(random.choices([1,2,3,4,5],[0.42,0.36,0.15,0.05,0.02])[0])
        if name in ("E1_ai_familiar","E1_ai_use"):
            return random.choices(["yes","no","somewhat"],[0.25,0.45,0.30])[0]
        if "confidence" in name:
            return random.choices(["high","medium","low"],[0.20,0.45,0.35])[0]
        if "workload" in name:
            return random.choices(["reduce_it_a_lot","reduce_it_a_little","no_difference","add_a_little","add_a_lot"],
                                   [0.05,0.15,0.20,0.35,0.25])[0]
        if name == "D3_workload":
            return random.choices(["reduce_it_a_lot","reduce_it_a_little","no_difference","add_a_little","add_a_lot"],
                                   [0.05,0.15,0.20,0.35,0.25])[0]
        if "permission" in name or "childrens_data" in name:
            return random.choices(["yes","no","unclear"],[0.40,0.35,0.25])[0]
        if "disability" in name:
            return random.choices(["yes","no","partial"],[0.20,0.60,0.20])[0]
        if "private_tutoring" in name:
            return random.choices(["yes","no","sometimes"],[0.35,0.45,0.20])[0]
        if "mno" in name or "telco" in name:
            return random.choices(["yes","no","partial"],[0.30,0.40,0.30])[0]
        if "data_location" in name:
            return random.choices(["local","cloud_africa","cloud_global","unknown"],[0.15,0.20,0.45,0.20])[0]
        if "ai_oversight" in name or "edtech_oversight" in name:
            return random.choices(["yes","no","unclear"],[0.20,0.55,0.25])[0]
        if "bias_audit" in name:
            return random.choices(["yes","no","planned"],[0.15,0.65,0.20])[0]
        # generic fallback
        return random.choice(choices)

    # ─────────────────────────────────────────────────────────────────────────
    # select_multiple
    # ─────────────────────────────────────────────────────────────────────────
    if qtype.startswith("select_multiple"):
        if not choices:
            return None
        k = random.randint(1, min(3, len(choices)))
        return " ".join(random.sample(choices, k))

    # ─────────────────────────────────────────────────────────────────────────
    # integer / decimal
    # ─────────────────────────────────────────────────────────────────────────
    if qtype in ("integer","decimal"):
        if "year" in name or "founded" in name:
            return str(random.randint(2010, 2024))
        if "staff" in name:
            return str(random.choice([1,3,5,8,12,20,35,60]))
        if "month" in name or "runway" in name:
            return str(random.choice([3,6,9,12,18,24,36]))
        if "user" in name or "active" in name or "learner" in name:
            return str(random.choice([200,500,1000,5000,10000,50000]))
        if "class" in name or "size" in name:
            return str(random.randint(20, 95))
        return str(random.randint(1, 10))

    # ─────────────────────────────────────────────────────────────────────────
    # text
    # ─────────────────────────────────────────────────────────────────────────
    if qtype == "text":
        if name == "A1_region" or ("region" in name):
            return random.choice(["East Africa","West Africa","Southern Africa","Central Africa"])
        if "org_name" in name or ("org" in name and "name" in name):
            return random.choice(_ORGS)
        if "countries" in name or ("operate" in name and "countr" in name):
            return ", ".join(random.sample(PILOT_COUNTRIES + ["TZA","UGA","ZAF"], k=random.randint(1,3)))
        if "language" in name and "local" in name:
            return random.choice(["Kiswahili","Hausa","Yoruba","Zulu","Amharic","Wolof","Twi","Lingala"])
        return None   # all other text: leave blank (realistic)

    # ─────────────────────────────────────────────────────────────────────────
    # date / range / rating
    # ─────────────────────────────────────────────────────────────────────────
    if qtype == "date":
        d = datetime.date.today() - datetime.timedelta(days=random.randint(0,180))
        return d.isoformat()
    if qtype in ("range","rating"):
        return str(random.randint(1, 5))

    return None   # catch-all


# ── Build one fresh submission dict ──────────────────────────────────────────
def build_submission(form_type: str, questions: list, sub_id: str) -> dict:
    country = pick_country()
    gps_consented = random.random() < 0.40   # ~40 % opt into GPS

    row: dict = {"_id": sub_id, "_synthetic": True}
    for q in questions:
        val = simulate_value(q, country=country, gps_consented=gps_consented)
        if val is not None:
            row[q["name"]] = val
    return row


# ── Special builder for followup (PII demonstration) ─────────────────────────
def build_followup_submission(questions: list, sub_id: str) -> dict:
    """
    Followup form: required fields (name, email) are pseudonymised.
    Phone is optional and present in ~45 % of rows.
    Demonstrates that this data lives in a separate JSON,
    never linked to the anonymous survey submissions.
    """
    country = pick_country()
    name_str = fake_name()
    email_str = fake_email(name_str)

    row: dict = {
        "_id":        sub_id,
        "_synthetic": True,
        "_pii_note":  ("Synthetic pseudonymous data — stored separately from "
                       "anonymous survey responses, never linkable to them."),
    }

    for q in questions:
        qn = q["name"]
        # PII overrides
        if qn == "full_name":
            row[qn] = name_str
            continue
        if qn == "email_address":
            row[qn] = email_str
            continue
        if qn == "phone_whatsapp":
            ph = fake_phone()
            if ph:
                row[qn] = ph
            continue
        if qn == "organisation_name":
            if random.random() < 0.70:    # 70 % share their org
                row[qn] = random.choice(_ORGS)
            continue
        if qn == "country":
            row[qn] = country
            continue

        val = simulate_value(q, country=country, gps_consented=False)
        if val is not None:
            row[qn] = val

    return row


# ── Patch existing submissions (expert / provider / teacher) ──────────────────
def patch_submissions(form_type: str, questions: list) -> list:
    path = os.path.join(DEMO_DIR, f"kobo_{form_type}_submissions.json")
    if not os.path.exists(path):
        print(f"  [skip] {path} not found")
        return []

    with open(path) as f:
        raw = json.load(f)
    submissions = raw.get("results", raw) if isinstance(raw, dict) else raw
    if not submissions:
        print(f"  [skip] {form_type}: file empty")
        return []

    # Backup (once per day)
    bk = path.replace(".json", f"_BACKUP_{TODAY}.json")
    if not os.path.exists(bk):
        shutil.copy2(path, bk)
        print(f"  Backed up → {os.path.basename(bk)}")

    q_names = [q["name"] for q in questions]
    patched_count = 0

    for sub in submissions:
        country = (sub.get("A1_country") or sub.get("A1_system") or pick_country())
        gps_consented = (sub.get("A1_expert_gps_consent") == "yes" or
                         sub.get("A2_office_gps_consent") == "yes" or
                         sub.get("A11_gps_consent") == "yes" or
                         random.random() < 0.40)

        for q in questions:
            if q["name"] in sub:
                continue    # already has a value – don't overwrite
            val = simulate_value(q, country=country, gps_consented=gps_consented)
            if val is not None:
                sub[q["name"]] = val
                patched_count += 1

    # Canonically order keys
    ordered = ["_id","_synthetic"] + q_names
    submissions = [{k: s[k] for k in ordered if k in s} for s in submissions]

    with open(path, "w") as f:
        json.dump(submissions, f, indent=2, ensure_ascii=False)

    total_fields = sum(len(s) for s in submissions)
    filled_pct   = 100 * total_fields / (len(submissions) * len(q_names)) if q_names else 0
    print(f"  ✓ {form_type}: +{patched_count} values added │ "
          f"avg fill-rate {filled_pct:.0f}% of non-PII fields │ "
          f"{len(submissions)} submissions")
    return submissions


# ── Generate followup file ────────────────────────────────────────────────────
def generate_followup(questions: list, n: int = 50) -> None:
    path = os.path.join(DEMO_DIR, "kobo_followup_submissions.json")
    rows = [build_followup_submission(questions, f"FLW-{i:03d}") for i in range(1, n+1)]

    bk = path.replace(".json", f"_BACKUP_{TODAY}.json")
    if os.path.exists(path) and not os.path.exists(bk):
        shutil.copy2(path, bk)

    with open(path, "w") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)

    has_phone = sum(1 for r in rows if "phone_whatsapp" in r)
    print(f"  ✓ followup: {n} submissions │ {has_phone} with phone │ "
          f"all PII pseudonymised → {os.path.basename(path)}")


# ── Live-test files (10 fresh submissions, KoboToolbox-uploadable format) ─────
def generate_live_test(form_type: str, questions: list, n: int = 10) -> None:
    if form_type == "followup":
        rows = [build_followup_submission(questions, f"LIVE-FLW-{i:03d}") for i in range(1, n+1)]
    else:
        rows = [build_submission(form_type, questions, f"LIVE-{form_type[:3].upper()}-{i:03d}")
                for i in range(1, n+1)]

    out = {"count": n, "results": rows}
    path = os.path.join(LIVE_DIR, f"kobo_{form_type}_live_test.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    avg_fields = sum(len(r) for r in rows) / len(rows)
    print(f"  ✓ live-test ({n} rows, avg {avg_fields:.0f} fields) → {os.path.basename(path)}")


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    for form_type, xlsform_path in XLSFORMS.items():
        print(f"\n=== {form_type.upper()} ===")
        questions, _ = load_xlsform(xlsform_path)
        if not questions:
            print(f"  [skip] XLSForm not found: {xlsform_path}")
            continue
        print(f"  Form questions: {len(questions)}")

        if form_type == "followup":
            generate_followup(questions, n=50)
        else:
            patch_submissions(form_type, questions)

        generate_live_test(form_type, questions, n=10)

    print("\n✅  All done.")
    print(f"   Demo data  : {DEMO_DIR}/")
    print(f"   Live-test  : {LIVE_DIR}/")


if __name__ == "__main__":
    main()
