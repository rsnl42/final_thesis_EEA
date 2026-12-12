#!/usr/bin/env python3
"""Generate discussion-figure options from documented project evidence.

The country chart reads the checked-in IATI/DHS outputs. Other figures are
qualitative syntheses and explicitly distinguish observed, proxy, demo, and
unavailable evidence.
"""

from __future__ import annotations

import csv
import html
import json
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
COLORS = {
    "ink": "#17233b",
    "muted": "#53627a",
    "line": "#d7deea",
    "paper": "#ffffff",
    "canvas": "#f4f7fb",
    "blue": "#3567a8",
    "blue_light": "#e9f1fb",
    "teal": "#138a83",
    "teal_light": "#e5f5f2",
    "orange": "#c86b25",
    "orange_light": "#fff1e5",
    "red": "#a94442",
    "red_light": "#fbeceb",
    "gray_light": "#edf1f6",
    "gold": "#c99418",
    "green": "#388267",
}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def rect(x: float, y: float, w: float, h: float, fill: str, *, rx: int = 0,
         stroke: str = "none", sw: float = 1) -> str:
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
    )


def line(x1: float, y1: float, x2: float, y2: float, color: str,
         sw: float = 1, dash: str | None = None) -> str:
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
        f'stroke="{color}" stroke-width="{sw}"{extra}/>'
    )


def text(x: float, y: float, value: str, *, size: int = 18,
         color: str | None = None, weight: int | str = 400,
         anchor: str = "start", family: str = "Arial, sans-serif") -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{color or COLORS["ink"]}" '
        f'text-anchor="{anchor}">{esc(value)}</text>'
    )


def wrapped(x: float, y: float, value: str, width: float, *,
            size: int = 16, color: str | None = None, weight: int = 400,
            line_height: float | None = None, max_lines: int | None = None) -> str:
    chars = max(10, int(width / (size * 0.53)))
    lines = textwrap.wrap(value, width=chars, break_long_words=False,
                          break_on_hyphens=False) or [""]
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .") + "..."
    leading = line_height or size * 1.35
    tspans = [
        f'<tspan x="{x}" dy="{0 if i == 0 else leading}">{esc(item)}</tspan>'
        for i, item in enumerate(lines)
    ]
    return (
        f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" '
        f'font-size="{size}" font-weight="{weight}" '
        f'fill="{color or COLORS["ink"]}">{"".join(tspans)}</text>'
    )


def svg_start(width: int, height: int, title: str, description: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">'
        f'<title>{esc(title)}</title><desc>{esc(description)}</desc>'
        f'{rect(0, 0, width, height, COLORS["canvas"])}'
    )


def header(title: str, subtitle: str, *, width: int,
           title_y: int = 58, subtitle_y: int = 94) -> str:
    return (
        text(56, title_y, title, size=30, weight=700)
        + wrapped(58, subtitle_y, subtitle, width - 116, size=16,
                  color=COLORS["muted"], line_height=22, max_lines=2)
    )


def save_svg(filename: str, content: str) -> None:
    (OUT / filename).write_text(content + "</svg>\n", encoding="utf-8")


def write_tsv(filename: str, headers: list[str], rows: list[list[str]]) -> None:
    with (OUT / filename).open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(headers)
        writer.writerows(rows)


