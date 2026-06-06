const EXAMPLE_TICKERS = ["AAPL", "NVDA", "AMD", "MSFT"];

interface Props {
  value: string;
  onChange: (v: string) => void;
  compareTicker: string;
  onCompareTickerChange: (v: string) => void;
  onSubmit: () => void;
  loading: boolean;
}

export default function TickerInput({
  value,
  onChange,
  compareTicker,
  onCompareTickerChange,
  onSubmit,
  loading,
}: Props) {
  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg-2)] p-6 shadow-xl shadow-black/20 sm:p-7">
      {/* Heading */}
      <div className="mb-5">
        <h2 className="text-lg font-semibold tracking-tight text-slate-50">Equity Research Memo</h2>
        <p className="mt-1 text-sm text-slate-400">
          Enter a ticker to generate an institutional-grade research report.
        </p>
      </div>

      {/* Primary ticker — command-bar style */}
      <label className="mb-1.5 block text-xs font-semibold uppercase tracking-widest text-slate-500">
        Stock Ticker
      </label>
      <div className="mm-glow flex items-center gap-2 rounded-xl border border-[var(--line)] bg-[var(--bg-1)] px-3 transition">
        <span className="mm-mono text-sm font-semibold text-indigo-400">$</span>
        <input
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value.toUpperCase())}
          onKeyDown={(e) => e.key === "Enter" && onSubmit()}
          placeholder="AAPL"
          disabled={loading}
          maxLength={10}
          autoComplete="off"
          spellCheck={false}
          aria-label="Stock ticker symbol"
          className="mm-mono flex-1 bg-transparent py-3 text-sm font-medium tracking-wide text-slate-100 placeholder-slate-600 outline-none disabled:opacity-50"
        />
        <button
          onClick={onSubmit}
          disabled={loading || !value.trim()}
          className="my-2 shrink-0 rounded-lg bg-gradient-to-br from-indigo-500 to-indigo-600 px-5 py-2 text-sm font-semibold text-white shadow-lg shadow-indigo-900/40 transition-all hover:from-indigo-400 hover:to-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {loading ? "Generating…" : "Generate"}
        </button>
      </div>

      {/* Example chips */}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="text-xs text-slate-500">Try:</span>
        {EXAMPLE_TICKERS.map((t) => (
          <button
            key={t}
            type="button"
            disabled={loading}
            onClick={() => onChange(t)}
            className={`mm-mono rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-50 ${
              value === t
                ? "border-indigo-500/50 bg-indigo-500/15 text-indigo-300"
                : "border-[var(--line)] bg-[var(--bg-3)] text-slate-400 hover:border-slate-600 hover:text-slate-200"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {/* Divider */}
      <div className="my-6 border-t border-[var(--line-soft)]" />

      {/* Compare against */}
      <label className="mb-1.5 block text-xs font-semibold uppercase tracking-widest text-slate-500">
        Compare Against{" "}
        <span className="font-normal normal-case tracking-normal text-slate-600">— optional</span>
      </label>
      <p className="mb-3 text-sm text-slate-400">
        Add a peer ticker for a side-by-side comparable company analysis.
      </p>
      <div className="mm-glow flex items-center gap-2 rounded-xl border border-[var(--line)] bg-[var(--bg-1)] px-3 transition">
        <span className="mm-mono text-sm font-semibold text-cyan-400">$</span>
        <input
          type="text"
          value={compareTicker}
          onChange={(e) => onCompareTickerChange(e.target.value.toUpperCase())}
          onKeyDown={(e) => e.key === "Enter" && onSubmit()}
          placeholder="NVDA"
          disabled={loading}
          maxLength={10}
          autoComplete="off"
          spellCheck={false}
          aria-label="Peer ticker for comparison (optional)"
          className="mm-mono flex-1 bg-transparent py-3 text-sm font-medium tracking-wide text-slate-100 placeholder-slate-600 outline-none disabled:opacity-50"
        />
      </div>
    </div>
  );
}
