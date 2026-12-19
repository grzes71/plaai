"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge, Card, ErrorText, Loading, formatDate, formatDateTime } from "@/components/ui";
import { api, type AnalysisOut, type JobOut } from "@/lib/api";
import { analysisStatusLabels, jobStatusLabels, label } from "@/lib/labels";

export default function AnalysesPage() {
  const [runs, setRuns] = useState<AnalysisOut[] | null>(null);
  const [jobs, setJobs] = useState<JobOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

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

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Analizy</h1>
      <Card className="flex flex-wrap items-center gap-3 text-sm">
        <button
          className="rounded border border-slate-300 px-3 py-1.5"
          onClick={() => run(api.syncActs, "Synchronizacja aktów dodana do kolejki.")}
        >
          Synchronizuj akty z API Sejmu
        </button>
        <button
          className="rounded bg-slate-900 px-3 py-1.5 text-white"
          onClick={() => run(api.startAnalysis, "Analiza dodana do kolejki.")}
        >
          Uruchom analizę odesłań
        </button>
        <span className="text-slate-500">Szacowany koszt AI: 0 USD (reguły, bez modelu językowego).</span>
        {message && <span className="text-green-700">{message}</span>}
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
                  <span className="font-medium">{r.analysis_type}</span>
                  <span className="text-slate-500">
                    stan prawny {formatDate(r.legal_as_of)} · start {formatDateTime(r.started_at)} · czas {duration} · koszt{" "}
                    {r.estimated_cost.toFixed(2)} USD · model: {r.model_name ?? "brak (reguły)"}
                  </span>
                </div>
                {stats && Object.keys(stats).length > 0 && (
                  <p className="mt-1 text-xs text-slate-500">
                    Odesłania: {JSON.stringify(stats.references)} · kandydaci: {String(stats.candidates)} · nowe problemy:{" "}
                    {String(stats.issues_created)} · zaktualizowane: {String(stats.issues_updated)}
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
