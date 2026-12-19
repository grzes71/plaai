"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Badge, Card, ErrorText, Loading, formatDate, formatDateTime } from "@/components/ui";
import { api, type EvidenceOut, type HistoryOut, type IssueDetailOut, type ReviewOut, provisionHref } from "@/lib/api";
import {
  changedByLabels,
  evidenceRoleLabels,
  issueStatusLabels,
  issueTypeLabels,
  label,
  quoteStatusLabels,
  resolutionStatusLabels,
  reviewConclusionLabels,
  reviewTypeLabels,
  assessmentLabels,
  scopeOverlapLabels,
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
  const legal = reviews.find((r) => r.review_type === "LEGAL_REVIEW");
  const supporting = legal ? legal.supporting_arguments : (reviews[0]?.supporting_arguments ?? []);
  const opposing = Array.from(
    new Set([...(legal?.opposing_arguments ?? []), ...((issue.details.counter_arguments as string[]) ?? [])]),
  );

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
          Stan prawny: {formatDate(issue.legal_as_of)} · Wykryto: {formatDateTime(issue.first_detected_at)} · Ostatnio:{" "}
          {formatDateTime(issue.last_detected_at)}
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
                  <Link
                    href={provisionHref(ev.act_id, ev.logical_provision_id)}
                    className="text-blue-700 hover:underline"
                  >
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

      {issue.issue_type === "DEFINITION_INCONSISTENCY" && <DefinitionDetails details={issue.details} />}

      <Card>
        <h2 className="mb-2 font-semibold">Argumenty za i przeciw</h2>
        <div className="grid gap-4 text-sm md:grid-cols-2">
          <div>
            <h3 className="font-medium">Za istnieniem problemu</h3>
            <ArgumentList items={supporting} empty="Brak argumentów." />
          </div>
          <div>
            <h3 className="font-medium">Przeciw</h3>
            <ArgumentList items={opposing} empty="Brak argumentów." />
          </div>
        </div>
        {typeof issue.details.potential_consequence === "string" && issue.details.potential_consequence && (
          <p className="mt-3 text-sm">
            <span className="font-medium">Możliwe konsekwencje: </span>
            {issue.details.potential_consequence}
          </p>
        )}
        {issue.proposed_solution && (
          <p className="mt-2 text-sm">
            <span className="font-medium">Propozycja rozwiązania (sugestia AI, nie projekt legislacyjny): </span>
            {issue.proposed_solution}
          </p>
        )}
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <h2 className="mb-2 font-semibold">Oceny cząstkowe</h2>
          <ul className="space-y-2 text-sm">
            {SCORE_FIELDS.map(([field, title]) => (
              <li key={field}>
                <div className="flex justify-between">
                  <span>{title}</span>
                  <span className="font-medium">{issue[field]}</span>
                </div>
                <p className="text-xs text-slate-500">
                  {String(issue.score_rationales[field.replace("_score", "")] ?? "")}
                </p>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <h2 className="mb-2 font-semibold">Weryfikacja</h2>
          {reviews.slice(0, 4).map((r) => (
            <ReviewBlock key={r.id} review={r} />
          ))}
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

function ArgumentList({ items, empty }: { items: string[]; empty: string }) {
  if (!items.length) return <p className="text-slate-500">{empty}</p>;
  return (
    <ul className="mt-1 list-disc space-y-1 pl-5 text-slate-700">
      {items.map((a) => (
        <li key={a}>{a}</li>
      ))}
    </ul>
  );
}

type CitedQuote = {
  logical_provision_id: string;
  quoted_text: string;
  explanation?: string;
};

function ReviewBlock({ review }: { review: ReviewOut }) {
  const details = review.details as Record<string, unknown>;
  const cited = (details.cited_evidence as CitedQuote[] | undefined) ?? [];
  const conclusion =
    review.review_type === "ASSESSMENT"
      ? label(assessmentLabels, review.conclusion)
      : label(reviewConclusionLabels, review.conclusion);
  return (
    <div className="mb-4 text-sm" data-testid="review">
      <p className="font-medium">
        {label(reviewTypeLabels, review.review_type)}: {conclusion}
      </p>
      <p className="text-xs text-slate-500">
        {formatDateTime(review.created_at)}
        {review.model_name ? ` · ${review.model_name}` : ""}
        {review.prompt_version ? ` · ${review.prompt_version}` : ""}
      </p>
      <p className="mt-1 text-slate-600">{review.reasoning}</p>
      {cited.length > 0 && (
        <ul className="mt-1 space-y-1 text-xs">
          {cited.map((q) => (
            <li key={q.logical_provision_id + q.quoted_text}>
              <span className="font-medium">{q.logical_provision_id}</span>: „{q.quoted_text}”
              {q.explanation ? ` – ${q.explanation}` : ""}
            </li>
          ))}
        </ul>
      )}
      {typeof details.exceptions_checked === "string" && details.exceptions_checked && (
        <p className="mt-1 text-xs text-slate-500">Sprawdzone wyjątki: {details.exceptions_checked}</p>
      )}
      {typeof details.further_verification === "string" && details.further_verification && (
        <p className="mt-1 text-xs text-slate-500">Dalsza weryfikacja: {details.further_verification}</p>
      )}
      {typeof details.note === "string" && details.note && (
        <p className="mt-1 text-xs text-amber-800">{details.note}</p>
      )}
    </div>
  );
}

function DefinitionDetails({ details }: { details: Record<string, unknown> }) {
  const scope = details.scope_comparison as { overlap?: string; explanation?: string } | undefined;
  const differences = (details.differences as string[] | undefined) ?? [];
  return (
    <Card className="text-sm">
      <h2 className="mb-2 font-semibold">Porównanie definicji</h2>
      <p>
        Terminy: „{String(details.term ?? "")}” i „{String(details.compared_term ?? "")}” · powód porównania:{" "}
        {String(details.pair_reason ?? "")}
      </p>
      {scope && (
        <p className="mt-1">
          <span className="font-medium">{label(scopeOverlapLabels, scope.overlap ?? "")}: </span>
          {scope.explanation}
        </p>
      )}
      {differences.length > 0 && (
        <>
          <h3 className="mt-2 font-medium">Różnice zakresu</h3>
          <ArgumentList items={differences} empty="" />
        </>
      )}
    </Card>
  );
}
