#!/usr/bin/env python3
"""
generate_800_kobo_responses.py
===============================================================================
Generates fully-realistic synthetic Kobo submissions that exactly mirror the
final SSA AoA XLSForm question names, choice codes, and logic:

  Teacher survey   : 600 responses
  Provider survey  : 120 responses
  Expert survey    :  80 responses
  Followup opt-in  :  50 responses  (PII pseudonymised, stored separately)

Design principles (same as patch_synthetic_with_new_questions.py):
  • Required questions are always answered.
  • Optional questions are skipped at empirically-plausible rates.
  • ~25 % of teachers have GPS consent (geopoint populated).
  • ~8 % of responses contain plausible "dirt": contradictory or borderline-
    invalid answers (e.g. reporting regular AI use but no electricity).
  • select_multiple fields can have 1–N values chosen at realistic rates.
  • Country weighting follows the sampling design (pilot countries + Big Four
    over-sampled, small countries under-sampled).
  • Timestamps are plausible Oct–Nov 2026 windows (survey launch period).

Outputs (always with _synthetic marker so the pipeline strips them):
  data/demo/kobo/kobo_teacher_submissions.json    (600 rows)
  data/demo/kobo/kobo_provider_submissions.json   (120 rows)
  data/demo/kobo/kobo_expert_submissions.json     ( 80 rows)
  data/demo/kobo/kobo_followup_submissions.json   ( 50 rows)

Backups of the previous files are created before overwriting.

Usage:
  python3 scripts/generate_800_kobo_responses.py
===============================================================================
"""

import json, random, datetime, os, shutil, math

random.seed(2026)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO_DIR = os.path.join(REPO, "data", "demo", "kobo")
os.makedirs(DEMO_DIR, exist_ok=True)

TODAY = datetime.date.today().isoformat()

