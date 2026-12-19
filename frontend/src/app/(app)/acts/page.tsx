"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card, ErrorText, Loading, formatDate } from "@/components/ui";
import { api, type ActOut } from "@/lib/api";
import { inForceLabels, label, parseQualityLabels, textKindLabels } from "@/lib/labels";

export default function ActsPage() {
  const [acts, setActs] = useState<ActOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .acts()
      .then((p) => setActs(p.items))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  if (error) return <ErrorText error={error} />;
  if (!acts) return <Loading />;

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Akty prawne</h1>
      {!acts.length && (
        <p className="text-sm text-slate-500">
          Brak aktów. Uruchom synchronizację na stronie <Link href="/analyses" className="text-blue-700">Analizy</Link>.
        </p>
      )}
      {acts.map((act) => (
        <Card key={act.id}>
          <Link href={`/acts/${act.id}`} className="font-medium text-blue-700 hover:underline">
            {act.short_title ?? act.title}
          </Link>
          <p className="text-xs text-slate-500">
            {act.eli_identifier} · {label(inForceLabels, act.in_force)} · {act.source_status}
          </p>
          <ul className="mt-2 text-sm">
            {act.versions.filter((v) => v.is_current).map((v) => (
              <li key={v.id}>
                {label(textKindLabels, v.text_kind)} ({v.source_eli}, od {formatDate(v.valid_from)}):{" "}
                {v.parse_quality ? label(parseQualityLabels, v.parse_quality) : "nie sparsowano"}
              </li>
            ))}
          </ul>
        </Card>
      ))}
    </section>
  );
}
