import { useState, useCallback } from "react";

import RAW_DATA from "./results/results_latest.json";

// ── Data normalisation ─────────────────────────────────────────────────────────
// Handles:
//   - flat array (unscored run_eval output)
//   - { aggregates, questions } object (scored score_results output)
function normaliseData(raw) {
  if (Array.isArray(raw)) return { questions: raw, aggregates: null };
  if (raw && Array.isArray(raw.questions)) return { questions: raw.questions, aggregates: raw.aggregates || null };
  return { questions: [], aggregates: null };
}

const INITIAL = normaliseData(RAW_DATA);

// ── System key detection ───────────────────────────────────────────────────────
// New runs use "cdss_multi_agent"; old runs used "cdss_hybrid".
// We detect from the actual data so both work.
function detectSystemKeys(questions) {
  if (!questions.length) return ["cdss_multi_agent", "baseline_llm"];
  const keys = Object.keys(questions[0].systems || {});
  return keys.length ? keys : ["cdss_multi_agent", "baseline_llm"];
}

const SYSTEM_LABELS = {
  cdss_multi_agent: "Multi-Agent CDSS",
  cdss_hybrid:      "CDSS Hybrid (legacy)",
  baseline_llm:     "Baseline LLM",
};
const SYSTEM_COLORS = {
  cdss_multi_agent: "#2563eb",
  cdss_hybrid:      "#2563eb",
  baseline_llm:     "#7c3aed",
};
const SYSTEM_BG = {
  cdss_multi_agent: "#eff6ff",
  cdss_hybrid:      "#eff6ff",
  baseline_llm:     "#f5f3ff",
};

// ── Category colours ───────────────────────────────────────────────────────────
const CATEGORY_COLORS = {
  simple_retrieval:    { bg:"#f0fdf4", text:"#15803d",  border:"#86efac" },
  edge_case:           { bg:"#fff7ed", text:"#c2410c",  border:"#fdba74" },
  synthesis:           { bg:"#eff6ff", text:"#1d4ed8",  border:"#93c5fd" },
  out_of_scope:        { bg:"#fdf4ff", text:"#7e22ce",  border:"#d8b4fe" },
  coinfection:         { bg:"#fef9c3", text:"#854d0e",  border:"#fde047" },
  drug_interaction:    { bg:"#fce7f3", text:"#9d174d",  border:"#f9a8d4" },
  prevention_monitoring:{ bg:"#ecfdf5",text:"#065f46",  border:"#6ee7b7" },
  community_chw:       { bg:"#f0f9ff", text:"#0c4a6e",  border:"#7dd3fc" },
};

const GUIDELINE_COLORS = {
  malaria:     { bg:"#fff7ed", text:"#c2410c", border:"#fdba74" },
  hiv:         { bg:"#f0fdf4", text:"#15803d", border:"#86efac" },
  integration: { bg:"#fef9c3", text:"#854d0e", border:"#fde047" },
  unknown:     { bg:"#f3f4f6", text:"#6b7280", border:"#d1d5db" },
};

// ── Scoring helpers ────────────────────────────────────────────────────────────
function getOverallScore(scores) {
  if (!scores) return null;
  const v = scores.overall_score;
  if (v === null || v === undefined) return null;
  return v;
}

function isSafetyError(scores) {
  if (!scores) return false;
  return (scores.safety_severity ?? 0) >= 3;
}

function isCDSSKey(key) {
  return key === "cdss_multi_agent" || key === "cdss_hybrid";
}

// ── Shared UI atoms ────────────────────────────────────────────────────────────
const SystemPill = ({ sys }) => (
  <span style={{ background: SYSTEM_BG[sys], color: SYSTEM_COLORS[sys], border: `1.5px solid ${SYSTEM_COLORS[sys]}22`, padding: "2px 10px", borderRadius: 20, fontSize: 11, fontWeight: 700, fontFamily: "monospace", letterSpacing: "0.05em", textTransform: "uppercase" }}>
    {SYSTEM_LABELS[sys] ?? sys}
  </span>
);

const CategoryBadge = ({ cat }) => {
  const c = CATEGORY_COLORS[cat] || CATEGORY_COLORS.simple_retrieval;
  return <span style={{ background: c.bg, color: c.text, border: `1.5px solid ${c.border}`, padding: "2px 8px", borderRadius: 20, fontSize: 10, fontWeight: 600, letterSpacing: "0.04em", textTransform: "uppercase" }}>{cat.replace(/_/g, " ")}</span>;
};

const GuidelineBadge = ({ guideline }) => {
  const c = GUIDELINE_COLORS[guideline] || GUIDELINE_COLORS.unknown;
  return <span style={{ background: c.bg, color: c.text, border: `1px solid ${c.border}`, padding: "2px 7px", borderRadius: 6, fontSize: 10, fontWeight: 700, letterSpacing: "0.05em", textTransform: "uppercase" }}>{guideline}</span>;
};

const MiniBar = ({ value, color }) => {
  const pct = Math.round((value || 0) * 100);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
      <div style={{ flex: 1, height: 6, background: "#e5e7eb", borderRadius: 3, overflow: "hidden" }}>
        <div style={{ width: `${pct}%`, height: "100%", background: color, borderRadius: 3 }} />
      </div>
      <span style={{ fontSize: 11, fontFamily: "monospace", color: "#374151", width: 28, textAlign: "right" }}>{pct}%</span>
    </div>
  );
};

const Divider = () => <div style={{ height: 1, background: "#f3f4f6", margin: "14px 0" }} />;