# ── Country taxonomy with sampling weights ────────────────────────────────────
# Weights ∝ population × EdTech activity × pilot-country priority
COUNTRIES = [
    # Pilot / Big Four (over-sampled)
    {"iso": "KEN", "name": "Kenya",          "bloc": "Anglophone", "region": "East Africa",     "w": 14, "lat_range": (-4.0, 4.5),    "lon_range": (33.9, 41.9)},
    {"iso": "NGA", "name": "Nigeria",        "bloc": "Anglophone", "region": "West Africa",     "w": 14, "lat_range": (4.3, 13.9),   "lon_range": (3.0, 14.7)},
    {"iso": "ZAF", "name": "South Africa",   "bloc": "Anglophone", "region": "Southern Africa", "w": 10, "lat_range": (-34.8, -22.1),"lon_range": (16.5, 32.9)},
    {"iso": "ETH", "name": "Ethiopia",       "bloc": "Anglophone", "region": "East Africa",     "w": 9,  "lat_range": (3.4, 14.9),   "lon_range": (33.0, 48.0)},
    {"iso": "TZA", "name": "Tanzania",       "bloc": "Anglophone", "region": "East Africa",     "w": 8,  "lat_range": (-11.7, -1.0), "lon_range": (29.3, 40.4)},
    {"iso": "RWA", "name": "Rwanda",         "bloc": "Anglophone", "region": "East Africa",     "w": 8,  "lat_range": (-2.8, -1.0),  "lon_range": (28.9, 30.9)},
    {"iso": "GHA", "name": "Ghana",          "bloc": "Anglophone", "region": "West Africa",     "w": 7,  "lat_range": (4.7, 11.2),   "lon_range": (-3.3, 1.2)},
    {"iso": "UGA", "name": "Uganda",         "bloc": "Anglophone", "region": "East Africa",     "w": 7,  "lat_range": (-1.5, 4.2),   "lon_range": (29.6, 35.0)},
    {"iso": "ZMB", "name": "Zambia",         "bloc": "Anglophone", "region": "Southern Africa", "w": 6,  "lat_range": (-18.1, -8.2), "lon_range": (21.9, 33.7)},
    {"iso": "MUS", "name": "Mauritius",      "bloc": "Anglophone", "region": "East Africa",     "w": 5,  "lat_range": (-20.6, -19.9),"lon_range": (57.3, 57.9)},
    # Francophone hubs
    {"iso": "SEN", "name": "Senegal",        "bloc": "Francophone","region": "West Africa",     "w": 6,  "lat_range": (12.3, 16.7),  "lon_range": (-17.5, -11.4)},
    {"iso": "CIV", "name": "Cote d'Ivoire",  "bloc": "Francophone","region": "West Africa",     "w": 6,  "lat_range": (4.4, 10.7),   "lon_range": (-8.6, -2.5)},
    {"iso": "CMR", "name": "Cameroon",       "bloc": "Francophone","region": "Central Africa",  "w": 5,  "lat_range": (1.7, 13.1),   "lon_range": (8.4, 16.2)},
    {"iso": "COD", "name": "Congo, Dem. Rep.","bloc": "Francophone","region": "Central Africa", "w": 5,  "lat_range": (-13.5, 5.4),  "lon_range": (12.2, 31.3)},
    {"iso": "BEN", "name": "Benin",          "bloc": "Francophone","region": "West Africa",     "w": 3,  "lat_range": (6.2, 12.4),   "lon_range": (0.8, 3.9)},
    {"iso": "BFA", "name": "Burkina Faso",   "bloc": "Francophone","region": "West Africa",     "w": 3,  "lat_range": (9.4, 15.1),   "lon_range": (-5.5, 2.4)},
    {"iso": "MLI", "name": "Mali",           "bloc": "Francophone","region": "West Africa",     "w": 3,  "lat_range": (10.1, 25.0),  "lon_range": (-4.2, 4.3)},
    {"iso": "MDG", "name": "Madagascar",     "bloc": "Francophone","region": "East Africa",     "w": 3,  "lat_range": (-25.6, -12.0),"lon_range": (43.2, 50.5)},
    {"iso": "TGO", "name": "Togo",           "bloc": "Francophone","region": "West Africa",     "w": 2,  "lat_range": (6.1, 11.1),   "lon_range": (-0.1, 1.8)},
    {"iso": "NER", "name": "Niger",          "bloc": "Francophone","region": "West Africa",     "w": 2,  "lat_range": (11.7, 23.5),  "lon_range": (2.1, 15.9)},
    {"iso": "GIN", "name": "Guinea",         "bloc": "Francophone","region": "West Africa",     "w": 2,  "lat_range": (7.2, 12.7),   "lon_range": (-15.1, -7.6)},
    {"iso": "TCD", "name": "Chad",           "bloc": "Francophone","region": "Central Africa",  "w": 2,  "lat_range": (7.5, 23.5),   "lon_range": (13.5, 24.0)},
    {"iso": "BDI", "name": "Burundi",        "bloc": "Francophone","region": "East Africa",     "w": 2,  "lat_range": (-4.4, -2.3),  "lon_range": (28.8, 30.9)},
    {"iso": "COG", "name": "Congo, Rep.",    "bloc": "Francophone","region": "Central Africa",  "w": 2,  "lat_range": (-5.0, 3.7),   "lon_range": (11.1, 18.7)},
    {"iso": "GAB", "name": "Gabon",          "bloc": "Francophone","region": "Central Africa",  "w": 2,  "lat_range": (-3.9, 2.3),   "lon_range": (8.7, 14.5)},
    {"iso": "MRT", "name": "Mauritania",     "bloc": "Francophone","region": "West Africa",     "w": 2,  "lat_range": (14.7, 27.3),  "lon_range": (-17.1, -4.8)},
    {"iso": "CAF", "name": "Central African Republic","bloc": "Francophone","region": "Central Africa","w": 1, "lat_range": (2.2, 11.0),"lon_range": (14.4, 27.5)},
    {"iso": "GNQ", "name": "Equatorial Guinea","bloc": "Francophone","region": "Central Africa","w": 1,  "lat_range": (0.9, 2.3),  "lon_range": (8.4, 11.3)},
    # Lusophone
    {"iso": "MOZ", "name": "Mozambique",     "bloc": "Lusophone",  "region": "Southern Africa", "w": 4,  "lat_range": (-26.9, -10.5),"lon_range": (30.2, 40.9)},
    {"iso": "AGO", "name": "Angola",         "bloc": "Lusophone",  "region": "Southern Africa", "w": 3,  "lat_range": (-18.1, -4.4), "lon_range": (11.6, 24.1)},
    {"iso": "GNB", "name": "Guinea-Bissau",  "bloc": "Lusophone",  "region": "West Africa",     "w": 1,  "lat_range": (10.9, 12.7),  "lon_range": (-16.7, -13.6)},
    {"iso": "CPV", "name": "Cabo Verde",     "bloc": "Lusophone",  "region": "West Africa",     "w": 1,  "lat_range": (14.8, 17.2),  "lon_range": (-25.4, -22.7)},
    {"iso": "STP", "name": "Sao Tome and Principe","bloc": "Lusophone","region": "Central Africa","w": 1, "lat_range": (0.0, 1.7),  "lon_range": (6.5, 7.5)},
    # Other Anglophone
    {"iso": "MWI", "name": "Malawi",         "bloc": "Anglophone", "region": "Southern Africa", "w": 3,  "lat_range": (-17.1, -9.4), "lon_range": (32.7, 35.9)},
    {"iso": "ZWE", "name": "Zimbabwe",       "bloc": "Anglophone", "region": "Southern Africa", "w": 3,  "lat_range": (-22.4, -15.6),"lon_range": (25.2, 33.1)},
    {"iso": "SLE", "name": "Sierra Leone",   "bloc": "Anglophone", "region": "West Africa",     "w": 2,  "lat_range": (6.9, 10.0),   "lon_range": (-13.3, -10.3)},
    {"iso": "LBR", "name": "Liberia",        "bloc": "Anglophone", "region": "West Africa",     "w": 2,  "lat_range": (4.4, 8.6),    "lon_range": (-11.5, -7.4)},
    {"iso": "GMB", "name": "Gambia, The",    "bloc": "Anglophone", "region": "West Africa",     "w": 1,  "lat_range": (13.1, 13.8),  "lon_range": (-16.8, -13.8)},
    {"iso": "NAM", "name": "Namibia",        "bloc": "Anglophone", "region": "Southern Africa", "w": 2,  "lat_range": (-29.0, -16.9),"lon_range": (11.7, 25.3)},
    {"iso": "BWA", "name": "Botswana",       "bloc": "Anglophone", "region": "Southern Africa", "w": 2,  "lat_range": (-26.9, -17.8),"lon_range": (20.0, 29.4)},
    {"iso": "LSO", "name": "Lesotho",        "bloc": "Anglophone", "region": "Southern Africa", "w": 1,  "lat_range": (-30.7, -28.6),"lon_range": (27.0, 29.5)},
    {"iso": "SWZ", "name": "Eswatini",       "bloc": "Anglophone", "region": "Southern Africa", "w": 1,  "lat_range": (-27.3, -25.7),"lon_range": (30.8, 32.1)},
    {"iso": "ERI", "name": "Eritrea",        "bloc": "Anglophone", "region": "East Africa",     "w": 1,  "lat_range": (12.4, 18.0),  "lon_range": (36.4, 43.1)},
    {"iso": "SOM", "name": "Somalia, Fed. Rep.","bloc": "Anglophone","region": "East Africa",   "w": 1,  "lat_range": (-1.7, 11.9),  "lon_range": (40.9, 51.4)},
    {"iso": "SSD", "name": "South Sudan",    "bloc": "Anglophone", "region": "East Africa",     "w": 1,  "lat_range": (3.5, 12.2),   "lon_range": (24.1, 36.9)},
    {"iso": "SDN", "name": "Sudan",          "bloc": "Anglophone", "region": "East Africa",     "w": 1,  "lat_range": (8.7, 23.1),   "lon_range": (21.8, 38.6)},
    {"iso": "SYC", "name": "Seychelles",     "bloc": "Anglophone", "region": "East Africa",     "w": 1,  "lat_range": (-10.2, -3.7), "lon_range": (45.9, 56.3)},
    {"iso": "COM", "name": "Comoros",        "bloc": "Francophone","region": "East Africa",     "w": 1,  "lat_range": (-12.4, -11.4),"lon_range": (43.2, 44.6)},
]

COUNTRY_POOL = []
for c in COUNTRIES:
    COUNTRY_POOL.extend([c] * c["w"])

# ── Helpers ───────────────────────────────────────────────────────────────────

def pick(choices, n=1):
    """Pick n random distinct items from a list."""
    return random.sample(choices, min(n, len(choices)))

def maybe(value, miss_rate):
    """Return value with probability (1-miss_rate), else None."""
    return value if random.random() > miss_rate else None

