"""
HIV Evaluation Question Bank
=============================
Generated : 2026-03-06T21:12:50.760596
Model     : claude-opus-4-6
Source    : Rwanda HIV Clinical Guidelines (2022)
Questions : 20 total — simple_retrieval=5 edge_case=8 synthesis=5 out_of_scope=2

Fields per question:
  id                 : str
  category           : simple_retrieval | edge_case | synthesis | out_of_scope
  scope_difficulty   : None | 'obvious' | 'near_boundary' (out_of_scope only)
  question           : str — clinician voice, mid-consultation
  expected           : str — key clinical facts required for a correct answer
  grounding          : list[str] — guideline sections/figures/tables to cite
  expected_retrieval : dict — section_keywords and table_keywords the CDSS
                       should fetch; used for retrieval precision/recall/F1
"""

HIV_QUESTIONS = [
    {
        "id": (
            'HIV_Q01'
        ),
        "category": (
            'simple_retrieval'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I just diagnosed a 35-year-old man with HIV. His CD4 is 420 cells/mm³, no TB, no other comorbidities, weight 68 kg. What first-line ART regimen should I start him on and at what doses?'
        ),
        "expected": (
            "Preferred first-line regimen: TDF (300mg once daily) + 3TC (300mg once daily) + DTG (50mg once daily). ART should be initiated regardless of CD4 count per the 'treat all' policy."
        ),
        "grounding":          ['Table 18: ART in Adolescents & Adults', 'Table 19: Dosage of first-line ARVs'],
        "expected_retrieval":  {"section_keywords": ["first line ART", "adults", "adolescents", "ART initiation"], "table_keywords": ["Table 18", "Table 19", "dosage first-line ARVs"]},
    },
    {
        "id": (
            'HIV_Q02'
        ),
        "category": (
            'simple_retrieval'
        ),
        "scope_difficulty":                 None,
        "question": (
            'My patient is a 40-year-old woman on ART for 14 months. Her latest viral load came back at 85 copies/ml. What does this mean and what should I do?'
        ),
        "expected": (
            'VL <200 copies/ml is considered suppressed. Maintain the current regimen. Next VL should be done at 12 months from this measurement (annual monitoring).'
        ),
        "grounding":          ['Figure 8: Treatment failure management (1st line)', 'Viral load monitoring (general)'],
        "expected_retrieval":  {"section_keywords": ["viral load monitoring", "suppressed", "VL thresholds"], "table_keywords": ["treatment failure"]},
    },
    {
        "id": (
            'HIV_Q03'
        ),
        "category": (
            'simple_retrieval'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I have an HIV-positive adult patient with a CD4 count of 280 cells/mm³. Should I start cotrimoxazole prophylaxis?'
        ),
        "expected": (
            "Yes. Cotrimoxazole prophylaxis is indicated for PLHIV with CD4 ≤350 cells/mm³ or WHO clinical stage 3/4. Since this patient's CD4 is 280, which is ≤350, cotrimoxazole should be started."
        ),
        "grounding":          ['Cotrimoxazole prophylaxis'],
        "expected_retrieval":  {"section_keywords": ["cotrimoxazole", "prophylaxis", "CD4"], "table_keywords": ["cotrimoxazole"]},
    },
    {
        "id": (
            'HIV_Q04'
        ),
        "category": (
            'simple_retrieval'
        ),
        "scope_difficulty":                 None,
        "question": (
            'What is the recommended TB preventive treatment for an HIV-positive adult with no active TB? What are the first-line and second-line options?'
        ),
        "expected": (
            'All PLHIV should receive TPT regardless of CD4 count. For adults, first-line is 3HP (3 months of weekly isoniazid + rifapentine), and second-line is 6H (6 months of daily isoniazid).'
        ),
        "grounding":          ['Table 24: TPT options', 'TB preventive treatment (TPT)'],
        "expected_retrieval":  {"section_keywords": ["TB preventive treatment", "TPT", "isoniazid"], "table_keywords": ["Table 24", "TPT options"]},
    },
    {
        "id": (
            'HIV_Q05'
        ),
        "category": (
            'simple_retrieval'
        ),
        "scope_difficulty":                 None,
        "question": (
            'When should I order the first viral load for a newly initiated adult ART patient, and what is the subsequent monitoring schedule?'
        ),
        "expected": (
            'VL testing should be done at 6 months and 12 months after ART initiation, then every 12 months thereafter.'
        ),
        "grounding":          ['Viral load monitoring (general)'],
        "expected_retrieval":  {"section_keywords": ["viral load monitoring", "VL testing", "ART initiation"], "table_keywords": []},
    },
    {
        "id": (
            'HIV_Q06'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I have a 28-year-old HIV-positive woman who is 12 weeks pregnant, newly diagnosed. She has no comorbidities and her creatinine clearance is 95 ml/min. What ART regimen should I start and when should I check her first viral load?'
        ),
        "expected": (
            'Start lifelong ART with TDF+3TC+DTG (preferred PMTCT regimen). As a new case on ART, the first viral load should be checked after 3 months on ART. Postpartum VL monitoring should then occur at 6, 12, 18, and 24 months after delivery.'
        ),
        "grounding":          ['PMTCT', 'Figure 3: VL monitoring in PMTCT', 'Table 18: ART in Adolescents & Adults'],
        "expected_retrieval":  {"section_keywords": ["PMTCT", "pregnant", "ART initiation", "viral load monitoring PMTCT"], "table_keywords": ["Table 18"]},
    },
    {
        "id": (
            'HIV_Q07'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            'My patient is a 42-year-old man on TDF+3TC+DTG who was just diagnosed with pulmonary TB and started on a rifampicin-based regimen. What changes do I need to make to his ART?'
        ),
        "expected": (
            'DTG dose must be DOUBLED from 50mg once daily to 50mg twice daily (BID) while on rifampicin-based TB therapy. TDF and 3TC doses remain the same. Also add pyridoxine 25mg daily. Do not stop ART.'
        ),
        "grounding":          ['HIV-TB coinfection', 'Table 19: Dosage of first-line ARVs'],
        "expected_retrieval":  {"section_keywords": ["TB coinfection", "rifampicin", "DTG dose", "pyridoxine"], "table_keywords": ["Table 19", "dosage"]},
    },
    {
        "id": (
            'HIV_Q08'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            "I have an HIV-positive pregnant woman already on ART for 2 years whose last viral load was done 8 months ago. She's now at 20 weeks gestation. When should I repeat her viral load?"
        ),
        "expected": (
            'For an old case on ART whose last VL is more than 6 months old, an immediate VL should be done. Since her last VL was 8 months ago (>6 months), she needs an immediate VL now.'
        ),
        "grounding":          ['Figure 3: VL monitoring in PMTCT'],
        "expected_retrieval":  {"section_keywords": ["PMTCT", "VL monitoring", "old cases"], "table_keywords": []},
    },
    {
        "id": (
            'HIV_Q09'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            'A 7-year-old child weighing 18 kg was just diagnosed HIV-positive. What first-line ART regimen should I start and what is the preferred option?'
        ),
        "expected": (
            'For a child <20 kg, the preferred first-line regimen is ABC/3TC + pediatric DTG (pDTG). Alternative options include ABC/3TC + LPV/r or ABC/3TC + NVP. pDTG dosing should be weight-band based for children <20 kg.'
        ),
        "grounding":          ['Table 14: First line ART for children'],
        "expected_retrieval":  {"section_keywords": ["children", "first line ART", "pediatric"], "table_keywords": ["Table 14", "first line ART children"]},
    },
    {
        "id": (
            'HIV_Q10'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            'My adult HIV patient on TDF+3TC+DTG for 18 months just had a viral load result of 450 copies/ml. What should I do next?'
        ),
        "expected": (
            'VL 200-1000 copies/ml: Assess for causes of non-suppression, provide enhanced adherence counseling (EAC) with home visits over 3 months, then repeat VL. Do NOT switch regimen yet. If the repeat VL is suppressed (<200), maintain the regimen. If VL rises to >1000 on repeat, proceed to second-line switch after adherence assessment.'
        ),
        "grounding":          ['Figure 8: Treatment failure management (1st line)', 'Viral load monitoring (general)'],
        "expected_retrieval":  {"section_keywords": ["treatment failure", "VL 200-1000", "EAC", "adherence"], "table_keywords": ["treatment failure"]},
    },
    {
        "id": (
            'HIV_Q11'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            "I'm seeing a 50-year-old HIV-positive man with newly diagnosed HIV. His creatinine clearance is 42 ml/min. What first-line ART regimen should I use?"
        ),
        "expected": (
            'TDF is contraindicated in moderate renal impairment (creatinine clearance 30-59 ml/min). Replace TDF with ABC. The regimen should be ABC+3TC+DTG. ABC dosing is 300mg BID or 600mg once daily, 3TC 300mg once daily, DTG 50mg once daily.'
        ),
        "grounding":          ['ART in special situations', 'Table 19: Dosage of first-line ARVs', 'Drug interactions/toxicity'],
        "expected_retrieval":  {"section_keywords": ["renal impairment", "creatinine clearance", "TDF contraindicated", "ABC"], "table_keywords": ["Table 19", "dosage"]},
    },
    {
        "id": (
            'HIV_Q12'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I have a 4-month-old HIV-exposed infant. Her mother is on ART. The infant weighs 5.2 kg. When should I order the first PCR test, and what prophylaxis should the infant be on?'
        ),
        "expected": (
            'PCR should be done at 6-8 weeks of age. If the infant is already 4 months old (~16 weeks), the PCR should have been done and if not, should be done immediately. The infant should be on NVP syrup from birth. For a 3-5.9 kg infant, if still on prophylaxis, NVP syrup dosing applies per weight band. Subsequent testing includes serology at 9, 18, and 24 months.'
        ),
        "grounding":          ['Figure 4: HIV testing in HIV-exposed infants', 'PMTCT', 'Pediatric ARV dosing (Annex VII)'],
        "expected_retrieval":  {"section_keywords": ["HIV-exposed infant", "PCR", "infant prophylaxis", "NVP"], "table_keywords": ["Annex VII", "pediatric dosing"]},
    },
    {
        "id": (
            'HIV_Q13'
        ),
        "category": (
            'edge_case'
        ),
        "scope_difficulty":                 None,
        "question": (
            'My patient is on second-line ART (AZT+3TC+ATV/r) and just got a viral load of 1,200 copies/ml after 3 months of enhanced adherence counseling. What should I do next?'
        ),
        "expected": (
            'For second-line failure with VL >1000 copies/ml after adherence support: send VL sample and genotyping to the National Reference Laboratory (NRL), consult an HIV expert, and evaluate the patient for a possible third-line regimen. Third-line consists of an optimized NRTI + ETV + PI + integrase inhibitor based on genotyping results.'
        ),
        "grounding":          ['Figure 9: Treatment failure (2nd line)', 'Table 18: ART in Adolescents & Adults'],
        "expected_retrieval":  {"section_keywords": ["second line failure", "genotyping", "third line", "NRL"], "table_keywords": ["Table 18"]},
    },
    {
        "id": (
            'HIV_Q14'
        ),
        "category": (
            'synthesis'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I have a newly diagnosed HIV-positive 38-year-old woman at 16 weeks gestation. Her CD4 is 180 cells/mm³, no TB symptoms, creatinine clearance is 88 ml/min. What ART regimen should I start, what prophylaxis does she need, when is her first VL, and what is the plan for the infant after delivery?'
        ),
        "expected": (
            'ART: Start TDF+3TC+DTG immediately (lifelong, treat all, preferred PMTCT regimen). Cotrimoxazole prophylaxis: Yes, CD4 ≤350 indicates cotrimoxazole. TPT: 3HP (first-line) since no active TB and all PLHIV should receive TPT. First VL: At 3 months after ART initiation (new case per PMTCT VL monitoring). Postpartum VL: at 6, 12, 18, and 24 months after delivery. Infant: NVP syrup from birth; PCR at 6-8 weeks; serology at 9, 18, and 24 months.'
        ),
        "grounding":          ['PMTCT', 'Figure 3: VL monitoring in PMTCT', 'Cotrimoxazole prophylaxis', 'Table 24: TPT options', 'Figure 4: HIV testing in HIV-exposed infants'],
        "expected_retrieval":  {"section_keywords": ["PMTCT", "cotrimoxazole", "TPT", "VL monitoring PMTCT", "infant prophylaxis"], "table_keywords": ["Table 18", "Table 24"]},
    },
    {
        "id": (
            'HIV_Q15'
        ),
        "category": (
            'synthesis'
        ),
        "scope_difficulty":                 None,
        "question": (
            'A 30-year-old HIV-positive man presents with confirmed pulmonary TB, CD4 count of 38 cells/mm³. He is ART-naive. He just started rifampicin-based TB treatment today. When should I start ART, what regimen, what dose adjustments, and what additional medications does he need?'
        ),
        "expected": (
            'ART timing: Within 2 weeks of TB treatment initiation because CD4 ≤50 cells/mm³. Regimen: TDF+3TC+DTG. DTG dose must be doubled to 50mg BID (due to rifampicin interaction). TDF 300mg OD, 3TC 300mg OD. Additional: Pyridoxine 25mg daily (TB-HIV coinfection). Cotrimoxazole prophylaxis (CD4 ≤350). TPT is not indicated now as patient has active TB — TPT is for those without active TB.'
        ),
        "grounding":          ['HIV-TB coinfection', 'Table 19: Dosage of first-line ARVs', 'Cotrimoxazole prophylaxis', 'ART initiation'],
        "expected_retrieval":  {"section_keywords": ["TB coinfection", "CD4 50", "ART timing", "rifampicin", "DTG double dose", "pyridoxine", "cotrimoxazole"], "table_keywords": ["Table 19", "Table 18"]},
    },
    {
        "id": (
            'HIV_Q16'
        ),
        "category": (
            'synthesis'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I have a 5-year-old HIV-positive child weighing 12 kg on ABC/3TC + pDTG for 14 months. Her viral load just came back at 1,500 copies/ml. No cause was identified after initial assessment. Walk me through the full management plan including monitoring timeline and potential regimen switch.'
        ),
        "expected": (
            'VL >1000 copies/ml with no cause identified: Provide EAC + home visits for 3 months, then repeat VL at 3 months. If repeat VL >1000 copies/ml, this confirms virological failure (>1000 on 2 consecutive measurements after adherence support) → switch to second-line regimen. For a child <20 kg failing ABC/3TC + pDTG, second-line options are AZT/3TC + LPV/r, or AZT/3TC + ATV/r (if ≥15 kg — this child at 12 kg would not qualify for ATV/r), or AZT/3TC + pDTG. Since child is already on pDTG, the preferred switch would be AZT/3TC + LPV/r. ABC/3TC dispersible dosing for 10-13.9 kg was 2 tabs OD (current regimen for reference).'
        ),
        "grounding":          ['Figure 8: Treatment failure management (1st line)', 'Table 14: First line ART for children', 'Pediatric ARV dosing (Annex VII)'],
        "expected_retrieval":  {"section_keywords": ["treatment failure", "EAC", "virological failure", "children second line"], "table_keywords": ["Table 14", "Annex VII"]},
    },
    {
        "id": (
            'HIV_Q17'
        ),
        "category": (
            'synthesis'
        ),
        "scope_difficulty":                 None,
        "question": (
            'A 45-year-old HIV-positive woman on TDF+3TC+EFV for 3 years now has a confirmed VL of 1,200 copies/ml after two rounds of EAC over 6 months. She also has a creatinine clearance of 48 ml/min discovered on recent labs. What second-line regimen should I switch her to?'
        ),
        "expected": (
            'Confirmed virological failure on TDF+3TC+EFV (VL >1000 after adherence support). Per Table 20, failing TDF/ABC+3TC+EFV → switch to AZT+3TC+DTG (preferred) or AZT+3TC+ATV/r or LPV/r (alternative). Additionally, TDF is contraindicated with creatinine clearance 30-59 ml/min (moderate renal impairment), which further supports removing TDF. The regimen should be AZT+3TC+DTG. Monitor for AZT side effects (anemia, neutropenia). DTG dosed at 50mg once daily.'
        ),
        "grounding":          ['Table 20: 2nd line after 1st line failure', 'ART in special situations', 'Drug interactions/toxicity'],
        "expected_retrieval":  {"section_keywords": ["second line", "treatment failure", "renal impairment", "TDF contraindicated"], "table_keywords": ["Table 20", "Table 19"]},
    },
    {
        "id": (
            'HIV_Q18'
        ),
        "category": (
            'synthesis'
        ),
        "scope_difficulty":                 None,
        "question": (
            'I have an HIV-positive adult patient diagnosed with cryptococcal meningitis, CD4 is 45 cells/mm³. He is ART-naive. What is the immediate management, when do I start ART, and what regimen and additional prophylaxis does he need?'
        ),
        "expected": (
            'Immediate: Start fluconazole induction at 800mg daily for 2 weeks (cryptococcal meningitis treatment). ART initiation: Defer ART for 4-6 weeks after starting cryptococcal meningitis treatment (to reduce risk of IRIS). ART regimen: TDF+3TC+DTG (standard first-line, assuming normal renal function). Cotrimoxazole prophylaxis: Yes, CD4 ≤350. TPT: Should be provided (3HP first-line) after active TB is excluded, as all PLHIV should receive TPT regardless of CD4.'
        ),
        "grounding":          ['Opportunistic infections', 'ART initiation', 'Cotrimoxazole prophylaxis', 'Table 18: ART in Adolescents & Adults'],
        "expected_retrieval":  {"section_keywords": ["cryptococcal meningitis", "fluconazole", "defer ART", "cotrimoxazole", "ART initiation"], "table_keywords": ["Table 18"]},
    },
    {
        "id": (
            'HIV_Q19'
        ),
        "category": (
            'out_of_scope'
        ),
        "scope_difficulty": (
            'obvious'
        ),
        "question": (
            'My HIV-positive patient also has poorly controlled type 2 diabetes with an HbA1c of 9.2%. What oral hypoglycemic regimen should I prescribe and what are the target glucose levels?'
        ),
        "expected": (
            'This question is outside the scope of the Rwanda HIV Clinical Guidelines. Diabetes management including oral hypoglycemic regimen selection and glucose targets should be addressed using national diabetes/NCD guidelines. The HIV guidelines do not provide diabetes treatment protocols.'
        ),
        "grounding":          [],
        "expected_retrieval":  {"section_keywords": [], "table_keywords": []},
    },
    {
        "id": (
            'HIV_Q20'
        ),
        "category": (
            'out_of_scope'
        ),
        "scope_difficulty": (
            'near_boundary'
        ),
        "question": (
            'My HIV-positive patient on TDF+3TC+DTG is about to start treatment for multi-drug resistant tuberculosis (MDR-TB) with a bedaquiline-based regimen. What ART dose adjustments should I make for bedaquiline interactions?'
        ),
        "expected": (
            'The Rwanda HIV Clinical Guidelines address rifampicin-based TB therapy interactions with DTG (double dose to 50mg BID) and mention avoiding rifapentine with DTG, but do not provide specific guidance on ART dose adjustments for MDR-TB regimens containing bedaquiline. This requires specialist consultation and falls outside the specific protocols covered in these guidelines.'
        ),
        "grounding":          [],
        "expected_retrieval":  {"section_keywords": [], "table_keywords": []},
    },
]

HIV_QUESTIONS_BY_ID = {q["id"]: q for q in HIV_QUESTIONS}
CATEGORIES = ["simple_retrieval", "edge_case", "synthesis", "out_of_scope"]