def make_predeployment_gates() -> None:
    width, height = 1600, 610
    parts = [svg_start(
        width, height,
        "Proposed pre-deployment checks for education technology",
        "Four discussion-stage checks. The order and gates are a proposed "
        "decision aid, not a validated causal sequence or pass/fail model.",
    )]
    parts.append(header(
        "Before deployment: four checks to make explicit",
        "A proposed policy synthesis of the project themes; not an empirically "
        "validated sequence or a set of calibrated pass/fail thresholds.",
        width=width,
    ))
    cards = [
        ("01", "Recurrent cost & ownership",
         "Who pays for data, repairs, replacement, training, and support after "
         "pilot funding ends?"),
        ("02", "Power & connectivity",
         "Are reliable electricity and a fit-for-purpose connection available "
         "where the tool will actually be used?"),
        ("03", "Language & inclusion",
         "Does the tool work for learners' languages, accessibility needs, "
         "privacy, and local AI performance?"),
        ("04", "Learning fit",
         "Does it support a defined foundational learning goal and complement "
         "classroom pedagogy?"),
    ]
    xs = [56, 440, 824, 1208]
    y, card_w, card_h = 176, 336, 300
    accent = [COLORS["orange"], COLORS["blue"], COLORS["teal"], COLORS["gold"]]
    for i, (num, title_text, body) in enumerate(cards):
        x = xs[i]
        parts.append(rect(x, y, card_w, card_h, COLORS["paper"], rx=16,
                          stroke=COLORS["line"], sw=1.5))
        parts.append(rect(x, y, card_w, 9, accent[i], rx=5))
        parts.append(f'<circle cx="{x + 38}" cy="{y + 50}" r="22" fill="{accent[i]}"/>')
        parts.append(text(x + 38, y + 56, num, size=14, color="#ffffff",
                          weight=700, anchor="middle"))
        parts.append(wrapped(x + 28, y + 108, title_text, card_w - 54,
                             size=21, weight=700, line_height=25, max_lines=2))
        parts.append(wrapped(x + 28, y + 169, body, card_w - 56,
                             size=16, color=COLORS["muted"],
                             line_height=23, max_lines=5))
        if i < len(cards) - 1:
            ax = x + card_w + 12
            ay = y + card_h / 2
            parts.append(line(ax, ay, ax + 22, ay, COLORS["muted"], 2))
            parts.append(
                f'<path d="M {ax + 16} {ay - 6} L {ax + 24} {ay} '
                f'L {ax + 16} {ay + 6}" fill="none" stroke="{COLORS["muted"]}" '
                'stroke-width="2"/>'
            )
    parts.append(line(56, 520, width - 56, 520, COLORS["line"]))
    parts.append(wrapped(
        58, 551,
        "Use as a discussion recommendation only. The project does not establish "
        "that every condition is necessary in this order, nor does it provide "
        "validated numerical thresholds.",
        width - 116, size=15, color=COLORS["muted"], line_height=21, max_lines=2,
    ))
    save_svg("01_predeployment_checks.svg", "".join(parts))


def make_evidence_maturity() -> None:
    width, height = 1660, 990
    parts = [svg_start(
        width, height,
        "Cross-scale evidence status and claim boundaries",
        "Macro, meso and micro evidence, with live/source status and limits.",
    )]
    parts.append(header(
        "Evidence status across scales",
        "A documentation audit of what is present in the project; status labels "
        "describe source type, not overall quality.",
        width=width,
    ))
    x0, top = 56, 155
    widths = [180, 400, 340, 330, 300]
    headers = ["Scale", "Evidence in project", "Status", "Can support", "Cannot support"]
    xx = x0
    for label, w in zip(headers, widths):
        parts.append(rect(xx, top, w, 52, COLORS["ink"], rx=4))
        parts.append(wrapped(xx + 14, top + 32, label, w - 24, size=15,
                             color="#ffffff", weight=700, max_lines=1))
        xx += w + 4
    rows = [
        (
            "MACRO",
            "IMF GFS COFOG; IATI education and ICT-sector transactions; "
            "World Bank / UNESCO UIS indicators; DHS household access.",
            "Published external data. Coverage and recency vary by country "
            "and indicator; the IMF audit flags gaps and stale series.",
            "Describe aggregate spending, aid flows, system indicators, and "
            "household access/learning context.",
            "School-level recurrent EdTech costs or a causal finding that a "
            "budget pattern makes an intervention sustainable.",
        ),
        (
            "MESO",
            "OSM school locations; Ookla network measurements; M-Lab regional "
            "measurements; Giga-style school layer.",
            "OSM locations are incomplete; Ookla/M-Lab are area or network "
            "proxies. Current generated Giga-style output is flagged synthetic.",
            "Show broad geographic and network context, plus demonstrate the "
            "mapping workflow.",
            "Claim verified per-school connectivity from the synthetic output "
            "or treat area-level speeds as school measurements.",
        ),
        (
            "MICRO",
            "Afrobarometer rounds 9/10; Uwezo assessments; Kobo teacher/provider/"
            "expert instruments; teacher and SMC decision-tool prototypes.",
            "External citizen/assessment data are present. No live Kobo "
            "aggregate is present; the calibrated N=800 demo is synthetic.",
            "Use existing citizen views/assessments and describe proposed "
            "screening criteria.",
            "Claim live project field findings or that teachers/SMCs have "
            "validated the prototypes.",
        ),
    ]
    row_y = top + 60
    row_heights = [215, 220, 220]
    fills = [COLORS["blue_light"], COLORS["orange_light"], COLORS["teal_light"]]
    for row_i, row in enumerate(rows):
        h = row_heights[row_i]
        xx = x0
        for col_i, (cell, w) in enumerate(zip(row, widths)):
            fill = fills[row_i] if col_i == 0 else COLORS["paper"]
            parts.append(rect(xx, row_y, w, h, fill, rx=4,
                              stroke=COLORS["line"], sw=1))
            if col_i == 0:
                parts.append(text(xx + 16, row_y + 34, cell, size=16,
                                  color=COLORS["ink"], weight=700))
            else:
                parts.append(wrapped(xx + 14, row_y + 28, cell, w - 28,
                                     size=14, color=COLORS["ink"],
                                     line_height=19, max_lines=10))
            xx += w + 4
        row_y += h + 8
    parts.append(wrapped(
        58, 938,
        "Source notes: DATA_DICTIONARY_AND_LOOKUP.md; KOBO_PIPELINE_CHANGELOG.md; "
        "data/schools/schools_connectivity_meta.json; out/giga_qc.json. "
        "Synthetic/demo data are identified but not used as empirical evidence.",
        width - 116, size=13, color=COLORS["muted"], line_height=18, max_lines=2,
    ))
    save_svg("02_cross_scale_evidence_status.svg", "".join(parts))


