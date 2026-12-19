"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Badge, Card, ErrorText, Loading, formatDate, formatDateTime } from "@/components/ui";
import {
  api,
  type EvidenceOut,
  type HistoryOut,
  type IssueDetailOut,
  type ReviewOut,
  provisionHref,
} from "@/lib/api";
import {
  changedByLabels,
  evidenceRoleLabels,
  issueStatusLabels,
  issueTypeLabels,
  label,
  quoteStatusLabels,
  resolutionStatusLabels,
  reviewConclusionLabels,
} from "@/lib/labels";

const USER_STATUSES = ["CONFIRMED", "LIKELY", "NEEDS_HUMAN_REVIEW", "REJECTED"];
const SCORE_FIELDS = [
  ["legal_impact_score", "Skutki prawne i społeczne"],
  ["scope_score", "Zasięg"],
  ["rights_score", "Prawa obywatelskie"],
  ["ambiguity_score", "Niepewność prawna"],
  ["likelihood_score", "Ryzyko wystąpienia"],
  ["urgency_score", "Pilność"],
] as const;

export default function IssuePage() {
  const { id } = useParams<{ id: string }>();
  const [issue, setIssue] = useState<IssueDetailOut | null>(null);
  const [evidence, setEvidence] = useState<EvidenceOut[]>([]);
  const [reviews, setReviews] = useState<ReviewOut[]>([]);
  const [history, setHistory] = useState<HistoryOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [reason, setReason] = useState("");

  const load = useCallback(
    () =>
      Promise.all([api.issue(id), api.evidence(id), api.reviews(id), api.history(id)])
        .then(([i, e, r, h]) => {
          setIssue(i);
          setEvidence(e);
          setReviews(r);
          setHistory(h);
        })
        .catch((e) => setError(e instanceof Error ? e.message : String(e))),
    [id],
  );

  useEffect(() => {
    load();
  }, [load]);

  async function changeStatus(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await api.setIssueStatus(id, status, reason);
      setReason("");
      setStatus("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  if (!issue) return error ? <ErrorText error={error} /> : <Loading />;
  const details = issue.details as Record<string, string | null>;

  return (
    <section className="space-y-4">
      <Link href="/issues" className="text-sm text-blue-700 hover:underline">
        ← Problemy
      </Link>
      <div>
        <h1 className="text-2xl font-semibold">{issue.title}</h1>
        <div className="mt-2 flex flex-wrap gap-2 text-sm">
          <Badge tone="blue">{label(issueTypeLabels, issue.issue_type)}</Badge>
          <Badge tone="amber">{label(issueStatusLabels, issue.status)}</Badge>
          <Badge>
            Priorytet {issue.priority_score.toFixed(1)} ({issue.priority_class})
          </Badge>
          <Badge>Pewność {issue.confidence_score.toFixed(0)}</Badge>
          {issue.is_partial && <Badge tone="red">Analiza częściowa</Badge>}
        </div>
      </div>

      <Card className="space-y-2 text-sm">
        <p>{issue.description}</p>
        <p className="text-slate-500">
          Stan prawny: {formatDate(issue.legal_as_of)} · Wykryto: {formatDateTime(issue.first_detected_at)} ·
          Ostatnio: {formatDateTime(issue.last_detected_at)}
        </p>
        {details.resolution_status && (
          <p className="text-slate-500">
            Odesłanie „{details.reference_text}”: {label(resolutionStatusLabels, details.resolution_status)}
            {details.target_logical_id ? ` (${details.target_logical_id})` : ""}
          </p>
        )}
        <p className="text-slate-500">
          Akty:{" "}
          {issue.acts.map((a, i) => (
            <span key={a.id}>
              {i > 0 && ", "}
              <Link href={`/acts/${a.id}`} className="text-blue-700 hover:underline">
                {a.short_title ?? a.eli_identifier}
              </Link>
            </span>
          ))}
        </p>
        {issue.reviewer_summary && <p className="text-amber-800">{issue.reviewer_summary}</p>}
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Dowody i cytaty</h2>
        <ul className="space-y-3">
          {evidence.map((ev) => (
            <li key={ev.id} className="text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{label(evidenceRoleLabels, ev.role)}</span>
                {ev.act_id ? (
                  <Link href={provisionHref(ev.act_id, ev.logical_provision_id)} className="text-blue-700 hover:underline">
                    {ev.logical_provision_id}
                  </Link>
                ) : (
                  <span>{ev.logical_provision_id}</span>
                )}
                <Badge tone={ev.quote_status === "VERIFIED" ? "green" : "red"}>
                  {label(quoteStatusLabels, ev.quote_status)}
                </Badge>
              </div>
              <blockquote className="mt-1 border-l-4 border-slate-300 pl-3 text-slate-700">{ev.quoted_text}</blockquote>
              <p className="mt-1 text-xs text-slate-500">
                {ev.explanation} Wersja: {ev.version_identifier ?? "–"}, od {formatDate(ev.version_valid_from)}.{" "}
                {ev.source_url && (
                  <a href={ev.source_url} target="_blank" rel="noreferrer" className="text-blue-700 hover:underline">
                    Źródło
                  </a>
                )}
              </p>
            </li>
          ))}
        </ul>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h2 className="mb-2 font-semibold">Oceny cząstkowe</h2>
          <ul className="space-y-1 text-sm">
            {SCORE_FIELDS.map(([field, title]) => (
              <li key={field} className="flex justify-between">
                <span>{title}</span>
                <span className="font-medium">{issue[field]}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-500">{Object.values(issue.score_rationales)[0] as string}</p>
        </Card>
        <Card>
          <h2 className="mb-2 font-semibold">Weryfikacja</h2>
          {reviews.map((r) => (
            <div key={r.id} className="mb-3 text-sm">
              <p className="font-medium">
                {label(reviewConclusionLabels, r.conclusion)} · {formatDateTime(r.created_at)}
              </p>
              <p className="text-slate-600">{r.reasoning}</p>
              {r.opposing_arguments.length > 0 && (
                <ul className="mt-1 list-disc pl-5 text-xs text-slate-500">
                  {r.opposing_arguments.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              )}
            </div>
          )).slice(0, 3)}
        </Card>
      </div>

      <Card>
        <h2 className="mb-2 font-semibold">Historia statusu</h2>
        <ul className="space-y-1 text-sm">
          {history.map((h) => (
            <li key={h.id}>
              {formatDateTime(h.changed_at)}: {h.old_status ? label(issueStatusLabels, h.old_status) + " → " : ""}
              <span className="font-medium">{label(issueStatusLabels, h.new_status)}</span> (
              {label(changedByLabels, h.changed_by)}) – {h.change_reason}
            </li>
          ))}
        </ul>
        <form onSubmit={changeStatus} className="mt-4 flex flex-wrap items-end gap-2 text-sm">
          <label className="flex flex-col">
            <span className="text-slate-500">Nowy status</span>
            <select
              className="rounded border border-slate-300 px-2 py-1"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              required
            >
              <option value="">wybierz</option>
              {USER_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {label(issueStatusLabels, s)}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-1 flex-col">
            <span className="text-slate-500">Powód</span>
            <input
              className="rounded border border-slate-300 px-2 py-1"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              minLength={3}
              required
            />
          </label>
          <button type="submit" className="rounded bg-slate-900 px-3 py-1.5 text-white">
            Zmień status
          </button>
        </form>
        <ErrorText error={error} />
      </Card>
    </section>
  );
}
