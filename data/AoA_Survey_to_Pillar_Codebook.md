# AoA Survey-to-Pillar Codebook
## Analysis A: Construct Validity / Survey-to-Pillar Mapping
**Version:** 2.0 · **Date:** 2026-12-07 (137 mapped items across T/P/E; updated from XLSForm v1)
**Instruments:** Teacher Survey (T), Provider Survey (P), Expert Consultation Round 1 (E)
**Framework:** UNESCO 6 Pillars of Digital Transformation in Education

---

## The 6 Pillars (Reference)

| # | Pillar Label | Core Dimension |
|---|---|---|
| 1 | **Coordination & Leadership** | National vision, governance, data-informed policy, political continuity |
| 2 | **Connectivity & Infrastructure** | Electricity, internet, devices, hybrid learning spaces |
| 3 | **Cost & Sustainability** | Funding models, OpEx lifecycle, donor dependency, multi-year viability |
| 4 | **Capacity & Culture** | Teacher CPD, digital pedagogy, parental/community engagement |
| 5 | **Content & Solutions** | OER, localised curricula, language fit, contextual software |
| 6 | **Data & Evidence** | Interoperability, data privacy, ethical AI, learning assessment |

---

## Section 1: Teacher Survey (T) — Full Mapping

| Q_ID | Question (condensed) | Pillar Primary | Pillar Secondary | Indicator Type | Notes / Gap Flag |
|---|---|---|---|---|---|
| T-A1 | Country of teaching | — | — | Categorical | Geo-stratification only |
| T-A2 | School type | 1 | 3 | Categorical | Policy context; funding stream proxy |
| T-A3 | Education level taught | — | — | Categorical | Segment variable |
| T-A4 | Language(s) of instruction | 5 | — | Categorical | Key: Pillar 5 language coverage · *GAP_FLAG: cross-ref with P-D1* |
| T-A5 | Student understanding of instruction language | 5 | — | Ordinal | Linguistic inclusion gap indicator · *GAP_FLAG: no AI-readiness cross-ref* |
| T-A6 | Subject area | — | — | Categorical | Segment variable |
| T-A7 | Years teaching experience | 4 | — | Ordinal | Teacher capacity proxy |
| T-A8 | Teacher training received | 4 | — | Multi-select | CPD baseline |
| T-A9 | School location (urban/rural) | 2 | 3 | Categorical | Infrastructure & cost access proxy |
| T-A10 | Class size | 4 | — | Ordinal | Teaching conditions / workload |
| T-A11 | School approximate GPS location (consent-gated) | 2 | 6 | Geopoint | Meso-level spatial infrastructure & connectivity mapping |
| T-B1 | Uses digital tools at all? + barriers | 2 | — | Binary+Multi | Core infrastructure barrier item · *GAP_FLAG: key non-use barrier decomposition* |
| T-B2 | Types of tools used | 5 | 6 | Multi-select | Content + assessment tool coverage |
| T-B3 | Frequency of tool use (5 domains) | 4 | — | Ordinal matrix | Digital pedagogy integration depth |
| T-B4 | Who decides which tools to use | 1 | — | Multi-select | Governance / autonomy signal |
| T-B5 | Student device access | 2 | 3 | Multi-select | Device access = Pillar 2 ground truth · *GAP_FLAG: key infrastructure item* |
| T-B5b | Usual student-to-device ratio in class | 2 | 3 | Ordinal | Classroom device scarcity / sharing ratio · *GAP_FLAG: classroom device sharing bottleneck* |
| T-B5c | Gender equity in classroom device access | 2 | 5 | Categorical | Female vs male student device access parity |
| T-B6 | School electricity reliability | 2 | — | Ordinal | Critical Pillar 2 item — electricity · *GAP_FLAG: HIGH — triangulate with E-F1* |
| T-B7 | Internet reliability | 2 | — | Ordinal | Critical Pillar 2 item — connectivity · *GAP_FLAG: HIGH — triangulate with P-C2 E-F1* |
| T-B7b | Whose internet connection is used during lessons | 2 | 3 | Categorical | Personal airtime/data burden vs institutional connectivity · *GAP_FLAG: hidden personal data taxation* |
| T-B8 | Ministry/school tool recommendations | 1 | 5 | Ordinal | Policy coherence / content governance |
| T-B9 | Relied-on digital tool disappeared/stopped in past 2 yrs + reason | 3 | 2 | Binary+Categorical | Pilot collapse & tool attrition ground truth · *GAP_FLAG: empirical pilot collapse rate* |
| T-C1 | Tool fit matrix (language/curriculum/assessment/devices) | 5 | 2,6 | Ordinal matrix | Multi-pillar validity block · *GAP_FLAG: HIGH — triangulate P-D1 P-D2* |
| T-C1b | Digital content alignment with national exam / leaving certificate | 5 | 6 | Ordinal | Curriculum-assessment alignment |
| T-C2 | Biggest reason tool doesn't fit | 5 | 2 | Multi-select | Barrier disaggregation |
| T-C3 | Trust signals for new tools | 6 | 1 | Multi-select | Evidence & governance norms |
| T-D1 | Most difficult classroom pressures | 4 | — | Multi-select | Teaching environment context |
| T-D2 | Private tutoring prevalence | 3 | — | Ordinal | Shadow education / equity signal |
| T-D3 | Tools reduce or add to workload | 4 | — | Ordinal | Teacher capacity friction |
| T-D4 | Parts of workload affected by digital tools | 4 | — | Multi-select | CPD & admin load |
| T-D5 | Monthly personal out-of-pocket spend on data, charging, or printing | 3 | 4 | Ordinal | Hidden teacher financial taxation / recurrent cost transfer · *GAP_FLAG: recurrent OpEx shifted to teachers* |
| T-E1 | AI tool use (ChatGPT/Gemini/Meta AI) | 6 | 4 | Ordinal | AI uptake baseline |
| T-E2 | Education-specific AI seen as safer | 6 | — | Ordinal | AI governance attitudes |
| T-E3 | Student AI tool use for schoolwork | 6 | — | Ordinal | Learner AI access |
| T-E4 | AI performance in local/national languages | 5 | 6 | Ordinal | Linguistic AI gap — key thesis item · *GAP_FLAG: HIGH — triangulate E-C3 P-D1* |
| T-E5 | Teacher digital/AI confidence | 4 | — | Ordinal | Self-efficacy / CPD need |
| T-E6 | Training on digital/AI tools + source | 4 | 1 | Multi-select | CPD provision & source |
| T-E6b | Recency of digital/AI teaching training | 4 | 1 | Ordinal | CPD currency & cadence |
| T-E7 | School/ministry AI governance rules | 1 | 6 | Ordinal | AI governance — Pillar 1 & 6 |
| T-F1 | Student wellbeing observations (matrix) | — | — | Ordinal matrix | Wellbeing / safeguarding context |
| T-F2 | Student out-of-school device use | 2 | — | Ordinal | Device access beyond school |
| T-F2b | Frequency of online-originating harm/bullying at school | 6 | 1 | Ordinal | Online safeguarding & harm incidence |
| T-F3 | Net effect of devices on student wellbeing | — | — | Ordinal | Wellbeing signal |
| T-F4 | School phone rules | 1 | — | Categorical | Policy / governance signal |
| T-F5 | Effect of phone restrictions | — | — | Ordinal | Policy implementation |
| T-F6 | Wellbeing considered when choosing tools | 1 | 6 | Ordinal | Responsible procurement signal |
| T-F7 | Know how to report harm from digital tool | 6 | — | Ordinal | Safeguarding / data protection capacity |
| T-G1 | Open text: anything review should understand | ALL | — | Qualitative | Catch-all; triangulation enrichment |
| T-G2 | Opt-in for future teacher focus groups / study summary | ALL | — | Binary | Participatory follow-up opt-in |
---