def rnd_datetime(start_days_ago=60, end_days_ago=1):
    base = datetime.datetime(2026, 10, 1, 0, 0, 0)
    span = (60 - end_days_ago) - (60 - start_days_ago)
    offset_minutes = random.randint(0, max(1, span * 24 * 60))
    dt = base + datetime.timedelta(minutes=offset_minutes)
    return dt.strftime("%Y-%m-%dT%H:%M:%S")

def gps_point(country):
    lat = round(random.uniform(*country["lat_range"]), 5)
    lon = round(random.uniform(*country["lon_range"]), 5)
    # altitude 0–2000m, accuracy 5–50m typical GPS
    alt = round(random.uniform(0, 2000), 1)
    acc = round(random.uniform(5, 48), 1)
    return f"{lat} {lon} {alt} {acc}"

def pick_multiple(choices, min_n=1, max_n=None, weights=None):
    """Pick a space-joined set of values mimicking realistic select_multiple."""
    max_n = max_n or len(choices)
    n = random.randint(min_n, max_n)
    chosen = random.choices(choices, weights=weights, k=n)
    return " ".join(dict.fromkeys(chosen))  # deduplicate, preserve order


# ── TEACHER SURVEY ────────────────────────────────────────────────────────────
def build_teacher(idx):
    cty = random.choice(COUNTRY_POOL)
    start = rnd_datetime()
    dirt  = random.random() < 0.08   # ~8 % "dirty" records

    # Section A ─ demographics
    has_gps = random.random() < 0.25
    location = random.choices(
        ["major_city", "smaller_town", "rural"],
        weights=[20, 35, 45]
    )[0]

    # Electricity probability conditional on location
    elec_weights = {
        "major_city":    [30, 40, 15, 5, 10],   # reliable_mains / mains_cuts / solar / none / dk
        "smaller_town":  [15, 35, 25, 15, 10],
        "rural":         [5,  25, 25, 40, 5],
    }
    electricity = random.choices(
        ["reliable_mains", "mains_cuts", "solar_generator", "none", "dont_know"],
        weights=elec_weights[location]
    )[0]

    internet_weights = {
        "reliable_mains":  [2, 20, 50, 28],
        "mains_cuts":      [10, 40, 35, 15],
        "solar_generator": [30, 45, 20, 5],
        "none":            [70, 25, 4, 1],
        "dont_know":       [30, 35, 25, 10],
    }
    internet = random.choices(
        ["no_access", "unreliable", "mostly_reliable", "fully_reliable"],
        weights=internet_weights[electricity]
    )[0]

    # Digital use: harder to use digital with no electricity
    can_use = electricity not in ("none",) or dirt
    use_digital = random.choices(
        ["yes", "no"],
        weights=[70, 30] if can_use else [15, 85]
    )[0]

    # dirty record: says they use AI regularly but has no electricity
    if dirt and electricity == "none":
        use_digital = "yes"

    # B2 tools — only if use_digital=yes
    tools = None
    if use_digital == "yes":
        tool_pool = ["apps", "video_platforms", "lms", "messaging", "sms",
                     "radio_tv", "teacher_guides", "assessment_tools", "ai_tools",
                     "projector", "gov_platform"]
        n_tools = random.randint(1, 5)
        tools = " ".join(random.sample(tool_pool, min(n_tools, len(tool_pool))))

    # B3 frequencies
    freq_opts = ["never", "occasionally", "most_days", "every_lesson"]
    def freq():
        return random.choices(freq_opts, weights=[10, 40, 35, 15])[0] if use_digital == "yes" else "never"

    # B6 electricity, B7 internet already set
    b7_source = maybe(random.choices(
        ["school_provided", "teacher_hotspot", "students_own", "no_internet", "other"],
        weights=[20, 35, 20, 20, 5]
    )[0], 0.15)

    # D3 workload
    workload = maybe(random.choices(
        ["reduce_it_a_lot", "reduce_it_a_little", "no_difference", "add_a_little", "add_a_lot"],
        weights=[8, 20, 25, 30, 17]
    )[0], 0.10)

    # E1 AI use
    ai_use = random.choices(
        ["regularly", "sometimes", "tried_once_or_twice", "never"],
        weights=[8, 20, 25, 47] if electricity != "none" else [2, 5, 10, 83]
    )[0]
    if dirt and electricity == "none":
        ai_use = "regularly"   # contradictory/dirt record

    # E5 confidence
    confidence_weights = {
        "regularly":           [5, 15, 50, 30],
        "sometimes":           [10, 30, 45, 15],
        "tried_once_or_twice": [25, 45, 25, 5],
        "never":               [50, 35, 12, 3],
    }
    ai_conf = maybe(random.choices(
        ["not_at_all", "a_little", "fairly_confident", "very_confident"],
        weights=confidence_weights[ai_use]
    )[0], 0.20)

    rec = {
        "_id": f"T-{idx:04d}",
        "_synthetic": True,
        "_pii_note": "Synthetic anonymous data — no real respondent.",
        "start": start,
        "today": TODAY,
        "consent_agreed": "yes",
        "A1_country": cty["iso"],
        "A1_region": maybe(f"Region-{random.randint(1,10)}", 0.55),
        "A2_school_type": random.choices(
            ["public", "low_fee_private", "other_private", "faith_based", "community",
             "international", "refugee_displaced", "other"],
            weights=[55, 12, 7, 10, 8, 2, 4, 2]
        )[0],
        "A3_levels": pick_multiple(["early_years","primary","lower_secondary","upper_secondary","other"],
                                   min_n=1, max_n=3),
        "A4_languages": pick_multiple(
            ["english","french","portuguese","kiswahili","arabic","local_language","spanish"],
            min_n=1, max_n=3,
            weights=[30,25,8,10,5,20,2] if cty["bloc"]=="Francophone"
                    else [45,10,5,15,5,20,0]
        ),
        "A4_languages_local_language": maybe("Local dialect", 0.60),
        "A5_understand": maybe(random.choices(
            ["well","partly","hardly","varies","not_sure"],
            weights=[30,35,15,15,5]
        )[0], 0.08),
        "A6_subject": random.choices(
            ["languages_literacy","maths_science","humanities","all_subjects","other"],
            weights=[25,30,15,25,5]
        )[0],
        "A7_experience": random.choices(["lt3","3_10","gt10"], weights=[20,45,35])[0],
        "A8_training": pick_multiple(
            ["college_programme","other_degree","in_service","short_course","studying_now","on_the_job"],
            min_n=1, max_n=3
        ),
        "A9_location": location,
        "A10_class_size": random.choices(
            ["lt30","30_50","51_80","gt80"],
            weights=[15,40,30,15] if location == "rural" else [25,45,25,5]
        )[0],
        "A11_gps_consent": "yes" if has_gps else "no",
        "A11_gps_location": gps_point(cty) if has_gps else None,
        "B1_use_digital": use_digital,
        "B1_why_no": maybe(
            pick_multiple(
                ["no_devices","no_electricity","no_internet","not_allowed","no_training","not_useful","cost","other"],
                min_n=1, max_n=3
            ), 0.0 if use_digital == "no" else 1.0
        ),
        "B2_tools": tools,
        "B3_prep": freq(),
        "B3_present": freq(),
        "B3_student_activities": freq(),
        "B3_assessment": maybe(freq(), 0.15),
        "B3_comm_admin": maybe(freq(), 0.15),
        "B4_who_decides": maybe(pick_multiple(
            ["ministry","school_leadership","i_choose","ngo_donor","students_parents","mix"],
            min_n=1, max_n=2
        ), 0.20),
        "B5_student_devices": maybe(pick_multiple(
            ["school_computers","own_smartphones","basic_phones","shared_school","family_phone",
             "own_home_computers","no_access","not_applicable"],
            min_n=1, max_n=3
        ), 0.20),
        "B5_device_ratio": maybe(random.choices(
            ["one_to_one","one_to_few","small_group","whole_class_screen","no_devices"],
            weights=[5, 15, 25, 30, 25]
        )[0], 0.25),
        "B5_gender_access": maybe(random.choices(
            ["equal","male_more","female_more","not_equal","dont_know"],
            weights=[35, 30, 5, 15, 15]
        )[0], 0.20),
        "B6_electricity": electricity,
        "B7_internet": internet,
        "B7_connection_source": b7_source,
        "B8_approved_tools": maybe(random.choices(
            ["official_list","informal","no","dont_know"],
            weights=[25, 30, 20, 25]
        )[0], 0.15),
        "B9_tool_disappeared": maybe(random.choices(
            ["yes","no","not_sure"], weights=[30,55,15]
        )[0], 0.20),
        "B9_disappeared_reason": None,  # filled below
        # Section C
        "C1_curriculum_fit": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","not_applicable"],
            weights=[8, 15, 20, 35, 15, 7]
        )[0], 0.18),
        "C1_exam_match": maybe(random.choices(
            ["well","partly","poorly","not_applicable"],
            weights=[25, 40, 25, 10]
        )[0], 0.20),
        "C2_misfit_reason": maybe(pick_multiple(
            ["language","curriculum_mismatch","assessment_mismatch","cultural_fit",
             "infrastructure","too_difficult","cost","fits_well","other"],
            min_n=1, max_n=3
        ), 0.30),
        "C3_trust": maybe(pick_multiple(
            ["ministry_approved","peer_recommended","seen_it_work","research_evidence",
             "known_organisation","training_support","other"],
            min_n=1, max_n=3
        ), 0.25),
        # Section D
        "D1_pressures": maybe(pick_multiple(
            ["class_size","workload_admin","mixed_levels","resources","attendance",
             "wellbeing_behaviour","exam_prep","other"],
            min_n=1, max_n=4
        ), 0.10),
        "D2_private_tutoring": maybe(random.choices(
            ["almost_none","some","about_half","most","almost_all","dont_know"],
            weights=[15, 30, 20, 15, 5, 15]
        )[0], 0.20),
        "D3_workload_effect": workload,
        "D4_workload_parts": maybe(pick_multiple(
            ["lesson_prep","marking","comm_admin","learning_tools","required_platforms","not_affected"],
            min_n=1, max_n=3
        ), 0.30),
        "D5_personal_spend": maybe(random.choices(
            ["nothing","lt2","2_5","5_15","gt15","not_sure"],
            weights=[20, 20, 25, 20, 5, 10]
        )[0], 0.20),
        # Section E – AI
        "E1_ai_use": ai_use,
        "E2_edu_ai_safer": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","not_sure"],
            weights=[5, 10, 25, 35, 15, 10]
        )[0], 0.25),
        "E3_student_ai": maybe(random.choices(
            ["regularly","sometimes","rarely","not_that_i_know","dont_know"],
            weights=[5, 20, 25, 25, 25]
        )[0], 0.25),
        "E4_ai_languages": maybe(random.choices(
            ["well","adequately","poorly","use_major_language","dont_know"],
            weights=[5, 20, 35, 25, 15]
        )[0], 0.30),
        "E5_confidence": ai_conf,
        "E6_training": maybe(random.choices(
            ["yes_good","yes_limited","no"],
            weights=[10, 20, 70]
        )[0], 0.20),
        "E6_who": maybe(pick_multiple(
            ["ministry_school","ngo_donor","tool_company","self_taught","colleagues"],
            min_n=1, max_n=2
        ), 0.35),
        "E6_recency": maybe(random.choices(
            ["past_year","1_3_years","gt3_years","never"],
            weights=[15, 20, 15, 50]
        )[0], 0.30),
        "E7_ai_rules": maybe(random.choices(
            ["yes_clear","yes_unclear","no","dont_know"],
            weights=[10, 20, 35, 35]
        )[0], 0.20),
        # Section F
        "F1_observations": maybe(random.choices(
            ["never","rarely","sometimes","often"],
            weights=[30, 35, 25, 10]
        )[0], 0.25),
        "F2_online_problems": maybe(random.choices(
            ["never","rarely","sometimes","often","dont_know"],
            weights=[15, 25, 35, 15, 10]
        )[0], 0.25),
        "F3_phone_wellbeing": maybe(random.choices(
            ["mostly_positive","both","mostly_negative","no_effect","dont_know"],
            weights=[15, 35, 25, 10, 15]
        )[0], 0.20),
        "F4_phone_rules": maybe(random.choices(
            ["not_allowed","certain_times","no_rules","dont_know"],
            weights=[30, 35, 20, 15]
        )[0], 0.15),
        "F5_restriction_effect": maybe(random.choices(
            ["positive","no_difference","harder","not_applicable"],
            weights=[25, 30, 20, 25]
        )[0], 0.30),
        "F6_wellbeing_considered": maybe(random.choices(
            ["yes","sometimes","no","dont_know"],
            weights=[20, 30, 25, 25]
        )[0], 0.20),
        "F7_report_harm": maybe(random.choices(
            ["yes_procedure","yes_informal","no","dont_know"],
            weights=[20, 20, 35, 25]
        )[0], 0.25),
    }

    # B9_disappeared_reason only if tool disappeared
    if rec["B9_tool_disappeared"] == "yes":
        rec["B9_disappeared_reason"] = random.choices(
            ["broken_hardware","license_expired","no_internet_power",
             "project_ended","dont_know","other"],
            weights=[20, 20, 25, 25, 7, 3]
        )[0]

    # Strip None values (realistic: omitted fields in Kobo)
    return {k: v for k, v in rec.items() if v is not None}


