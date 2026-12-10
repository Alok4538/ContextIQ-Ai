"use client";

import { useEffect, useState } from "react";

import { ApiError } from "@/services/api-client";
import { getReadiness } from "@/services/health";
import type { ReadinessResponse } from "@/types/health";

const COMPONENT_LABELS: Record<string, string> = {
  database: "PostgreSQL + pgvector",
  redis: "Redis",
  llm: "LLM provider",
};

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "loaded"; data: ReadinessResponse; checkedAt: Date };

export function SystemStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [refreshCount, setRefreshCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getReadiness(controller.signal).then(
      (data) => setState({ kind: "loaded", data, checkedAt: new Date() }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof ApiError ? error.message : "Unexpected error.";
        setState({ kind: "error", message });
      },
    );
    return () => controller.abort();
  }, [refreshCount]);

  function refresh() {
    setState({ kind: "loading" });
    setRefreshCount((count) => count + 1);
  }

  return (
    <section
      aria-labelledby="system-status-heading"
      className="w-full rounded-xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-950"
    >
      <div className="flex items-center justify-between gap-4">
        <h2 id="system-status-heading" className="text-lg font-semibold">
          System status
        </h2>
        <button
          type="button"
          onClick={refresh}
          disabled={state.kind === "loading"}
          className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm font-medium hover:bg-zinc-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:cursor-not-allowed disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-900"
        >
          {state.kind === "loading" ? "Checking…" : "Refresh"}
        </button>
      </div>

      <div aria-live="polite" className="mt-4">
        {state.kind === "loading" && (
          <p className="text-sm text-zinc-500">Checking backend services…</p>
        )}

        {state.kind === "error" && (
          <p role="alert" className="text-sm text-red-700 dark:text-red-400">
            {state.message}
          </p>
        )}

        {state.kind === "loaded" && (
          <>
            <p className="text-sm">
              Overall:{" "}
              <StatusText ok={state.data.status === "ok"}>
                {state.data.status === "ok" ? "All systems operational" : "Degraded"}
              </StatusText>
            </p>
            <ul className="mt-3 divide-y divide-zinc-200 dark:divide-zinc-800">
              {Object.entries(state.data.checks).map(([name, check]) => (
                <li key={name} className="flex items-start justify-between gap-4 py-2 text-sm">
                  <div>
                    <p className="font-medium">{COMPONENT_LABELS[name] ?? name}</p>
                    {check.detail && (
                      <p className="text-xs text-zinc-500">{check.detail}</p>
                    )}
                  </div>
                  <div className="shrink-0 text-right">
                    <StatusText ok={check.status === "ok"}>
                      {check.status === "ok" ? "OK" : "Error"}
                    </StatusText>
                    <p className="text-xs text-zinc-500">{check.latency_ms} ms</p>
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-zinc-500">
              Last checked {state.checkedAt.toLocaleTimeString()}
            </p>
          </>
        )}
      </div>
    </section>
  );
}

function StatusText({ ok, children }: { ok: boolean; children: React.ReactNode }) {
  return (
    <span
      className={
        ok
          ? "font-medium text-green-700 dark:text-green-400"
          : "font-medium text-red-700 dark:text-red-400"
      }
    >
      {children}
    </span>
  );
}
