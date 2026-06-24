"use client";

import { useState, useEffect, useCallback } from "react";

// ── Minimal types matching the backend history response shapes ─────────────────

interface MemoHistoryItem {
  id: number;
  ticker: string;
  generated_at: string;
  preview: string;
}

interface ResearchHistoryItem {
  id: number;
  question: string;
  generated_at: string;
  final_confidence_score: number | null;
}

// These shapes match what MemoApp/ResearchAgentMode expect
export interface MemoResult {
  ticker: string;
  generated_at: string;
  memo: string;
}

export interface AgentResult {
  question: string;
  generated_at: string;
  report: string;
  research_trace: Record<string, unknown>;
}

interface HistoryPanelProps {
  onLoadMemo: (result: MemoResult) => void;
  onLoadResearch: (result: AgentResult) => void;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function fmtDate(iso: string) {
  return new Date(iso).toLocaleString("en-US", {
    month: "short", day: "numeric", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

function confidenceColor(score: number | null) {
  if (score === null) return "text-slate-500";
  if (score >= 65) return "text-emerald-400";
  if (score >= 31) return "text-amber-400";
  return "text-rose-400";
}

// ── Sub-components ────────────────────────────────────────────────────────────

function EmptyHistory({ label }: { label: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-8 text-center">
      <svg viewBox="0 0 24 24" className="h-8 w-8 text-slate-700" fill="none" stroke="currentColor" strokeWidth={1.5}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6M9 8h6M5 4h14a1 1 0 011 1v14a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1z" />
      </svg>
      <p className="mt-2 text-xs text-slate-600">{label}</p>
    </div>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

export default function HistoryPanel({ onLoadMemo, onLoadResearch }: HistoryPanelProps) {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"memos" | "research">("memos");
  const [memos, setMemos] = useState<MemoHistoryItem[]>([]);
  const [research, setResearch] = useState<ResearchHistoryItem[]>([]);
  const [loadingItem, setLoadingItem] = useState<number | null>(null);

  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  const fetchHistory = useCallback(async () => {
    const [memosRes, researchRes] = await Promise.allSettled([
      fetch(`${apiUrl}/api/history/memos`),
      fetch(`${apiUrl}/api/history/research`),
    ]);
    if (memosRes.status === "fulfilled" && memosRes.value.ok) {
      setMemos(await memosRes.value.json());
    }
    if (researchRes.status === "fulfilled" && researchRes.value.ok) {
      setResearch(await researchRes.value.json());
    }
  }, [apiUrl]);

  useEffect(() => {
    if (open) fetchHistory();
  }, [open, fetchHistory]);

  async function loadMemo(id: number) {
    setLoadingItem(id);
    try {
      const res = await fetch(`${apiUrl}/api/history/memos/${id}`);
      if (!res.ok) return;
      const data = await res.json();
      onLoadMemo(data as MemoResult);
    } finally {
      setLoadingItem(null);
    }
  }

  async function loadResearch(id: number) {
    setLoadingItem(id);
    try {
      const res = await fetch(`${apiUrl}/api/history/research/${id}`);
      if (!res.ok) return;
      const data = await res.json();
      onLoadResearch(data as AgentResult);
    } finally {
      setLoadingItem(null);
    }
  }

  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] shadow-lg shadow-black/20">
      {/* Header toggle */}
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-5 py-3.5 text-left transition-colors hover:bg-white/[0.02]"
        aria-expanded={open}
      >
        <div className="flex items-center gap-2">
          <svg viewBox="0 0 24 24" className="h-4 w-4 text-indigo-400" fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p className="text-sm font-semibold text-slate-100">History</p>
          {(memos.length > 0 || research.length > 0) && !open && (
            <span className="mm-mono rounded-full bg-indigo-500/20 px-1.5 py-0.5 text-xs font-semibold text-indigo-300">
              {memos.length + research.length}
            </span>
          )}
        </div>
        <span className="text-slate-500">{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="border-t border-[var(--line)]">
          {/* Tabs + refresh */}
          <div className="flex items-center justify-between px-5 pt-4">
            <div className="flex gap-1 rounded-lg bg-[var(--bg-1)] p-1">
              {(["memos", "research"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={`rounded-md px-3 py-1 text-xs font-semibold transition-colors ${
                    tab === t
                      ? "bg-[var(--bg-2)] text-slate-100 shadow"
                      : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  {t === "memos" ? `Memos (${memos.length})` : `Research (${research.length})`}
                </button>
              ))}
            </div>
            <button
              onClick={fetchHistory}
              className="rounded-lg border border-[var(--line)] p-1.5 text-slate-500 transition-colors hover:text-slate-300"
              title="Refresh"
              aria-label="Refresh history"
            >
              <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 4v5h5M20 20v-5h-5M4 9a9 9 0 0115-2.3M20 15a9 9 0 01-15 2.3" />
              </svg>
            </button>
          </div>

          {/* List */}
          <div className="mt-3 max-h-72 overflow-y-auto px-5 pb-5">
            {tab === "memos" ? (
              memos.length === 0 ? (
                <EmptyHistory label="No memos saved yet. Generate one to see it here." />
              ) : (
                <ul className="space-y-2">
                  {memos.map((m) => (
                    <li key={m.id}>
                      <button
                        onClick={() => loadMemo(m.id)}
                        disabled={loadingItem === m.id}
                        className="mm-lift group w-full rounded-xl border border-[var(--line)] bg-[var(--bg-1)] p-3.5 text-left transition-colors hover:border-indigo-500/40 disabled:opacity-50"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="mm-mono text-sm font-semibold text-slate-100">{m.ticker}</span>
                          {loadingItem === m.id ? (
                            <span className="h-3 w-3 animate-spin rounded-full border-2 border-slate-600 border-t-indigo-400" />
                          ) : (
                            <span className="text-xs text-slate-600">{fmtDate(m.generated_at)}</span>
                          )}
                        </div>
                        <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-500">
                          {m.preview}
                        </p>
                      </button>
                    </li>
                  ))}
                </ul>
              )
            ) : (
              research.length === 0 ? (
                <EmptyHistory label="No research results saved yet. Run a research query to see it here." />
              ) : (
                <ul className="space-y-2">
                  {research.map((r) => (
                    <li key={r.id}>
                      <button
                        onClick={() => loadResearch(r.id)}
                        disabled={loadingItem === r.id}
                        className="mm-lift group w-full rounded-xl border border-[var(--line)] bg-[var(--bg-1)] p-3.5 text-left transition-colors hover:border-indigo-500/40 disabled:opacity-50"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p className="line-clamp-2 flex-1 text-xs font-medium text-slate-200">{r.question}</p>
                          {loadingItem === r.id && (
                            <span className="mt-0.5 h-3 w-3 shrink-0 animate-spin rounded-full border-2 border-slate-600 border-t-indigo-400" />
                          )}
                        </div>
                        <div className="mt-1.5 flex items-center gap-2">
                          <span className="text-xs text-slate-600">{fmtDate(r.generated_at)}</span>
                          {r.final_confidence_score !== null && (
                            <span className={`mm-mono text-xs font-semibold ${confidenceColor(r.final_confidence_score)}`}>
                              · {r.final_confidence_score}/100
                            </span>
                          )}
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )
            )}
          </div>
        </div>
      )}
    </div>
  );
}
