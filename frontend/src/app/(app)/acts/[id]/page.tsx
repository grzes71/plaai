"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Badge, Card, ErrorText, IssueTable, Loading, formatDate } from "@/components/ui";
import { api, type IssueOut, type ProvisionOut, type StructureOut, provisionAnchor } from "@/lib/api";
import {
  inForceLabels,
  ingestionStatusLabels,
  label,
  parseQualityLabels,
  resolutionStatusLabels,
  textKindLabels,
} from "@/lib/labels";

const STRUCTURAL = new Set(["ACT", "BOOK", "PART", "TITLE", "DIVISION", "CHAPTER", "SUBCHAPTER", "ANNEX"]);

export default function ActPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<StructureOut | null>(null);
  const [issues, setIssues] = useState<IssueOut[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.actStructure(id), api.issues({ act_id: id })])
      .then(([structure, page]) => {
        setData(structure);
        setIssues(page.items);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [id]);

  useEffect(() => {
    if (!data || !window.location.hash) return;
    const target = document.getElementById(window.location.hash.slice(1));
    target?.scrollIntoView({ block: "center" });
  }, [data]);

  const depth = useMemo(() => {
    const byId = new Map(data?.provisions.map((p) => [p.id, p]) ?? []);
    const cache = new Map<string, number>();
    const get = (p: ProvisionOut): number => {
      if (cache.has(p.id)) return cache.get(p.id)!;
      const parent = p.parent_id ? byId.get(p.parent_id) : undefined;
      const d = parent ? get(parent) + 1 : 0;
      cache.set(p.id, d);
      return d;
    };
    return get;
  }, [data]);

  if (error) return <ErrorText error={error} />;
  if (!data) return <Loading />;
  const { act, version } = data;
  const report = (data.parse_report ?? {}) as Record<string, unknown>;
  const selection = (act.version_selection ?? {}) as Record<string, unknown>;

  return (
    <section className="space-y-4">
      <Link href="/acts" className="text-sm text-blue-700 hover:underline">
        ← Akty prawne
      </Link>
      <h1 className="text-2xl font-semibold">{act.title}</h1>
      <Card className="grid gap-1 text-sm md:grid-cols-2">
        <p>ELI: {act.eli_identifier}</p>
        <p>Status: {label(inForceLabels, act.in_force)} ({act.source_status})</p>
        <p>Ogłoszenie: {formatDate(act.promulgation_date)}</p>
        <p>Wejście w życie: {formatDate(act.effective_from)}</p>
        <p>
          Źródło:{" "}
          <a href={act.source_url} target="_blank" rel="noreferrer" className="text-blue-700 hover:underline">
            ELI API Sejmu
          </a>
        </p>
        {Boolean(selection.partial) && (
          <p className="text-amber-800">
            Analiza częściowa: nowsze teksty jednolite bez HTML ({String(selection.skipped_without_html)}).
          </p>
        )}
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Wersje</h2>
        <ul className="text-sm">
          {act.versions.map((v) => (
            <li key={v.id} className={v.id === version?.id ? "font-medium" : ""}>
              {label(textKindLabels, v.text_kind)} {v.source_eli} · od {formatDate(v.valid_from)} ·{" "}
              {label(ingestionStatusLabels, v.ingestion_status)}
              {v.parse_quality ? ` · ${label(parseQualityLabels, v.parse_quality)}` : ""}
              {v.id === version?.id ? " · analizowana" : ""}
              {!v.is_current ? " · historyczna" : ""}
            </li>
          ))}
        </ul>
        {version && (
          <p className="mt-2 text-xs text-slate-500">
            Parser: artykuły {String(report.articles)} (struct: {String(report.struct_articles)}), jednostki{" "}
            {String(report.units_total)}, nierozpoznane {String(report.unrecognized_units)}.
          </p>
        )}
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Wykryte problemy</h2>
        {issues.length ? <IssueTable issues={issues} /> : <p className="text-sm text-slate-500">Brak.</p>}
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Treść i struktura</h2>
        <div className="space-y-1 text-sm">
          {data.provisions.map((p) => (
            <div
              key={p.id}
              id={provisionAnchor(p.logical_provision_id)}
              data-logical-id={p.logical_provision_id}
              className="scroll-mt-20 target:bg-yellow-50"
              style={{ paddingLeft: `${Math.max(depth(p) - 1, 0) * 1.25}rem` }}
            >
              <p className={STRUCTURAL.has(p.provision_type) ? "pt-3 font-semibold" : p.is_repealed ? "text-slate-400" : ""}>
                {p.original_text}
              </p>
              {p.references.some((r) => r.resolution_status !== "RESOLVED") && (
                <p className="flex flex-wrap gap-1">
                  {p.references
                    .filter((r) => r.resolution_status !== "RESOLVED")
                    .map((r, i) => (
                      <Badge
                        key={i}
                        tone={r.resolution_status.startsWith("TARGET") ? "red" : "slate"}
                      >
                        {r.reference_text}: {label(resolutionStatusLabels, r.resolution_status)}
                      </Badge>
                    ))}
                </p>
              )}
            </div>
          ))}
        </div>
      </Card>
    </section>
  );
}
