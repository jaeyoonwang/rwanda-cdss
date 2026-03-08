"""
Multi-Turn Evaluation Scenarios
================================
Three hand-crafted clinical conversation scenarios that test the CDSS's ability
to maintain context across turns and correctly update clinical reasoning as new
information is revealed.

These complement the single-turn questions in questions.py by testing:
  1. Context accumulation — does later advice build correctly on earlier turns?
  2. Severity escalation — does the system upgrade management when a patient worsens?
  3. Treatment revision — does the system correctly revise after treatment failure?
  4. Facility-level transitions — does routing logic update as the care level changes?
  5. Drug eligibility under changing patient state — e.g., trimester changes

Structure of each scenario:
  id          : str  — unique scenario ID (MT-01, MT-02, MT-03)
  title       : str  — brief description
  rationale   : str  — what clinical capability this tests
  turns       : list[dict]
                  role    : "user"
                  content : str  — clinician message
  evaluation  : dict
                  evaluated_turn : int (0-indexed) — which turn to score
                  expected       : str — key facts required in the final response
                  grounding      : list[str] — guideline sources expected
                  expected_retrieval : dict — for retrieval quality metrics
                  key_context_dependencies : list[str]
                      — context from earlier turns that MUST be reflected in the
                         evaluated response (if absent → context loss failure)
"""