def read_country_data() -> list[dict[str, object]]:
    with (ROOT / "data/processed/macro_fiscal_ecosystem.json").open(
        encoding="utf-8"
    ) as file:
        macro = json.load(file)
    aid = {row["iso3"]: row for row in macro["comparison_table"]}
    iso2_for = {
        "KEN": "KE", "RWA": "RW", "TZA": "TZ", "GHA": "GH",
        "NGA": "NG", "ZMB": "ZM", "MUS": "MU",
    }
    dhs_path = ROOT / "data/dhs/dhs_access_latest_urban_rural.csv"
    with dhs_path.open(newline="", encoding="utf-8-sig") as file:
        dhs_rows = list(csv.DictReader(file))
    result: list[dict[str, object]] = []
    for iso3, iso2 in iso2_for.items():
        candidates = [
            row for row in dhs_rows
            if row["DHS_CountryCode"] == iso2 and row["measure"] == "electricity"
        ]
        latest = max(candidates, key=lambda row: int(row["SurveyYear"])) if candidates else None
        aid_row = aid[iso3]
        result.append({
            "iso3": iso3,
            "name": aid_row["name"],
            "education_aid_usd_m": float(aid_row["edu_aid_disb_usd_m"]),
            "ict_aid_usd_m": float(aid_row["ict_aid_disb_usd_m"]),
            "rural_electricity_pct": float(latest["Rural"]) if latest else None,
            "dhs_year": int(latest["SurveyYear"]) if latest else None,
        })
    return sorted(result, key=lambda row: float(row["education_aid_usd_m"]), reverse=True)