# ── PROVIDER SURVEY ───────────────────────────────────────────────────────────
def build_provider(idx):
    cty = random.choice(COUNTRY_POOL)
    start = rnd_datetime()
    dirt = random.random() < 0.07

    solution_type = random.choices(
        ["curriculum_content","teacher_tools","tutoring","skills",
         "general_productivity","general_ai","hardware_connectivity","other"],
        weights=[25, 20, 15, 15, 10, 5, 8, 2]
    )[0]

    offline_cap = random.choices(
        ["fully_offline","partly","needs_connection"],
        weights=[20, 45, 35]
    )[0]

    min_device = random.choices(
        ["basic_phone","low_cost_smartphone","tablet_computer",
         "supplied_device","no_personal_device"],
        weights=[20, 35, 25, 10, 10]
    )[0]

    rec = {
        "_id": f"P-{idx:04d}",
        "_synthetic": True,
        "_pii_note": "Synthetic anonymous data — no real respondent.",
        "start": start,
        "today": TODAY,
        "consent_agreed": "yes",
        "A1_country": cty["iso"],
        "A1_region": maybe(f"Region-{random.randint(1,8)}", 0.60),
        "A2_solution_type": solution_type,
        "A3_target_levels": pick_multiple(
            ["early_years","primary","lower_secondary","upper_secondary","tertiary","skills","other"],
            min_n=1, max_n=3
        ),
        "A4_target_countries": pick_multiple(
            [c["iso"] for c in COUNTRIES], min_n=1, max_n=5
        ),
        "A5_languages": pick_multiple(
            ["english","french","portuguese","kiswahili","arabic","local_language","other"],
            min_n=1, max_n=4
        ),
        "A6_years_active": random.choices(
            ["lt1","1_3","3_5","gt5"],
            weights=[10, 25, 30, 35]
        )[0],
        "A7_org_type": random.choices(
            ["private_company","ngo","gov_agency","university","social_enterprise","cooperative","other"],
            weights=[40, 20, 10, 10, 15, 3, 2]
        )[0],
        # Section B
        "B1_deployment_model": random.choices(
            ["d2c","b2b_schools","b2g","b2b_employers","mixed","other"],
            weights=[30, 25, 20, 10, 12, 3]
        )[0],
        "B1_offline_capability": offline_cap,
        "B1_min_device": min_device,
        "B2_decision_drivers": maybe(pick_multiple(
            ["ministry","other_gov","regional_local_gov","schools_heads","donors","ngos",
             "edtech_companies","mno_bigtech","parents","other"],
            min_n=1, max_n=3
        ), 0.15),
        "B2_who_pays": maybe(pick_multiple(
            ["national_gov","regional_local_gov","school_budgets","donors","companies_mno","families"],
            min_n=1, max_n=3
        ), 0.15),
        "B2_confidence": maybe(random.choices(
            ["low","medium","high"], weights=[25, 50, 25]
        )[0], 0.20),
        "B2_budget_line": maybe(random.choices(
            ["dedicated_line","contingency","donor_funded","ppp","not_funded","dont_know"],
            weights=[15, 20, 30, 10, 10, 15]
        )[0], 0.20),
        "B3_after_pilots": maybe(random.choices(
            ["sustained","reduced","taken_over","stops","varies_widely","no_view"],
            weights=[15, 20, 10, 25, 20, 10]
        )[0], 0.15),
        "B3_end_causes": maybe(pick_multiple(
            ["change_government","lost_champion","turnover_training","equipment_not_replaced",
             "running_costs","policy_curriculum_change","other","no_view"],
            min_n=1, max_n=3
        ), 0.25),
        "B4_procurement": maybe(pick_multiple(
            ["needs_undefined","procurement_expertise","supplier_transparency","delays",
             "no_school_testing","no_running_budget","no_evaluation","outside_government","no_view"],
            min_n=1, max_n=4
        ), 0.20),
        "B4_friction_point": maybe(random.choices(
            ["central_planning","procurement_agency","district_county","school_heads","teacher_acceptance","no_view"],
            weights=[15, 20, 20, 20, 20, 5]
        )[0], 0.25),
        # Section C
        "C1_misfit": maybe(pick_multiple(
            ["language_instruction","home_languages","curriculum_exam","infrastructure_assumptions",
             "teaching_approach","cultural_fit","cost","other"],
            min_n=1, max_n=3
        ), 0.20),
        "C2_adaptation": maybe(random.choices(
            ["almost_none","superficial","some","substantial","no_view"],
            weights=[20, 25, 30, 15, 10]
        )[0], 0.20),
        "C3_ai_readiness": maybe(random.choices(
            ["far_off","some_way_off","nearly_there","already_adequate","no_view"],
            weights=[30, 40, 15, 5, 10]
        )[0], 0.20),
        "C4_teacher_shortage": maybe(pick_multiple(
            ["supporting_teachers","training_new","enabling_less_qualified","reaching_no_teacher",
             "adding_workload","drawing_funding","little_or_no_role","no_view"],
            min_n=1, max_n=3
        ), 0.25),
        "C5_foundational_quality": maybe(random.choices(
            ["well","adequately","poorly","not_at_all","no_view"],
            weights=[10, 25, 35, 20, 10]
        )[0], 0.20),
        # Section D
        "D1_checkable": maybe(random.choices(
            ["routinely","some","outside_support","not_at_present","dont_know"],
            weights=[15, 25, 20, 25, 15]
        )[0], 0.20),
        "D2_data_oversight": maybe(pick_multiple(
            ["provider_self","ministry","regulator","university","schools_local","donor_intl","no_one"],
            min_n=1, max_n=3
        ), 0.25),
        "D3_constraints": maybe(pick_multiple(
            ["no_mandate","no_body","no_expertise","no_funding","not_priority",
             "changes_government_staff","language_capacity","info_abroad","other"],
            min_n=1, max_n=4
        ), 0.20),
        "D4_evidence_level": maybe(random.choices(
            ["description","use_evidence","independent_eval","rigorous_impact","no_view"],
            weights=[25, 30, 20, 10, 15]
        )[0], 0.20),
        "D5_ai_oversight": maybe(random.choices(
            ["no_guidance","guidance_unused","guidance_inconsistent","broadly_covered",
             "ai_not_used_enough","no_view"],
            weights=[25, 20, 20, 15, 10, 10]
        )[0], 0.25),
        # Section E
        "E1_wellbeing_design": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view","cant_evidence"],
            weights=[10, 15, 20, 30, 10, 10, 5]
        )[0], 0.25),
        "E2_agenda": maybe(random.choices(
            ["not_on_agenda","discussed_not_acted","some_action","major_priority","no_view"],
            weights=[20, 30, 25, 10, 15]
        )[0], 0.25),
        # Section F
        "F1_constraints": maybe(pick_multiple(
            ["electricity","connectivity","data_cost","devices","maintenance","security_theft",
             "teacher_capacity","language_content","other"],
            min_n=1, max_n=4
        ), 0.10),
    }

    # Dirt: claims fully offline but requires connection
    if dirt:
        rec["B1_offline_capability"] = "fully_offline"
        rec["B1_min_device"] = "basic_phone"

    return {k: v for k, v in rec.items() if v is not None}


