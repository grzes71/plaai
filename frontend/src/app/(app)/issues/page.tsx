"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Card, ErrorText, IssueTable, Loading } from "@/components/ui";
import { api, type ActOut, type IssueFilters, type IssueOut, queryString } from "@/lib/api";
import { issueStatusLabels, issueTypeLabels } from "@/lib/labels";

const FILTERS = ["issue_type", "status", "priority_class", "act_id"] as const;

function IssuesView() {
  const router = useRouter();
  const params = useSearchParams();
  const filters: IssueFilters = Object.fromEntries(
    FILTERS.map((k) => [k, params.get(k) ?? undefined]),
  );
  const key = params.toString();
  const [issues, setIssues] = useState<IssueOut[] | null>(null);
  const [total, setTotal] = useState(0);
  const [acts, setActs] = useState<ActOut[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.acts().then((p) => setActs(p.items)).catch(() => setActs([]));
  }, []);

  useEffect(() => {
    const current = Object.fromEntries(new URLSearchParams(key)) as IssueFilters;
    api
      .issues(current)
      .then((page) => {
        setIssues(page.items);
        setTotal(page.total);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [key]);

  function update(name: (typeof FILTERS)[number], value: string) {
    const next = { ...filters, [name]: value || undefined };
    router.replace("/issues" + queryString(next));
  }

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Problemy</h1>
      <Card className="flex flex-wrap gap-3 text-sm">
        <Select label="Typ" value={filters.issue_type} onChange={(v) => update("issue_type", v)} options={issueTypeLabels} />
        <Select label="Status" value={filters.status} onChange={(v) => update("status", v)} options={issueStatusLabels} />
        <Select
          label="Priorytet"
          value={filters.priority_class}
          onChange={(v) => update("priority_class", v)}
          options={{ P0: "P0 – krytyczny", P1: "P1 – wysoki", P2: "P2 – średni", P3: "P3 – niski" }}
        />
        <Select
          label="Akt"
          value={filters.act_id}
          onChange={(v) => update("act_id", v)}
          options={Object.fromEntries(acts.map((a) => [a.id, a.short_title ?? a.eli_identifier]))}
        />
      </Card>
      <ErrorText error={error} />
      {issues === null ? (
        <Loading />
      ) : (
        <Card>
          <p className="mb-2 text-xs text-slate-500">Znaleziono: {total}</p>
          {issues.length ? <IssueTable issues={issues} /> : <p className="text-sm text-slate-500">Brak problemów.</p>}
        </Card>
      )}
    </section>
  );
}

function Select({
  label: title,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string | undefined;
  onChange: (value: string) => void;
  options: Record<string, string>;
}) {
  return (
    <label className="flex items-center gap-2">
      <span className="text-slate-500">{title}</span>
      <select
        className="rounded border border-slate-300 px-2 py-1"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">wszystkie</option>
        {Object.entries(options).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
}

export default function IssuesPage() {
  return (
    <Suspense fallback={<Loading />}>
      <IssuesView />
    </Suspense>
  );
}
