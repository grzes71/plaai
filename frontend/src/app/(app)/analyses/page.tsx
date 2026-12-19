"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge, Card, ErrorText, Loading, formatDate, formatDateTime, formatUsd } from "@/components/ui";
import { api, type AnalysisOut, type AnalysisType, type EstimateOut, type JobOut } from "@/lib/api";
import { analysisStatusLabels, analysisTypeLabels, jobStatusLabels, label } from "@/lib/labels";

const TYPES: AnalysisType[] = ["PHASE_A", "BROKEN_REFERENCE", "DEFINITION_INCONSISTENCY"];

export default function AnalysesPage() {
  const [runs, setRuns] = useState<AnalysisOut[] | null>(null);
  const [jobs, setJobs] = useState<JobOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [analysisType, setAnalysisType] = useState<AnalysisType>("PHASE_A");
  const [estimate, setEstimate] = useState<EstimateOut | null>(null);

  const load = useCallback(
    () =>
      Promise.all([api.analyses(), api.jobs()])
        .then(([a, j]) => {
          setRuns(a.items);
          setJobs(j.items);
        })
        .catch((e) => setError(e instanceof Error ? e.message : String(e))),
    [],
  );

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load]);

  useEffect(() => {
    api
      .estimate(analysisType)
      .then(setEstimate)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [analysisType]);

  async function run(action: () => Promise<unknown>, done: string) {
    setError(null);
    try {
      await action();
      setMessage(done);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  if (!runs) return error ? <ErrorText error={error} /> : <Loading />;
  const current = estimate?.analysis_type === analysisType ? estimate : null;

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Analizy</h1>
      <Card className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-3">
          <button
            className="rounded border border-slate-300 px-3 py-1.5"
            onClick={() => run(() => api.syncActs("enabled"), "Synchronizacja 6 aktów Fazy A dodana do kolejki.")}
          >
            Synchronizuj akty Fazy A z API Sejmu
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2">
            <span className="text-slate-500">Rodzaj analizy</span>
            <select
              className="rounded border border-slate-300 px-2 py-1"
              value={analysisType}
              onChange={(e) => setAnalysisType(e.target.value as AnalysisType)}
            >
              {TYPES.map((t) => (
                <option key={t} value={t}>
                  {label(analysisTypeLabels, t)}
                </option>
              ))}
            </select>
          </label>
          <button
            className="rounded bg-slate-900 px-3 py-1.5 text-white disabled:opacity-50"
            disabled={current !== null && !current.allowed}
            onClick={() => run(() => api.startAnalysis(analysisType), "Analiza dodana do kolejki.")}
          >
            Uruchom analizę
          </button>
          {message && <span className="text-green-700">{message}</span>}
        </div>
        {current && (
          <p className={current.allowed ? "text-slate-500" : "text-red-700"} data-testid="estimate">
            Szacowany koszt AI: {formatUsd(current.estimated_cost_usd)} (pozostało w miesiącu{" "}
            {formatUsd(current.month_remaining_usd)}, limit na analizę {formatUsd(current.per_run_limit_usd)}).{" "}
            {current.ai_configured &&
              `Kandydaci: ${current.reference_candidates} odesłań, ${current.definition_pairs} par definicji. `}
            {current.note}
            {!current.allowed && " Analiza przekracza budżet i nie zostanie uruchomiona."}
            {current.error && ` Błąd konfiguracji: ${current.error}`}
          </p>
        )}
      </Card>
      <ErrorText error={error} />

      <Card>
        <h2 className="mb-2 font-semibold">Uruchomienia analiz</h2>
        {!runs.length && <p className="text-sm text-slate-500">Brak analiz.</p>}
        <ul className="divide-y divide-slate-100 text-sm">
          {runs.map((r) => {
            const stats = r.stats as Record<string, unknown>;
            const duration =
              r.started_at && r.finished_at
                ? ((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000).toFixed(1) + " s"
                : "–";
            return (
              <li key={r.id} className="py-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={r.status === "SUCCEEDED" ? "green" : r.status === "FAILED" ? "red" : "amber"}>
                    {label(analysisStatusLabels, r.status)}
                  </Badge>
                  <span className="font-medium">{label(analysisTypeLabels, r.analysis_type)}</span>
                  <span className="text-slate-500">
                    stan prawny {formatDate(r.legal_as_of)} · start {formatDateTime(r.started_at)} · czas {duration} ·
                    koszt {formatUsd(r.estimated_cost)} · model: {r.model_name ?? "brak (reguły)"}
                  </span>
                </div>
                {stats && Object.keys(stats).length > 0 && (
                  <p className="mt-1 text-xs text-slate-500">
                    Kandydaci: {String(stats.candidates ?? 0)} (odesłania: {String(stats.reference_candidates ?? 0)},
                    pary definicji: {String(stats.definition_pairs ?? 0)}) · nowe problemy:{" "}
                    {String(stats.issues_created ?? 0)} · zaktualizowane: {String(stats.issues_updated ?? 0)}
                  </p>
                )}
                {r.error_message && <p className="mt-1 text-xs text-red-700">{r.error_message}</p>}
              </li>
            );
          })}
        </ul>
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Zadania w tle</h2>
        <ul className="text-sm">
          {jobs.map((j) => (
            <li key={j.id}>
              {formatDateTime(j.created_at)} · {j.type} · {label(jobStatusLabels, j.status)}
              {j.error ? ` · ${j.error.split("\n")[0]}` : ""}
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}
