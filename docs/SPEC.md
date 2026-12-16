# Polish Legal Audit AI (PLAAI)

Specyfikacja funkcjonalna i techniczna – dokument główny.

**Wersja:** 1.1  
**Status:** Projektowa – źródło prawdy dla implementacji  
**Język aplikacji:** polski (interfejs i treści); nazwy pól, enumów i kodu po angielsku  
**Docelowe środowisko:** lokalne Docker Compose (development) oraz prywatny VPS (OVH) dla jednego użytkownika  
**Model AI:** dowolny provider z API zgodnym z OpenAI (np. OpenAI, DeepSeek, Gemini), wybierany w `.env` ([ADR-0006](ADR/0006-ai-provider-configuration.md))  
**Typ systemu:** wieloagentowa platforma do analizy polskiego prawa  
**Główny użytkownik:** właściciel projektu (jedno konto)

---

## Mapa dokumentacji

Specyfikacja jest podzielona na pliki tematyczne. W razie rozbieżności obowiązuje kolejność: ten plik, następnie plik tematyczny, następnie README.

| Plik | Zawartość |
|---|---|
| [SPEC.md](SPEC.md) | Cel, zakres PoC, zasady, plan etapów, kryteria ukończenia |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Komponenty, przepływ, stos, struktura repo, Docker Compose, zadania w tle, wymagania niefunkcjonalne |
| [DATA_SOURCES.md](DATA_SOURCES.md) | Źródło danych (ELI API Sejmu), model wersji, parsowanie, identyfikatory jednostek |
| [DATA_MODEL.md](DATA_MODEL.md) | Encje bazy danych |
| [AGENT_DESIGN.md](AGENT_DESIGN.md) | Typy problemów, agenci, wybór kandydatów, workflow, dowody, deduplikacja, budżet LLM, wersjonowanie promptów |
| [SCORING.md](SCORING.md) | Priority Score, Confidence Score, statusy problemów, reguły TOP 10 |
| [API_SPECIFICATION.md](API_SPECIFICATION.md) | REST API, uwierzytelnianie, format błędów |
| [FRONTEND.md](FRONTEND.md) | Widoki i zasady UI |
| [QUALITY.md](QUALITY.md) | Testy, Golden Dataset, metryki |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Wdrożenie na VPS |
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | Zadania Fazy A z kryteriami akceptacji |
| [DEVELOPMENT_RULES.md](DEVELOPMENT_RULES.md) | Zasady pracy agenta AI implementującego projekt |
| [ADR/](ADR/) | Zapisane decyzje architektoniczne (m.in. [ADR-0006](ADR/0006-ai-provider-configuration.md): provider AI) |

---

## Cel projektu

Polish Legal Audit AI (PLAAI) to system wspomagający automatyczną analizę polskiego systemu prawnego w celu identyfikowania potencjalnych wad legislacyjnych.

System ma analizować akty prawne, ich wzajemne relacje, zmiany w czasie oraz powiązania między przepisami.

Głównym zadaniem jest identyfikowanie:

1. Sprzeczności pomiędzy przepisami.
2. Niespójności terminologicznych i definicyjnych.
3. Niejasnych lub wieloznacznych sformułowań.
4. Potencjalnych luk prawnych.
5. Nieaktualnych lub błędnych odesłań.
6. Niekompletnych procedur.
7. Niespójności pomiędzy przesłankami odpowiedzialności a sankcjami.
8. Problemów wynikających z nowelizacji.
9. Niespójności między przepisami ogólnymi i szczególnymi.
10. Problemów związanych z przepisami przejściowymi i wejściem w życie.

System nie może automatycznie uznawać wykrytej niejednoznaczności za błąd legislacyjny.

Każde wykrycie jest początkowo hipotezą wymagającą weryfikacji.

### Główny rezultat biznesowy

Najważniejszym elementem aplikacji jest ranking:

**TOP 10 najważniejszych potencjalnych problemów legislacyjnych wymagających interwencji.**

Ranking powinien uwzględniać zarówno wagę problemu, jak i poziom pewności jego wykrycia.

Użytkownik powinien móc przejść od pozycji w rankingu do szczegółowej analizy, zobaczyć konkretne przepisy, ich brzmienie, uzasadnienie wykrycia i argumenty przeciwne.

### Granice odpowiedzialności systemu

PLAAI jest narzędziem analitycznym, a nie systemem wydającym wiążące opinie prawne.

System:
- nie zastępuje prawnika;
- nie rozstrzyga sporów interpretacyjnych;
- nie uznaje automatycznie przepisu za nieważny;
- nie utożsamia różnych definicji z automatyczną sprzecznością;
- nie traktuje braku znalezionego przepisu jako dowodu istnienia luki;
- nie publikuje hipotez jako potwierdzonych wad.

