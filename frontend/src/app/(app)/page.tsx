"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { BudgetWidget, Card, ErrorText, IssueTable, Loading, formatDateTime } from "@/components/ui";
import { api, type BudgetOut, type IssueOut, type SummaryOut, type TopIssuesOut } from "@/lib/api";
import { analysisStatusLabels, issueStatusLabels, issueTypeLabels, label } from "@/lib/labels";

export default function DashboardPage() {
  const [summary, setSummary] = useState<SummaryOut | null>(null);
  const [top, setTop] = useState<TopIssuesOut | null>(null);
  const [recent, setRecent] = useState<IssueOut[]>([]);
  const [budget, setBudget] = useState<BudgetOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.summary(), api.topIssues(), api.issues({ status: "NEEDS_HUMAN_REVIEW" }), api.budget()])
      .then(([s, t, r, b]) => {
        setSummary(s);
        setTop(t);
        setRecent(r.items);
        setBudget(b);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  if (error) return <ErrorText error={error} />;
  if (!summary || !top) return <Loading />;

  const last = summary.last_analysis;
  const confirmed = (summary.by_status["CONFIRMED"] ?? 0) + (summary.by_status["LIKELY"] ?? 0);
  const toReview = summary.by_status["NEEDS_HUMAN_REVIEW"] ?? 0;

  return (
    <section className="space-y-6">
      <h1 className="text-2xl font-semibold">TOP 10 potencjalnych problemów legislacyjnych</h1>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Analizowane akty" value={summary.acts} href="/acts" />
        <Stat label="Wykryte problemy" value={summary.issues_total} href="/issues" />
        <Stat label="Potwierdzone" value={confirmed} />
        <Stat label="Wymagają weryfikacji" value={toReview} href="/issues?status=NEEDS_HUMAN_REVIEW" />
        <Card>
          <p className="text-xs text-slate-500">Ostatnia analiza</p>
          {last ? (
            <Link href="/analyses" className="text-sm font-medium text-blue-700 hover:underline">
              {label(analysisStatusLabels, last.status)}
            </Link>
          ) : (
            <p className="text-sm font-medium">–</p>
          )}
          <p className="text-xs text-slate-500">{last ? formatDateTime(last.finished_at ?? last.created_at) : ""}</p>
        </Card>
      </div>
      {budget && <BudgetWidget budget={budget} />}

      {!last ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center">
          <p className="font-medium">Brak analiz</p>
          <p className="mt-1 text-sm text-slate-500">
            Ranking pojawi się po pobraniu aktów prawnych i uruchomieniu pierwszej analizy.
          </p>
          <Link href="/analyses" className="mt-3 inline-block text-sm text-blue-700 hover:underline">
            Przejdź do analiz
          </Link>
        </div>
      ) : (
        <>
          <Card>
            <h2 className="mb-2 font-semibold">TOP 10</h2>
            {top.top10.length ? (
              <IssueTable issues={top.top10} numbered />
            ) : (
              <p className="text-sm text-slate-500">
                Brak problemów spełniających warunki TOP 10 (status potwierdzony lub prawdopodobny, pewność co najmniej{" "}
                {top.top10_confidence_threshold}, pełny stan prawny). Analiza tekstów jednolitych sprzed ostatnich
                nowelizacji jest częściowa, więc jej wyniki trafiają do sekcji poniżej.
              </p>
            )}
          </Card>

          <Card>
            <h2 className="font-semibold">Wymaga weryfikacji</h2>
            <p className="mb-2 text-xs text-slate-500">
              Problemy o priorytecie co najmniej {top.review_priority_threshold}, które nie spełniają warunków TOP 10.
            </p>
            {top.needs_review.length ? (
              <IssueTable issues={top.needs_review} />
            ) : (
              <p className="text-sm text-slate-500">Brak problemów o tak wysokim priorytecie.</p>
            )}
          </Card>

          <Card>
            <h2 className="font-semibold">Wykryte, czekające na ocenę</h2>
            <p className="mb-2 text-xs text-slate-500">
              Problemy ze statusem „{label(issueStatusLabels, "NEEDS_HUMAN_REVIEW")}”: bez rozstrzygnięcia Legal
              Reviewera albo z wynikiem wymagającym oceny człowieka.
            </p>
            {recent.length ? (
              <IssueTable issues={recent.slice(0, 10)} />
            ) : (
              <p className="text-sm text-slate-500">Brak.</p>
            )}
          </Card>

          <div className="grid gap-3 md:grid-cols-2">
            <Card>
              <h2 className="mb-2 font-semibold">Według typu</h2>
              <Distribution data={summary.by_type} labels={issueTypeLabels} />
            </Card>
            <Card>
              <h2 className="mb-2 font-semibold">Według priorytetu</h2>
              <Distribution data={summary.by_priority} />
            </Card>
          </div>
        </>
      )}
    </section>
  );
}

function Stat({ label: title, value, href }: { label: string; value: number; href?: string }) {
  const body = <p className="text-2xl font-semibold">{value}</p>;
  return (
    <Card>
      <p className="text-xs text-slate-500">{title}</p>
      {href ? (
        <Link href={href} className="text-blue-700 hover:underline">
          {body}
        </Link>
      ) : (
        body
      )}
    </Card>
  );
}

function Distribution({ data, labels }: { data: Record<string, number>; labels?: Record<string, string> }) {
  const entries = Object.entries(data).sort();
  if (!entries.length) return <p className="text-sm text-slate-500">Brak danych.</p>;
  return (
    <ul className="space-y-1 text-sm">
      {entries.map(([key, count]) => (
        <li key={key} className="flex justify-between">
          <span>{labels ? label(labels, key) : key}</span>
          <span className="font-medium">{count}</span>
        </li>
      ))}
    </ul>
  );
}