# ── EXPERT SURVEY ─────────────────────────────────────────────────────────────
def build_expert(idx):
    cty = random.choice(COUNTRY_POOL)
    start = rnd_datetime()
    dirt = random.random() < 0.05

    # Experts considering Round 2 participation
    wants_round2 = random.random() < 0.60
    anon_code = f"EXP-{random.randint(1000, 9999)}" if wants_round2 else None

    rec = {
        "_id": f"E-{idx:04d}",
        "_synthetic": True,
        "_pii_note": "Synthetic anonymous data — no real respondent.",
        "start": start,
        "today": TODAY,
        "consent_agreed": "yes",
        "A1_country": cty["iso"],
        "A1_region": maybe(f"Region-{random.randint(1,8)}", 0.60),
        "A2_role": random.choices(
            ["national_gov","regional_local_gov","ministry_advisor","donor_intl","ngo",
             "academic","edtech_company","civil_society","journalist","other"],
            weights=[15, 8, 10, 15, 12, 20, 10, 5, 2, 3]
        )[0],
        "A3_expertise_years": random.choices(
            ["lt3","3_10","gt10"],
            weights=[15, 40, 45]
        )[0],
        # Section B – Policy & Procurement
        "B1_mandate": maybe(random.choices(
            ["national","regional","subnational","cross_border","no_view"],
            weights=[35, 15, 20, 20, 10]
        )[0], 0.10),
        "B2_decision_drivers": maybe(pick_multiple(
            ["ministry","other_gov","regional_local_gov","schools_heads","donors","ngos",
             "edtech_companies","mno_bigtech","parents","other"],
            min_n=2, max_n=4
        ), 0.10),
        "B2_who_pays": maybe(pick_multiple(
            ["national_gov","regional_local_gov","school_budgets","donors","companies_mno","families"],
            min_n=1, max_n=3
        ), 0.15),
        "B2_confidence": maybe(random.choices(
            ["low","medium","high"], weights=[30, 50, 20]
        )[0], 0.10),
        "B2_budget_line": maybe(random.choices(
            ["dedicated_line","contingency","donor_funded","ppp","not_funded","dont_know"],
            weights=[12, 20, 35, 8, 15, 10]
        )[0], 0.15),
        "B3_after_pilots": random.choices(
            ["sustained","reduced","taken_over","stops","varies_widely","no_view"],
            weights=[8, 15, 10, 35, 25, 7]
        )[0],
        "B3_end_causes": maybe(pick_multiple(
            ["change_government","lost_champion","turnover_training","equipment_not_replaced",
             "running_costs","policy_curriculum_change","other","no_view"],
            min_n=1, max_n=4
        ), 0.10),
        "B4_procurement": maybe(pick_multiple(
            ["needs_undefined","procurement_expertise","supplier_transparency","delays",
             "no_school_testing","no_running_budget","no_evaluation","outside_government","no_view"],
            min_n=2, max_n=5
        ), 0.10),
        "B4_friction_point": maybe(random.choices(
            ["central_planning","procurement_agency","district_county","school_heads","teacher_acceptance","no_view"],
            weights=[20, 20, 20, 15, 20, 5]
        )[0], 0.15),
        # Section C
        "C1_misfit": maybe(pick_multiple(
            ["language_instruction","home_languages","curriculum_exam","infrastructure_assumptions",
             "teaching_approach","cultural_fit","cost","other"],
            min_n=1, max_n=4
        ), 0.10),
        "C2_adaptation": maybe(random.choices(
            ["almost_none","superficial","some","substantial","no_view"],
            weights=[25, 30, 25, 10, 10]
        )[0], 0.10),
        "C3_ai_readiness": maybe(random.choices(
            ["far_off","some_way_off","nearly_there","already_adequate","no_view"],
            weights=[35, 40, 10, 3, 12]
        )[0], 0.10),
        "C4_teacher_shortage": maybe(pick_multiple(
            ["supporting_teachers","training_new","enabling_less_qualified","reaching_no_teacher",
             "adding_workload","drawing_funding","little_or_no_role","no_view"],
            min_n=1, max_n=4
        ), 0.10),
        "C4_main_role": maybe(random.choices(
            ["supporting_teachers","training_new","enabling_less_qualified","reaching_no_teacher","no_view"],
            weights=[30, 20, 20, 15, 15]
        )[0], 0.15),
        "C5_foundational_quality": maybe(random.choices(
            ["well","adequately","poorly","not_at_all","no_view"],
            weights=[8, 25, 40, 20, 7]
        )[0], 0.10),
        "C5_preservice_training": maybe(random.choices(
            ["very_well","somewhat","weakly","not_addressed","no_view"],
            weights=[5, 20, 35, 30, 10]
        )[0], 0.15),
        # Section D – Quality & Oversight
        "D1_checkable": maybe(random.choices(
            ["routinely","some","outside_support","not_at_present","dont_know"],
            weights=[10, 20, 25, 35, 10]
        )[0], 0.10),
        "D2_data_oversight": maybe(pick_multiple(
            ["provider_self","ministry","regulator","university","schools_local","donor_intl","no_one"],
            min_n=1, max_n=3
        ), 0.15),
        "D3_constraints": maybe(pick_multiple(
            ["no_mandate","no_body","no_expertise","no_funding","not_priority",
             "changes_government_staff","language_capacity","info_abroad","other"],
            min_n=2, max_n=5
        ), 0.10),
        "D3_most_urgent": maybe(random.choice(["a","b","c","d","e","f","g","h","i"]), 0.30),
        "D4_evidence_level": maybe(random.choices(
            ["description","use_evidence","independent_eval","rigorous_impact","no_view"],
            weights=[30, 30, 20, 8, 12]
        )[0], 0.10),
        # Judgement items (d4_agree scale)
        "D4_provider_self_reported": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view"],
            weights=[15, 20, 20, 25, 10, 10]
        )[0], 0.15),
        "D5_ai_oversight": maybe(random.choices(
            ["no_guidance","guidance_unused","guidance_inconsistent","broadly_covered",
             "ai_not_used_enough","no_view"],
            weights=[30, 20, 20, 10, 10, 10]
        )[0], 0.10),
        "D5_biggest_gap": maybe(random.choices(
            ["no_one_responsible","no_expertise","personal_phones","built_in_unreviewed","other"],
            weights=[25, 25, 20, 20, 10]
        )[0], 0.20),
        "D6_familiarity": maybe(random.choices(
            ["never_heard_of_it","heard_of_it","have_looked_at_it","used"],
            weights=[20, 40, 30, 10]
        )[0], 0.15),
        "D6_own_list": maybe(random.choices(
            ["yes_formal","yes_unused","informal","no","dont_know"],
            weights=[10, 15, 20, 35, 20]
        )[0], 0.20),
        "D7_edtech_oversight_body": maybe(random.choices(
            ["functional","under_resourced","shared_mandate","none","dont_know"],
            weights=[10, 20, 15, 35, 20]
        )[0], 0.10),
        # Section E – Wellbeing
        "E1_wellbeing_design": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view","cant_evidence"],
            weights=[15, 20, 20, 20, 8, 10, 7]
        )[0], 0.15),
        "E2_agenda": maybe(random.choices(
            ["not_on_agenda","discussed_not_acted","some_action","major_priority","no_view"],
            weights=[25, 30, 25, 8, 12]
        )[0], 0.15),
        # Section F – System constraints
        "F1_constraints": maybe(pick_multiple(
            ["electricity","connectivity","data_cost","devices","maintenance","security_theft",
             "teacher_capacity","language_content","other"],
            min_n=2, max_n=5
        ), 0.10),
        # Lesson guides judgements
        "F2_judgement": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view"],
            weights=[8, 15, 20, 30, 15, 12]
        )[0], 0.20),
        "F2_conditions": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view"],
            weights=[5, 10, 20, 35, 20, 10]
        )[0], 0.20),
        "F2_sustainable": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view"],
            weights=[20, 30, 20, 15, 5, 10]
        )[0], 0.20),
        "F2_scale_up": maybe(random.choices(
            ["strongly_disagree","disagree","neither","agree","strongly_agree","no_view"],
            weights=[15, 20, 25, 25, 5, 10]
        )[0], 0.20),
        "F3_family_edtech": maybe(random.choices(
            ["negligible","small_urban","significant_growing","larger_than_school","no_view"],
            weights=[15, 25, 35, 10, 15]
        )[0], 0.15),
        "F3_gaps": maybe(random.choices(
            ["widens_lot","widens_little","no_difference","narrows","no_view"],
            weights=[30, 30, 15, 10, 15]
        )[0], 0.15),
        # F4 evidence weights (ranked choice)
        "F4_evidence_weight_1": maybe(random.choices(
            ["international_research","national_evaluations","donor_pilots","provider_claims",
             "agency_recommendations","teacher_feedback","political_visibility","other"],
            weights=[20, 15, 15, 10, 15, 15, 8, 2]
        )[0], 0.15),
        "F4_evidence_weight_2": maybe(random.choices(
            ["international_research","national_evaluations","donor_pilots","provider_claims",
             "agency_recommendations","teacher_feedback","political_visibility","other"],
            weights=[15, 20, 15, 12, 15, 13, 8, 2]
        )[0], 0.20),
        "F5_mno_role": maybe(pick_multiple(
            ["free_discounted","school_connectivity","own_platforms","programme_partners",
             "payment_channels","little_or_no_role","no_view"],
            min_n=1, max_n=3
        ), 0.15),
        "F5_influence": maybe(random.choices(
            ["none","some","considerable","substantial","no_view"],
            weights=[10, 25, 30, 25, 10]
        )[0], 0.15),
        # F6 crisis constraints (ranked)
        "F6_crisis_constraints_1": maybe(random.choices(
            ["accreditation","connectivity_devices","power","language_content",
             "teacher_capacity","safety_protection","funding_sustainability","coordination","other"],
            weights=[5, 20, 15, 15, 15, 10, 15, 4, 1]
        )[0], 0.20),
        "F6_crisis_constraints_2": maybe(random.choices(
            ["accreditation","connectivity_devices","power","language_content",
             "teacher_capacity","safety_protection","funding_sustainability","coordination","other"],
            weights=[5, 15, 20, 15, 15, 12, 12, 5, 1]
        )[0], 0.25),
        # Section G – Equity
        "G1_equity_1": maybe(random.choices(
            ["gender","rural_remote","disability","income","minority_languages","displacement","conflict_area","other"],
            weights=[15, 25, 10, 20, 15, 10, 4, 1]
        )[0], 0.10),
        "G1_equity_2": maybe(random.choices(
            ["gender","rural_remote","disability","income","minority_languages","displacement","conflict_area","other"],
            weights=[15, 15, 15, 20, 15, 10, 8, 2]
        )[0], 0.20),
        "G4_round2": "yes" if wants_round2 else "no",
        "G4_interview": "yes" if (wants_round2 and random.random() < 0.5) else "no",
        "G4_delphi_code": anon_code,
        # G4_contact deliberately left blank (PII — goes in followup form only)
    }

    if dirt:
        # Contradictory: says AI is classroom-ready but thinks oversight has no guidance
        rec["C3_ai_readiness"] = "already_adequate"
        rec["D5_ai_oversight"] = "no_guidance"

    return {k: v for k, v in rec.items() if v is not None}