## Section 2: Provider Survey (P) — Full Mapping

| Q_ID | Question (condensed) | Pillar Primary | Pillar Secondary | Indicator Type | Notes / Gap Flag |
|---|---|---|---|---|---|
| P-A1 | Organisation name (stripped in de-identification) | — | — | Text (PII) | Organisation identifier; stripped before analytical release |
| P-A2 | HQ country | — | — | Categorical | Ownership geography |
| P-A2b | Organisation HQ or regional office GPS location (consent-gated) | 1 | 2 | Geopoint | Provider geographic footprint |
| P-A3 | Operating countries in SSA | — | — | Multi-select | Market reach |
| P-A4 | Organisation type | 3 | 1 | Categorical | Revenue model context |
| P-A5 | Ownership (local vs. foreign) | 1 | 3 | Categorical | Governance + capital origin |
| P-A6 | Year founded | — | — | Categorical | Ecosystem maturity |
| P-A7 | Organisation size | — | — | Ordinal | Scale context |
| P-B1 | Main product type | 5 | 6 | Multi-select | Content vs. infrastructure vs. data tools |
| P-B2 | Main target users (teachers, learners, parents, admins) | 5 | 4 | Multi-select | Target user segment |
| P-B3 | Target education levels | 5 | — | Multi-select | Education level coverage |
| P-B3b | Primarily designed for foundational reading or numeracy | 5 | 6 | Binary | Foundational learning alignment |
| P-B4 | Active users in SSA (past 12 months) | — | — | Ordinal | Reach/scale proxy |
| P-C1 | Delivery channels | 2 | 5 | Multi-select | Infrastructure dependency of solutions · *GAP_FLAG: HIGH — triangulate T-B7* |
| P-C2 | Offline capability | 2 | — | Ordinal | Offline-first vs. broadband-dependent · *GAP_FLAG: HIGH — core Connectivity Assumption Gap* |
| P-C3 | Minimum device required | 2 | 3 | Categorical | Hardware access threshold |
| P-C4 | Who pays for mobile data | 3 | 2 | Categorical | Cost burden — Pillar 3 ground truth · *GAP_FLAG: HIGH — Cost Absorption Gap* |
| P-C5 | MNO partnerships | 2 | 3 | Multi-select | Connectivity infrastructure links |
| P-D1 | Languages product available in | 5 | — | Multi-select | Language coverage — Pillar 5 key item · *GAP_FLAG: HIGH — triangulate T-A4 T-E4* |
| P-D2 | National curriculum alignment | 5 | 1 | Ordinal | Policy fit / government adoption signal |
| P-D3 | Who adapts content for new country/language | 5 | 1 | Categorical | Localisation model |
| P-E1 | Revenue/funding sources | 3 | — | Multi-select | B2G vs B2C vs donor dependency · *GAP_FLAG: HIGH — Cost Absorption Gap* |
| P-E1b | Approximate annual cost per active learner in SSA | 3 | — | Ordinal | Unit economics & fiscal sustainability · *GAP_FLAG: unit cost vs public per-pupil budget* |
| P-E2 | Route to learners | 1 | 3 | Categorical | Distribution + procurement channel |
| P-E3 | Product continuity if main funding ends | 3 | — | Ordinal | Sustainability fragility — critical Pillar 3 · *GAP_FLAG: HIGH — triangulate E-B3* |
| P-E3b | Operational runway (months) if external grant funding ended | 3 | 1 | Ordinal | Donor dependency & runway fragility · *GAP_FLAG: post-grant survival horizon* |
| P-E4 | Data portability if school/ministry exits | 6 | — | Ordinal | Data governance / interoperability |
| P-E4b | Export/sync learning data to national EMIS or open standards | 6 | 1 | Ordinal | Systemic EMIS interoperability |
| P-E5 | Teacher training / support provided | 4 | — | Ordinal | CPD provision by provider |
| P-F1 | Collects children's personal data | 6 | — | Binary | Data protection baseline |
| P-F2 | Data storage location | 6 | — | Categorical | Data sovereignty |
| P-F3 | Children's data consent mechanism | 6 | — | Multi-select | Safeguarding process |
| P-F4 | Harmful content/contact reporting mechanism | 6 | — | Ordinal | Safeguarding infrastructure |
| P-F5 | AI use in product | 6 | 5 | Multi-select | AI transparency — Pillar 6 key item · *GAP_FLAG: HIGH — triangulate E-D5* |
| P-F5b | AI techniques used, pedagogical role & direct learner interaction | 6 | 5 | Multi+Binary | AI transparency & learner-facing exposure |
| P-F6 | Algorithmic bias/fairness testing across languages, gender, ability | 6 | 5 | Categorical | Algorithmic fairness & linguistic/equity auditing · *GAP_FLAG: unverified AI fairness in local contexts* |
| P-G1 | Evidence of product effectiveness | 6 | — | Multi-select | Evidence base quality — Pillar 6 · *GAP_FLAG: triangulate E-D4* |
| P-G2 | Government engagement (pilot/contract/endorsement) | 1 | — | Ordinal | Policy adoption track record |
| P-G3 | Disability testing | — | — | Ordinal | Equity / inclusion signal |
| P-G4 | External certification / DPG recognition | 1 | 6 | Ordinal | Governance quality standard |
| P-H1 | Familiarity with UNICEF EdTech for Good / Learning Cabinet | 1 | 6 | Ordinal matrix | Standards awareness |
| P-H2 | Hardest compliance areas if required | 6 | 4 | Multi-select | Capability gap for responsible EdTech |
| P-H3a | Main reasons for compliance difficulty | 3 | — | Multi-select | Capacity & cost barrier |
| P-H3b | International standards favour large providers | 1 | 3 | Ordinal | Market power / equity of standards |
| P-I1 | Biggest barriers to reaching more learners (rank 3) | 2 | 3 | Rank | Infrastructure + cost barrier composite |
| P-J1 | Open text: anything review should understand | ALL | — | Qualitative | Catch-all |
| P-J2 | Consent to contact for regional EdTech provider directory | 1 | — | Binary | Ecosystem transparency opt-in |
| P-J3 | Willingness to take part in short interview / focus group | ALL | — | Binary | Qualitative follow-up opt-in |
---