Każdy wynik musi mieć określony status epistemiczny i poziom pewności.

---

## Zakres pierwszej wersji – PoC

PoC jest realizowany w dwóch fazach. Faza A dostarcza działający przekrój end-to-end dla dwóch typów analiz. Faza B dodaje pozostałe analizy dopiero wtedy, gdy Faza A osiąga wymaganą jakość.

### Zakres prawny

Pierwsza wersja obejmuje 20–30 polskich ustaw z dziedzin: prawo karne, cywilne, postępowanie administracyjne i cywilne, prawo budowlane, samorządowe, pracy, podatkowe, ochrona zabytków, działalność gospodarcza.

Lista aktów jest przechowywana w manifeście `config/legal_corpus.yaml`, nie w kodzie. Manifest zawiera propozycję listy aktów. Identyfikatory ELI muszą zostać zweryfikowane w ELI API Sejmu przed włączeniem aktu (`enabled: true`). Nie wolno wpisywać identyfikatorów z pamięci.

Faza A korzysta z podzbioru 5–8 aktów oznaczonych `priority: 1`, wybranych tak, aby miały wzajemne odesłania i wspólne pojęcia.

### Zakres funkcjonalny – Faza A

- pobieranie aktów z ELI API Sejmu, metadane, treść i wersje (zob. [DATA_SOURCES.md](DATA_SOURCES.md));
- parsowanie struktury i rozpoznawanie jednostek redakcyjnych;
- ekstrakcja i rozwiązywanie odesłań;
- ekstrakcja definicji legalnych;
- analiza **BROKEN_REFERENCE** (nieaktualne i błędne odesłania);
- analiza **DEFINITION_INCONSISTENCY** (niespójności definicyjne);
- weryfikacja hipotez (Legal Reviewer) i automatyczna weryfikacja cytatów;
- Priority Score i Confidence Score liczone deterministycznie;
- dashboard TOP 10, karty problemów, historia analiz i zmian statusu;
- logowanie jednego użytkownika;
- wdrożenie na VPS;
- limit kosztów AI: **10 USD miesięcznie** (zob. [AGENT_DESIGN.md](AGENT_DESIGN.md#budżet-llm)).

Wybór tych dwóch analiz uzasadnia [ADR-0002](ADR/0002-poc-phase-a-analyses.md): da się je w dużej części sprawdzić kodem, są tanie i można ocenić ich wyniki bez opinii prawnika.

### Zakres funkcjonalny – Faza B

- NORMATIVE_CONFLICT (Conflict Detector);
- LEGAL_GAP i INCOMPLETE_PROCEDURE (Gap Analyzer);
- SANCTION_INCONSISTENCY (Sanction Analyzer);
- TEMPORAL_INCONSISTENCY (Temporal Analyzer);
- rozszerzenie korpusu do pełnych 20–30 ustaw.

Faza B zaczyna się, gdy Faza A spełnia kryteria jakości z [QUALITY.md](QUALITY.md).

### Funkcje poza zakresem PoC

- AMBIGUITY (wieloznaczność przepisu) jako osobny agent – typ istnieje w klasyfikacji, ale nie ma agenta w PoC;
- automatyczne generowanie projektów ustaw;
- automatyczne przesyłanie propozycji zmian do instytucji publicznych;
- pełna analiza orzecznictwa;
- prawo miejscowe i akty wykonawcze;
- automatyczne wydawanie opinii prawnych;
- system wieloużytkownikowy i RBAC;
- integracje z komercyjnymi bazami prawnymi;
- źródła ISAP i RCL (ELI API Sejmu jest jedynym źródłem PoC, zob. [ADR-0001](ADR/0001-legal-data-source.md)).

Architektura powinna jednak umożliwiać rozwijanie tych funkcji.

---

## Najważniejsze zasady projektowe – podsumowanie

1. **Źródło prawne jest ważniejsze niż odpowiedź modelu.**
2. **Cytat musi być weryfikowalny.**
3. **Wersja aktu i data obowiązywania są obowiązkowe.**
4. **Różnica w definicjach nie oznacza automatycznie sprzeczności.**
5. **Brak przepisu nie jest automatycznie luką prawną.**
6. **Każda hipoteza musi przejść próbę obalenia.**
7. **Priorytet i pewność są oddzielnymi wartościami.**
8. **Ranking wylicza deterministyczny kod.**
9. **Wyniki muszą być odtwarzalne.**
10. **System ma minimalizować fałszywe alarmy.**
11. **Wyniki wymagające interpretacji muszą być wyraźnie oznaczone.**
12. **Nie wolno przedstawiać danych przykładowych jako rzeczywistych.**

**Ostateczna wizja:** PLAAI ma być narzędziem, które systematycznie przeszukuje polski system prawny, wskazuje miejsca potencjalnych niespójności, przedstawia konkretne dowody i argumenty, a następnie pomaga ustalić, które problemy wymagają największej uwagi legislatora.

---

## Plan implementacji

Etapy są realizowane po kolei. Każdy kończy się działającą, przetestowaną funkcjonalnością. Szczegółowe zadania Fazy A i kryteria akceptacji zawiera [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

| Etap | Faza | Zakres | Rezultat |
|---|---|---|---|
| 1. Fundament | A | Struktura repo, Docker Compose (dev i prod), PostgreSQL + pgvector, FastAPI, Next.js, Alembic, konfiguracja, logowanie użytkownika, healthchecki | Aplikacja uruchomiona lokalnie i na VPS |
| 2. Pobieranie aktów | A | Klient ELI API Sejmu, manifest, metadane, treść, wersje, SHA-256, idempotentny import | Akty Fazy A w bazie |
| 3. Parser | A | Parsowanie HTML, hierarchia jednostek, `logical_provision_id`, raport jakości | Strukturalna baza przepisów |
| 4. Baza wiedzy | A | Odesłania i ich rozwiązywanie, definicje legalne, embeddingi, wyszukiwanie hybrydowe | Graf odesłań i indeks definicji |
| 5. Analizy Fazy A | A | Reference Analyzer, Definition Analyzer, Legal Reviewer, weryfikacja cytatów, budżet LLM | Zweryfikowane kandydatury problemów |
| 6. Scoring i TOP 10 | A | Priority Engine, Confidence Score, statusy, deduplikacja | Ranking TOP 10 |
| 7. Dashboard | A | TOP 10, karta problemu, widok aktu, historia analiz, filtry | Działająca aplikacja |
| 8. Walidacja Fazy A | A | Golden Dataset Fazy A, Precision/Recall, raport | Raport jakości Fazy A |
| 9. Analizy Fazy B | B | Conflict, Gap, Sanction, Temporal; pełny korpus | Pełny zakres PoC |
| 10. Walidacja końcowa | B | Rozszerzony Golden Dataset, regresja, kalibracja scoringu | Raport jakości PoC |

---

## Kryteria ukończenia

### Faza A

1. Środowisko uruchamia się przez Docker Compose lokalnie i na VPS, za HTTPS i logowaniem.
2. System pobiera i zapisuje akty Fazy A z ELI API Sejmu wraz z wersjami i hashami.
3. Parser rozpoznaje co najmniej 98% artykułów i 95% ustępów na zestawie testowym parsera (zob. [QUALITY.md](QUALITY.md)).
4. System ekstraktuje definicje legalne i ekstraktuje oraz rozwiązuje odesłania.
5. Działają analizy BROKEN_REFERENCE i DEFINITION_INCONSISTENCY.
6. Każdy problem ma dowody źródłowe, a każdy cytat jest automatycznie zweryfikowany.
7. Działa Legal Reviewer i mapowanie jego wyników na statusy.
8. Priority Score i Confidence Score liczy deterministyczny kod.
9. Dashboard prezentuje TOP 10, a użytkownik może przejść od problemu do przepisu.
10. Działa historia analiz i zmian statusu.
11. Pełna analiza korpusu Fazy A mieści się w limicie budżetu.
12. Istnieje Golden Dataset Fazy A i raport jakości z Precision dla CONFIRMED.

### Faza B (pełny PoC)

1. Kryteria Fazy A są spełnione na pełnym korpusie 20–30 ustaw.
2. Działają co najmniej cztery typy analiz, w tym dwa z Fazy A.
3. System rozpoznaje problemy naprawione nowelizacją (status RESOLVED, zob. [SCORING.md](SCORING.md)).
4. Dostępny jest raport jakości całego PoC.

Nie należy uznawać projektu za ukończony wyłącznie dlatego, że endpointy odpowiadają lub interfejs wyświetla dane. Najważniejszym kryterium jest wiarygodność wyników analizy prawnej.

---

## Przyszłe rozszerzenia

Architektura powinna umożliwiać późniejsze dodanie:

- analizy orzecznictwa;
- analizy uzasadnień projektów ustaw;
- analizy procesu legislacyjnego;
- porównywania projektów ustaw z obowiązującym prawem;
- analizy zgodności z Konstytucją;
- analizy zgodności z prawem UE;
- analizy aktów wykonawczych;
- analizy prawa miejscowego;
- raportów dla określonych dziedzin prawa;
- eksportu raportów do PDF;
- mechanizmu zgłaszania problemów przez użytkowników;
- workflow eksperckiej weryfikacji;
- porównywania wyników różnych modeli AI.
