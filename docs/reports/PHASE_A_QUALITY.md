# Raport jakości Fazy A (A-11)

**Stan:** wersja wstępna, 2026-12-19. Metryki bez modelu językowego są zmierzone. Metryki z LLM czekają na pierwsze uruchomienie z prawdziwymi kluczami i na zatwierdzenie Golden Dataset przez właściciela.

**Wersje:** workflow `phase-a-1`, parser `eli-html-2`, prompty z `config/analysis.yaml` (`prompts`), modele z [ADR-0007](../ADR/0007-phase-a-models-and-cost.md).

**Teksty:** najnowsze teksty jednolite w HTML (2024 r.), więc wszystkie wyniki są częściowe ([ADR-0003](../ADR/0003-act-version-model.md)). CONFIRMED zamienia się na LIKELY, a TOP 10 zostaje puste do czasu obsługi tekstów PDF.

## 1. Korpus i parser

| Akt | Tekst | Artykuły (parser = struct API) | Jakość |
|---|---|---:|---|
| Prawo budowlane (DU/1994/414) | DU/2024/725 | 233 | OK |
| KPA (DU/1960/168) | DU/2024/572 | 304 | OK |
| Gospodarka nieruchomościami (DU/1997/741) | DU/2024/1145 | 305 | OK |
| Samorząd gminny (DU/1990/95) | DU/2024/1465 | 166 | OK |
| Ochrona zabytków (DU/2003/1568) | DU/2024/1292 | 178 | OK |
| Planowanie przestrzenne (DU/2003/717) | DU/2024/1130 | 146 | OK |

Razem 8 474 jednostek redakcyjnych. Poprawka parsera w M3: ustęp bez numeru (`data-id="pass_"`) jest doklejany do poprzedniej jednostki (reguła 9 w [DATA_SOURCES.md](../DATA_SOURCES.md)).

Znany defekt źródła: w HTML Prawa budowlanego art. 57 ust. 1 pkt 6a jest sklejony z pkt 6 w jednym elemencie. Parser tego nie naprawia (nie zgaduje struktury), a Golden Dataset ma ten przypadek jako negatywny (GD-0005).

## 2. Odesłania (BROKEN_REFERENCE, etap reguł)

| Status odesłania | Liczba |
|---|---:|
| RESOLVED | 3 443 |
| ACT_OUTSIDE_CORPUS | 296 |
| UNRESOLVED | 110 |
| TARGET_MISSING | 6 |
| TARGET_REPEALED | 1 |

Kandydatów do oceny modelu: 7 (przed regułą „po łańcuchu stoi nazwa innego aktu” było 20). Ręczny przegląd 7 kandydatów (Golden Dataset GD-0001..0006):

- 3 prawdopodobnie prawdziwe wady (PB art. 33 ust. 5, PB art. 84ab pkt 1, planowanie art. 67c ust. 5);
- 3 fałszywe alarmy reguł, które ma odrzucić model: przepis o wejściu w życie (USG art. 103), defekt HTML (PB art. 57 ust. 1bb) i odesłanie do ustawy o ochronie przyrody błędnie powiązane z ustawą o zabytkach (planowanie art. 38a ust. 6 pkt 3).

Precyzja samych reguł na tych 7 kandydatach to ok. 50%, więc ocena modelu i Reviewer są potrzebne.

## 3. Definicje legalne (A-04)

- Wyodrębnione definicje: 112 (KPA 6, USG 2, PB 24, UGN 27, zabytki 15, planowanie 38).
- Recall na ręcznie sprawdzonych słowniczkach: 100% (109 z 109, test `test_definitions.py`).
- Par do porównania: 25. 3 pary z tego samego lematu (teren zamknięty, roboty budowlane, działka budowlana), 22 z podobieństwa embeddingów. W teście pary z embeddingów pochodzą z atrapy wektorów i nic nie mówią o jakości; z prawdziwym modelem embeddingów ich liczba i trafność będą inne.

## 4. Koszt

| | Szacunek | Źródło |
|---|---:|---|
| Pierwsza pełna analiza 6 aktów | ~0,40 USD | ADR-0007, pomiar rozmiaru promptów |
| Powtórna analiza bez zmian w przepisach | 0 USD | cache `ai_call` |
| Ewaluacja na Golden Dataset (`make eval`) | 0 USD | czyta tylko bazę; płaci się za samo uruchomienie analizy |

Rzeczywisty koszt pierwszego uruchomienia: _do uzupełnienia_ (widżet budżetu na pulpicie, `analysis_run.token_usage`).

## 5. Golden Dataset (A-10)

21 proponowanych przypadków w `backend/tests/golden/`: BROKEN_REFERENCE 14 (3 pozytywne, 11 negatywnych), DEFINITION_INCONSISTENCY 7 (1 pozytywny, 6 negatywnych). Negatywnych jest 16 z 21, czyli więcej niż wymagana 1/3. Wszystkie mają `status: PROPOSED` i `reviewed_by: null`: oczekiwany wynik zatwierdza właściciel (zmiana na `status: APPROVED`, `reviewed_by: owner`).

Pozytywnych przypadków jest tylko 4, więc Recall będzie mierzony z dużą niepewnością. Warto, żeby właściciel dodał znane z praktyki niespójności definicji lub nieaktualne odesłania w tych 6 ustawach.

## 6. Metryki z LLM

_Do uzupełnienia po pierwszym uruchomieniu (`make eval`, wynik w `backend/tests/golden/results/`)._

| Metryka | Wartość |
|---|---|
| Precision (zgłoszone: CONFIRMED + LIKELY + NEEDS_HUMAN_REVIEW) | – |
| Recall | – |
| F1 | – |
| False Positive Rate | – |
| Precision dla CONFIRMED | nie do zmierzenia, dopóki wyniki są częściowe |
| Poprawność cytatów (VERIFIED / wszystkie) | – |
| Stabilność ocen (`--stability`, różnica ≤ 1 pkt) | – |

## 7. Przykłady błędów

_Do uzupełnienia na podstawie przypadków, w których wynik modelu różni się od Golden Dataset._

## 8. Rekomendacja co do Fazy B

_Do uzupełnienia._ Wstępnie: przed Fazą B trzeba obsłużyć najnowsze teksty jednolite w PDF (ADR-0003). Bez tego żaden problem nie dostanie statusu CONFIRMED, a TOP 10 zostaje puste.
