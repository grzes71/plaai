# ADR-0002: Faza A PoC obejmuje BROKEN_REFERENCE i DEFINITION_INCONSISTENCY

**Status:** Przyjęta
**Data:** 2026-12-16

## Kontekst

Specyfikacja 1.0 wymagała co najmniej czterech typów analiz bez wskazania, których. Projekt realizuje jedna osoba, z budżetem OpenAI 10 USD miesięcznie i bez stałego wsparcia prawnika przy ocenie wyników.

## Decyzja

Pierwsza faza PoC obejmuje dwie analizy:

- BROKEN_REFERENCE – kandydaci wybierani regułami na grafie odesłań, LLM tylko ocenia;
- DEFINITION_INCONSISTENCY – kandydaci wybierani przez grupowanie definicji legalnych, LLM porównuje zakresy.

Pozostałe analizy wchodzą w Fazie B, po osiągnięciu kryteriów jakości Fazy A.

## Konsekwencje

- Faza A daje działający przekrój end-to-end przy niskim koszcie.
- Wyniki obu analiz da się w dużej części sprawdzić bez specjalistycznej opinii prawnej.
- Conflict Detector i Gap Analyzer, najbardziej wartościowe i najtrudniejsze, powstają później.

## Rozważane alternatywy

- Cztery analizy od razu: wyższe koszty, trudniejsza ocena jakości, dłuższy czas do pierwszego działającego wyniku.
