"use client";

import { useState, useEffect } from "react";
import Header from "./Header";
import TickerInput from "./TickerInput";
import MemoDisplay from "./MemoDisplay";
import ErrorCard from "./ErrorCard";
import ResearchAgentMode from "./ResearchAgentMode";
import HistoryPanel, { type MemoResult as HistoryMemoResult, type AgentResult as HistoryAgentResult } from "./HistoryPanel";
import { parseErrorDetail, type AppError } from "./errorDetail";

type Mode = "memo" | "agent";

interface MemoResult {
  ticker: string;
  generated_at: string;
  memo: string;
}

// ── Animated background ───────────────────────────────────────────────────────

function AnimatedBackground() {
  return (
    <div className="mm-bg" aria-hidden>
      <div className="mm-blob mm-blob-1" />
      <div className="mm-blob mm-blob-2" />
    </div>
  );
}

// ── Premium mode selector (dark) ──────────────────────────────────────────────

const MODE_META: Record<Mode, { title: string; desc: string; icon: React.ReactNode }> = {
  memo: {
    title: "Memo Mode",
    desc: "Generate structured equity research.",
    icon: (
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6M9 8h6M5 4h14a1 1 0 011 1v14a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1z" />
      </svg>
    ),
  },
  agent: {
    title: "Research Agent",
    desc: "Autonomous multi-stage investment research.",
    icon: (
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v2m0 14v2m9-9h-2M5 12H3m14.5-6.5l-1.4 1.4M7.9 16.1l-1.4 1.4m11.6 0l-1.4-1.4M7.9 7.9L6.5 6.5" />
        <circle cx="12" cy="12" r="3.2" />
      </svg>
    ),
  },
};

function ModeSelector({ mode, onChange }: { mode: Mode; onChange: (m: Mode) => void }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {(["memo", "agent"] as const).map((m) => {
        const meta = MODE_META[m];
        const active = mode === m;
        return (
          <button
            key={m}
            onClick={() => onChange(m)}
            className={`mm-lift group relative overflow-hidden rounded-2xl border p-4 text-left ${
              active
                ? "border-indigo-500/40 bg-[var(--bg-2)] shadow-lg shadow-indigo-950/40 ring-1 ring-indigo-500/20"
                : "border-[var(--line)] bg-[var(--bg-2)]/50 hover:border-[var(--line)] hover:bg-[var(--bg-2)]"
            }`}
          >
            {active && (
              <span className="absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r from-indigo-500 to-cyan-400" />
            )}
            <div className="flex items-start gap-3">
              <div
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg transition-colors ${
                  active
                    ? "bg-gradient-to-br from-indigo-500 to-cyan-400 text-[#0b0e16]"
                    : "bg-[var(--bg-3)] text-slate-400 group-hover:text-slate-300"
                }`}
              >
                {meta.icon}
              </div>
              <div className="min-w-0">
                <p className={`text-sm font-semibold ${active ? "text-slate-50" : "text-slate-300"}`}>
                  {meta.title}
                </p>
                <p className="mt-0.5 text-xs leading-relaxed text-slate-500">{meta.desc}</p>
              </div>
            </div>
          </button>
        );
      })}
    </div>
  );
}

// ── Memo Mode ─────────────────────────────────────────────────────────────────

interface MemoModeProps {
  externalResult?: MemoResult | null;
  onExternalReset?: () => void;
}

function MemoMode({ externalResult, onExternalReset }: MemoModeProps = {}) {
  const [ticker, setTicker] = useState("");
  const [compareTicker, setCompareTicker] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<MemoResult | null>(null);
  const [error, setError] = useState<AppError | null>(null);

  useEffect(() => {
    if (externalResult) {
      setResult(externalResult);
      setTicker(externalResult.ticker);
      setError(null);
      setLoading(false);
    }
  }, [externalResult]);

  const handleSubmit = async () => {
    const trimmed = ticker.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
      const body: { ticker: string; compare_ticker?: string } = { ticker: trimmed };
      const ct = compareTicker.trim();
      if (ct) body.compare_ticker = ct;

      const res = await fetch(`${apiUrl}/api/memo`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      const data = await res.json();

      if (!res.ok) {
        setError(parseErrorDetail(data.detail, `Request failed (${res.status})`));
        return;
      }

      setResult(data as MemoResult);
    } catch {
      setError({
        message: "Could not reach the backend. Make sure the FastAPI server is running on port 8000.",
        kind: "generic",
        retryable: true,
      });
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    setResult(null);
    setError(null);
    setTicker("");
    setCompareTicker("");
    onExternalReset?.();
  };

  const isComparison = compareTicker.trim().length > 0;

  return (
    <div className="space-y-5">
      {!result && (
        <TickerInput
          value={ticker}
          onChange={setTicker}
          compareTicker={compareTicker}
          onCompareTickerChange={setCompareTicker}
          onSubmit={handleSubmit}
          loading={loading}
        />
      )}

      {loading && (
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] p-10 shadow-xl shadow-black/20">
          <div className="flex flex-col items-center justify-center gap-4">
            <div className="h-9 w-9 animate-spin rounded-full border-[3px] border-[var(--line)] border-t-indigo-400" />
            <p className="text-sm text-slate-300">
              {isComparison ? (
                <>
                  Comparing{" "}
                  <span className="mm-mono font-semibold text-slate-100">{ticker}</span>
                  {" vs "}
                  <span className="mm-mono font-semibold text-slate-100">{compareTicker}</span>
                </>
              ) : (
                <>
                  Building institutional memo for{" "}
                  <span className="mm-mono font-semibold text-slate-100">{ticker}</span>
                </>
              )}
            </p>
            <p className="text-xs text-slate-500">Fetching market data · Drafting analysis · 10–20s</p>
          </div>
        </div>
      )}

      {error && !loading && (
        <ErrorCard
          message={error.message}
          kind={error.kind}
          retryable={error.retryable}
          onRetry={handleSubmit}
        />
      )}

      {result && !loading && <MemoDisplay result={result} onReset={handleReset} />}
    </div>
  );
}

// ── App shell ─────────────────────────────────────────────────────────────────

export default function MemoApp() {
  const [mode, setMode] = useState<Mode>("agent");
  const [externalMemo, setExternalMemo] = useState<MemoResult | null>(null);
  const [externalResearch, setExternalResearch] = useState<HistoryAgentResult | null>(null);

  function handleLoadMemo(result: HistoryMemoResult) {
    setExternalMemo(result as MemoResult);
    setExternalResearch(null);
    setMode("memo");
  }

  function handleLoadResearch(result: HistoryAgentResult) {
    setExternalResearch(result);
    setExternalMemo(null);
    setMode("agent");
  }

  return (
    <div className="relative min-h-screen">
      <AnimatedBackground />
      <div className="relative z-10">
        <Header />
        <main className="mx-auto max-w-6xl px-4 sm:px-6 py-8 space-y-6">
          <ModeSelector mode={mode} onChange={setMode} />
          {mode === "memo" ? (
            <MemoMode
              externalResult={externalMemo}
              onExternalReset={() => setExternalMemo(null)}
            />
          ) : (
            <ResearchAgentMode
              externalResult={externalResearch}
              onExternalReset={() => setExternalResearch(null)}
            />
          )}
          <HistoryPanel onLoadMemo={handleLoadMemo} onLoadResearch={handleLoadResearch} />
        </main>
      </div>
    </div>
  );
}
