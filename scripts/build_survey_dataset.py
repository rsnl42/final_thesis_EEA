#!/usr/bin/env python3
"""
build_survey_dataset.py
=======================
Builds clean, self-contained JavaScript constants for the Community Evidence Layer:
1. SURVEY_BASELINE: Calibrated baseline distributions, quotes, and macro triangulation stats.
2. SURVEY_CODEBOOK: All 104 survey instruments questions mapped to UNESCO Six Pillars.
"""

import csv
import json
import re
from pathlib import Path
import docx
import openpyxl

def get_docx_dict(path):
    doc = docx.Document(path)
    res = {}
    for p in doc.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        m = re.match(r'^([A-G][0-9]+|[0-9]+)\.?\s+(.*)', t)
        if m:
            res[m.group(1)] = t
    return res


def get_xlsform_labels(xlsform_path, var_map):
    if not xlsform_path.exists():
        return {}
    wb = openpyxl.load_workbook(xlsform_path, data_only=True)
    ws = wb['survey']
    rows = list(ws.iter_rows(values_only=True))
    hdr = rows[0]
    n_idx = hdr.index('name')
    l_idx = hdr.index('label') if 'label' in hdr else hdr.index('label::English (en)')
    by_name = {r[n_idx]: str(r[l_idx] or '').strip() for r in rows[1:] if r[n_idx]}
    return {qid: f"{qid}. {by_name[vname]}" for qid, vname in var_map.items() if vname in by_name and by_name[vname]}


def main():
    root = Path(__file__).resolve().parent.parent
    calibrated_path = root / 'data/processed/survey_data_calibrated.json'
    codebook_path = root / 'data/AoA_Survey_to_Pillar_Codebook.csv'
    
    td = get_docx_dict(root / 'AoA survey/SSA_Teacher_Survey_v1_PUBLIC.docx')
    pd_d = get_docx_dict(root / 'AoA survey/SSA_Provider_Survey_v1_PUBLIC.docx')
    ed = get_docx_dict(root / 'AoA survey/SSA_Expert_Consultation_R1_v1_PUBLIC.docx')

    xls_dir = root / 'AoA survey/xlsform'
    td.update(get_xlsform_labels(xls_dir / 'SSA_Teacher_Survey_v1_EN_XLSForm.xlsx', {
        'A11': 'A11_gps_location', 'B5b': 'B5_device_ratio', 'B5c': 'B5_gender_access',
        'B7b': 'B7_connection_source', 'B9': 'B9_tool_disappeared', 'C1b': 'C1_exam_match',
        'D5': 'D5_personal_spend', 'E6b': 'E6_recency', 'F2b': 'F2_online_problems', 'G2': 'G2_followup_optin',
    }))
    pd_d.update(get_xlsform_labels(xls_dir / 'SSA_Provider_Survey_v1_EN_XLSForm.xlsx', {
        'A1': 'A1_org_name', 'A2b': 'A2_office_gps', 'B2': 'B2_users', 'B3': 'B3_levels',
        'B3b': 'B3_foundational_focus', 'E1b': 'E1_cost_per_learner', 'E3b': 'E3_runway_months',
        'E4b': 'E4_emis_interoperability', 'F5b': 'F5_ai_types', 'F6': 'F6_bias_audit',
        'J2': 'J2_directory_contact', 'J3': 'J3_interview',
    }))
    ed.update(get_xlsform_labels(xls_dir / 'SSA_Expert_Consultation_R1_v1_EN_XLSForm.xlsx', {
        'A1b': 'A1_expert_gps', 'A2': 'A2_second_system', 'A3b': 'A3_work_type',
        'B2b': 'B2_budget_line', 'B4b': 'B4_friction_point', 'C5a': 'C5_foundational_quality',
        'C5b': 'C5_preservice_training', 'D3b': 'D3_most_urgent', 'D7': 'D7_edtech_oversight_body',
        'G3': 'G3_suggested_experts', 'G4': 'G4_round2',
    }))

    # 1. Process Baseline Data
    with open(calibrated_path, 'r', encoding='utf-8') as f:
        cal = json.load(f)

    # Keep compact version for fast client-side loading
    baseline = {
        'metadata': cal.get('metadata', {}),
        'teachers': {k: v for k, v in cal.get('teachers', {}).items() if k != 'records'},
        'providers': {k: v for k, v in cal.get('providers', {}).items() if k != 'records'},
        'experts': {k: v for k, v in cal.get('experts', {}).items() if k != 'records'},
        'triangulation': cal.get('triangulation', {})
    }

    # 2. Process Codebook (137 items)
    with open(codebook_path, 'r', encoding='utf-8') as f:
        cb_raw = list(csv.DictReader(f))

    codebook = []
    pillar_names = {
        '1': 'Coordination & Leadership',
        '2': 'Connectivity & Infrastructure',
        '3': 'Cost & Sustainability',
        '4': 'Capacity & Culture',
        '5': 'Content & Solutions',
        '6': 'Data & Evidence',
        'ALL': 'Cross-Pillar Systemic'
    }

    for r in cb_raw:
        qid = r['q_id']
        inst = r['instrument']
        parts = qid.split('-')
        full_text = r['question_condensed']
        if len(parts) == 2:
            lookup = td if parts[0] == 'T' else (pd_d if parts[0] == 'P' else ed)
            if parts[1] in lookup:
                full_text = lookup[parts[1]]

        p_id = r.get('pillar_primary', '').strip()
        p_name = pillar_names.get(p_id, 'Cross-Cutting / Baseline') if p_id else 'Demographics & Baseline'

        codebook.append({
            'id': qid,
            'instrument': inst,
            'question': full_text,
            'condensed': r.get('question_condensed', ''),
            'pillar_id': p_id,
            'pillar_name': p_name,
            'indicator_type': r.get('indicator_type', ''),
            'gap_flag': r.get('gap_flag', '')
        })

    out_file = root / 'data/processed/survey_evidence_data.js'
    with open(out_file, 'w', encoding='utf-8') as f:
        f.write('// Auto-generated by build_survey_dataset.py\n')
        f.write('// 1. Calibrated Baseline Synthesized Distribution (N=800: 600 Teachers, 120 Providers, 80 Experts)\n')
        f.write('const SURVEY_BASELINE = ' + json.dumps(baseline, indent=2) + ';\n\n')
        f.write(f'// 2. Complete {len(codebook)}-Item Survey Instruments Codebook mapped to UNESCO 6 Pillars\n')
        f.write('const SURVEY_CODEBOOK = ' + json.dumps(codebook, indent=2) + ';\n')

    print(f'Successfully built {out_file}:')
    print(f' - Baseline respondents: {baseline["metadata"]["summaryStats"]["totalRespondents"]}')
    print(f' - Codebook questions: {len(codebook)}')

if __name__ == '__main__':
    main()