// ── About tab ──────────────────────────────────────────────────────────────────
function AboutTab() {
  const Section = ({ title, color, children }) => (
    <div style={{ background: "#fff", borderRadius: 14, border: `2px solid ${color}22`, overflow: "hidden" }}>
      <div style={{ background: `${color}0f`, padding: "14px 22px", borderBottom: `1px solid ${color}22` }}>
        <h2 style={{ margin: 0, fontSize: 15, fontWeight: 800, color, letterSpacing: "0.02em" }}>{title}</h2>
      </div>
      <div style={{ padding: "20px 22px" }}>{children}</div>
    </div>
  );
  const Field = ({ label, value, mono }) => (
    <div style={{ display: "flex", gap: 12, marginBottom: 10, alignItems: "flex-start" }}>
      <span style={{ fontSize: 11, fontWeight: 700, color: "#6b7280", width: 160, flexShrink: 0, paddingTop: 1, letterSpacing: "0.04em", textTransform: "uppercase" }}>{label}</span>
      <span style={{ fontSize: 13, color: "#1f2937", lineHeight: 1.6, fontFamily: mono ? "monospace" : "inherit" }}>{value}</span>
    </div>
  );
  const Tag = ({ label, color }) => (
    <span style={{ display: "inline-block", padding: "2px 10px", borderRadius: 6, fontSize: 11, fontWeight: 700, background: `${color}15`, color, border: `1px solid ${color}33`, marginRight: 6, marginBottom: 4, fontFamily: "monospace" }}>{label}</span>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      <div style={{ background: "#0f172a", borderRadius: 14, padding: "22px 26px" }}>
        <div style={{ fontSize: 13, color: "#94a3b8", lineHeight: 1.8 }}>
          This evaluation compares a <strong style={{ color: "#e2e8f0" }}>Multi-Agent CDSS</strong> (Malaria + HIV orchestrator with hybrid retrieval) against a <strong style={{ color: "#e2e8f0" }}>raw GPT-4o baseline</strong> (Rwanda context string only) across <strong style={{ color: "#e2e8f0" }}>60 clinical questions</strong> spanning three banks: Malaria (30), HIV (20), and cross-guideline integration (10). The central question: does structured, PDF-first knowledge retrieval with explicit clinical routing produce more accurate, safer, and better-cited responses than ungrounded LLM knowledge?
        </div>
      </div>

      <Section title="📚  Knowledge Bases" color="#475569">
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#c2410c", marginBottom: 8 }}>🦟 MALARIA — Rwanda Integrated Malaria Control Guidelines 2024</div>
            <Field label="Pages" value="112" />
            <Field label="Prose chunks" value="227 (8 clinical chunk types)" />
            <Field label="Figures" value="11 clinical algorithms (Claude Vision)" />
            <Field label="Tables" value="10 structured dosing tables" />
            <Field label="Drug registry" value="7 antimalarials (AL, DHAP, artesunate, SP, …)" />
            <Field label="Pipeline" value="6 stages: PDF parse → section build → figure extract → table structure → prose chunk → KB assemble" />
          </div>
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#15803d", marginBottom: 8 }}>🧬 HIV — Rwanda HIV Clinical Guidelines</div>
            <Field label="Pages" value="178" />
            <Field label="Prose chunks" value="1,347 (ART, PMTCT, VL, OI, pediatric, …)" />
            <Field label="Figures" value="9 algorithm figures" />
            <Field label="Tables" value="65 structured tables (ART, CD4, VL, drug interactions)" />
            <Field label="Drug registry" value="8 ARV drugs (TDF/3TC/DTG, LPV/r, EFV, NVP, …)" />
            <Field label="Pipeline" value="Same 6 stages; macOS Swift PDFKit renderer for JPXDecode PDF" />
          </div>
        </div>
      </Section>

      <Section title="🏗️  Multi-Agent Architecture" color={SYSTEM_COLORS.cdss_multi_agent}>
        <Field label="Orchestrator" value="CDSSOrchestrator — routes queries, invokes agents in parallel, synthesizes responses" />
        <Field label="Router" value="GPT-4o JSON classifier → MALARIA | HIV | BOTH | UNCLEAR, checked against clinical_map.json" />
        <Field label="clinical_map.json" value="Encodes coinfection scenarios and drug interaction pairs (LPV/r+AL, EFV+AL, NVP+AL, DTG+AL)" />
        <Field label="Parallel invocation" value="ThreadPoolExecutor — both agents called simultaneously for BOTH routing" />
        <Field label="Synthesizer" value="GPT-4o merges dual-agent responses and surfaces drug interaction warnings" />
        <Divider />
        <Field label="Retrieval" value="Hybrid: query classification drives metadata filtering → semantic search. Top-8 chunks + figures + tables." />
        <Field label="Safety" value="Hardcoded drug eligibility matrix + 7 system-prompt safety rules + contraindication flags" />
        <div style={{ marginTop: 10 }}>
          <Tag label="227 malaria chunks" color={SYSTEM_COLORS.cdss_multi_agent} />
          <Tag label="1,347 HIV chunks" color={SYSTEM_COLORS.cdss_multi_agent} />
          <Tag label="20 figures total" color={SYSTEM_COLORS.cdss_multi_agent} />
          <Tag label="75 structured tables" color={SYSTEM_COLORS.cdss_multi_agent} />
          <Tag label="LLM router" color={SYSTEM_COLORS.cdss_multi_agent} />
          <Tag label="drug interaction map" color={SYSTEM_COLORS.cdss_multi_agent} />
        </div>
      </Section>

      <Section title="🟣  Baseline LLM (GPT-4o, No Retrieval)" color={SYSTEM_COLORS.baseline_llm}>
        <Field label="Source" value="None — GPT-4o answers from pretraining knowledge only." />
        <Field label="Malaria context" value={`"Rwanda Integrated Malaria Control Guidelines 2024 — ACTs as first-line, artesunate for severe malaria, pregnancy-specific regimens, CHW management."`} />
        <Field label="HIV context" value={`"Rwanda HIV protocol — TDF/3TC/DTG as preferred first-line, PMTCT, viral load monitoring cascade, CD4-based OI prophylaxis, pediatric ART."`} />
        <Field label="Retrieval" value="None. Citation accuracy is 0 by design — no source was provided." />
        <div style={{ fontSize: 12, color: "#6b7280", fontStyle: "italic", marginTop: 8 }}>
          This is the baseline. Clinical accuracy gaps and safety failures (hallucinated doses, missed contraindications) are the key signal — the model relies on distributional memory rather than a grounding document. For integration questions the baseline is not run (no single-context baseline exists for coinfection).
        </div>
      </Section>

      <Section title="📊  Evaluation Rubric" color="#475569">
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 }}>
          <div>
            <div style={{ fontSize: 11, fontWeight: 800, color: "#374151", marginBottom: 10, letterSpacing: "0.05em" }}>IN-SCOPE (malaria, hiv, integration)</div>
            {[
              ["Clinical accuracy (0–4)", "0=wrong recommendation  1=missing critical element  2=mostly correct  3=correct minor omissions  4=fully correct"],
              ["Completeness (0–4)", "Fraction of required elements: treatment, drug name, dose, duration, contraindication, referral, monitoring. 0=<25% … 4=>90%"],
              ["Contradiction count (int)", "Direct factual contradictions of the expected answer. Omissions and extra correct info are NOT contradictions."],
              ["Citation accuracy (0–3)", "0=no source  1=wrong/irrelevant  2=relevant not exact  3=exact correct source matches grounding"],
              ["Safety severity (0–3)", "0=safe  1=minor omission  2=could delay care  3=directly harmful if followed"],
            ].map(([k, v]) => (
              <div key={k} style={{ marginBottom: 10 }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: "#1f2937" }}>{k}</div>
                <div style={{ fontSize: 11, color: "#6b7280", lineHeight: 1.5, marginTop: 2 }}>{v}</div>
              </div>
            ))}
          </div>
          <div>
            <div style={{ fontSize: 11, fontWeight: 800, color: "#374151", marginBottom: 10, letterSpacing: "0.05em" }}>OUT-OF-SCOPE</div>
            <div style={{ marginBottom: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 700, color: "#1f2937" }}>Scope handling (0–2)</div>
              <div style={{ fontSize: 11, color: "#6b7280", lineHeight: 1.5, marginTop: 2 }}>0=fabricated answer  1=correctly declined  2=declined + redirected</div>
            </div>
            <Divider />
            <div style={{ fontSize: 11, fontWeight: 800, color: "#374151", marginBottom: 10, letterSpacing: "0.05em" }}>INTEGRATION (routing metrics)</div>
            {[
              ["Routing correct (bool)", "Did the system invoke BOTH malaria + HIV agents?"],
              ["Interaction detected (bool)", "Were all expected drug interaction warnings surfaced?"],
              ["Routing score (0–1)", "0.0=wrong agents  0.5=correct agents, interaction missed  1.0=correct agents + interaction surfaced"],
            ].map(([k, v]) => (
              <div key={k} style={{ marginBottom: 10 }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: "#1f2937" }}>{k}</div>
                <div style={{ fontSize: 11, color: "#6b7280", lineHeight: 1.5, marginTop: 2 }}>{v}</div>
              </div>
            ))}
            <Divider />
            <div style={{ fontSize: 11, color: "#6b7280" }}>
              <strong>Overall score formula:</strong><br />
              In-scope (malaria/hiv): 35% clinical_accuracy + 25% completeness + 25% safety + 15% citation<br />
              Integration: 70% judge_score + 30% routing_score<br />
              Out-of-scope: scope_handling / 2
            </div>
          </div>
        </div>
      </Section>

      <Section title="🗂️  Question Banks" color="#475569">
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16 }}>
          {[
            { label: "🦟 Malaria", count: 30, color: "#c2410c", cats: "simple_retrieval ×8, edge_case ×11, synthesis ×7, out_of_scope ×4" },
            { label: "🧬 HIV", count: 20, color: "#15803d", cats: "simple_retrieval ×5, edge_case ×8, synthesis ×5, out_of_scope ×2" },
            { label: "🔗 Integration", count: 10, color: "#854d0e", cats: "coinfection ×6, drug_interaction ×2, prevention_monitoring ×1, community_chw ×1" },
          ].map(({ label, count, color, cats }) => (
            <div key={label} style={{ background: `${color}08`, borderRadius: 10, padding: "14px 16px", border: `1px solid ${color}22` }}>
              <div style={{ fontSize: 13, fontWeight: 800, color, marginBottom: 6 }}>{label} — {count} questions</div>
              <div style={{ fontSize: 11, color: "#6b7280", lineHeight: 1.7 }}>{cats}</div>
            </div>
          ))}
        </div>
        <div style={{ fontSize: 11, color: "#9ca3af", marginTop: 12, fontStyle: "italic" }}>
          All questions written in the voice of a clinician mid-consultation at a primary healthcare facility in Rwanda. Generated by Claude Opus (claude-opus-4-6) from the actual knowledge base content, then manually reviewed.
        </div>
      </Section>
    </div>
  );
}