## Section 3: Expert Consultation Round 1 (E) — Full Mapping

| Q_ID | Question (condensed) | Pillar Primary | Pillar Secondary | Indicator Type | Notes / Gap Flag |
|---|---|---|---|---|---|
| E-A1 | Country/system answered for | — | — | Categorical | Expert stratification |
| E-A1b | Expert office/institutional GPS location (consent-gated) | 1 | — | Geopoint | Institutional geography |
| E-A2 | Optional second education system known well | — | — | Categorical | Cross-system triangulation |
| E-A3 | Expert location (in-country vs. diaspora) | — | — | Categorical | Positionality signal |
| E-A3b | Nature of work in system if not based in-country | 1 | — | Categorical | Insider vs external/donor vantage point |
| E-A4 | Vantage point (policy/provider/research/NGO…) | — | — | Multi-select | Expert stratification |
| E-A5 | Years working in this system | — | — | Ordinal | Experience weighting |
| E-B1 | What counts as EdTech in this system | — | — | Multi-select | Definitional framing item |
| E-B2 | Who drives EdTech decisions (rank 3) + who pays | 1 | 3 | Rank+Multi | Governance power mapping — Pillar 1 · *GAP_FLAG: HIGH — triangulate P-E2 T-B4* |
| E-B2b | Dedicated public budget line for recurrent EdTech costs | 3 | 1 | Ordinal | Recurrent OpEx budgeting vs Digital Recurrent Cliff · *GAP_FLAG: recurrent budget line vs donor CapEx* |
| E-B3 | What happens when donor pilots end | 3 | 1 | Ordinal+Free text | Sustainability / continuity — Pillar 3 · *GAP_FLAG: HIGH — triangulate P-E3* |
| E-B4 | Where public procurement breaks down (select 3) | 1 | — | Multi-select | Procurement failure points — Pillar 1 |
| E-B4b | Single greatest friction point between policy announcements and classrooms | 1 | 2 | Categorical | Design-reality policy-to-classroom friction · *GAP_FLAG: primary design-reality bottleneck* |
| E-C1 | Sharpest misfit between tools and classrooms | 5 | 2 | Multi-select | Content + infrastructure gap · *GAP_FLAG: triangulate T-C1 P-D2* |
| E-C2 | How much genuine local adaptation is happening | 5 | — | Ordinal+Free text | Localisation quality signal |
| E-C3 | AI readiness for: official lang / early-grade L1 / home langs / classrooms (matrix) | 5 | 6 | Ordinal matrix | AI language gap — expert validation · *GAP_FLAG: HIGH — triangulate T-E4 P-D1* |
| E-C4 | EdTech role re: teacher shortage | 4 | — | Multi-select | Teacher capacity / substitution debate |
| E-C5a | How well available EdTech addresses early-grade foundational reading & maths | 5 | 6 | Ordinal | Foundational learning fit |
| E-C5b | How well pre-service teacher education prepares teachers for digital tools | 4 | 1 | Ordinal | Pre-service teacher capacity pipeline |
| E-D1 | Can responsible EdTech criteria be checked today? (a–i matrix) | 6 | 1 | Ordinal matrix | Regulatory/accountability gap audit — Pillar 6 · *GAP_FLAG: HIGH* |
| E-D2 | Who would realistically do the checking (a–i × actor matrix) | 1 | 6 | Multi matrix | Governance actor mapping |
| E-D3 | Main constraints where checking is absent | 1 | 6 | Multi-select | Accountability gap drivers |
| E-D3b | Most urgent responsible-EdTech checking gap (areas a-i) | 6 | 1 | Categorical | Priority governance/evidence bottleneck |
| E-D4 | Realistic evidence threshold before government adoption | 6 | 1 | Ordinal | Evidence standards debate |
| E-D5 | AI oversight in schools now | 6 | 1 | Ordinal | AI governance posture — Pillar 6 |
| E-D6 | Familiarity with UNICEF EdTech for Good + own approval list | 1 | 6 | Ordinal | Standards uptake + national governance |
| E-D7 | Dedicated government body/unit overseeing EdTech data & AI | 1 | 6 | Categorical | Institutional AI & data governance |
| E-E1 | Providers meaningfully design for learner wellbeing | 6 | — | Ordinal | Safeguarding / ethics signal |
| E-E2 | Prominence of screen-time / online-harm debates | 6 | 1 | Ordinal | Policy salience |
| E-F1 | Biggest constraints on EdTech reaching public schools (rank 3) | 2 | 3,4,5 | Rank | Expert-rated infrastructure + capacity barrier · *GAP_FLAG: HIGH — triangulate T-B6 T-B7 P-C2* |
| E-F2 | Structured lesson-guide tools: 4-item agreement matrix | 4 | 1,3 | Ordinal matrix | Teacher autonomy vs. standardisation debate |
| E-F3 | Family-direct EdTech significance + equity effect | 3 | — | Ordinal+Binary | Shadow EdTech / equity — Pillar 3 |
| E-F4 | What evidence carries most weight in decisions (rank 3) | 6 | 1 | Rank | Evidence hierarchy in practice |
| E-F5 | MNO role in EdTech + influence | 2 | 1,3 | Multi+Ordinal | Infrastructure / market power |
| E-F6 | Biggest constraints for refugee/displaced learners (rank 3) | 2 | 3,4,5 | Rank | Crisis context — Pillar 2 priority |
| E-G1 | Most consequential equity dimension (rank 3) | — | ALL | Rank | Cross-cutting equity audit |
| E-G2 | Open text: missed question in consultation | ALL | — | Qualitative | Catch-all + enrichment |
| E-G3 | Snowball nomination of other experts (especially in-country/frontline) | ALL | — | Qualitative (PII) | Expert panel snowball sampling |
| E-G4 | Opt-in for Delphi Round 2 and/or interview | ALL | — | Categorical | Delphi R2 & qualitative follow-up opt-in |
---