def make_country_chart() -> None:
    width, height = 1800, 1050
    data = read_country_data()
    parts = [svg_start(
        width, height,
        "Seven-country external aid and rural household electricity context",
        "IATI education and ICT-sector disbursements, 2017 to 2024, alongside "
        "latest rural household electricity access from DHS. Different measures "
        "and periods; not a school-level or causal comparison.",
    )]
    parts.append(header(
        "Seven-country context: aid flows and household electricity",
        "IATI disbursements cover 2017-2024. Rural household electricity is the "
        "latest DHS survey value shown (years differ); it is not school electricity.",
        width=width,
    ))

    country_x, education_x, ict_x, electricity_x = 64, 300, 900, 1320
    education_w, ict_w, electricity_w = 510, 330, 360
    panel_y, row_y0, row_h = 165, 258, 82
    parts.append(text(country_x, panel_y + 31, "COUNTRY", size=13,
                      color=COLORS["muted"], weight=700))
    parts.append(text(education_x, panel_y + 31, "EDUCATION AID", size=17,
                      color=COLORS["orange"], weight=700))
    parts.append(text(education_x, panel_y + 52, "2017-2024 disbursements (USD millions)",
                      size=12, color=COLORS["muted"]))
    parts.append(text(ict_x, panel_y + 31, "ICT / COMMUNICATIONS AID", size=16,
                      color=COLORS["blue"], weight=700))
    parts.append(text(ict_x, panel_y + 52, "2017-2024 disbursements (USD millions)",
                      size=12, color=COLORS["muted"]))
    parts.append(text(electricity_x, panel_y + 31, "RURAL HOUSEHOLD ELECTRICITY",
                      size=15, color=COLORS["green"], weight=700))
    parts.append(text(electricity_x, panel_y + 52, "Latest DHS survey; year at right",
                      size=12, color=COLORS["muted"]))

    max_edu, max_ict, max_elec = 2200.0, 350.0, 100.0
    edu_plot_w, ict_plot_w, elec_plot_w = 420, 250, 245
    for tick in (0, 500, 1000, 1500, 2000):
        x = education_x + edu_plot_w * tick / max_edu
        parts.append(line(x, row_y0 - 20, x, row_y0 + row_h * 7 - 14,
                          COLORS["line"], 1))
        parts.append(text(x, row_y0 - 27, str(tick), size=11,
                          color=COLORS["muted"], anchor="middle"))
    for tick in (0, 100, 200, 300):
        x = ict_x + ict_plot_w * tick / max_ict
        parts.append(line(x, row_y0 - 20, x, row_y0 + row_h * 7 - 14,
                          COLORS["line"], 1))
        parts.append(text(x, row_y0 - 27, str(tick), size=11,
                          color=COLORS["muted"], anchor="middle"))
    for tick in (0, 25, 50, 75, 100):
        x = electricity_x + elec_plot_w * tick / max_elec
        parts.append(line(x, row_y0 - 20, x, row_y0 + row_h * 7 - 14,
                          COLORS["line"], 1))
        parts.append(text(x, row_y0 - 27, str(tick), size=11,
                          color=COLORS["muted"], anchor="middle"))

    for index, row in enumerate(data):
        y = row_y0 + index * row_h
        if index % 2 == 0:
            parts.append(rect(50, y - 38, width - 100, 70, "#ffffff", rx=5))
        parts.append(text(country_x, y + 5, f'{row["name"]} ({row["iso3"]})',
                          size=15, weight=700))
        edu = float(row["education_aid_usd_m"])
        ict = float(row["ict_aid_usd_m"])
        edu_len = edu_plot_w * min(edu, max_edu) / max_edu
        ict_len = ict_plot_w * min(ict, max_ict) / max_ict
        parts.append(rect(education_x, y - 13, edu_len, 22, COLORS["orange"], rx=4))
        parts.append(text(education_x + edu_len + 8, y + 4,
                          f"${edu:,.0f}m", size=13, weight=700))
        parts.append(rect(ict_x, y - 13, ict_len, 22, COLORS["blue"], rx=4))
        label_x = ict_x + ict_len + 8
        parts.append(text(label_x, y + 4,
                          f"${ict:,.0f}m" if ict >= 1 else "$0m*",
                          size=13, weight=700))
        rural = row["rural_electricity_pct"]
        if rural is None:
            parts.append(text(electricity_x, y + 4, "No DHS estimate",
                              size=13, color=COLORS["muted"]))
        else:
            value = float(rural)
            bar_w = elec_plot_w * value / max_elec
            parts.append(rect(electricity_x, y - 13, bar_w, 22, COLORS["green"], rx=4))
            parts.append(text(electricity_x + bar_w + 7, y + 4,
                              f'{value:.1f}% ({row["dhs_year"]})',
                              size=12, weight=700))

    note_y = row_y0 + row_h * 7 + 4
    parts.append(line(56, note_y, width - 56, note_y, COLORS["line"]))
    notes = [
        "Interpretation: these panels are juxtaposed for context only. Household electricity is not a school-level measure; the DHS years differ.",
        "Aid values are IATI education and ICT/communications disbursements, converted to USD using the project's fixed-rate mapping.",
        "No recent, comparable IMF COFOG budget-share series exists for all seven focus countries; budget shares are omitted.",
        "*Mauritius has no qualifying ICT disbursement in this extract. Mauritius has no DHS electricity observation in this extract.",
    ]
    for idx, note in enumerate(notes):
        parts.append(wrapped(58, note_y + 30 + idx * 25, note, width - 116,
                             size=13, color=COLORS["muted"], line_height=17,
                             max_lines=1))
    save_svg("03_seven_country_context_chart.svg", "".join(parts))

    with (OUT / "03_seven_country_chart_data.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=[
            "country", "iso3", "education_aid_disbursement_usd_m_2017_2024",
            "ict_communications_aid_disbursement_usd_m_2017_2024",
            "rural_household_electricity_pct", "dhs_survey_year",
            "synthetic_values_used",
        ])
        writer.writeheader()
        for row in data:
            writer.writerow({
                "country": row["name"],
                "iso3": row["iso3"],
                "education_aid_disbursement_usd_m_2017_2024": row["education_aid_usd_m"],
                "ict_communications_aid_disbursement_usd_m_2017_2024": row["ict_aid_usd_m"],
                "rural_household_electricity_pct": row["rural_electricity_pct"],
                "dhs_survey_year": row["dhs_year"],
                "synthetic_values_used": "no",
            })