# ── FOLLOWUP OPT-IN ───────────────────────────────────────────────────────────
# Reuse realistic pseudonym pools from earlier generation
FIRST_NAMES = [
    "Amara","Chimdi","Fatou","Grace","Halima","Ifeoma","Josephine","Kamara",
    "Latifah","Miriam","Ngozi","Oluwaseun","Priya","Rashida","Sade","Taiwo",
    "Uchenna","Violet","Wambui","Yewande","Zainab","Abena","Bisi","Chiamaka",
    "Damilola","Emeka","Femi","Gideon","Hassan","Idrissa","Jide","Kwame",
    "Lamine","Moussa","Nana","Obinna","Pascal","Qadri","Roland","Seun",
    "Tobi","Uche","Victor","Wole","Xavier","Yusuf","Zack","Abiodun",
    "Blessing","Collins"
]
LAST_NAMES = [
    "Mwangi","Nwosu","Okafor","Diallo","Mensah","Traoré","Koné","Osei",
    "Nkosi","Dlamini","Phiri","Banda","Kamau","Otieno","Ngugi","Abubakar",
    "Ibrahim","Yusuf","Adeyemi","Ogundimu","Alabi","Fashola","Eze","Chukwu",
    "Obasi","Nwachukwu","Diouf","Sarr","Fall","Sow","Coulibaly","Keita",
    "Bagayoko","Touré","Sidibé","Cissé","Konaté","Ouédraogo","Zongo","Sawadogo"
]
ORGS = [
    "Ministry of Education","UNESCO Country Office","UNICEF SSA","World Bank EdTech",
    "African EdTech Initiative","Teach For Africa","Ubuntu Schools Network",
    "Digital Learning Foundation","EdAccess NGO","Frontier EdTech Ltd",
    "MoE Policy Unit","GIZ Education Programme","Aga Khan Foundation",
    "Save the Children","UNHCR Education","IRC Education","Plan International",
    "Room to Read","Camfed","African Union Commission","ECOWAS Secretariat",
    "East African Community","IGAD Education","African Development Bank",
    "Bill & Melinda Gates Foundation","Hewlett Foundation","Mastercard Foundation",
]
DOMAINS = ["gov.example","ngo.example","university.example","edtech.example","org.example"]

