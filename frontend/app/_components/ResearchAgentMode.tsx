"use client";

import { useState, useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import ErrorCard from "./ErrorCard";
import CountUp from "./CountUp";
import { darkMarkdown } from "./MemoDisplay";
import { parseErrorDetail, type AppError } from "./errorDetail";

// ── Pipeline steps ────────────────────────────────────────────────────────────

const AGENT_STEPS: Array<{ key: string; label: string }> = [
  { key: "planner",                label: "Research Planner" },
  { key: "discover_companies",     label: "Company Discovery" },
  { key: "gather_stock_data",      label: "Financial Data" },
  { key: "gather_news",            label: "Recent News" },
  { key: "evaluate_evidence",      label: "Evidence Evaluation" },
  { key: "analyze_contradictions", label: "Contradiction Analysis" },
  { key: "identify_research_gaps", label: "Research Gaps" },
  { key: "confidence_check",       label: "Confidence Check" },
  { key: "synthesize",             label: "Final Synthesis" },
];

const STEP_LABEL: Record<string, string> = Object.fromEntries(
  AGENT_STEPS.map((s) => [s.key, s.label])
);

const EXAMPLE_QUESTIONS = [
  "Who benefits most from AI data center spending?",
  "Which companies benefit from rising power demand?",
  "What are the biggest risks to the AI infrastructure trade?",
  "Which semiconductor companies have the strongest AI exposure?",
];

// ── Types ─────────────────────────────────────────────────────────────────────

interface CriticReview {
  confidence_score: number;
  confidence_label: string;
  is_sufficient: boolean;
  reason: string;
  missing_evidence: string[];
  recommended_next_tasks: Array<{ task_type: string; reason: string }>;
}

interface AgentResult {
  question: string;
  generated_at: string;
  report: string;
  research_trace: {
    plan: {
      question_type: string;
      research_goal: string;
      initial_hypotheses: string[];
      required_tasks: Array<{ task_type: string; reason: string }>;
      success_criteria: string[];
    };
    executed_tasks: string[];
    hypotheses: Array<{ id: number; statement: string }>;
    companies: Array<{ ticker: string; company_name: string; hypothesis_id: number; rationale: string }>;
    evaluations: Array<{ hypothesis_id: number; strength_score: number; confidence: string }>;
    contradictions: Array<{ hypothesis_id: number; counterarguments: string[] }>;
    research_gaps: Array<{ gap: string; impact: string }>;
    confidence_history: number[];
    critic_reviews: CriticReview[];
    iterations_run: number;
    final_confidence: CriticReview;
  };
}

type StreamEvent =
  | { type: "stage_start"; task: string; label: string }
  | { type: "stage_complete"; task: string; label: string; result: { companies?: string[] } }
  | { type: "confidence"; iteration: number; score: number; label: string; is_sufficient: boolean; reason: string }
  | { type: "complete"; question: string; generated_at: string; report: string; research_trace: AgentResult["research_trace"] }
  | { type: "error"; message: string; kind?: "quota" | "config" | "generic"; retryable?: boolean };

interface TimelineEntry {
  key: string;
  label: string;
  startedAt: number;
  completedAt: number | null;
  status: "running" | "done";
  detail?: string;
}

interface LiveState {
  timeline: TimelineEntry[];
  activeStep: string | null;
  companies: string[];
  confidenceScore: number | null;
  confidenceLabel: string | null;
  iteration: number;
  confidenceHistory: Array<{ iteration: number; score: number; label: string }>;
}

const INITIAL_LIVE: LiveState = {
  timeline: [],
  activeStep: null,
  companies: [],
  confidenceScore: null,
  confidenceLabel: null,
  iteration: 0,
  confidenceHistory: [],
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function fmtTime(ms: number): string {
  return new Date(ms).toLocaleTimeString("en-US", { hour12: false });
}

function confidenceTone(label: string) {
  switch (label?.toLowerCase()) {
    case "high":   return { text: "text-emerald-300", bg: "bg-emerald-500/12", ring: "ring-emerald-500/30", bar: "bg-emerald-400", dot: "bg-emerald-400", glow: "shadow-emerald-500/20" };
    case "medium": return { text: "text-amber-300",   bg: "bg-amber-500/12",   ring: "ring-amber-500/30",   bar: "bg-amber-400",   dot: "bg-amber-400",   glow: "shadow-amber-500/20" };
    default:       return { text: "text-rose-300",    bg: "bg-rose-500/12",    ring: "ring-rose-500/30",    bar: "bg-rose-400",    dot: "bg-rose-400",    glow: "shadow-rose-500/20" };
  }
}

// ── Confidence gauge (with count-up) ──────────────────────────────────────────

function ConfidenceGauge({
  score,
  label,
  history,
}: {
  score: number;
  label: string;
  history: Array<{ iteration: number; score: number; label: string }>;
}) {
  const tone = confidenceTone(label);
  const cap = label ? label.charAt(0).toUpperCase() + label.slice(1) : "—";

  return (
    <div className={`rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] p-5 shadow-lg ${tone.glow}`}>
      <p className="text-xs font-semibold uppercase tracking-widest text-slate-500">
        Confidence Assessment
      </p>

      <div className="mt-3 flex items-end gap-3">
        <div className="flex items-baseline gap-1">
          <CountUp value={score} className="mm-mono text-4xl font-bold text-slate-50" />
          <span className="text-sm font-medium text-slate-600">/ 100</span>
        </div>
        <span className={`mb-1 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${tone.bg} ${tone.text} ${tone.ring}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} />
          {cap}
        </span>
      </div>

      <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-[var(--bg-3)]">
        <div className={`h-2 rounded-full transition-all duration-700 ${tone.bar}`} style={{ width: `${score}%` }} />
      </div>

      {history.length > 1 && (
        <div className="mt-4 border-t border-[var(--line-soft)] pt-3">
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
            Confidence loop
          </p>
          <div className="space-y-2">
            {history.map((h) => {
              const t = confidenceTone(h.label);
              return (
                <div key={h.iteration} className="flex items-center gap-2.5">
                  <span className="w-12 shrink-0 text-xs text-slate-500">Iter {h.iteration}</span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--bg-3)]">
                    <div className={`h-1.5 rounded-full ${t.bar}`} style={{ width: `${h.score}%` }} />
                  </div>
                  <span className="mm-mono w-10 shrink-0 text-right text-xs font-semibold text-slate-400">
                    {h.score}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Agent Activity Panel / live timeline ──────────────────────────────────────

function AgentActivityPanel({ live, running }: { live: LiveState; running: boolean }) {
  const lastByKey = new Map<string, TimelineEntry>();
  for (const e of live.timeline) lastByKey.set(e.key, e);

  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] shadow-lg shadow-black/20">
      <div className="flex items-center justify-between border-b border-[var(--line)] px-5 py-3.5">
        <div className="flex items-center gap-2">
          <span className="relative inline-flex h-2 w-2 text-indigo-400">
            {running && <span className="mm-pulse-ring" />}
            <span className={`relative inline-flex h-2 w-2 rounded-full ${running ? "bg-indigo-400" : "bg-slate-600"}`} />
          </span>
          <p className="text-sm font-semibold text-slate-100">Agent Activity</p>
        </div>
        {running && <span className="text-xs font-medium text-indigo-300">Working…</span>}
      </div>

      <ol className="relative px-5 py-4">
        <span className="absolute left-[1.65rem] top-5 bottom-5 w-px bg-[var(--line)]" aria-hidden />

        {AGENT_STEPS.map((step) => {
          const entry = lastByKey.get(step.key);
          const isActive = live.activeStep === step.key;
          const isDone = entry?.status === "done";
          const status: "pending" | "running" | "done" = isDone ? "done" : isActive ? "running" : "pending";

          return (
            <li key={step.key} className="relative flex gap-3 pb-4 last:pb-0">
              <span className="relative z-10 mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center">
                {status === "done" ? (
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-500 text-[#07090f] shadow-md shadow-emerald-500/30">
                    <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth={3}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                    </svg>
                  </span>
                ) : status === "running" ? (
                  <span className="relative inline-flex h-5 w-5 items-center justify-center text-indigo-400">
                    <span className="mm-pulse-ring" />
                    <span className="h-3 w-3 animate-spin rounded-full border-2 border-indigo-500/30 border-t-indigo-400" />
                  </span>
                ) : (
                  <span className="h-2.5 w-2.5 rounded-full border-2 border-slate-700 bg-[var(--bg-2)]" />
                )}
              </span>

              <div className={`min-w-0 flex-1 ${status === "running" ? "mm-rise" : ""}`}>
                <div className="flex items-center justify-between gap-2">
                  <p className={`text-sm font-medium ${
                    status === "done" ? "text-slate-300" :
                    status === "running" ? "text-slate-50" :
                    "text-slate-600"
                  }`}>
                    {step.label}
                  </p>
                  <span className="mm-mono shrink-0 text-[11px] text-slate-600">
                    {status === "done" && entry?.completedAt
                      ? fmtTime(entry.completedAt)
                      : status === "running"
                      ? "running…"
                      : ""}
                  </span>
                </div>

                <p className={`mt-0.5 text-xs ${
                  status === "done" ? "text-emerald-400" :
                  status === "running" ? "text-indigo-300" :
                  "text-slate-600"
                }`}>
                  {status === "done" ? "Complete" : status === "running" ? "Running…" : "Pending"}
                </p>

                {step.key === "discover_companies" && live.companies.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {live.companies.map((t) => (
                      <span key={t} className="mm-mono mm-rise inline-flex items-center rounded-md bg-cyan-500/12 px-2 py-0.5 text-xs font-semibold text-cyan-300">
                        {t}
                      </span>
                    ))}
                  </div>
                )}

                {step.key === "confidence_check" && live.confidenceScore !== null && (status === "done" || status === "running") && (
                  <div className="mt-1.5">
                    <span className={`mm-mono inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-semibold ${confidenceTone(live.confidenceLabel ?? "").bg} ${confidenceTone(live.confidenceLabel ?? "").text}`}>
                      {live.confidenceScore}/100
                      {live.iteration > 1 && <span className="opacity-70">· iter {live.iteration}</span>}
                    </span>
                  </div>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

// ── Reasoning trace (collapsible, open by default) ────────────────────────────

function ReasoningTrace({ trace }: { trace: AgentResult["research_trace"] }) {
  const [open, setOpen] = useState(true);

  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] shadow-lg shadow-black/20">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-5 py-3.5 text-left transition-colors hover:bg-white/[0.02]"
      >
        <div className="flex items-center gap-2">
          <svg viewBox="0 0 24 24" className="h-4 w-4 text-indigo-400" fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M9 3v2m6-2v2M9 19v2m6-2v2M3 9h2m-2 6h2m14-6h2m-2 6h2M7 7h10v10H7z" />
          </svg>
          <p className="text-sm font-semibold text-slate-100">Agent Reasoning Trace</p>
        </div>
        <span className="text-slate-500">{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="space-y-5 border-t border-[var(--line)] px-5 py-5 text-sm">
          <section>
            <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
              Research Plan
            </p>
            <p className="text-xs text-slate-500">
              Type:{" "}
              <span className="font-medium text-slate-300">{trace.plan?.question_type ?? "—"}</span>
            </p>
            {trace.plan?.research_goal && (
              <p className="mt-1 text-xs leading-relaxed text-slate-400">{trace.plan.research_goal}</p>
            )}
            <div className="mt-2 flex flex-wrap gap-1.5">
              {(trace.plan?.required_tasks ?? []).map((t, i) => (
                <span key={i} className="rounded-md bg-[var(--bg-3)] px-2 py-0.5 text-xs text-slate-400">
                  {STEP_LABEL[t.task_type] ?? t.task_type}
                </span>
              ))}
            </div>
          </section>

          {(trace.hypotheses ?? []).length > 0 && (
            <section>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
                Hypotheses Investigated
              </p>
              <div className="space-y-1.5">
                {trace.hypotheses.map((h) => (
                  <div key={h.id} className="flex gap-2 rounded-lg bg-[var(--bg-1)] px-3 py-2">
                    <span className="mm-mono shrink-0 text-xs font-semibold text-indigo-400">H{h.id}</span>
                    <span className="text-xs leading-relaxed text-slate-300">{h.statement}</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {(trace.companies ?? []).length > 0 && (
            <section>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
                Companies Discovered
              </p>
              <div className="flex flex-wrap gap-1.5">
                {trace.companies.map((c) => (
                  <span key={c.ticker} className="mm-mono rounded-md bg-[var(--bg-3)] px-2.5 py-1 text-xs font-semibold text-slate-200">
                    {c.ticker}
                  </span>
                ))}
              </div>
            </section>
          )}

          {(trace.evaluations ?? []).length > 0 && (
            <section>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
                Evidence Evaluation
              </p>
              <div className="space-y-1.5">
                {trace.evaluations.map((e) => (
                  <div key={e.hypothesis_id} className="flex items-center gap-3">
                    <span className="mm-mono w-7 shrink-0 text-xs text-slate-500">H{e.hypothesis_id}</span>
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--bg-3)]">
                      <div className="h-1.5 rounded-full bg-indigo-400" style={{ width: `${(e.strength_score / 10) * 100}%` }} />
                    </div>
                    <span className="mm-mono w-24 shrink-0 text-right text-xs font-medium text-slate-400">
                      {e.strength_score}/10 · {e.confidence}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {(trace.contradictions ?? []).length > 0 && (
            <section>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
                Contradicting Evidence
              </p>
              <div className="space-y-2">
                {trace.contradictions.map((c) => (
                  <div key={c.hypothesis_id}>
                    <p className="mm-mono text-xs font-semibold text-slate-400">H{c.hypothesis_id}</p>
                    <ul className="mt-0.5 space-y-0.5">
                      {(c.counterarguments ?? []).slice(0, 3).map((a, i) => (
                        <li key={i} className="flex gap-1.5 text-xs leading-relaxed text-slate-400">
                          <span className="mt-1 h-1 w-1 shrink-0 rounded-full bg-rose-400" />
                          {a}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </section>
          )}

          {(trace.research_gaps ?? []).length > 0 && (
            <section>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
                Research Gaps
              </p>
              <div className="space-y-1.5">
                {trace.research_gaps.map((g, i) => (
                  <div key={i} className="flex gap-2">
                    <span className={`shrink-0 rounded px-1.5 py-0.5 text-xs font-medium ${
                      g.impact === "High"   ? "bg-rose-500/15 text-rose-300" :
                      g.impact === "Medium" ? "bg-amber-500/15 text-amber-300" :
                                             "bg-[var(--bg-3)] text-slate-400"
                    }`}>{g.impact}</span>
                    <span className="text-xs leading-relaxed text-slate-400">{g.gap}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

function EmptyState({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] p-8 text-center shadow-xl shadow-black/20 sm:p-10">
      <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-cyan-400 shadow-lg shadow-indigo-500/30">
        <svg viewBox="0 0 24 24" className="h-6 w-6 text-[#07090f]" fill="none" stroke="currentColor" strokeWidth={1.8}>
          <circle cx="11" cy="11" r="7" />
          <path strokeLinecap="round" d="M21 21l-4.3-4.3" />
        </svg>
      </div>
      <h2 className="text-lg font-semibold tracking-tight text-slate-50">
        Autonomous Investment Research
      </h2>
      <p className="mx-auto mt-1.5 max-w-md text-sm leading-relaxed text-slate-400">
        Ask an open-ended question. The agent plans its own approach, discovers companies,
        gathers live market data, and evaluates its own confidence before writing the report.
      </p>

      <div className="mx-auto mt-6 grid max-w-xl grid-cols-1 gap-2.5 sm:grid-cols-2">
        {EXAMPLE_QUESTIONS.map((q) => (
          <button
            key={q}
            onClick={() => onPick(q)}
            className="mm-lift group rounded-xl border border-[var(--line)] bg-[var(--bg-1)] p-3.5 text-left hover:border-indigo-500/40"
          >
            <span className="flex items-start gap-2">
              <svg viewBox="0 0 24 24" className="mt-0.5 h-4 w-4 shrink-0 text-slate-600 transition-colors group-hover:text-indigo-400" fill="none" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
              </svg>
              <span className="text-xs leading-relaxed text-slate-400 group-hover:text-slate-200">{q}</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

// ── Command bar ───────────────────────────────────────────────────────────────

function CommandBar({
  question,
  setQuestion,
  onSubmit,
  loading,
}: {
  question: string;
  setQuestion: (v: string) => void;
  onSubmit: () => void;
  loading: boolean;
}) {
  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] p-4 shadow-xl shadow-black/20 sm:p-5">
      <div className="mm-glow flex items-center gap-3 rounded-xl border border-[var(--line)] bg-[var(--bg-1)] px-4 py-2 transition">
        {/* prompt icon */}
        <span className="text-indigo-400">
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M5 8l4 4-4 4M13 16h6" />
          </svg>
        </span>
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && onSubmit()}
          placeholder="Ask the research agent anything about the market…"
          disabled={loading}
          maxLength={1000}
          aria-label="Research question"
          className="flex-1 bg-transparent py-2 text-sm text-slate-100 placeholder-slate-600 outline-none disabled:opacity-50"
        />
        <button
          onClick={onSubmit}
          disabled={loading || !question.trim()}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-400 px-4 py-2 text-sm font-semibold text-[#07090f] shadow-lg shadow-indigo-500/25 transition-all hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {loading ? (
            <>
              <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#07090f]/40 border-t-[#07090f]" />
              Running
            </>
          ) : (
            <>
              Run
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2.2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            </>
          )}
        </button>
      </div>
      <div className="mt-2.5 flex items-center justify-between px-1">
        <span className="text-xs text-slate-600">8 reasoning stages · live execution</span>
        {question.length > 0 && (
          <span className="mm-mono text-xs text-slate-600">{question.length}/1000</span>
        )}
      </div>
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

interface ExternalAgentResult {
  question: string;
  generated_at: string;
  report: string;
  research_trace: Record<string, unknown>;
}

interface ResearchAgentModeProps {
  externalResult?: ExternalAgentResult | null;
  onExternalReset?: () => void;
}

export default function ResearchAgentMode({ externalResult, onExternalReset }: ResearchAgentModeProps = {}) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [live, setLive] = useState<LiveState>(INITIAL_LIVE);
  const [result, setResult] = useState<AgentResult | null>(null);
  const [error, setError] = useState<AppError | null>(null);
  const esRef = useRef<EventSource | null>(null);
  const completedRef = useRef(false);

  useEffect(() => {
    if (externalResult) {
      closeStream();
      setResult(externalResult as AgentResult);
      setQuestion(externalResult.question);
      setError(null);
      setLive(INITIAL_LIVE);
      setLoading(false);
      completedRef.current = true;
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalResult]);

  function closeStream() {
    if (esRef.current) {
      esRef.current.close();
      esRef.current = null;
    }
  }

  useEffect(() => () => closeStream(), []);

  // Apply one streamed event to local state. (SSE contract preserved exactly.)
  function applyEvent(ev: StreamEvent) {
    switch (ev.type) {
      case "stage_start":
        setLive((s) => {
          const label = STEP_LABEL[ev.task] ?? ev.label;
          const timeline = [
            ...s.timeline,
            { key: ev.task, label, startedAt: Date.now(), completedAt: null, status: "running" as const },
          ];
          return { ...s, activeStep: ev.task, timeline };
        });
        break;

      case "stage_complete":
        setLive((s) => {
          const timeline = [...s.timeline];
          for (let i = timeline.length - 1; i >= 0; i--) {
            if (timeline[i].key === ev.task && timeline[i].status === "running") {
              timeline[i] = { ...timeline[i], status: "done", completedAt: Date.now() };
              break;
            }
          }
          const companies = ev.result?.companies ?? s.companies;
          return { ...s, timeline, companies, activeStep: null };
        });
        break;

      case "confidence":
        setLive((s) => {
          const timeline = [...s.timeline];
          for (let i = timeline.length - 1; i >= 0; i--) {
            if (timeline[i].key === "confidence_check" && timeline[i].status === "running") {
              timeline[i] = {
                ...timeline[i],
                status: "done",
                completedAt: Date.now(),
                detail: `${ev.score}/100`,
              };
              break;
            }
          }
          return {
            ...s,
            timeline,
            activeStep: null,
            confidenceScore: ev.score,
            confidenceLabel: ev.label,
            iteration: ev.iteration,
            confidenceHistory: [
              ...s.confidenceHistory,
              { iteration: ev.iteration, score: ev.score, label: ev.label },
            ],
          };
        });
        break;

      case "complete":
        completedRef.current = true;
        setResult({
          question: ev.question,
          generated_at: ev.generated_at,
          report: ev.report,
          research_trace: ev.research_trace,
        });
        setLoading(false);
        closeStream();
        break;

      case "error":
        completedRef.current = true;
        // SSE error events carry { message, kind, retryable } at the top level.
        setError(parseErrorDetail(ev, ev.message));
        setLoading(false);
        closeStream();
        break;
    }
  }

  async function runBlocking(q: string) {
    try {
      const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
      const res = await fetch(`${apiUrl}/api/research-agent`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(parseErrorDetail(data.detail, `Request failed (${res.status})`));
        return;
      }
      setResult(data as AgentResult);
    } catch {
      setError({
        message: "Could not reach the backend. Make sure the FastAPI server is running on port 8000.",
        kind: "generic",
        retryable: true,
      });
    } finally {
      setLoading(false);
    }
  }

  const startRun = (raw: string) => {
    const q = raw.trim();
    if (!q || loading) return;

    setLoading(true);
    setError(null);
    setResult(null);
    setLive(INITIAL_LIVE);
    completedRef.current = false;
    closeStream();

    const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
    const url = `${apiUrl}/api/research-agent/stream?question=${encodeURIComponent(q)}`;

    if (typeof window === "undefined" || typeof window.EventSource === "undefined") {
      runBlocking(q);
      return;
    }

    const es = new EventSource(url);
    esRef.current = es;

    es.onmessage = (e) => {
      try {
        applyEvent(JSON.parse(e.data) as StreamEvent);
      } catch {
        // ignore malformed frames
      }
    };

    es.onerror = () => {
      closeStream();
      if (!completedRef.current) {
        runBlocking(q);
      }
    };
  };

  const handleSubmit = () => startRun(question);

  const handlePickExample = (q: string) => {
    setQuestion(q);
    startRun(q);
  };

  const handleReset = () => {
    closeStream();
    setResult(null);
    setError(null);
    setQuestion("");
    setLive(INITIAL_LIVE);
    completedRef.current = false;
    onExternalReset?.();
  };

  const finalConfidence = result?.research_trace?.final_confidence;
  const date = result
    ? new Date(result.generated_at).toLocaleString("en-US", {
        month: "short", day: "numeric", year: "numeric",
        hour: "2-digit", minute: "2-digit",
      })
    : null;

  const showWorkspace = loading || !!result;

  return (
    <div className="space-y-5">
      {/* Composer (hidden once a result exists) */}
      {!result && (
        <CommandBar
          question={question}
          setQuestion={setQuestion}
          onSubmit={handleSubmit}
          loading={loading}
        />
      )}

      {/* Empty state */}
      {!showWorkspace && !error && <EmptyState onPick={handlePickExample} />}

      {/* Error */}
      {error && !loading && (
        <ErrorCard
          message={error.message}
          kind={error.kind}
          retryable={error.retryable}
          onRetry={() => startRun(question)}
        />
      )}

      {/* Workspace */}
      {showWorkspace && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)] lg:items-start">
          {/* LEFT: live activity + confidence (sticky) */}
          <div className="space-y-5 lg:sticky lg:top-20">
            <AgentActivityPanel live={live} running={loading} />
            {live.confidenceScore !== null && (
              <ConfidenceGauge
                score={live.confidenceScore}
                label={live.confidenceLabel ?? "low"}
                history={live.confidenceHistory}
              />
            )}
          </div>

          {/* RIGHT: report (or thinking placeholder) */}
          <div className="space-y-5">
            {result ? (
              <>
                <div className="overflow-hidden rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] shadow-xl shadow-black/20">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] bg-gradient-to-r from-[var(--bg-3)] to-[var(--bg-2)] px-6 py-4">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-400 px-3 py-1.5 text-xs font-semibold text-[#07090f]">
                        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2}>
                          <circle cx="12" cy="12" r="3.2" />
                          <path strokeLinecap="round" d="M12 3v2m0 14v2m9-9h-2M5 12H3" />
                        </svg>
                        Research Agent
                      </span>
                      {finalConfidence && (
                        <span className={`mm-mono inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold ${confidenceTone(finalConfidence.confidence_label).bg} ${confidenceTone(finalConfidence.confidence_label).text}`}>
                          {finalConfidence.confidence_score}/100 ·{" "}
                          {finalConfidence.confidence_label.charAt(0).toUpperCase() + finalConfidence.confidence_label.slice(1)}
                        </span>
                      )}
                      {result.research_trace?.iterations_run != null && (
                        <span className="text-xs text-slate-500">
                          {result.research_trace.iterations_run} iteration
                          {result.research_trace.iterations_run !== 1 ? "s" : ""}
                        </span>
                      )}
                      <span className="text-xs text-slate-600">· {date}</span>
                    </div>
                    <button
                      onClick={handleReset}
                      className="rounded-lg border border-[var(--line)] bg-[var(--bg-3)] px-3.5 py-1.5 text-xs font-medium text-slate-300 transition-colors hover:bg-[var(--bg-1)] hover:text-slate-100"
                    >
                      New question
                    </button>
                  </div>

                  <div className="mm-reveal px-6 py-6 sm:px-8">
                    <ReactMarkdown remarkPlugins={[remarkGfm]} components={darkMarkdown}>
                      {result.report}
                    </ReactMarkdown>
                  </div>

                  <div className="border-t border-[var(--line)] bg-[var(--bg-1)] px-6 py-3">
                    <span className="text-xs text-slate-600">
                      Generated by MarketMind AI Research Agent · For informational purposes only
                    </span>
                  </div>
                </div>

                <ReasoningTrace trace={result.research_trace} />
              </>
            ) : (
              <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] p-6 shadow-xl shadow-black/20 sm:p-8">
                <div className="flex items-center gap-2">
                  <span className="relative inline-flex h-2 w-2 text-indigo-400">
                    <span className="mm-pulse-ring" />
                    <span className="relative inline-flex h-2 w-2 rounded-full bg-indigo-400" />
                  </span>
                  <p className="text-sm font-medium text-slate-200">
                    The agent is researching your question…
                  </p>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  The report appears here once the agent finishes its reasoning stages.
                </p>
                <div className="mt-6 space-y-3">
                  {[100, 92, 96, 85, 90, 70].map((w, i) => (
                    <div key={i} className="mm-shimmer h-3 rounded-md" style={{ width: `${w}%` }} />
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