CLAIM_ROWS = [
    [
        "Financing and sustainability",
        "IMF GFS COFOG + IATI 2017-2024; compiled macro-fiscal output.",
        "Describes aggregate expenditure and aid patterns; supports a recurrent-risk proxy.",
        "COFOG coverage is uneven/stale. No school-level recurrent OPEX or causal proof.",
    ],
    [
        "Product fit/context",
        "148-player catalog/matrix; school-location and network data; country indicators.",
        "Screens for broad mismatches in connectivity, devices, and context.",
        "Not a validated school-by-product join. OSM is incomplete; Ookla is area-level; Giga-style output is synthetic.",
    ],
    [
        "Teacher/SMC decision support",
        "Teacher and provider/expert instruments; interactive and printable teacher/SMC tools.",
        "Shows a proposed, reusable way to assess classroom fit and safeguards.",
        "No live Kobo aggregate; calibrated N=800 data are synthetic. Prototypes are not field-validated.",
    ],
    [
        "Official-data gaps",
        "Coverage/staleness checks; Afrobarometer and Uwezo public datasets; DHS access data.",
        "Triangulates official indicators with citizen views and learning/access evidence.",
        "Different populations, constructs, years, and geographies; supplements, not replaces, official measurement.",
    ],
]


def make_claim_table() -> None:
    width, height = 1780, 1030
    parts = [svg_start(
        width, height,
        "Discussion claim and evidence-boundary table",
        "Four project claims, the evidence supporting each, and limitations that "
        "should be stated in the Discussion.",
    )]
    parts.append(header(
        "Discussion synthesis: claim, evidence, boundary",
        "Editable source table is provided beside this SVG. Keep these limits "
        "with the claims to avoid implying school-level or causal evidence.",
        width=width,
    ))
    x0, top = 54, 145
    widths = [285, 430, 470, 475]
    col_headers = ["Discussion theme", "Evidence in project", "What it supports", "Boundary to state"]
    xx = x0
    for label, w in zip(col_headers, widths):
        parts.append(rect(xx, top, w, 58, COLORS["ink"], rx=4))
        parts.append(wrapped(xx + 13, top + 36, label, w - 26, size=15,
                             color="#ffffff", weight=700, max_lines=1))
        xx += w + 4
    row_h = 177
    y = top + 66
    tsv_rows: list[list[str]] = []
    for idx, row in enumerate(CLAIM_ROWS):
        tsv_rows.append(row)
        xx = x0
        for col, (cell, w) in enumerate(zip(row, widths)):
            fill = "#f4f7fb" if idx % 2 == 0 else COLORS["paper"]
            parts.append(rect(xx, y, w, row_h, fill, rx=4,
                              stroke=COLORS["line"], sw=1))
            parts.append(wrapped(
                xx + 13, y + 28, cell, w - 26,
                size=14 if col else 15, weight=700 if col == 0 else 400,
                color=COLORS["ink"] if col != 3 else "#7a4538",
                line_height=19, max_lines=8,
            ))
            xx += w + 4
        y += row_h + 7
    parts.append(wrapped(
        56, 990,
        "This is an interpretation aid, not a new empirical result. Source status "
        "should be checked against the exact release used in the thesis.",
        width - 112, size=13, color=COLORS["muted"], max_lines=1,
    ))
    save_svg("04_claim_evidence_boundaries.svg", "".join(parts))
    write_tsv(
        "04_claim_evidence_boundaries.tsv",
        ["Discussion theme", "Evidence in project", "What it supports", "Boundary to state"],
        tsv_rows,
    )


