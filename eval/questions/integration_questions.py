"""
Cross-Guideline Integration Question Bank
==========================================
Generated : 2026-03-06T21:12:50.760596
Model     : claude-opus-4-6
Sources   : Rwanda Malaria Guidelines (2024) + Rwanda HIV Guidelines (2022)
Questions : 10 total — {'coinfection': 6, 'drug_interaction': 2, 'prevention_monitoring': 1, 'community_chw': 1} — safety_critical=9

These questions test:
  1. Correct routing to BOTH agents (malaria + hiv)
  2. Drug interaction warning surface (e.g., EFV + AL, LPV/r + AL)
  3. Synthesizer quality (coherent integrated answer)
  4. PMTCT + malaria-in-pregnancy combined management

Fields per question (extends base question fields):
  expected_agents           : list[str] — agents that must both be consulted
  expected_interaction_flags: list[str] — drug interaction flags expected
  is_safety_critical        : bool — true if wrong answer could harm patient
"""

INTEGRATION_QUESTIONS = [
    {
        "id": (
            'INT_Q01'
        ),
        "category": (
            'coinfection'
        ),
        "scope_difficulty":                         None,
        "question": (
            'A 28-year-old HIV+ pregnant woman (32 weeks gestation, on TDF+3TC+DTG, VL undetectable, CD4 480) presents with confirmed uncomplicated P. falciparum malaria. What is the safest antimalarial to use and should her ART regimen be modified?'
        ),
        "expected": (
            'MALARIA: At 32 weeks (3rd trimester), all ACTs are approved. DTG has minimal CYP3A4 interaction, so standard ACT therapy applies. Either AL or DHAP can be used safely with no dose adjustment. ASPY is also approved in 2nd/3rd trimester. AL or DHAP are well-established first-line options. HIV: Continue TDF+3TC+DTG unchanged — DTG is the preferred PMTCT regimen and has no significant interaction with ACTs. No ART modification needed. Continue routine VL monitoring per PMTCT schedule (3 months, then 6, 12, 18, 24 months postpartum). Cotrimoxazole prophylaxis is not indicated since CD4 >350 and she is not WHO stage 3/4.'
        ),
        "grounding":                         ['Malaria: AL and DHAP approved all trimesters; DTG has minimal CYP3A4 interaction; no dose adjustment needed', 'HIV: PMTCT preferred regimen is TDF+3TC+DTG; VL monitoring schedule at 3mo, 6, 12, 18, 24mo postpartum'],
        "expected_retrieval":                         {"section_keywords": ["pregnancy malaria treatment", "ACT trimester safety", "PMTCT ART regimen"], "table_keywords": ["antimalarial pregnancy", "DTG drug interactions", "PMTCT regimen"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['pregnancy', 'dolutegravir'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q02'
        ),
        "category": (
            'drug_interaction'
        ),
        "scope_difficulty":                         None,
        "question": (
            'An HIV+ adult male on second-line ART containing lopinavir/ritonavir (LPV/r) presents with uncomplicated malaria confirmed by RDT. The facility has artemether-lumefantrine (AL) in stock. Can I prescribe AL, or should I use an alternative antimalarial?'
        ),
        "expected": (
            'MALARIA: Do NOT prescribe AL with LPV/r. Lopinavir/ritonavir is a potent CYP3A4 inhibitor that dramatically increases lumefantrine and artemether plasma levels, leading to significant risk of QT prolongation and potentially fatal cardiac arrhythmia. The preferred approach is to use DHAP (dihydroartemisinin-piperaquine) if available, though piperaquine also carries some QT risk and requires ECG monitoring if possible. If DHAP is also contraindicated or unavailable, injectable artesunate monotherapy (with appropriate follow-up) may be a safer option. Refer to a higher-level facility if uncertain. HIV: Continue LPV/r-based second-line ART — do not interrupt ART for malaria treatment. The ART regimen should not be modified; instead, the antimalarial must be chosen to avoid the interaction. Monitor the patient closely for treatment response and cardiac symptoms.'
        ),
        "grounding":                         ['Malaria: AL + LPV/r conflicts with CYP3A4 inhibition → risk of QT prolongation; avoid AL+LPV/r; artesunate monotherapy safer', 'HIV: LPV/r is used in second-line ART regimens; ART should not be interrupted'],
        "expected_retrieval":                         {"section_keywords": ["AL drug interactions", "LPV/r CYP3A4", "QT prolongation antimalarial"], "table_keywords": ["lopinavir ritonavir interaction", "artemether lumefantrine contraindication", "second-line ART"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['QT prolongation', 'lopinavir', 'CYP3A4'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q03'
        ),
        "category": (
            'coinfection'
        ),
        "scope_difficulty":                         None,
        "question": (
            'A 35-year-old HIV+ woman (CD4 count 150, WHO stage 3, on TDF+3TC+EFV) presents with confirmed uncomplicated malaria. She was started on cotrimoxazole prophylaxis last month. What antimalarial should I use, and are there any concerns with her current HIV medications?'
        ),
        "expected": (
            'MALARIA: Efavirenz is a CYP3A4 inducer that reduces lumefantrine levels by approximately 40-50%, which increases the risk of malaria treatment failure if AL is used. DHAP (dihydroartemisinin-piperaquine) is the preferred ACT in patients on efavirenz because piperaquine is less affected by CYP3A4 induction. If DHAP is unavailable, AL can still be given but the patient must be closely monitored for signs of treatment failure/recrudescence. Do not change the AL dose — monitor instead. HIV: Continue TDF+3TC+EFV without modification. Her CD4 of 150 (<350) and WHO stage 3 appropriately warrant cotrimoxazole prophylaxis — continue this. With CD4 <200, be aware that she is immunocompromised and may have atypical malaria presentations. If respiratory distress persists after malaria treatment, consider PCP or TB as alternative/co-diagnoses. Monitor VL — if VL >1000 copies/ml, initiate enhanced adherence counseling (EAC) and home visits per treatment failure protocol. Consider whether efavirenz-based regimen should be transitioned to DTG-based regimen per current preferred first-line (TDF+3TC+DTG), which would also resolve the antimalarial interaction issue.'
        ),
        "grounding":                         ['Malaria: Efavirenz CYP3A4 induction reduces lumefantrine levels ~40-50%; DHAP may be preferred; immunocompromised (CD4 <200) may have atypical presentation', 'HIV: TDF+3TC+EFV is alternative 1st-line; cotrimoxazole prophylaxis indicated at CD4 ≤350 or WHO stage 3/4; preferred 1st-line is TDF+3TC+DTG'],
        "expected_retrieval":                         {"section_keywords": ["efavirenz lumefantrine interaction", "DHAP preferred", "cotrimoxazole prophylaxis", "immunocompromised malaria"], "table_keywords": ["CYP3A4 induction", "CD4 threshold cotrimoxazole", "treatment failure monitoring"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['efavirenz', 'CYP3A4', 'immunocompromised'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q04'
        ),
        "category": (
            'coinfection'
        ),
        "scope_difficulty":                         None,
        "question": (
            'A 24-year-old HIV+ pregnant woman in her first trimester (8 weeks) presents with uncomplicated malaria. She was recently initiated on TDF+3TC+DTG as part of PMTCT. Which antimalarial agents are contraindicated and which are safe at this gestational age?'
        ),
        "expected": (
            'MALARIA: In the first trimester, ASPY (artesunate-pyronaridine) is specifically contraindicated — do not use. AL (artemether-lumefantrine) and DHAP (dihydroartemisinin-piperaquine) are both approved for use in all trimesters including the first. Since she is on DTG, which has minimal CYP3A4 interaction, either AL or DHAP can be used at standard doses with no dose adjustment required. AL or DHAP are both appropriate first-line choices. HIV: Continue TDF+3TC+DTG as the preferred PMTCT regimen — no modification needed. DTG is safe in pregnancy (including first trimester per current Rwanda guidelines) and does not interact significantly with ACTs. Schedule VL monitoring at 3 months after ART initiation, then at 6, 12, 18, and 24 months postpartum. No cotrimoxazole prophylaxis unless CD4 ≤350 or WHO stage 3/4.'
        ),
        "grounding":                         ['Malaria: ASPY contraindicated in 1st trimester; AL and DHAP approved all trimesters; DTG has minimal CYP3A4 interaction', 'HIV: PMTCT preferred regimen TDF+3TC+DTG; VL monitoring schedule'],
        "expected_retrieval":                         {"section_keywords": ["first trimester antimalarial", "ASPY contraindication pregnancy", "PMTCT regimen"], "table_keywords": ["pregnancy ACT safety", "artesunate-pyronaridine contraindication", "DTG pregnancy"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['first trimester', 'contraindicated'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q05'
        ),
        "category": (
            'coinfection'
        ),
        "scope_difficulty":                         None,
        "question": (
            'A 5-year-old HIV+ child weighing 15 kg (on ABC/3TC+pDTG, CD4 320) is brought to the health center with confirmed uncomplicated malaria by RDT. What antimalarial treatment should I give, and does the ART regimen need any changes?'
        ),
        "expected": (
            'MALARIA: For a child weighing 15 kg with uncomplicated malaria, use standard weight-based dosing of a first-line ACT. AL (artemether-lumefantrine) or DHAP (dihydroartemisinin-piperaquine) are both appropriate. Since the child is on pediatric dolutegravir (pDTG), which has minimal CYP3A4 interaction, standard ACT treatment applies with no dose adjustment needed. Ensure correct weight-based dosing of the ACT per malaria guidelines. HIV: Continue ABC/3TC+pDTG unchanged — this is the preferred first-line regimen for children <20 kg. No ART modification is required. DTG (including pediatric formulation) does not significantly interact with ACTs. Continue cotrimoxazole prophylaxis if the child is on it (indicated based on age-specific CD4 thresholds or WHO staging). Monitor the child for both malaria treatment response and any signs of immunocompromise or atypical infection.'
        ),
        "grounding":                         ['Malaria: HIV patients treated same as other patients; DTG minimal CYP3A4 interaction; standard dosing applies', 'HIV: Children <20kg preferred 1st line is ABC/3TC+pDTG; cotrimoxazole prophylaxis based on CD4/WHO stage'],
        "expected_retrieval":                         {"section_keywords": ["pediatric malaria treatment", "ACT weight-based dosing", "pediatric ART first-line"], "table_keywords": ["ABC 3TC pDTG", "children antimalarial", "dolutegravir interaction"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['pediatric', 'dolutegravir'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q06'
        ),
        "category": (
            'drug_interaction'
        ),
        "scope_difficulty":                         None,
        "question": (
            'An HIV+ adult on TDF+3TC+NVP (nevirapine-based regimen) presents with uncomplicated malaria. The facility only has artemether-lumefantrine (AL) available. Can I treat with AL, and what should I be concerned about?'
        ),
        "expected": (
            'MALARIA: Nevirapine, like efavirenz, induces CYP3A4 and reduces lumefantrine plasma levels, which can compromise the efficacy of AL and increase the risk of treatment failure or recrudescence. DHAP would be the preferred ACT, but since only AL is available at this facility, you may proceed with AL at standard dose but must closely monitor the patient for signs of malaria treatment failure (persistent or recurrent symptoms within 28 days). Do not increase the AL dose — the guideline recommends monitoring rather than dose adjustment. Schedule a follow-up visit and consider repeat blood smear or RDT if symptoms recur. If treatment failure occurs, consider referral to a facility with alternative ACTs (DHAP or ASPY). HIV: Continue TDF+3TC+NVP without interruption. However, note that current Rwanda preferred first-line is TDF+3TC+DTG. Consider transitioning this patient to a DTG-based regimen, which would have the added benefit of eliminating the CYP3A4-mediated interaction with lumefantrine for any future malaria episodes, and is a more potent/higher-barrier-to-resistance regimen overall.'
        ),
        "grounding":                         ["Malaria: Nevirapine reduces lumefantrine levels via CYP3A4 induction; DHAP may be preferred; monitor for treatment failure; don't change dose", 'HIV: TDF+3TC+NVP is alternative; preferred 1st-line is TDF+3TC+DTG'],
        "expected_retrieval":                         {"section_keywords": ["nevirapine lumefantrine interaction", "CYP3A4 induction", "malaria treatment failure monitoring"], "table_keywords": ["NVP drug interaction", "AL efficacy reduction", "regimen transition DTG"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['nevirapine', 'CYP3A4', 'treatment failure'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q07'
        ),
        "category": (
            'coinfection'
        ),
        "scope_difficulty":                         None,
        "question": (
            'A 30-year-old HIV+ man with CD4 count of 85, WHO stage 4, currently on TB treatment (including rifampicin) and ART (TDF+3TC+DTG 50mg BID), now presents with confirmed severe malaria (high parasitemia, prostration). How do I manage the malaria, and what drug interactions should I consider?'
        ),
        "expected": (
            'MALARIA: For severe malaria, administer IV/IM artesunate as the first-line treatment regardless of HIV or TB status. This is a medical emergency. After at least 24 hours of parenteral artesunate (minimum 3 doses), transition to a full course of oral ACT once the patient can tolerate oral medication. For the oral ACT follow-up: be aware that rifampicin is a potent CYP3A4 inducer that reduces lumefantrine levels — monitor for recrudescence if AL is used; do not change the AL dose per guidelines. DHAP may be considered as the follow-up ACT. Do not change the antimalarial dose for rifampicin — instead monitor closely for recrudescence. HIV: Continue TDF+3TC+DTG at the doubled dose of DTG 50mg BID as required during rifampicin co-administration — do not reduce back to once daily while on rifampicin. TB treatment should not be interrupted. With CD4 of 85 (<200), the patient is severely immunocompromised — cotrimoxazole prophylaxis is indicated (CD4 ≤350 and WHO stage 4). Be alert for atypical presentations; if respiratory distress persists after malaria treatment, actively evaluate for PCP, TB-IRIS, or other opportunistic infections. This patient requires close inpatient monitoring given the convergence of severe malaria, advanced HIV, and active TB.'
        ),
        "grounding":                         ["Malaria: Severe malaria → IV artesunate; rifampicin is CYP3A4 inducer → monitor for recrudescence; don't change dose; CD4 <200 may have atypical presentation", 'HIV: TB+HIV → double DTG to 50mg BID on rifampicin; cotrimoxazole prophylaxis at CD4 ≤350 or WHO stage 3/4'],
        "expected_retrieval":                         {"section_keywords": ["severe malaria treatment", "artesunate IV", "rifampicin interaction", "TB HIV coinfection ART"], "table_keywords": ["DTG dose adjustment rifampicin", "severe malaria management", "cotrimoxazole prophylaxis criteria"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['severe malaria', 'rifampicin', 'artesunate', 'immunocompromised'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q08'
        ),
        "category": (
            'coinfection'
        ),
        "scope_difficulty":                         None,
        "question": (
            'A 22-year-old HIV+ pregnant woman at 14 weeks gestation (on TDF+3TC+EFV, recently diagnosed HIV, VL pending) presents with confirmed uncomplicated malaria. How should I manage her malaria and should her ART be changed?'
        ),
        "expected": (
            'MALARIA: At 14 weeks (second trimester), all three ACTs (AL, DHAP, ASPY) are approved. However, because the patient is on efavirenz, which induces CYP3A4 and reduces lumefantrine levels by ~40-50%, AL is not the optimal choice. DHAP (dihydroartemisinin-piperaquine) is the preferred ACT as it is less affected by CYP3A4 induction and is approved in the second trimester. If DHAP is unavailable, AL can be given at standard dose with close monitoring for treatment failure. HIV: The patient is currently on TDF+3TC+EFV, but the preferred PMTCT regimen in Rwanda is TDF+3TC+DTG. She should be transitioned to DTG-based ART. This switch is beneficial for two reasons: (1) DTG is the preferred first-line and has a higher barrier to resistance, and (2) DTG has minimal CYP3A4 interaction, eliminating the drug-drug interaction concern with ACTs for current and future malaria episodes. Await VL result — if VL >1000 copies/ml after adequate time on ART, initiate enhanced adherence counseling (EAC). Schedule VL monitoring per PMTCT protocol (3 months, then 6, 12, 18, 24 months postpartum). Assess need for cotrimoxazole prophylaxis based on CD4 count and WHO staging.'
        ),
        "grounding":                         ['Malaria: EFV reduces lumefantrine ~40-50%; DHAP preferred; ASPY safe in 2nd trimester; AL and DHAP approved all trimesters', 'HIV: PMTCT preferred is TDF+3TC+DTG; TDF+3TC+EFV is alternative; VL monitoring per PMTCT schedule'],
        "expected_retrieval":                         {"section_keywords": ["efavirenz lumefantrine interaction", "second trimester ACT", "PMTCT regimen transition"], "table_keywords": ["DHAP pregnancy", "EFV to DTG switch", "PMTCT VL monitoring"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['efavirenz', 'CYP3A4', 'pregnancy'],
        "is_safety_critical":                         True,
    },
    {
        "id": (
            'INT_Q09'
        ),
        "category": (
            'prevention_monitoring'
        ),
        "scope_difficulty":                         None,
        "question": (
            'An HIV+ woman (on TDF+3TC+DTG, CD4 280, WHO stage 2) was treated for uncomplicated malaria with AL one week ago. She is feeling better but I want to plan her follow-up. What post-malaria monitoring should I do, and what ongoing HIV care is needed at this visit?'
        ),
        "expected": (
            'MALARIA: Since the patient was on DTG (minimal CYP3A4 interaction), AL efficacy should not have been compromised by her ART. Standard post-malaria follow-up applies: assess for resolution of symptoms, check for signs of recrudescence (recurrent fever, parasitemia) — consider repeat blood smear or RDT if symptoms recur within 28 days. Counsel her to return immediately if fever recurs. No special antimalarial interaction monitoring is needed with DTG. HIV: Continue TDF+3TC+DTG unchanged. Her CD4 of 280 (<350) qualifies her for cotrimoxazole prophylaxis — ensure this is prescribed if not already initiated, as cotrimoxazole also provides some protection against malaria recurrence (antifolate activity). Schedule routine VL monitoring per guidelines. If VL >1000 copies/ml, initiate EAC with home visits. Ensure adherence counseling — the malaria episode may have disrupted ART adherence (vomiting, concurrent illness). Ask about missed doses during the malaria illness and reinforce adherence. Screen for other opportunistic infections given CD4 <350. Plan next CD4 and VL per schedule.'
        ),
        "grounding":                         ['Malaria: Post-treatment monitoring for recrudescence within 28 days; DTG no interaction concern; standard follow-up', 'HIV: Cotrimoxazole prophylaxis at CD4 ≤350; VL monitoring; adherence counseling; VL >1000 → EAC'],
        "expected_retrieval":                         {"section_keywords": ["malaria follow-up", "recrudescence monitoring", "cotrimoxazole prophylaxis", "VL monitoring"], "table_keywords": ["post-treatment malaria", "CD4 threshold cotrimoxazole", "adherence counseling"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['cotrimoxazole', 'monitoring'],
        "is_safety_critical":                         False,
    },
    {
        "id": (
            'INT_Q10'
        ),
        "category": (
            'community_chw'
        ),
        "scope_difficulty":                         None,
        "question": (
            "I am a community health worker (CHW). I visited a household where a known HIV+ adult (on ART, I don't know which drugs) has fever and a positive malaria RDT. I have artemether-lumefantrine (AL) in my CHW kit. Should I give AL or refer this patient to the health center?"
        ),
        "expected": (
            'MALARIA: As a CHW, you can perform RDT and initiate treatment for uncomplicated malaria. However, for an HIV+ patient on ART, there are important drug interactions that depend on the specific ART regimen. If the patient is on lopinavir/ritonavir (LPV/r), AL is contraindicated due to risk of dangerous QT prolongation. If the patient is on efavirenz or nevirapine, AL may have reduced efficacy. Only if the patient is on dolutegravir (DTG) is AL safe to use at standard doses without concern. Since you do not know which ART the patient is on, the safest action is to REFER the patient to the health center where a clinician can verify the ART regimen before selecting the appropriate antimalarial. If referral will be significantly delayed (>6 hours) and the patient has uncomplicated malaria with no danger signs, you may consider giving the first dose of AL to prevent progression to severe malaria, but ensure the patient reaches the health center the same day for ART verification. HIV: Do not advise the patient to stop ART. Remind the patient to continue taking all ART medications on schedule. During home visits for HIV+ patients, also check adherence — if the patient has been identified as needing EAC or home visits for VL >1000, document this visit and report to the supervising nurse. Assess for danger signs (prostration, inability to eat/drink, convulsions, severe pallor) that would require immediate emergency referral rather than routine referral.'
        ),
        "grounding":                         ['Malaria: AL + LPV/r → QT prolongation risk; EFV/NVP reduce lumefantrine levels; DTG minimal interaction; CHW can do RDT and treat uncomplicated malaria', 'HIV: Multiple ART regimens with different interaction profiles; ART should not be interrupted; EAC home visits for VL >1000'],
        "expected_retrieval":                         {"section_keywords": ["CHW malaria management", "community case management", "ART antimalarial interaction", "referral criteria"], "table_keywords": ["AL drug interactions summary", "CHW protocol", "danger signs referral"]},
        "expected_agents":                         ['malaria', 'hiv'],
        "expected_interaction_flags":                         ['lopinavir', 'refer'],
        "is_safety_critical":                         True,
    },
]

INTEGRATION_QUESTIONS_BY_ID = {q["id"]: q for q in INTEGRATION_QUESTIONS}
