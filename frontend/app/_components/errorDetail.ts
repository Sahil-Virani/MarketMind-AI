import type { ErrorKind } from "./ErrorCard";

export interface AppError {
  message: string;
  kind: ErrorKind;
  retryable: boolean;
}

/**
 * Normalise a backend error into { message, kind, retryable }.
 *
 * The backend now returns `detail` as either:
 *   - a structured object { message, kind, retryable }  (Gemini errors), or
 *   - a plain string                                    (validation, 404, …).
 * SSE error events carry the same fields at the top level.
 * This helper accepts any of those and always yields a complete AppError.
 */
export function parseErrorDetail(detail: unknown, fallback = "Something went wrong."): AppError {
  if (detail && typeof detail === "object") {
    const d = detail as Record<string, unknown>;
    const message = typeof d.message === "string" ? d.message : fallback;
    const kind = (d.kind === "quota" || d.kind === "config" ? d.kind : "generic") as ErrorKind;
    const retryable = typeof d.retryable === "boolean" ? d.retryable : true;
    return { message, kind, retryable };
  }
  if (typeof detail === "string") {
    return { message: detail, kind: "generic", retryable: true };
  }
  return { message: fallback, kind: "generic", retryable: true };
}
