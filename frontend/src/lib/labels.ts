// Polish UI labels for backend enum values (docs/DEVELOPMENT_RULES.md, "Język").
// Every enum shown in the UI is translated here and nowhere else.

export const jobStatusLabels: Record<string, string> = {
  QUEUED: "W kolejce",
  RUNNING: "W trakcie",
  SUCCEEDED: "Zakończone",
  FAILED: "Błąd",
};

export const issueStatusLabels: Record<string, string> = {
  NEW: "Nowy",
  UNDER_REVIEW: "W weryfikacji",
  CONFIRMED: "Potwierdzony",
  LIKELY: "Prawdopodobny",
  NEEDS_HUMAN_REVIEW: "Wymaga oceny człowieka",
  REJECTED: "Odrzucony",
  RESOLVED: "Naprawiony nowelizacją",
  STALE: "Nieaktualny",
};

export const issueTypeLabels: Record<string, string> = {
  BROKEN_REFERENCE: "Nieaktualne lub błędne odesłanie",
  DEFINITION_INCONSISTENCY: "Niespójność definicji",
  NORMATIVE_CONFLICT: "Potencjalna sprzeczność norm",
  LEGAL_GAP: "Potencjalna luka prawna",
  INCOMPLETE_PROCEDURE: "Niekompletna procedura",
  SANCTION_INCONSISTENCY: "Niespójność sankcji",
  TEMPORAL_INCONSISTENCY: "Niespójność czasowa",
  SCOPE_INCONSISTENCY: "Problem zakresu zastosowania",
  AMBIGUITY: "Wieloznaczność przepisu",
  LEGISLATIVE_TECHNIQUE: "Problem techniki legislacyjnej",
};

export function label(dictionary: Record<string, string>, value: string): string {
  return dictionary[value] ?? value;
}
