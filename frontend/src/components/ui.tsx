import Link from "next/link";

import type { BudgetOut, IssueOut } from "@/lib/api";
import { issueStatusLabels, issueTypeLabels, label } from "@/lib/labels";

export function Badge({
  children,
  tone = "slate",
}: {
  children: React.ReactNode;
  tone?: "slate" | "amber" | "red" | "green" | "blue";
}) {
  const tones = {
    slate: "bg-slate-100 text-slate-700",
    amber: "bg-amber-100 text-amber-800",
    red: "bg-red-100 text-red-800",
    green: "bg-green-100 text-green-800",
    blue: "bg-blue-100 text-blue-800",
  };
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-slate-200 bg-white p-4 ${className}`}>{children}</div>;
}

export function Loading() {
  return <p className="text-sm text-slate-500">Ładowanie…</p>;
}

export function ErrorText({ error }: { error: string | null }) {
  return error ? <p className="text-sm text-red-700">{error}</p> : null;
}

export function formatDate(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleDateString("pl-PL") : "–";
}

export function formatDateTime(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString("pl-PL") : "–";
}

export function IssueTable({ issues, numbered = false }: { issues: IssueOut[]; numbered?: boolean }) {
  return (
    <table className="w-full text-left text-sm">
      <thead className="text-xs uppercase text-slate-500">
        <tr>
          {numbered && <th className="py-2 pr-2">#</th>}
          <th className="py-2 pr-2">Problem</th>
          <th className="py-2 pr-2">Typ</th>
          <th className="py-2 pr-2 text-right">Priorytet</th>
          <th className="py-2 pr-2 text-right">Pewność</th>
          <th className="py-2">Status</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {issues.map((issue, index) => (
          <tr key={issue.id} className="align-top">
            {numbered && <td className="py-2 pr-2 text-slate-500">{index + 1}</td>}
            <td className="py-2 pr-2">
              <Link href={`/issues/${issue.id}`} className="font-medium text-blue-700 hover:underline">
                {issue.title}
              </Link>
              <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{issue.description}</p>
              {issue.is_partial && (
                <p className="mt-0.5 text-xs text-amber-700">Analiza częściowa (niepełny stan prawny)</p>
              )}
            </td>
            <td className="py-2 pr-2 text-xs">{label(issueTypeLabels, issue.issue_type)}</td>
            <td className="py-2 pr-2 text-right">
              {issue.priority_score.toFixed(1)} <span className="text-xs text-slate-500">{issue.priority_class}</span>
            </td>
            <td className="py-2 pr-2 text-right">{issue.confidence_score.toFixed(0)}</td>
            <td className="py-2">
              <Badge tone={issue.status === "CONFIRMED" ? "green" : issue.status === "REJECTED" ? "slate" : "amber"}>
                {label(issueStatusLabels, issue.status)}
              </Badge>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function formatUsd(value: number): string {
  return value < 0.01 && value > 0 ? `${value.toFixed(4)} USD` : `${value.toFixed(2)} USD`;
}

export function BudgetWidget({ budget }: { budget: BudgetOut }) {
  const percent = Math.round(budget.used_ratio * 100);
  const tone = percent >= 90 ? "bg-red-600" : percent >= 70 ? "bg-amber-500" : "bg-green-600";
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Budżet AI w tym miesiącu</h2>
        <span className="text-sm">
          {formatUsd(budget.spent_usd)} z {formatUsd(budget.monthly_limit_usd)} ({percent}%)
        </span>
      </div>
      <div
        className="mt-2 h-2 w-full rounded bg-slate-200"
        role="progressbar"
        aria-label="Wykorzystanie budżetu AI"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className={`h-2 rounded ${tone}`} style={{ width: `${Math.max(percent, 1)}%` }} />
      </div>
      <p className="mt-2 text-xs text-slate-500">
        {budget.ai_configured
          ? `Provider: ${budget.provider} · model: ${budget.chat_model} · Reviewer: ${budget.reviewer_model} · embeddingi: ${budget.embedding_model || "brak"}`
          : "Provider AI nie jest skonfigurowany (.env): analizy działają tylko na regułach, bez kosztu."}
        {" · "}wywołania: {budget.calls} (z cache: {budget.cached_calls}) · limit na analizę{" "}
        {formatUsd(budget.per_run_limit_usd)}
      </p>
    </Card>
  );
}