def build_followup(idx):
    cty = random.choice(COUNTRY_POOL)
    role = random.choices(
        ["teacher","provider","expert","other"],
        weights=[30, 30, 35, 5]
    )[0]
    first = random.choice(FIRST_NAMES)
    last  = random.choice(LAST_NAMES)
    org   = random.choice(ORGS)
    domain = random.choice(DOMAINS)
    email = f"{first.lower()}.{last.lower()}@{domain}"
    has_phone = random.random() < 0.35
    anon_code = f"EXP-{random.randint(1000, 9999)}" if role == "expert" and random.random() < 0.70 else None

    rec = {
        "_id": f"FLW-{idx:03d}",
        "_synthetic": True,
        "_pii_note": "Synthetic pseudonymous data — stored separately from anonymous survey responses, never linkable to them.",
        "start": rnd_datetime(),
        "today": TODAY,
        "stakeholder_role": role,
        "stakeholder_role_other": None,
        "optin_purposes": pick_multiple(
            ["delphi_round2","provider_directory","qualitative_interview","findings_report"],
            min_n=1, max_n=3
        ),
        "full_name": f"{first} {last}",
        "organisation_name": maybe(org, 0.15),
        "country": cty["iso"],
        "email_address": email,
        "phone_whatsapp": f"+{random.randint(200,299)}{random.randint(10000000,99999999)}" if has_phone else None,
        "delphi_anon_code": anon_code,
    }
    return {k: v for k, v in rec.items() if v is not None}