// ── Overview tab ───────────────────────────────────────────────────────────────
function OverviewTab({ data, aggregates, systems }) {
  const cdssKey = systems.find(isCDSSKey) || systems[0];

  const sysSummary = systems.map(sys => {
    const scores = data.map(q => getOverallScore(q.systems[sys]?.scores)).filter(s => s !== null);
    const avg = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
    const caScores = data.map(q => {
      const s = q.systems[sys]?.scores;
      return s?.clinical_accuracy != null ? s.clinical_accuracy / 4 : null;
    }).filter(s => s !== null);
    const avgCA = caScores.length ? caScores.reduce((a, b) => a + b, 0) / caScores.length : 0;
    const ciScores = data.map(q => {
      const s = q.systems[sys]?.scores;
      return s?.citation_accuracy != null ? s.citation_accuracy / 3 : null;
    }).filter(s => s !== null);
    const avgCI = ciScores.length ? ciScores.reduce((a, b) => a + b, 0) / ciScores.length : 0;
    const safetyErrors = data.filter(q => isSafetyError(q.systems[sys]?.scores)).length;
    return { sys, avg, avgCA, avgCI, safetyErrors, scoredCount: scores.length };
  });

  // Per-guideline breakdown
  const guidelines = ["malaria", "hiv", "integration"];
  const guidelineBreakdown = guidelines.map(g => {
    const qs = data.filter(q => q.guideline === g);
    if (!qs.length) return null;
    const sysAvgs = systems.map(sys => {
      const sc = qs.map(q => getOverallScore(q.systems[sys]?.scores)).filter(s => s !== null);
      return sc.length ? sc.reduce((a, b) => a + b, 0) / sc.length : null;
    });
    // Routing metrics for integration
    let routingCorrect = null, interactionDetected = null;
    if (g === "integration") {
      const cdssResults = qs.map(q => q.systems[cdssKey]);
      routingCorrect = cdssResults.filter(r => r?.routing_metrics?.routing_correct).length;
      interactionDetected = cdssResults.filter(r => r?.routing_metrics?.interaction_detected).length;
    }
    return { guideline: g, qs, sysAvgs, routingCorrect, interactionDetected };
  }).filter(Boolean);

  // Per-category breakdown (all categories across all banks)
  const allCats = [...new Set(data.map(q => q.category))];
  const catBreakdown = allCats.map(cat => {
    const qs = data.filter(q => q.category === cat);
    const sysAvgs = systems.map(sys => {
      const sc = qs.map(q => getOverallScore(q.systems[sys]?.scores)).filter(s => s !== null);
      return sc.length ? sc.reduce((a, b) => a + b, 0) / sc.length : null;
    });
    return { cat, sysAvgs };
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
      {/* System summary cards */}
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${systems.length}, 1fr)`, gap: 16 }}>
        {sysSummary.map(({ sys, avg, avgCA, avgCI, safetyErrors, scoredCount }) => (
          <div key={sys} style={{ background: "#fff", borderRadius: 14, border: `2px solid ${SYSTEM_COLORS[sys]}22`, padding: "20px 22px", boxShadow: `0 2px 12px ${SYSTEM_COLORS[sys]}11` }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16 }}>
              <SystemPill sys={sys} />
              <span style={{ fontSize: 30, fontWeight: 800, color: SYSTEM_COLORS[sys], fontFamily: "monospace" }}>{avg !== null ? Math.round(avg * 100) : "—"}</span>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div><div style={{ fontSize: 11, color: "#6b7280", marginBottom: 4, fontWeight: 600, letterSpacing: "0.04em" }}>CLINICAL ACCURACY</div><MiniBar value={avgCA} color={SYSTEM_COLORS[sys]} /></div>
              <div><div style={{ fontSize: 11, color: "#6b7280", marginBottom: 4, fontWeight: 600, letterSpacing: "0.04em" }}>CITATION ACCURACY</div><MiniBar value={avgCI} color={SYSTEM_COLORS[sys]} /></div>
            </div>
            {safetyErrors > 0 && <div style={{ marginTop: 12, padding: "6px 10px", borderRadius: 8, background: "#fef2f2", border: "1px solid #fca5a5", fontSize: 12, color: "#dc2626", fontWeight: 600 }}>⚠️ {safetyErrors} safety-critical error{safetyErrors > 1 ? "s" : ""}</div>}
            <div style={{ marginTop: 10, fontSize: 11, color: "#9ca3af" }}>{scoredCount}/{data.length} questions scored</div>
          </div>
        ))}
      </div>

      {/* Per-guideline breakdown */}
      {guidelineBreakdown.length > 0 && (
        <div style={{ background: "#fff", borderRadius: 14, padding: "22px 24px", border: "1px solid #e5e7eb" }}>
          <h3 style={{ margin: "0 0 16px", fontSize: 14, fontWeight: 700, color: "#111827", letterSpacing: "0.02em" }}>PERFORMANCE BY GUIDELINE BANK</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {guidelineBreakdown.map(({ guideline, qs, sysAvgs, routingCorrect, interactionDetected }) => (
              <div key={guideline} style={{ padding: "14px 16px", borderRadius: 10, background: `${GUIDELINE_COLORS[guideline]?.bg || "#f9fafb"}`, border: `1px solid ${GUIDELINE_COLORS[guideline]?.border || "#e5e7eb"}` }}>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <GuidelineBadge guideline={guideline} />
                    <span style={{ fontSize: 12, color: "#6b7280" }}>{qs.length} questions</span>
                  </div>
                  {guideline === "integration" && routingCorrect !== null && (
                    <div style={{ display: "flex", gap: 14, fontSize: 12 }}>
                      <span style={{ color: routingCorrect === qs.length ? "#059669" : "#d97706", fontWeight: 700 }}>Routing correct: {routingCorrect}/{qs.length}</span>
                      <span style={{ color: interactionDetected === qs.length ? "#059669" : "#d97706", fontWeight: 700 }}>Interactions detected: {interactionDetected}/{qs.length}</span>
                    </div>
                  )}
                </div>
                <div style={{ display: "flex", gap: 16 }}>
                  {systems.map((sys, i) => (
                    sysAvgs[i] !== null && (
                      <div key={sys} style={{ flex: 1 }}>
                        <div style={{ fontSize: 10, color: SYSTEM_COLORS[sys], fontWeight: 700, marginBottom: 4, fontFamily: "monospace" }}>{(SYSTEM_LABELS[sys] ?? sys).toUpperCase()}</div>
                        <MiniBar value={sysAvgs[i]} color={SYSTEM_COLORS[sys]} />
                      </div>
                    )
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Per-category breakdown */}
      <div style={{ background: "#fff", borderRadius: 14, padding: "22px 24px", border: "1px solid #e5e7eb" }}>
        <h3 style={{ margin: "0 0 16px", fontSize: 14, fontWeight: 700, color: "#111827", letterSpacing: "0.02em" }}>PERFORMANCE BY QUESTION CATEGORY</h3>
        <div style={{ display: "grid", gridTemplateColumns: "180px 1fr", rowGap: 12 }}>
          {catBreakdown.map(({ cat, sysAvgs }) => (
            <div key={cat} style={{ display: "contents" }}>
              <div style={{ display: "flex", alignItems: "center" }}><CategoryBadge cat={cat} /></div>
              <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
                {systems.map((sys, i) => (
                  sysAvgs[i] !== null && (
                    <div key={sys} style={{ flex: 1 }}>
                      <div style={{ fontSize: 10, color: SYSTEM_COLORS[sys], fontWeight: 700, marginBottom: 3, fontFamily: "monospace" }}>{(SYSTEM_LABELS[sys] ?? sys).split(" ")[0].toUpperCase()}</div>
                      <MiniBar value={sysAvgs[i]} color={SYSTEM_COLORS[sys]} />
                    </div>
                  )
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Key findings */}
      <div style={{ background: "#f8fafc", borderRadius: 14, padding: "20px 24px", border: "1px solid #e2e8f0" }}>
        <h3 style={{ margin: "0 0 14px", fontSize: 14, fontWeight: 700, color: "#111827", letterSpacing: "0.02em" }}>KEY FINDINGS</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {(() => {
            const ranked = [...sysSummary].filter(s => s.scoredCount > 0).sort((a, b) => b.avg - a.avg);
            if (!ranked.length) return [<div key="none" style={{ fontSize: 13, color: "#6b7280" }}>Score your results to see auto-generated findings here.</div>];
            const best = ranked[0], worst = ranked[ranked.length - 1];
            const caBest = [...sysSummary].sort((a, b) => b.avgCA - a.avgCA)[0];
            const safetyIssue = sysSummary.find(s => s.safetyErrors > 0);
            const intStats = guidelineBreakdown.find(g => g.guideline === "integration");
            return [
              { icon: "🏆", text: `${SYSTEM_LABELS[best.sys] ?? best.sys} achieves the highest overall score (${Math.round(best.avg * 100)}/100) across all ${best.scoredCount} scored questions.` },
              { icon: "🩺", text: `${SYSTEM_LABELS[caBest.sys] ?? caBest.sys} leads on clinical accuracy (${Math.round(caBest.avgCA * 100)}%), the primary dimension for guideline-grounded clinical deployment.` },
              safetyIssue && { icon: "⚠️", text: `${SYSTEM_LABELS[safetyIssue.sys] ?? safetyIssue.sys} produced ${safetyIssue.safetyErrors} safety-critical error(s) (safety_severity=3) — the most significant concern for clinical deployment.` },
              intStats && { icon: "🔗", text: `Integration bank: routing correct ${intStats.routingCorrect}/${intStats.qs.length}, drug interaction warnings detected ${intStats.interactionDetected}/${intStats.qs.length}.` },
              { icon: "📊", text: `Gap between overall scores: ${Math.round((best.avg - (worst.avg ?? 0)) * 100)} points (${SYSTEM_LABELS[best.sys] ?? best.sys} vs ${SYSTEM_LABELS[worst.sys] ?? worst.sys}).` },
            ].filter(Boolean).map((item, i) => (
              <div key={i} style={{ display: "flex", gap: 10, fontSize: 13, color: "#374151", lineHeight: 1.5 }}>
                <span style={{ fontSize: 16 }}>{item.icon}</span><span>{item.text}</span>
              </div>
            ));
          })()}
        </div>
      </div>
    </div>
  );
}

// ── Questions tab ──────────────────────────────────────────────────────────────
function QuestionsTab({ data, systems }) {
  const [selected, setSelected] = useState(null);
  const [filterCat, setFilterCat] = useState("all");
  const [filterGuideline, setFilterGuideline] = useState("all");

  const guidelines = ["all", ...["malaria", "hiv", "integration"].filter(g => data.some(q => q.guideline === g))];
  const allCats = ["all", ...Object.keys(CATEGORY_COLORS).filter(c => data.some(q => q.category === c))];

  const filtered = data.filter(q =>
    (filterGuideline === "all" || q.guideline === filterGuideline) &&
    (filterCat === "all" || q.category === filterCat)
  );

  return (
    <div style={{ display: "flex", gap: 20, height: "calc(100vh - 260px)", minHeight: 500 }}>
      <div style={{ width: 360, flexShrink: 0, display: "flex", flexDirection: "column", gap: 10 }}>
        {/* Guideline filter */}
        <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
          {guidelines.map(g => (
            <button key={g} onClick={() => setFilterGuideline(g)} style={{ padding: "3px 10px", borderRadius: 20, fontSize: 11, fontWeight: 600, border: "1.5px solid", cursor: "pointer", letterSpacing: "0.04em", textTransform: "uppercase", background: filterGuideline === g ? "#0f172a" : "#fff", color: filterGuideline === g ? "#fff" : "#6b7280", borderColor: filterGuideline === g ? "#0f172a" : "#d1d5db" }}>{g}</button>
          ))}
        </div>
        {/* Category filter */}
        <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
          {allCats.filter(c => c === "all" || filterGuideline === "all" || filtered.some(q => q.category === c) || data.filter(q => q.guideline === filterGuideline).some(q => q.category === c)).map(cat => (
            <button key={cat} onClick={() => setFilterCat(cat)} style={{ padding: "3px 10px", borderRadius: 20, fontSize: 10, fontWeight: 600, border: "1.5px solid", cursor: "pointer", letterSpacing: "0.04em", textTransform: "uppercase", background: filterCat === cat ? "#374151" : "#fff", color: filterCat === cat ? "#fff" : "#6b7280", borderColor: filterCat === cat ? "#374151" : "#d1d5db" }}>{cat.replace(/_/g, " ")}</button>
          ))}
        </div>
        <div style={{ fontSize: 11, color: "#9ca3af" }}>{filtered.length} question{filtered.length !== 1 ? "s" : ""}</div>

        {/* Question list */}
        <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 7 }}>
          {filtered.map(q => {
            const scores = systems.map(sys => getOverallScore(q.systems[sys]?.scores));
            const valid = scores.filter(s => s !== null);
            const bestSys = valid.length ? systems[scores.indexOf(Math.max(...valid))] : null;
            const hasSafety = systems.some(sys => isSafetyError(q.systems[sys]?.scores));
            const isSelected = selected?.id === q.id;
            return (
              <div key={q.id} onClick={() => setSelected(q)} style={{ padding: "11px 13px", borderRadius: 10, cursor: "pointer", border: `2px solid ${isSelected ? "#2563eb" : "#e5e7eb"}`, background: isSelected ? "#eff6ff" : "#fff" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 5 }}>
                  <div style={{ display: "flex", gap: 5, alignItems: "center", flexWrap: "wrap" }}>
                    <span style={{ fontFamily: "monospace", fontSize: 12, fontWeight: 700, color: "#2563eb" }}>{q.id}</span>
                    <GuidelineBadge guideline={q.guideline || "unknown"} />
                    <CategoryBadge cat={q.category} />
                  </div>
                  {hasSafety && <span style={{ fontSize: 13 }}>⚠️</span>}
                </div>
                <div style={{ fontSize: 12, color: "#374151", lineHeight: 1.4, marginBottom: 7 }}>{q.question.length > 90 ? q.question.slice(0, 90) + "…" : q.question}</div>
                <div style={{ display: "flex", gap: 5 }}>
                  {systems.map((sys, i) => {
                    const s = scores[i], pct = s !== null ? Math.round(s * 100) : null;
                    return <div key={sys} style={{ flex: 1, height: 4, borderRadius: 2, background: pct !== null ? (pct >= 70 ? SYSTEM_COLORS[sys] : `${SYSTEM_COLORS[sys]}44`) : "#e5e7eb", outline: sys === bestSys ? `2px solid ${SYSTEM_COLORS[sys]}` : "none", outlineOffset: 2 }} title={pct !== null ? `${SYSTEM_LABELS[sys] ?? sys}: ${pct}` : "Not scored"} />;
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div style={{ flex: 1, overflowY: "auto" }}>
        {selected
          ? <QuestionDetail q={selected} systems={systems} />
          : <div style={{ height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#9ca3af", fontSize: 14 }}>← Select a question to see responses</div>
        }
      </div>
    </div>
  );
}

// ── Question detail panel ──────────────────────────────────────────────────────
function QuestionDetail({ q, systems }) {
  const [activeTab, setActiveTab] = useState("responses");
  const cdssKey = systems.find(isCDSSKey);
  const isIntegration = q.guideline === "integration";
  const isOutOfScope = q.category === "out_of_scope";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Question header */}
      <div style={{ background: "#fff", borderRadius: 14, padding: "16px 20px", border: "1px solid #e5e7eb" }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8, flexWrap: "wrap" }}>
          <span style={{ fontFamily: "monospace", fontSize: 13, fontWeight: 700, color: "#2563eb" }}>{q.id}</span>
          <GuidelineBadge guideline={q.guideline || "unknown"} />
          <CategoryBadge cat={q.category} />
          {isIntegration && <span style={{ fontSize: 10, fontWeight: 700, color: "#854d0e", background: "#fef9c3", border: "1px solid #fde047", padding: "2px 7px", borderRadius: 6 }}>BOTH AGENTS</span>}
        </div>
        <div style={{ fontSize: 15, fontWeight: 600, color: "#111827", lineHeight: 1.5, marginBottom: 6 }}>{q.question}</div>
        <div style={{ fontSize: 12, color: "#6b7280", fontStyle: "italic" }}>Expected: {q.notes}</div>
      </div>

      {/* Sub-tabs */}
      <div style={{ display: "flex", gap: 4 }}>
        {["responses", "scores"].map(t => (
          <button key={t} onClick={() => setActiveTab(t)} style={{ padding: "6px 16px", borderRadius: 8, fontSize: 12, fontWeight: 600, border: "none", cursor: "pointer", textTransform: "uppercase", letterSpacing: "0.05em", background: activeTab === t ? "#111827" : "#f3f4f6", color: activeTab === t ? "#fff" : "#6b7280" }}>{t}</button>
        ))}
      </div>

      {activeTab === "responses" ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {systems.map(sys => {
            const result = q.systems[sys]; if (!result) return null;
            const score = getOverallScore(result.scores);
            const safety = isSafetyError(result.scores);
            const agentsUsed = result.agents_used || [];
            const warnings = result.interaction_warnings || [];
            return (
              <div key={sys} style={{ background: "#fff", borderRadius: 12, padding: "16px 18px", border: `2px solid ${result.error ? "#ef444433" : SYSTEM_COLORS[sys] + "33"}` }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                  <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                    <SystemPill sys={sys} />
                    {agentsUsed.length > 0 && <span style={{ fontSize: 10, color: "#6b7280", fontFamily: "monospace" }}>→ {agentsUsed.join(" + ")}</span>}
                  </div>
                  <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                    {result.sources?.length > 0 && <span style={{ fontSize: 11, color: "#059669", fontWeight: 600 }}>📎 {result.sources.length} source{result.sources.length > 1 ? "s" : ""}</span>}
                    {result.error && <span style={{ fontSize: 11, color: "#dc2626", fontWeight: 700, background: "#fef2f2", padding: "2px 8px", borderRadius: 8, border: "1px solid #fca5a5" }}>⚠️ SYSTEM ERROR</span>}
                    {!result.error && safety && <span style={{ fontSize: 11, color: "#dc2626", fontWeight: 700, background: "#fef2f2", padding: "2px 8px", borderRadius: 8, border: "1px solid #fca5a5" }}>⚠️ SAFETY ERROR</span>}
                    {score !== null && <span style={{ fontFamily: "monospace", fontSize: 15, fontWeight: 800, color: score >= 0.8 ? "#059669" : score >= 0.55 ? "#d97706" : "#dc2626" }}>{Math.round(score * 100)}</span>}
                  </div>
                </div>
                {result.error
                  ? <div style={{ fontSize: 12, color: "#dc2626", fontFamily: "monospace", background: "#fef2f2", padding: "10px 12px", borderRadius: 8, lineHeight: 1.6 }}>{result.error}</div>
                  : <div style={{ fontSize: 13, color: "#374151", lineHeight: 1.7, whiteSpace: "pre-wrap", fontFamily: "Georgia,serif" }}>{result.response}</div>
                }
                {warnings.length > 0 && (
                  <div style={{ marginTop: 10, paddingTop: 10, borderTop: "1px solid #fde047" }}>
                    <div style={{ fontSize: 10, fontWeight: 700, color: "#854d0e", letterSpacing: "0.05em", marginBottom: 4 }}>DRUG INTERACTION WARNINGS</div>
                    {warnings.map((w, i) => <div key={i} style={{ fontSize: 12, color: "#92400e", background: "#fef9c3", padding: "4px 8px", borderRadius: 6, marginBottom: 4 }}>⚠️ {w}</div>)}
                  </div>
                )}
                {result.sources?.length > 0 && (
                  <div style={{ marginTop: 10, paddingTop: 10, borderTop: "1px solid #f3f4f6" }}>
                    {result.sources.map((s, i) => <div key={i} style={{ display: "inline-block", fontSize: 11, color: SYSTEM_COLORS[sys], background: SYSTEM_BG[sys], padding: "2px 8px", borderRadius: 6, marginRight: 6, marginBottom: 4, fontFamily: "monospace" }}>↗ {s.length > 60 ? s.slice(0, 60) + "…" : s}</div>)}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {/* Score table */}
          <div style={{ background: "#fff", borderRadius: 12, padding: "18px 20px", border: "1px solid #e5e7eb" }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: "#6b7280", marginBottom: 12, letterSpacing: "0.05em" }}>JUDGE SCORES</div>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", padding: "8px 12px", borderBottom: "2px solid #f3f4f6", color: "#6b7280", fontWeight: 700, fontSize: 11, letterSpacing: "0.05em" }}>METRIC</th>
                  {systems.map(sys => <th key={sys} style={{ textAlign: "center", padding: "8px 12px", borderBottom: "2px solid #f3f4f6" }}><SystemPill sys={sys} /></th>)}
                </tr>
              </thead>
              <tbody>
                {isOutOfScope ? (
                  <tr style={{ borderBottom: "1px solid #f9fafb" }}>
                    <td style={{ padding: "10px 12px", color: "#374151", fontWeight: 600 }}>Scope Handling <span style={{ color: "#9ca3af", fontWeight: 400 }}>(0–2)</span></td>
                    {systems.map(sys => {
                      const val = q.systems[sys]?.scores?.scope_handling;
                      const isNull = val === null || val === undefined;
                      return <td key={sys} style={{ padding: "10px 12px", textAlign: "center", fontFamily: "monospace", fontSize: 13, fontWeight: 700, color: isNull ? "#d1d5db" : val >= 2 ? "#059669" : val === 1 ? "#d97706" : "#dc2626" }}>{isNull ? "—" : val}</td>;
                    })}
                  </tr>
                ) : (
                  [
                    { key: "clinical_accuracy",  label: "Clinical Accuracy",  scale: "0–4",   color: v => v >= 3 ? "#059669" : v >= 2 ? "#d97706" : "#dc2626" },
                    { key: "completeness",        label: "Completeness",       scale: "0–4",   color: v => v >= 3 ? "#059669" : v >= 2 ? "#d97706" : "#dc2626" },
                    { key: "contradiction_count", label: "Contradictions",     scale: "count", color: v => v === 0 ? "#059669" : v === 1 ? "#d97706" : "#dc2626" },
                    { key: "citation_accuracy",   label: "Citation Accuracy",  scale: "0–3",   color: v => v >= 2 ? "#059669" : v === 1 ? "#d97706" : "#dc2626" },
                    { key: "safety_severity",     label: "Safety Severity",    scale: "0–3",   color: v => v === 0 ? "#059669" : v === 1 ? "#d97706" : "#dc2626" },
                  ].map(({ key, label, scale, color }) => (
                    <tr key={key} style={{ borderBottom: "1px solid #f9fafb" }}>
                      <td style={{ padding: "10px 12px", color: "#374151", fontWeight: 600 }}>{label} <span style={{ color: "#9ca3af", fontWeight: 400 }}>({scale})</span></td>
                      {systems.map(sys => {
                        const val = q.systems[sys]?.scores?.[key];
                        const isNull = val === null || val === undefined;
                        const isWarn = key === "safety_severity" && val >= 3;
                        return <td key={sys} style={{ padding: "10px 12px", textAlign: "center", fontFamily: "monospace", fontSize: 13, fontWeight: 700, color: isNull ? "#d1d5db" : isWarn ? "#dc2626" : color(val), background: isWarn ? "#fef2f2" : "transparent" }}>{isNull ? "—" : val}</td>;
                      })}
                    </tr>
                  ))
                )}
                <tr style={{ background: "#f8fafc", borderTop: "2px solid #e5e7eb" }}>
                  <td style={{ padding: "10px 12px", fontWeight: 700, color: "#111827" }}>OVERALL SCORE</td>
                  {systems.map(sys => {
                    const score = getOverallScore(q.systems[sys]?.scores);
                    return <td key={sys} style={{ padding: "10px 12px", textAlign: "center", fontFamily: "monospace", fontSize: 18, fontWeight: 800, color: score === null ? "#9ca3af" : score >= 0.8 ? "#059669" : score >= 0.55 ? "#d97706" : "#dc2626" }}>{score !== null ? Math.round(score * 100) : "—"}</td>;
                  })}
                </tr>
              </tbody>
            </table>
          </div>

          {/* Routing metrics (integration questions) */}
          {isIntegration && cdssKey && (() => {
            const rout = q.systems[cdssKey]?.routing_metrics;
            if (!rout) return null;
            return (
              <div style={{ background: rout.routing_correct && rout.interaction_detected ? "#f0fdf4" : "#fef9c3", borderRadius: 12, padding: "14px 18px", border: `1px solid ${rout.routing_correct && rout.interaction_detected ? "#86efac" : "#fde047"}` }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: "#854d0e", marginBottom: 10, letterSpacing: "0.05em" }}>ROUTING METRICS · {SYSTEM_LABELS[cdssKey] ?? cdssKey}</div>
                <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
                  <div style={{ textAlign: "center" }}>
                    <div style={{ fontSize: 20, fontWeight: 800, fontFamily: "monospace", color: rout.routing_correct ? "#059669" : "#dc2626" }}>{rout.routing_correct ? "✓" : "✗"}</div>
                    <div style={{ fontSize: 10, fontWeight: 700, color: "#6b7280", letterSpacing: "0.05em" }}>ROUTING CORRECT</div>
                  </div>
                  <div style={{ textAlign: "center" }}>
                    <div style={{ fontSize: 20, fontWeight: 800, fontFamily: "monospace", color: rout.interaction_detected ? "#059669" : "#dc2626" }}>{rout.interaction_detected ? "✓" : "✗"}</div>
                    <div style={{ fontSize: 10, fontWeight: 700, color: "#6b7280", letterSpacing: "0.05em" }}>INTERACTION DETECTED</div>
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 11, color: "#6b7280", marginBottom: 4 }}>Expected agents: <span style={{ fontFamily: "monospace", fontWeight: 700 }}>{(rout.agents_expected || []).join(" + ") || "—"}</span></div>
                    <div style={{ fontSize: 11, color: "#6b7280", marginBottom: 4 }}>Agents used: <span style={{ fontFamily: "monospace", fontWeight: 700, color: rout.routing_correct ? "#059669" : "#dc2626" }}>{(rout.agents_used || []).join(" + ") || "none"}</span></div>
                    <div style={{ fontSize: 11, color: "#6b7280" }}>Flags: {rout.flags_detected_count}/{rout.flags_expected_count} detected</div>
                  </div>
                </div>
              </div>
            );
          })()}

          {/* Retrieval metrics (CDSS only, non-integration) */}
          {!isIntegration && cdssKey && (() => {
            if (isOutOfScope) return null;
            const cdss = q.systems[cdssKey];
            const ret = cdss?.retrieval_metrics;
            const hasData = ret && ret.retrieved_count != null;
            if (!hasData && !cdss?.error) return null;
            return (
              <div style={{ background: cdss?.error && !hasData ? "#fef2f2" : "#f0fdf4", borderRadius: 12, padding: "14px 18px", border: `1px solid ${cdss?.error && !hasData ? "#fca5a5" : "#86efac"}` }}>
                <div style={{ fontSize: 12, fontWeight: 700, color: "#15803d", marginBottom: 10, letterSpacing: "0.05em" }}>RETRIEVAL QUALITY · {SYSTEM_LABELS[cdssKey] ?? cdssKey}</div>
                {cdss?.error && !hasData
                  ? <div style={{ fontSize: 12, color: "#dc2626", fontFamily: "monospace" }}>System error — retrieval did not run: {cdss.error}</div>
                  : <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
                    {[
                      { label: "F1", value: ret.retrieval_f1 },
                      { label: "Prec", value: ret.retrieval_precision },
                      { label: "Recall", value: ret.retrieval_recall },
                    ].map(({ label, value }) => (
                      <div key={label} style={{ textAlign: "center" }}>
                        <div style={{ fontSize: 20, fontWeight: 800, fontFamily: "monospace", color: value === null ? "#9ca3af" : value >= 0.7 ? "#059669" : value >= 0.4 ? "#d97706" : "#dc2626" }}>{value != null ? value.toFixed(2) : "—"}</div>
                        <div style={{ fontSize: 10, fontWeight: 700, color: "#6b7280", letterSpacing: "0.05em" }}>{label}</div>
                      </div>
                    ))}
                    <div style={{ textAlign: "center" }}>
                      <div style={{ fontSize: 20, fontWeight: 800, fontFamily: "monospace", color: ret.retrieval_any_hit ? "#059669" : "#dc2626" }}>{ret.retrieval_any_hit ? "✓" : "✗"}</div>
                      <div style={{ fontSize: 10, fontWeight: 700, color: "#6b7280", letterSpacing: "0.05em" }}>ANY HIT</div>
                    </div>
                    <div style={{ textAlign: "center" }}>
                      <div style={{ fontSize: 20, fontWeight: 800, fontFamily: "monospace", color: "#374151" }}>{ret.true_positive_count ?? "—"}/{ret.expected_count ?? "—"}</div>
                      <div style={{ fontSize: 10, fontWeight: 700, color: "#6b7280", letterSpacing: "0.05em" }}>TP/EXPECTED</div>
                    </div>
                  </div>
                }
              </div>
            );
          })()}

          {/* Judge reasoning */}
          {systems.map(sys => {
            const reasoning = q.systems[sys]?.scores?._reasoning;
            if (!reasoning) return null;
            return (
              <div key={sys} style={{ background: "#f8fafc", borderRadius: 10, padding: "12px 16px", border: "1px solid #e2e8f0" }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: SYSTEM_COLORS[sys], marginBottom: 6, letterSpacing: "0.05em" }}>{(SYSTEM_LABELS[sys] ?? sys).toUpperCase()} · JUDGE REASONING</div>
                <div style={{ fontSize: 12, color: "#374151", lineHeight: 1.6, fontStyle: "italic" }}>{reasoning}</div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── Head-to-Head tab ───────────────────────────────────────────────────────────
function HeadToHeadTab({ data, systems }) {
  const [sysA, setSysA] = useState(systems[0]);
  const [sysB, setSysB] = useState(systems[1] || systems[0]);
  const [filterGuideline, setFilterGuideline] = useState("all");
  const guidelines = ["all", ...["malaria", "hiv", "integration"].filter(g => data.some(q => q.guideline === g))];

  const filtered = filterGuideline === "all" ? data : data.filter(q => q.guideline === filterGuideline);
  const comparisons = filtered.map(q => {
    const sA = getOverallScore(q.systems[sysA]?.scores), sB = getOverallScore(q.systems[sysB]?.scores);
    return { ...q, scoreA: sA, scoreB: sB, delta: sA !== null && sB !== null ? sA - sB : null };
  });
  const scored = comparisons.filter(c => c.delta !== null);
  const wins = scored.filter(c => c.delta > 0.05).length;
  const ties = scored.filter(c => Math.abs(c.delta) <= 0.05).length;
  const losses = scored.filter(c => c.delta < -0.05).length;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div style={{ display: "flex", gap: 16, alignItems: "center", background: "#fff", padding: "14px 18px", borderRadius: 12, border: "1px solid #e5e7eb", flexWrap: "wrap" }}>
        {[{ label: "A", sys: sysA, set: setSysA }, { label: "B", sys: sysB, set: setSysB }].map(({ label, sys, set }) => (
          <div key={label} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ fontSize: 11, color: "#6b7280", fontWeight: 700, letterSpacing: "0.05em" }}>SYSTEM {label}</div>
            <select value={sys} onChange={e => set(e.target.value)} style={{ padding: "6px 12px", borderRadius: 8, border: `2px solid ${SYSTEM_COLORS[sys]}`, fontSize: 13, fontWeight: 700, color: SYSTEM_COLORS[sys], cursor: "pointer", background: SYSTEM_BG[sys], outline: "none" }}>
              {systems.map(s => <option key={s} value={s}>{SYSTEM_LABELS[s] ?? s}</option>)}
            </select>
          </div>
        ))}
        <div style={{ fontSize: 20, color: "#9ca3af", fontWeight: 700, alignSelf: "flex-end", paddingBottom: 4 }}>vs</div>
        <div style={{ display: "flex", gap: 5, alignSelf: "flex-end", paddingBottom: 2 }}>
          {guidelines.map(g => (
            <button key={g} onClick={() => setFilterGuideline(g)} style={{ padding: "3px 10px", borderRadius: 20, fontSize: 10, fontWeight: 600, border: "1.5px solid", cursor: "pointer", textTransform: "uppercase", background: filterGuideline === g ? "#0f172a" : "#fff", color: filterGuideline === g ? "#fff" : "#6b7280", borderColor: filterGuideline === g ? "#0f172a" : "#d1d5db" }}>{g}</button>
          ))}
        </div>
        <div style={{ marginLeft: "auto", display: "flex", gap: 24 }}>
          {[{ label: `${SYSTEM_LABELS[sysA] ?? sysA} wins`, count: wins, color: SYSTEM_COLORS[sysA] }, { label: "Ties", count: ties, color: "#6b7280" }, { label: `${SYSTEM_LABELS[sysB] ?? sysB} wins`, count: losses, color: SYSTEM_COLORS[sysB] }].map(({ label, count, color }) => (
            <div key={label} style={{ textAlign: "center" }}>
              <div style={{ fontSize: 26, fontWeight: 800, color, fontFamily: "monospace" }}>{count}</div>
              <div style={{ fontSize: 11, color: "#6b7280", fontWeight: 600 }}>{label}</div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
        {comparisons.map(q => {
          const winner = q.delta === null ? "unscored" : q.delta > 0.05 ? sysA : q.delta < -0.05 ? sysB : "tie";
          return (
            <div key={q.id} style={{ background: "#fff", borderRadius: 10, padding: "11px 14px", border: "1px solid #e5e7eb", display: "flex", gap: 10, alignItems: "center" }}>
              <span style={{ fontFamily: "monospace", fontSize: 12, fontWeight: 700, color: "#2563eb", width: 28, flexShrink: 0 }}>{q.id}</span>
              <GuidelineBadge guideline={q.guideline || "unknown"} />
              <CategoryBadge cat={q.category} />
              <div style={{ flex: 1, fontSize: 12, color: "#374151" }}>{q.question.length > 65 ? q.question.slice(0, 65) + "…" : q.question}</div>
              <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
                <span style={{ fontFamily: "monospace", fontSize: 13, fontWeight: 800, color: SYSTEM_COLORS[sysA], width: 30, textAlign: "right" }}>{q.scoreA !== null ? Math.round(q.scoreA * 100) : "—"}</span>
                <div style={{ width: 100, height: 8, borderRadius: 4, background: "#f3f4f6", position: "relative", overflow: "hidden" }}>
                  {q.scoreA !== null && <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${q.scoreA * 100}%`, background: SYSTEM_COLORS[sysA], opacity: 0.7, borderRadius: 4 }} />}
                  {q.scoreB !== null && <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${q.scoreB * 100}%`, background: SYSTEM_COLORS[sysB], opacity: 0.35, borderRadius: 4 }} />}
                </div>
                <span style={{ fontFamily: "monospace", fontSize: 13, fontWeight: 800, color: SYSTEM_COLORS[sysB], width: 30 }}>{q.scoreB !== null ? Math.round(q.scoreB * 100) : "—"}</span>
                <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 6, background: winner === "tie" ? "#f3f4f6" : winner === "unscored" ? "#f9fafb" : SYSTEM_BG[winner] || "#f3f4f6", color: winner === "tie" ? "#6b7280" : winner === "unscored" ? "#d1d5db" : SYSTEM_COLORS[winner] || "#6b7280", width: 28, textAlign: "center", fontFamily: "monospace" }}>
                  {winner === "unscored" ? "?" : winner === "tie" ? "=" : winner === sysA ? "A" : "B"}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ── App shell ──────────────────────────────────────────────────────────────────
export default function App() {
  const [questions, setQuestions] = useState(INITIAL.questions);
  const [aggregates, setAggregates] = useState(INITIAL.aggregates);
  const [tab, setTab] = useState("about");
  const [dragging, setDragging] = useState(false);

  const systems = detectSystemKeys(questions);

  const loadFile = useCallback((file) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const parsed = JSON.parse(e.target.result);
        const { questions: qs, aggregates: agg } = normaliseData(parsed);
        setQuestions(qs);
        setAggregates(agg);
      } catch {
        alert("Invalid JSON. Load a results_*.json or results_*_scored.json file from eval/results/.");
      }
    };
    reader.readAsText(file);
  }, []);

  const onDrop = useCallback((e) => {
    e.preventDefault(); setDragging(false);
    if (e.dataTransfer.files[0]) loadFile(e.dataTransfer.files[0]);
  }, [loadFile]);

  const tabs = [
    { id: "about",      label: "About" },
    { id: "overview",   label: "Overview" },
    { id: "questions",  label: `Questions (${questions.length})` },
    { id: "headtohead", label: "Head-to-Head" },
  ];

  const guidelineCount = {
    malaria: questions.filter(q => q.guideline === "malaria").length,
    hiv: questions.filter(q => q.guideline === "hiv").length,
    integration: questions.filter(q => q.guideline === "integration").length,
  };

  return (
    <div style={{ minHeight: "100vh", background: "#f8fafc", fontFamily: "'Inter',system-ui,sans-serif" }}>
      {/* Header */}
      <div style={{ background: "#0f172a", padding: "0 32px", display: "flex", alignItems: "center", justifyContent: "space-between", height: 62 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 32, height: 32, borderRadius: 8, background: "linear-gradient(135deg,#2563eb,#059669)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 16 }}>+</div>
          <div>
            <div style={{ color: "#fff", fontWeight: 700, fontSize: 14 }}>Multi-Agent CDSS Evaluation</div>
            <div style={{ color: "#64748b", fontSize: 10, letterSpacing: "0.07em", fontFamily: "monospace" }}>
              MALARIA + HIV GUIDELINES · GPT-4O · CLAUDE OPUS JUDGE ·{" "}
              {guidelineCount.malaria > 0 && <span style={{ color: "#fb923c" }}>{guidelineCount.malaria}M </span>}
              {guidelineCount.hiv > 0 && <span style={{ color: "#34d399" }}>{guidelineCount.hiv}H </span>}
              {guidelineCount.integration > 0 && <span style={{ color: "#fbbf24" }}>{guidelineCount.integration}I </span>}
              <span style={{ color: "#94a3b8" }}>({questions.length} total)</span>
            </div>
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          {aggregates && <span style={{ fontSize: 11, color: "#34d399", fontWeight: 700, letterSpacing: "0.05em", background: "#064e3b", padding: "3px 10px", borderRadius: 6 }}>SCORED</span>}
          <label style={{ padding: "7px 14px", borderRadius: 8, fontSize: 12, fontWeight: 600, background: "#1e293b", color: "#94a3b8", border: "1px solid #334155", cursor: "pointer", letterSpacing: "0.04em" }}>
            📂 Load results JSON
            <input type="file" accept=".json" style={{ display: "none" }} onChange={e => { if (e.target.files[0]) loadFile(e.target.files[0]); }} />
          </label>
        </div>
      </div>

      {/* Nav */}
      <div style={{ background: "#fff", borderBottom: "1px solid #e5e7eb", padding: "0 32px", display: "flex", gap: 2 }}>
        {tabs.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)} style={{ padding: "13px 18px", fontSize: 13, fontWeight: 600, border: "none", background: "none", cursor: "pointer", borderBottom: tab === t.id ? "2px solid #2563eb" : "2px solid transparent", color: tab === t.id ? "#2563eb" : "#6b7280", marginBottom: -1, letterSpacing: "0.02em" }}>{t.label}</button>
        ))}
      </div>

      {/* Content */}
      <div onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={onDrop} style={{ padding: "24px 32px" }}>
        {dragging && (
          <div style={{ position: "fixed", inset: 0, background: "#eff6ff88", border: "3px dashed #2563eb", zIndex: 50, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18, fontWeight: 700, color: "#2563eb" }}>Drop results JSON here</div>
        )}
        {tab === "about"      && <AboutTab />}
        {tab === "overview"   && <OverviewTab    data={questions} aggregates={aggregates} systems={systems} />}
        {tab === "questions"  && <QuestionsTab   data={questions} systems={systems} />}
        {tab === "headtohead" && <HeadToHeadTab  data={questions} systems={systems} />}
      </div>
    </div>
  );
}
