export type ErrorKind = "quota" | "config" | "generic";

interface Props {
  message: string;
  /** From the backend error_detail(). Defaults keep older string-only callers working. */
  kind?: ErrorKind;
  retryable?: boolean;
  onRetry?: () => void;
}

/**
 * Professional error card.
 *
 * - quota (daily, retryable=false): amber "limit reached" treatment, no Retry,
 *   honest "resets at midnight PT" framing.
 * - quota (per-minute, retryable=true) / generic: rose, offers Retry.
 * - config (missing key): rose, no Retry (retrying won't help).
 *
 * Also parses an optional stage name out of agent stage-specific messages, e.g.
 *   "Research failed during 'Discovering Companies' — the AI model was temporarily unavailable."
 */
export default function ErrorCard({ message, kind = "generic", retryable = true, onRetry }: Props) {
  const stageMatch = message.match(/during ['"]([^'"]+)['"]/i);
  const stage = stageMatch?.[1] ?? null;

  let body = message.replace(/^Research failed during ['"][^'"]+['"]\s*[—-]\s*/i, "").trim();
  if (!body) body = message;

  const isQuota = kind === "quota";
  const isDailyQuota = isQuota && !retryable;

  // Tone: daily quota is an expected limit (amber, calm), not a failure (rose).
  const tone = isDailyQuota
    ? {
        border: "border-amber-500/30",
        headBorder: "border-amber-500/20",
        headBg: "bg-amber-500/10",
        icon: "text-amber-400",
        title: "text-amber-300",
        heading: "Daily limit reached",
      }
    : {
        border: "border-rose-500/30",
        headBorder: "border-rose-500/20",
        headBg: "bg-rose-500/10",
        icon: "text-rose-400",
        title: "text-rose-300",
        heading: "Request could not complete",
      };

  // Suggestion text
  let suggestion: string | null = null;
  if (isDailyQuota) {
    suggestion =
      "No action needed — the free-tier quota refreshes daily at midnight Pacific Time. " +
      "To remove the limit entirely, enable billing on your Google AI Studio key.";
  } else if (retryable && /temporarily unavailable|overloaded|rate limit|try again|timed out/i.test(message)) {
    suggestion = "Please retry in a few moments — this is usually a temporary capacity issue.";
  }

  const showRetry = retryable && !!onRetry;

  return (
    <div className={`overflow-hidden rounded-2xl border ${tone.border} bg-[var(--bg-2)] shadow-xl shadow-black/20`}>
      <div className={`flex items-center gap-2 border-b ${tone.headBorder} ${tone.headBg} px-5 py-3`}>
        {isDailyQuota ? (
          // clock icon for quota
          <svg viewBox="0 0 24 24" className={`h-4 w-4 ${tone.icon}`} fill="none" stroke="currentColor" strokeWidth={2}>
            <circle cx="12" cy="12" r="9" />
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 7v5l3 2" />
          </svg>
        ) : (
          // warning triangle
          <svg viewBox="0 0 24 24" className={`h-4 w-4 ${tone.icon}`} fill="none" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.5M12 16h.01M10.3 3.9L2.4 18a1.8 1.8 0 001.6 2.7h16a1.8 1.8 0 001.6-2.7L13.7 3.9a1.8 1.8 0 00-3.4 0z" />
          </svg>
        )}
        <p className={`text-sm font-semibold ${tone.title}`}>{tone.heading}</p>
      </div>

      <div className="space-y-3 px-5 py-4">
        {stage && (
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-500">Stage</p>
            <p className="mt-0.5 text-sm font-medium text-slate-200">{stage}</p>
          </div>
        )}

        <div>
          <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-500">
            {isDailyQuota ? "What happened" : "Message"}
          </p>
          <p className="mt-0.5 text-sm leading-relaxed text-slate-300">{body}</p>
        </div>

        {suggestion && (
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-500">
              {isDailyQuota ? "What to do" : "Suggestion"}
            </p>
            <p className="mt-0.5 text-sm leading-relaxed text-slate-400">{suggestion}</p>
          </div>
        )}

        {showRetry && (
          <div className="pt-1">
            <button
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-4 py-2 text-xs font-semibold text-slate-900 transition-colors hover:bg-white"
            >
              <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 4v5h5M20 20v-5h-5M5 9a7 7 0 0111.5-3.5L20 9M19 15a7 7 0 01-11.5 3.5L4 15" />
              </svg>
              Retry
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
