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

export const analysisStatusLabels: Record<string, string> = {
  QUEUED: "W kolejce",
  RUNNING: "W trakcie",
  SUCCEEDED: "Zakończona",
  FAILED: "Błąd",
  STOPPED_BUDGET: "Zatrzymana (budżet)",
};

export const resolutionStatusLabels: Record<string, string> = {
  RESOLVED: "Rozwiązane",
  TARGET_MISSING: "Brak jednostki docelowej",
  TARGET_REPEALED: "Jednostka docelowa uchylona",
  ACT_OUTSIDE_CORPUS: "Akt spoza korpusu",
  UNRESOLVED: "Nierozstrzygnięte",
};

export const referenceTypeLabels: Record<string, string> = {
  INTERNAL: "Wewnętrzne",
  EXTERNAL: "Zewnętrzne",
  DYNAMIC: "Dynamiczne",
  STATIC: "Statyczne",
  BLANKET: "Blankietowe",
  DELEGATION: "Delegacja",
};

export const textKindLabels: Record<string, string> = {
  ORIGINAL: "Tekst pierwotny",
  CONSOLIDATED: "Tekst jednolity",
  UNIFIED: "Tekst ujednolicony (nieurzędowy)",
};

export const parseQualityLabels: Record<string, string> = {
  OK: "Poprawne",
  DEGRADED: "Częściowo poprawne",
  FAILED: "Nieudane",
};

export const ingestionStatusLabels: Record<string, string> = {
  FETCHED: "Pobrany",
  PARSED: "Sparsowany",
  NO_HTML_TEXT: "Brak treści HTML",
  FAILED: "Błąd",
};

export const inForceLabels: Record<string, string> = {
  IN_FORCE: "Obowiązuje",
  NOT_IN_FORCE: "Nie obowiązuje",
  UNKNOWN: "Nieznany",
};

export const evidenceRoleLabels: Record<string, string> = {
  SOURCE: "Przepis źródłowy",
  COMPARED: "Przepis porównywany",
  DEFINITION: "Definicja",
  REFERENCE_TARGET: "Cel odesłania",
  TRANSITIONAL: "Przepis przejściowy",
};

export const quoteStatusLabels: Record<string, string> = {
  VERIFIED: "Cytat zweryfikowany",
  NOT_FOUND: "Cytat niezweryfikowany",
};

export const changedByLabels: Record<string, string> = {
  USER: "Użytkownik",
  REVIEWER: "Reviewer",
  SYSTEM: "System",
};

export const reviewConclusionLabels: Record<string, string> = {
  CONFIRMED: "Potwierdzony",
  LIKELY: "Prawdopodobny",
  PLAUSIBLE: "Możliwy",
  UNCONFIRMED: "Niepotwierdzony",
  NEEDS_HUMAN_REVIEW: "Wymaga oceny człowieka",
  REJECTED: "Odrzucony",
};

export const provisionTypeLabels: Record<string, string> = {
  ACT: "Akt",
  BOOK: "Księga",
  PART: "Część",
  TITLE: "Tytuł",
  DIVISION: "Dział",
  CHAPTER: "Rozdział",
  SUBCHAPTER: "Oddział",
  ARTICLE: "Artykuł",
  SECTION: "Paragraf",
  PARAGRAPH: "Ustęp",
  POINT: "Punkt",
  LETTER: "Litera",
  INDENT: "Tiret",
  ANNEX: "Załącznik",
  UNKNOWN: "Nierozpoznana jednostka",
};

export function label(dictionary: Record<string, string>, value: string): string {
  return dictionary[value] ?? value;
}

export const analysisTypeLabels: Record<string, string> = {
  PHASE_A: "Pełna Faza A (odesłania i definicje)",
  BROKEN_REFERENCE: "Odesłania",
  DEFINITION_INCONSISTENCY: "Definicje",
};

export const reviewTypeLabels: Record<string, string> = {
  RULE: "Reguła",
  ASSESSMENT: "Ocena kandydata (model)",
  LEGAL_REVIEW: "Legal Reviewer",
};

export const assessmentLabels: Record<string, string> = {
  BROKEN: "Odesłanie błędne",
  NOT_BROKEN: "Odesłanie poprawne",
  UNCERTAIN: "Niepewne",
  INCONSISTENT: "Definicje niespójne",
  CONSISTENT: "Definicje spójne",
};

export const scopeOverlapLabels: Record<string, string> = {
  OVERLAPPING: "Zakresy się pokrywają",
  PARTIALLY_OVERLAPPING: "Zakresy częściowo się pokrywają",
  SEPARATE: "Zakresy rozłączne",
  UNCLEAR: "Nie da się ustalić",
};
