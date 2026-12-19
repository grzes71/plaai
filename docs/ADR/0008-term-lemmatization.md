# ADR-0008: Lematyzacja terminów definicji

**Status:** Przyjęta
**Data:** 2026-12-19
**Zadanie:** A-04

## Kontekst

Definicje w słownikach ustawowych mają terminy w miejscowniku („Ilekroć w ustawie jest mowa o obiekcie budowlanym”), a w innych ustawach w mianowniku („Użyte w ustawie określenia oznaczają: roboty budowlane”). Żeby porównać definicje z różnych aktów, potrzebna jest forma podstawowa (`term_lemma`).

## Decyzja

Biblioteka `simplemma` 2.0.0: czysty Python, bez modeli do pobrania w czasie działania, licencja MIT, słownik języka polskiego w pakiecie. Każde słowo terminu jest lematyzowane osobno, a lemat terminu to złączone lematy słów („obiekcie budowlanym” → „obiekt budowlany”).

Błędy lematyzacji (np. „remoncie” → „remonta”, „zamknięty” → „zamknąć”) kompensują dwie dodatkowe reguły wyboru par w Definition Analyzer:

1. terminy wielowyrazowe o tej samej liczbie słów, z co najmniej jednym identycznym słowem i podobieństwem pozostałych co najmniej 0,6 (`difflib`);
2. podobieństwo embeddingów terminów co najmniej `definitions.term_similarity_threshold` (domyślnie 0,86).

Pojedyncze słowa nie są porównywane w przybliżeniu, bo „budowa” i „budowla” to różne pojęcia.

## Konsekwencje

- Lematyzator działa w procesie, bez kosztu i bez sieci.
- Lemat jest kluczem grupowania, a nie poprawną formą językową; nie jest pokazywany jako tekst przepisu.
- Recall ekstrakcji definicji na słownikach ustawowych 6 aktów Fazy A: 100% (test `tests/unit/test_definitions.py`).

## Rozważane alternatywy

- Morfeusz 2: dokładniejszy, ale wymaga natywnej biblioteki i słowników, co komplikuje obraz Dockera.
- spaCy `pl_core_news`: duże modele (setki MB) i wolniejszy start workera.
- Tylko embeddingi terminów: wymagałyby providera embeddingów nawet do podstawowego grupowania.