## Section 4: Coverage Summary by Pillar

| Pillar | Teacher Survey Items | Provider Survey Items | Expert Consultation Items | Total Q Count | Coverage Quality |
|---|---|---|---|---|---|
| **P1: Coordination & Leadership** | B4, B8, E7, F4, F6 | A4, A5, D2, D3, E2, G2, G4, H1, H3b | B2, B4, D1–D6, E2, F4 | ~25 | ✅ **Good** — governance covered across all 3 |
| **P2: Connectivity & Infrastructure** | B1 (barriers), B5, B6, B7, F2 | C1, C2, C3, C5 | F1, F5, F6 | ~15 | ✅ **Good** — electricity + internet + device items in Teacher & Expert |
| **P3: Cost & Sustainability** | A2, A9, D2 | C4, E1, E3, H3a | B2 (who pays), B3, E-F3 | ~12 | ⚠️ **Moderate** — cost burden on teacher side thin; Provider has stronger items |
| **P4: Capacity & Culture** | A7, A8, B3, D1, D3, D4, E5, E6 | E5 | C4, F2 | ~12 | ✅ **Good** — CPD items rich in Teacher Survey |
| **P5: Content & Solutions** | A4, A5, C1, C2, E4 | B1, C1, D1, D2, D3 | C1, C2, C3 | ~15 | ✅ **Good** — language + curriculum fit well-covered; AI language gap in all 3 |
| **P6: Data & Evidence** | C3, E1–E7, F7 | E4, F1–F5, G1, G4, H2 | D1–D5, E1, F4 | ~22 | ✅ **Good** — strongest coverage; data governance + AI + evidence well-represented |

