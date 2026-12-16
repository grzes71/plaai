# Testowanie i walidacja jakości

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

Jakość systemu nie może być mierzona liczbą wygenerowanych problemów.

Priorytetem jest precyzja.

## Testy jednostkowe

Obejmują:

- parser;
- normalizację;
- ekstrakcję odesłań;
- rozpoznawanie definicji;
- wersjonowanie;
- scoring;
- walidację cytatów;
- walidację statusów.

## Testy integracyjne

Obejmują:

- pobieranie aktu;
- zapis do PostgreSQL;
- odtworzenie wersji;
- budowanie relacji;
- uruchamianie workflow;
- zapis wyników;
- odczyt przez REST API.

Testy integracyjne i jednostkowe nie wywołują prawdziwego API providera AI ani ELI API. Używają nagranych odpowiedzi (fixtures) oznaczonych jako dane testowe. Nagrania odpowiedzi ELI API są prawdziwymi odpowiedziami źródła z datą pobrania.

## Zestaw testowy parsera

Zestaw testowy parsera to 5 aktów z korpusu Fazy A z ręcznie sprawdzoną liczbą artykułów i ustępów oraz co najmniej 30 ręcznie opisanych jednostek (pełna ścieżka i tekst). Kryterium Fazy A: co najmniej 98% artykułów i 95% ustępów rozpoznanych poprawnie.

## Golden Dataset

Należy przygotować zestaw referencyjny zawierający:

1. Rzeczywiste, znane problemy legislacyjne.
2. Przepisy z różnymi definicjami tego samego pojęcia.
3. Przykłady pozornych sprzeczności.
4. Nieaktualne odesłania.
5. Przepisy, których znaczenie wyjaśnia orzecznictwo.
6. Przepisy poprawione nowelizacją.
7. Przykłady prawidłowych regulacji, które nie powinny zostać uznane za wadliwe.

Każdy przypadek powinien mieć oczekiwany wynik oceniony przez człowieka.

Golden Dataset Fazy A:

- 20–30 przypadków dla BROKEN_REFERENCE i DEFINITION_INCONSISTENCY, w tym co najmniej 1/3 przypadków negatywnych (prawidłowe regulacje, które nie powinny zostać zgłoszone);
- przygotowuje go właściciel projektu; agent AI może proponować kandydatów, ale oczekiwany wynik zatwierdza człowiek;
- przypadki są przechowywane jako pliki YAML w `backend/tests/golden/`.

Format przypadku:

```yaml
id: GD-0001
issue_type: BROKEN_REFERENCE
expected: POSITIVE          # POSITIVE | NEGATIVE
legal_as_of: 2026-12-01
provisions:
  - DU/RRRR/POZ:art-N:ust-M  # identyfikatory zweryfikowane w źródle
rationale: Uzasadnienie oczekiwanego wyniku
source: Skąd wiadomo, że to problem (np. publikacja, orzeczenie)
reviewed_by: owner
```

Pełny Golden Dataset (pozostałe typy) powstaje w Fazie B.

## Metryki

Wymagane metryki:

- Precision;
- Recall;
- F1;
- False Positive Rate;
- poprawność cytatów;
- poprawność identyfikacji wersji;
- zgodność ocen priorytetu;
- stabilność wyników między uruchomieniami.

Najważniejszym wskaźnikiem PoC powinna być Precision dla problemów oznaczonych jako CONFIRMED.

Recall należy mierzyć osobno, aby nie ukrywać problemów pominiętych przez system.

## Testy regresyjne

Każda zmiana:

- promptu;
- modelu;
- parsera;
- algorytmu scoringu;
- workflow;

powinna być oceniana na tym samym Golden Dataset.

Wyniki należy porównywać z poprzednią wersją.

Uruchomienia regresyjne na Golden Dataset zużywają budżet AI i są uruchamiane ręcznie, nie w każdym CI. Koszt jednego uruchomienia regresji musi być zapisany w raporcie.