# ── MAIN ──────────────────────────────────────────────────────────────────────
def backup_and_write(path, data):
    if os.path.exists(path):
        bk = path.replace(".json", f"_BACKUP_{TODAY}.json")
        if not os.path.exists(bk):
            shutil.copy2(path, bk)
            print(f"  ↩ Backed up → {os.path.basename(bk)}")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"  ✓ Wrote {len(data)} rows → {os.path.basename(path)}")


def main():
    print("=== Generating 800 Kobo-schema synthetic responses ===\n")

    print("[1/4] Teacher survey (N=600)…")
    teachers = [build_teacher(i) for i in range(1, 601)]
    backup_and_write(os.path.join(DEMO_DIR, "kobo_teacher_submissions.json"), teachers)

    print("\n[2/4] Provider survey (N=120)…")
    providers = [build_provider(i) for i in range(1, 121)]
    backup_and_write(os.path.join(DEMO_DIR, "kobo_provider_submissions.json"), providers)

    print("\n[3/4] Expert survey (N=80)…")
    experts = [build_expert(i) for i in range(1, 81)]
    backup_and_write(os.path.join(DEMO_DIR, "kobo_expert_submissions.json"), experts)

    print("\n[4/4] Followup opt-in (N=50)…")
    followups = [build_followup(i) for i in range(1, 51)]
    backup_and_write(os.path.join(DEMO_DIR, "kobo_followup_submissions.json"), followups)

    # Quick sanity print
    print("\n── Sanity checks ──")
    gps_t = sum(1 for r in teachers if "A11_gps_location" in r)
    dirty_t = sum(1 for r in teachers if r.get("B6_electricity") == "none" and r.get("E1_ai_use") == "regularly")
    print(f"  Teachers with GPS: {gps_t} ({gps_t/6:.1f}%)")
    print(f"  Teachers with dirty record (no-elec + AI): {dirty_t}")
    print(f"  Teachers missing B7_internet: {sum(1 for r in teachers if 'B7_internet' not in r)}")
    exp_round2 = sum(1 for r in experts if r.get("G4_round2") == "yes")
    print(f"  Experts wanting Round 2: {exp_round2}")
    followup_experts = sum(1 for r in followups if r.get("stakeholder_role") == "expert")
    print(f"  Followup expert opt-ins: {followup_experts}")

    print("\n✅ Done. Run 'bash scripts/run_demo_pipeline.sh' next.")


if __name__ == "__main__":
    main()