---

## Section 5: Key Gap Analysis

### Gaps in Survey Coverage (items thin or missing)

| Gap | Pillar | Severity | Note |
|---|---|---|---|
| **Out-of-pocket teacher cost** (airtime, data, device charging) | P3 | 🔴 HIGH | Teacher Survey doesn't ask what teachers personally spend. Provider C4 asks who pays for data, but no teacher-side cost item exists. |
| **Multi-year government budget commitment** | P1 / P3 | 🔴 HIGH | No survey item asks whether national EdTech funding is line-item budgeted vs. donor-dependent. Expert B3 gets at sustainability but from a programme lens only. |
| **Teacher salary / compensation** | P3 | 🟡 MEDIUM | Workload items (D3, D4) don't address whether digital work is compensated. |
| **Parental engagement / community culture** | P4 | 🟡 MEDIUM | No direct parent engagement item. Teacher F2 asks about student device use; Expert G1 flags gender/rural as equity dims but no culture-of-learning item. |
| **Learning assessment data flows** | P6 | 🟡 MEDIUM | Teacher B2 mentions assessment tools; no item asks whether results feed back into national data systems (EMIS/SIS interoperability). |
| **Disability / accessibility** | — | 🟡 MEDIUM | Provider G3 asks about disability testing, but Teacher and Expert surveys don't probe this. Expert G1 includes disability as equity dimension. |
| **Shadow education / private tutoring** | P3 | 🟢 LOW | Teacher D2 covers this; Expert F3 covers family-direct EdTech. Reasonable coverage. |