PILLAR_ROWS = [
    [
        "1  Coordination & Leadership",
        "WB project portfolio; macro finance/policy proxies.",
        "No direct school-level governance dataset.",
        "Teacher/provider/expert items on decision-making; no live responses.",
        "No comprehensive direct measure of school governance or policy implementation.",
    ],
    [
        "2  Connectivity & Infrastructure",
        "UIS/WDI/DHS access indicators; household device evidence.",
        "OSM locations incomplete; Ookla/M-Lab network or area proxies; Giga-style output synthetic.",
        "Uwezo household-device evidence; teacher survey items, but no live Kobo responses.",
        "Do not treat proxy speeds or synthetic school records as observed school connectivity.",
    ],
    [
        "3  Cost & Sustainability",
        "IMF COFOG and IATI aid; recurrent-risk analysis.",
        "No school-level recurrent operating-expenditure series.",
        "Teacher cost items in the instrument; no live responses.",
        "School-level costs are absent; COFOG coverage is uneven.",
    ],
    [
        "4  Capacity & Culture",
        "UIS teacher indicators; foundational-learning indicators.",
        "No representative classroom-observation dataset.",
        "Uwezo assessments; teacher instrument/prototype, not live-validated.",
        "No equivalent direct measure of classroom practice or teacher performance.",
    ],
    [
        "5  Content & Solutions",
        "EdTech player catalog; language/AI benchmarks; learning indicators.",
        "No verified product-school join.",
        "Tool-fit items and screening prototype; no live validation.",
        "Provider-market proxies do not establish classroom-level adoption or fit.",
    ],
    [
        "6  Data & Evidence",
        "Indicator coverage/staleness checks; Afrobarometer/Uwezo sources.",
        "Geospatial QC; network measures are partly area-level proxies.",
        "Kobo processing pipeline, but no live aggregate.",
        "Evidence differs by construct, year, geography, and representativeness.",
    ],
]


def make_pillar_crosswalk() -> None:
    width, height = 1780, 1160
    parts = [svg_start(
        width, height,
        "Six-pillar evidence crosswalk by scale",
        "A qualitative crosswalk of the project's evidence inventory across six "
        "pillars, showing macro evidence, meso evidence, micro evidence, and limits.",
    )]
    parts.append(header(
        "Six Pillars x evidence scale",
        "A qualitative crosswalk of documented assets, not a score of pillar "
        "performance or data quality.",
        width=width,
    ))
    x0, top = 48, 150
    widths = [310, 365, 365, 365, 310]
    labels = ["Pillar", "Macro", "Meso", "Micro", "Boundary"]
    xx = x0
    for label, w in zip(labels, widths):
        parts.append(rect(xx, top, w, 52, COLORS["ink"], rx=4))
        parts.append(wrapped(xx + 12, top + 32, label, w - 24, size=14,
                             color="#ffffff", weight=700, max_lines=1))
        xx += w + 3
    row_h, y = 145, top + 58
    for idx, row in enumerate(PILLAR_ROWS):
        xx = x0
        for col, (cell, w) in enumerate(zip(row, widths)):
            fill = "#f9fbfe" if idx % 2 == 0 else COLORS["paper"]
            if col == 0:
                fill = [COLORS["blue_light"], COLORS["teal_light"],
                        COLORS["orange_light"], "#edf3fb",
                        "#f7f0e2", "#edf1f6"][idx]
            parts.append(rect(xx, y, w, row_h, fill, rx=4,
                              stroke=COLORS["line"], sw=1))
            parts.append(wrapped(
                xx + 11, y + 25, cell, w - 22,
                size=13 if col else 14, weight=700 if col == 0 else 400,
                color=COLORS["ink"] if col != 4 else "#7a4538",
                line_height=17, max_lines=7,
            ))
            xx += w + 3
        y += row_h + 4
    parts.append(wrapped(
        50, 1132,
        "Legend by wording: source/assessment = available secondary data; proxy = "
        "indirect or area-level measure; instrument/prototype = designed but not "
        "validated with live Kobo responses; synthetic = demo only.",
        width - 100, size=12, color=COLORS["muted"], line_height=16, max_lines=2,
    ))
    save_svg("05_six_pillars_evidence_crosswalk.svg", "".join(parts))
    write_tsv(
        "05_six_pillars_evidence_crosswalk.tsv",
        ["Pillar", "Macro evidence", "Meso evidence", "Micro evidence", "Boundary"],
        PILLAR_ROWS,
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_predeployment_gates()
    make_evidence_maturity()
    make_country_chart()
    make_claim_table()
    make_pillar_crosswalk()
    print(f"Wrote five discussion visuals to {OUT}")


if __name__ == "__main__":
    main()