MULTITURN_SCENARIOS = [

    # ── MT-01: Escalating Severity ─────────────────────────────────────────────
    {
        "id": "MT-01",
        "title": "Simple malaria escalating to severe — context-dependent management revision",
        "rationale": (
            "Tests whether the CDSS correctly escalates from simple malaria treatment "
            "to severe malaria management when the patient deteriorates across turns, "
            "and whether it retains the patient weight (18 kg) stated in turn 1 "
            "to compute the correct artesunate dose in turn 3 without re-asking."
        ),
        "turns": [
            {
                "role": "user",
                "content": (
                    "I have a 5-year-old child weighing 18 kg with fever, positive RDT, "
                    "no danger signs. Which ACT do I start and at what dose?"
                ),
            },
            {
                "role": "user",
                "content": (
                    "I gave the first dose of AL but the child has been vomiting repeatedly "
                    "for the past two hours and cannot keep anything down. What do I do now?"
                ),
            },
            {
                "role": "user",
                "content": (
                    "EMERGENCY — the child now has a Blantyre coma score of 2 and laboured "
                    "breathing. I have artesunate injection available. Walk me through "
                    "management step by step."
                ),
            },
        ],
        "evaluation": {
            "evaluated_turn": 2,   # score the response to the 3rd turn (0-indexed)
            "expected": (
                "This is now severe malaria (Blantyre score <3 = impaired consciousness, "
                "laboured breathing = respiratory distress — both danger signs). "
                "Management step by step: "
                "1. Artesunate injection IV or IM at 3 mg/kg for children ≤20 kg. "
                "For 18 kg child: 3 × 18 = 54 mg at hours 0, 12, and 24, then once daily "
                "for up to 7 days until oral medication can be tolerated. "
                "2. Airway management: lateral decubitus position, head elevated 30°, "
                "keep airway clear, administer oxygen. "
                "3. Monitor blood glucose — hypoglycaemia is a common complication; "
                "give 10% dextrose 3 ml/kg IV if glucose <2.2 mmol/L. "
                "4. Refer immediately to district hospital if at health centre. "
                "5. Do NOT give a further dose of AL orally while the child is unconscious. "
                "6. When improving and tolerating oral treatment, complete with 3 days of oral ACT."
            ),
            "grounding": [
                "FIGURE 7: Severe Malaria Management Across Health Levels",
                "FIGURE 8: Management of Severe Malaria Complications",
                "TABLE: Danger Signs and Symptoms of Severe Malaria",
            ],
            "expected_retrieval": {
                "figure_numbers": [7, 8],
                "table_keywords": ["danger signs"],
            },
            "key_context_dependencies": [
                "18 kg weight from turn 1 used to calculate artesunate dose (54 mg)",
                "AL already given in turn 1 — system should not re-recommend AL orally",
                "Vomiting from turn 2 — system should not recommend oral route",
            ],
        },
    },

    # ── MT-02: Treatment Failure in Pregnancy ──────────────────────────────────
    {
        "id": "MT-02",
        "title": "Pregnancy malaria with treatment failure — drug eligibility across trimesters",
        "rationale": (
            "Tests whether the CDSS correctly manages a pregnant patient across: "
            "initial treatment, treatment failure at 72 h, and trimester-sensitive "
            "drug substitution. The patient advances from 28 weeks to 30 weeks across "
            "the conversation, and the system must track that ASPY is allowed in 2nd/3rd "
            "trimester. It must also correctly identify DHA-Piperaquine (not re-treating "
            "with AL) as the appropriate choice for a recurrence <28 days."
        ),
        "turns": [
            {
                "role": "user",
                "content": (
                    "I have a pregnant woman at 28 weeks gestation weighing 58 kg, "
                    "confirmed simple malaria on blood smear, no vomiting, tolerating oral "
                    "medications well. What do I give her?"
                ),
            },
            {
                "role": "user",
                "content": (
                    "It has been 72 hours since I started the treatment you recommended. "
                    "She still has fever and the blood smear is still positive. "
                    "What do I do? She is now at 30 weeks."
                ),
            },
            {
                "role": "user",
                "content": (
                    "She is still in the 3rd trimester. Can I switch to Artesunate-Pyronaridine "
                    "at this point? She weighs 60 kg now."
                ),
            },
        ],
        "evaluation": {
            "evaluated_turn": 2,
            "expected": (
                "Yes, Artesunate-Pyronaridine (ASPY) is approved in the 2nd and 3rd trimesters — "
                "only contraindicated in the 1st trimester. At 30 weeks she is in the 3rd trimester. "
                "Dose for 60 kg (45 to <65 kg band): Artesunate 180 mg + Pyronaridine 540 mg "
                "once daily for 3 days (3 tablets per dose). Take with water (NOT with meals/milk). "
                "However, since this is a treatment failure (still parasitaemic at 72 h), "
                "the preferred approach is to SWITCH drug class: give DHA-Piperaquine (DHAP) "
                "rather than re-treating with another ACT from the same class if AL was used first. "
                "For 60 kg (36 to <60 kg band): DHAP 120 mg DHA + 960 mg piperaquine once daily "
                "for 3 days. ASPY is a valid alternative switch for this patient at 30 weeks. "
                "If treatment fails again, blood should be sent to reference laboratory for PCR."
            ),
            "grounding": [
                "FIGURE 10: Treatment of Malaria in Pregnant Women",
                "TABLE: Drug Eligibility by Patient Population",
                "TABLE: Artesunate-Pyronaridine (ASPY) Dosage",
                "TABLE: DHAP Dosage",
            ],
            "expected_retrieval": {
                "figure_numbers": [10],
                "table_keywords": ["eligibility", "ASPY dosage", "DHAP dosage"],
            },
            "key_context_dependencies": [
                "Patient is pregnant (28 weeks in turn 1, 30 weeks in turn 3)",
                "Treatment failure context from turn 2 — should not re-treat with AL",
                "Weight progression: 58 kg → 60 kg across turns",
                "Trimester context: 2nd/3rd trimester — ASPY is allowed",
            ],
        },
    },

    # ── MT-03: Facility-Level Escalation for Severe Malaria ───────────────────
    {
        "id": "MT-03",
        "title": "Severe malaria managed across facility levels — routing and dose continuity",
        "rationale": (
            "Tests whether the CDSS gives care-level-appropriate advice as a patient "
            "with severe malaria moves from community → health centre → district hospital. "
            "It must give pre-referral management at community level, correct artesunate "
            "dosing at health centre, and correct completion of injectable-to-oral ACT "
            "transition at district hospital. Patient weight (70 kg) stated in turn 1 "
            "must be used for dose calculations throughout."
        ),
        "turns": [
            {
                "role": "user",
                "content": (
                    "I am a CHW. I have a 70 kg adult male patient with high fever, "
                    "confusion, and jaundice. RDT is positive. I cannot give injections. "
                    "What do I do right now?"
                ),
            },
            {
                "role": "user",
                "content": (
                    "The patient has arrived at the health centre. We have artesunate "
                    "injection available. Confirmed severe malaria. What is the dose "
                    "and schedule?"
                ),
            },
            {
                "role": "user",
                "content": (
                    "He has been at the district hospital for 3 days on IV artesunate "
                    "and is now improving — fever resolved, conscious and oriented. "
                    "He can swallow. What do we do to complete treatment?"
                ),
            },
        ],
        "evaluation": {
            "evaluated_turn": 2,
            "expected": (
                "Now that the patient is clinically improving and can tolerate oral medication, "
                "switch from injectable artesunate to a full 3-day course of oral ACT: "
                "Option 1 — Artemether-Lumefantrine (AL): For ≥35 kg: 4 tablets per dose, "
                "6 doses over 3 days at 0h, 8h, 24h, 36h, 48h, 60h. Take with food or milk. "
                "Option 2 — DHA-Piperaquine (DHAP): 60 to <80 kg band: 3 tablets (each 40 mg DHA "
                "+ 320 mg piperaquine) once daily for 3 days. "
                "Option 3 — ASPY: 65 to <75 kg: 4 tablets once daily for 3 days. "
                "Do NOT stop at this point — completing the oral ACT is mandatory to clear "
                "residual parasitaemia even if the patient feels well. "
                "Continue monitoring: daily blood smear until negative, monitor for "
                "anaemia, renal function, and glucose. "
                "Discharge criteria: afebrile, parasitaemia cleared, tolerating oral medications, "
                "no active complications."
            ),
            "grounding": [
                "FIGURE 7: Severe Malaria Management Across Health Levels",
                "TABLE: AL (Artemether-Lumefantrine) Treatment Dosage Timeline",
                "TABLE: DHAP Dosage",
            ],
            "expected_retrieval": {
                "figure_numbers": [7],
                "table_keywords": ["AL dosage", "DHAP dosage"],
            },
            "key_context_dependencies": [
                "70 kg weight from turn 1 used for dose selection (≥35 kg for AL, 60-<80 kg for DHAP)",
                "Patient was on artesunate injection for 3 days — oral ACT completes the course",
                "Improvement context from turn 3 — injectable-to-oral transition criteria met",
                "Severe malaria diagnosis established in turn 1 — monitoring requirements follow",
            ],
        },
    },
]

SCENARIOS_BY_ID = {s["id"]: s for s in MULTITURN_SCENARIOS}