### Triangulation Opportunities (items appearing in 2–3 instruments)

| Theme | Teacher Item | Provider Item | Expert Item | Triangulation Value |
|---|---|---|---|---|
| Language fit / AI in local language | A4, A5, C1, E4 | D1 | C1, C2, C3 | ⭐⭐⭐ HIGH — all 3 instruments probe this |
| Infrastructure barriers (electricity, internet) | B1, B6, B7 | C1, C2 | F1, F5 | ⭐⭐⭐ HIGH |
| Tool-curriculum alignment | C1 | D2 | C1 | ⭐⭐⭐ HIGH |
| Data/privacy governance | E7, F7 | F1–F4 | D1–D3 | ⭐⭐⭐ HIGH |
| Donor sustainability / pilot-to-scale | — | E3 | B3 | ⭐⭐ MEDIUM — teacher perspective absent |
| Evidence standards (what counts, who decides) | C3 | G1 | D4, F4 | ⭐⭐ MEDIUM |
| MNO role in EdTech access | B7 (indirect) | C5 | F5 | ⭐⭐ MEDIUM |

---

## Section 6: Three Core Triangulation Gaps for Analysis B

These are the structural discrepancies the codebook reveals — to be quantified in Analysis B:

### Gap 1: Connectivity Assumption Gap
- **Provider side (P-C2):** What % of provider solutions require broadband vs. fully offline?
- **Teacher side (T-B7):** What % of classrooms have reliable internet?
- **Expert validation (E-F1):** Is infrastructure ranked as top constraint?
- *Hypothesis: provider solutions systematically assume better connectivity than classrooms have.*

### Gap 2: Cost Absorption Gap
- **Provider side (P-E1):** What % of providers depend on donor/grant funding?
- **Provider side (P-C4):** Who pays for mobile data (user vs. covered)?
- **Teacher side (T-D2):** Private tutoring prevalence as cost-willingness signal
- *Gap:* No teacher-side item on personal airtime/device cost expenditure (🔴 survey gap).
- *Hypothesis: teacher personal cost is systematically underestimated by both provider and policy models.*

### Gap 3: Linguistic Inclusion Gap
- **Provider side (P-D1):** What % of products support languages beyond English/French/Portuguese?
- **Teacher side (T-A4, T-E4):** What languages are actually taught in; how AI performs in local languages
- **Expert validation (E-C3):** How close is AI to usable in early-grade local languages?
- *Hypothesis: < 20% of solutions support indigenous SSA languages, while > 50% of classroom instruction uses national/local languages.*

---

## Section 7: Synthesis Anchors — Landscape Baselines for EEA_3 Calibration

Key statistics from `Synthesis and landscape anchors SSA.docx` to anchor synthetic data distributions in `EEA_3`:

| Statistic | Value | Source | EEA_3 Calibration Use |
|---|---|---|---|
| Rural SSA without electricity (2021) | >70% | GEM Report 2023 / UNESCO | Pillar 2: electricity baseline for rural school profiles |
| SSA countries with unique student ID system | 22% (vs. 54% global) | GEM Report 2023 / UNESCO | Pillar 6: data infrastructure baseline |
| SSA learning poverty rate | ~90% | World Bank 2024 | Context anchor for outcome severity |
| African EdTech start-ups (2022 estimate) | 500+ | Briter | Supply-side panel context |
| "Big four" (Nigeria, Kenya, SA, Egypt) market share | $2.4bn of $2.8bn (86%) | Briter 2025 | Methodological caveat: panel skew |
| HolonIQ 2025 Africa EdTech 50: D2C share | 70% | HolonIQ | Provider revenue model distribution |
| Countries with SSA EdTech policy (active) | Ethiopia, Rwanda, Zimbabwe, Ghana, Mozambique, Mauritius, Nigeria, Senegal | World Bank TES | Pillar 1: governance baseline |
| bilingual/multilingual education policy countries | 31 of 55 African countries | GEM Spotlight 2024 | Pillar 5: language-of-instruction distribution |
| Countries switching to 2nd language before Grade 5 | 23 of 31 bilingual | GEM Spotlight 2024 | Pillar 5: early-grade linguistic context |
| Mastercard Foundation EdTech ventures supported | 40+ | Mastercard Foundation | Donor dependency / Pillar 3 |

---

*This codebook is an original analytical synthesis by the thesis author. Survey instruments are cited as primary sources under the AoA/UNESCO GEC framework. Landscape anchors cite secondary sources as listed in `Synthesis and landscape anchors SSA.docx`.*
