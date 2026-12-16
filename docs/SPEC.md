# Polish Legal Audit AI (PLAAI)
## Kompleksowa specyfikacja funkcjonalna i techniczna

**Wersja:** 1.0  
**Status:** Projektowa – źródło prawdy dla implementacji  
**Język aplikacji:** polski  
**Docelowe środowisko:** lokalne Docker Compose  
**Typ systemu:** wieloagentowa platforma do automatycznej analizy polskiego prawa  
**Główny użytkownik:** analityk, prawnik, badacz legislacji, administrator systemu

---

# 1. Cel projektu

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

## 1.1. Główny rezultat biznesowy

Najważniejszym elementem aplikacji jest ranking:

**TOP 10 najważniejszych potencjalnych problemów legislacyjnych wymagających interwencji.**

Ranking powinien uwzględniać zarówno wagę problemu, jak i poziom pewności jego wykrycia.

Użytkownik powinien móc przejść od pozycji w rankingu do szczegółowej analizy, zobaczyć konkretne przepisy, ich brzmienie, uzasadnienie wykrycia i argumenty przeciwne.

## 1.2. Granice odpowiedzialności systemu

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

# 2. Zakres pierwszej wersji – PoC

## 2.1. Zakres prawny

Pierwsza wersja obejmuje 20–30 polskich ustaw.

Początkowy korpus powinien zawierać akty z następujących obszarów:

- prawo karne;
- prawo cywilne;
- postępowanie administracyjne;
- postępowanie cywilne;
- prawo budowlane;
- prawo samorządowe;
- prawo pracy;
- prawo podatkowe;
- ochrona zabytków i dziedzictwa;
- regulacje dotyczące działalności gospodarczej.

Lista aktów musi być przechowywana w konfigurowalnym manifeście, a nie na stałe w kodzie aplikacji.

Przykładowy plik:

`config/legal_corpus.yaml`

```yaml
corpus:
  name: "PLAAI Initial Corpus"
  version: 1

  acts:
    - eli_id: "IDENTYFIKATOR_ELI"
      short_name: "Kodeks karny"
      enabled: true
      priority: 1

    - eli_id: "IDENTYFIKATOR_ELI"
      short_name: "Prawo budowlane"
      enabled: true
      priority: 1
```

Identyfikatory muszą zostać zweryfikowane na podstawie oficjalnych źródeł. Przykładowe wartości nie mogą być używane jako rzeczywiste identyfikatory.

System powinien umożliwiać późniejsze rozszerzenie korpusu bez zmian w kodzie.

## 2.2. Zakres funkcjonalny PoC

Pierwsza wersja musi implementować:

- pobieranie aktów prawnych;
- przechowywanie metadanych i tekstów;
- zachowanie historycznych wersji;
- parsowanie struktury dokumentów;
- rozpoznawanie jednostek redakcyjnych;
- ekstrakcję odesłań;
- ekstrakcję definicji legalnych;
- analizę potencjalnych sprzeczności;
- analizę nieaktualnych odesłań;
- analizę niespójności definicyjnych;
- analizę potencjalnych luk;
- weryfikację wykrytych problemów;
- ocenę priorytetu;
- dashboard TOP 10;
- szczegółowe karty wykrytych problemów;
- historię analiz i zmian statusu.

## 2.3. Funkcje poza zakresem PoC

Pierwsza wersja nie musi implementować:

- automatycznego generowania projektów ustaw;
- automatycznego przesyłania propozycji zmian do instytucji publicznych;
- pełnej analizy orzecznictwa wszystkich sądów;
- analizy wszystkich aktów prawa miejscowego;
- analizy wszystkich aktów wykonawczych;
- automatycznego wydawania opinii prawnych;
- systemu wieloużytkownikowego z rozbudowanym RBAC;
- integracji z komercyjnymi bazami prawnymi.

Architektura powinna jednak umożliwiać rozwijanie tych funkcji.

---

# 3. Architektura systemu

## 3.1. Stos technologiczny

| Warstwa | Technologia |
|---|---|
| Backend | Python 3.12+ |
| API | FastAPI |
| Walidacja | Pydantic |
| ORM | SQLAlchemy 2 |
| Migracje | Alembic |
| Baza danych | PostgreSQL |
| Wyszukiwanie semantyczne | pgvector |
| Workflow agentów | LangGraph |
| LLM | OpenAI API |
| Embeddings | Model embeddingowy dostępny przez API |
| Frontend | Next.js + TypeScript |
| UI | Tailwind CSS |
| Testy backendu | pytest |
| Testy frontendowe | Vitest |
| Testy E2E | Playwright |
| Konteneryzacja | Docker |
| Orkiestracja lokalna | Docker Compose |

Wersje zależności powinny być przypięte do konkretnych wersji w plikach projektu.

Nie należy automatycznie aktualizować zależności produkcyjnych przy każdym uruchomieniu.

## 3.2. Architektura logiczna

System składa się z następujących komponentów:

1. Legal Source Connector
2. Legal Ingestion Pipeline
3. Legal Document Parser
4. Legal Knowledge Store
5. Legal Reference Resolver
6. Definition Analyzer
7. Conflict Detector
8. Ambiguity Analyzer
9. Gap Analyzer
10. Sanction Analyzer
11. Temporal Analyzer
12. Legal Reviewer
13. Priority Engine
14. Issue Management
15. REST API
16. Frontend Dashboard

## 3.3. Schemat przepływu

```text
              OFFICIAL LEGAL SOURCES
                       |
                       v
              LEGAL SOURCE CONNECTOR
                       |
                       v
                INGESTION PIPELINE
                       |
                       v
                 DOCUMENT PARSER
                       |
                       v
               LEGAL KNOWLEDGE STORE
                       |
             +---------+----------+
             |                    |
             v                    v
       REFERENCE GRAPH       VECTOR INDEX
             |                    |
             +---------+----------+
                       |
                       v
                ANALYSIS ENGINE
                       |
        +--------------+---------------+
        |              |               |
        v              v               v
   Definitions     Conflicts        Gaps
        |              |               |
        +--------------+---------------+
                       |
                       v
                 LEGAL REVIEWER
                       |
                       v
                 PRIORITY ENGINE
                       |
                       v
                  ISSUE STORE
                       |
                       v
                  REST API
                       |
                       v
                  DASHBOARD
```

---

# 4. Źródła danych prawnych

## 4.1. Podstawowe źródła

System powinien korzystać przede wszystkim z oficjalnych źródeł:

- ELI – https://eli.gov.pl/
- ISAP – https://isap.sejm.gov.pl/
- Rządowe Centrum Legislacji – https://legislacja.gov.pl/

Dla każdej integracji należy najpierw zweryfikować dostępne interfejsy, formaty dokumentów, warunki korzystania i możliwości pobierania wersji historycznych.

Nie wolno zakładać istnienia endpointu API bez potwierdzenia jego dostępności.

## 4.2. Abstrakcja źródła danych

Backend musi korzystać z interfejsu niezależnego od konkretnego dostawcy danych.

```python
class LegalSourceProvider:
    async def search_acts(self, query):
        ...

    async def get_act_metadata(self, identifier):
        ...

    async def get_act_versions(self, identifier):
        ...

    async def get_act_text(self, identifier, version=None):
        ...
```

Implementacje:

```text
LegalSourceProvider
    |
    +-- EliProvider
    |
    +-- IsapProvider
    |
    +-- RclProvider
```

Nie wszystkie źródła muszą implementować wszystkie metody. Brak funkcji musi być jawnie sygnalizowany.

## 4.3. Wymagania dotyczące źródeł

Każdy pobrany dokument musi mieć zapisane:

- źródło;
- identyfikator dokumentu;
- identyfikator ELI, jeżeli istnieje;
- datę publikacji;
- datę ogłoszenia;
- datę wejścia w życie;
- datę utraty mocy, jeśli dotyczy;
- numer Dz.U.;
- pozycję Dz.U.;
- rodzaj dokumentu;
- status obowiązywania;
- datę pobrania;
- URL źródłowy;
- hash treści.

System musi rozróżniać tekst pierwotny, tekst jednolity, tekst ujednolicony i historyczne brzmienie aktu.

## 4.4. Integralność danych

Dla każdego pobranego dokumentu należy obliczać SHA-256.

Jeżeli treść zmieniła się względem poprzednio pobranej wersji, system powinien:

1. zachować poprzednią treść;
2. zapisać nową wersję;
3. oznaczyć dokument jako zmieniony;
4. zidentyfikować zmienione jednostki redakcyjne;
5. unieważnić lub oznaczyć jako wymagające ponownej weryfikacji analizy zależne od zmienionych przepisów.

---

# 5. Parsowanie aktów prawnych

## 5.1. Cel

Dokument prawny nie może być przechowywany wyłącznie jako zwykły tekst.

System musi odtworzyć jego strukturę.

## 5.2. Hierarchia dokumentu

Parser powinien obsługiwać:

```text
Act
 ├── Preamble
 ├── Chapter
 │    ├── Article
 │    │    ├── Paragraph
 │    │    │    ├── Point
 │    │    │    │    └── Subpoint
 │    │    └── Point
 │    └── Article
 ├── Annex
 └── Final Provisions
```

Parser powinien rozpoznawać także jednostki takie jak:

- księga;
- część;
- tytuł;
- dział;
- rozdział;
- oddział;
- artykuł;
- paragraf;
- ustęp;
- punkt;
- litera;
- tiret;
- załącznik.

Nie wszystkie dokumenty muszą mieć wszystkie poziomy.

## 5.3. Identyfikacja jednostki redakcyjnej

Każda jednostka musi mieć stabilny identyfikator wewnętrzny.

Przykład:

```text
ACT: kodeks-karny
ARTICLE: 261
PARAGRAPH: 1
```

Identyfikator jednostki nie może zależeć wyłącznie od jej treści.

Zmiana tekstu przepisu nie powinna tworzyć nowego logicznego identyfikatora tej samej jednostki, o ile nie zmieniła się jej tożsamość redakcyjna.

## 5.4. Zachowanie oryginalnego tekstu

Dla każdej jednostki należy zachować:

- oryginalny tekst;
- tekst znormalizowany;
- numerację;
- typ jednostki;
- relację z jednostką nadrzędną;
- kolejność występowania;
- pozycję w dokumencie;
- wersję aktu;
- hash treści.

Normalizacja nie może zastępować oryginalnego tekstu.

Każdy cytat prezentowany użytkownikowi musi pochodzić z oryginalnego tekstu źródłowego.

## 5.5. Jakość parsowania

Parser musi raportować:

- liczbę rozpoznanych artykułów;
- liczbę rozpoznanych ustępów;
- liczbę jednostek nierozpoznanych;
- potencjalne błędy hierarchii;
- nieciągłości numeracji;
- ostrzeżenia dotyczące niejednoznacznego formatowania.

Dokument z niską jakością parsowania nie może być traktowany jako w pełni gotowy do audytu.

---

# 6. Model danych

Baza danych powinna być zorganizowana wokół następujących encji.

## 6.1. LegalAct

Reprezentuje akt prawny.

Pola:

- id;
- eli_identifier;
- title;
- short_title;
- act_type;
- journal_number;
- journal_year;
- journal_position;
- promulgation_date;
- effective_from;
- effective_until;
- source_url;
- created_at;
- updated_at.

## 6.2. LegalActVersion

Reprezentuje konkretną wersję aktu.

Pola:

- id;
- legal_act_id;
- version_identifier;
- valid_from;
- valid_until;
- publication_date;
- source_url;
- content_hash;
- raw_content;
- parser_version;
- ingestion_status;
- created_at.

Wersje historyczne muszą być zachowywane.

## 6.3. LegalProvision

Reprezentuje jednostkę redakcyjną.

Pola:

- id;
- legal_act_version_id;
- logical_provision_id;
- parent_id;
- provision_type;
- number;
- ordinal;
- original_text;
- normalized_text;
- content_hash;
- start_offset;
- end_offset.

## 6.4. LegalReference

Reprezentuje odesłanie prawne.

Pola:

- id;
- source_provision_id;
- target_act_id;
- target_provision_id;
- reference_text;
- reference_type;
- resolution_status;
- valid_from;
- valid_until.

Rodzaje odesłań:

- internal;
- external;
- dynamic;
- static;
- blanket;
- delegation.

Odesłanie może pozostać nierozwiązane, jeśli nie można jednoznacznie ustalić celu.

## 6.5. LegalDefinition

Reprezentuje definicję legalną.

Pola:

- id;
- defined_term;
- definition_text;
- source_provision_id;
- scope_type;
- scope_act_id;
- valid_from;
- valid_until.

Zakres definicji musi być uwzględniony w analizie.

Różne definicje tego samego terminu nie stanowią automatycznie błędu.

## 6.6. LegalIssue

Reprezentuje potencjalny problem legislacyjny.

Pola:

- id;
- title;
- description;
- issue_type;
- status;
- priority_score;
- confidence_score;
- legal_impact_score;
- scope_score;
- rights_score;
- ambiguity_score;
- likelihood_score;
- urgency_score;
- legal_as_of;
- detected_at;
- verified_at;
- first_detected_at;
- last_detected_at;
- proposed_solution;
- reviewer_summary;
- created_at;
- updated_at.

## 6.7. LegalIssueEvidence

Przechowuje dowody.

Pola:

- id;
- legal_issue_id;
- legal_provision_id;
- evidence_type;
- quoted_text;
- explanation;
- source_url;
- relevance_score;
- created_at.

Dowody mogą obejmować:

- przepis źródłowy;
- przepis porównywany;
- definicję legalną;
- odesłanie;
- przepis historyczny;
- orzeczenie;
- dokument legislacyjny.

## 6.8. LegalIssueReview

Przechowuje kolejne etapy weryfikacji.

Pola:

- id;
- legal_issue_id;
- review_type;
- conclusion;
- reasoning;
- supporting_arguments;
- opposing_arguments;
- model_name;
- prompt_version;
- created_at.

## 6.9. AnalysisRun

Reprezentuje wykonanie analizy.

Pola:

- id;
- analysis_type;
- status;
- model_name;
- model_version;
- prompt_version;
- corpus_version;
- started_at;
- finished_at;
- token_usage;
- estimated_cost;
- error_message.

## 6.10. AnalysisArtifact

Przechowuje wyniki pośrednie.

Pola:

- id;
- analysis_run_id;
- artifact_type;
- input_hash;
- output_json;
- created_at.

Dzięki temu można odtworzyć przebieg analizy.

## 6.11. IssueStatusHistory

Historia zmian statusu problemu.

Pola:

- id;
- legal_issue_id;
- old_status;
- new_status;
- change_reason;
- changed_at.

---

# 7. Klasyfikacja problemów legislacyjnych

Każdy problem musi mieć przypisany typ.

Wymagane typy:

| Typ | Znaczenie |
|---|---|
| DEFINITION_INCONSISTENCY | Niespójność definicji |
| NORMATIVE_CONFLICT | Potencjalna sprzeczność norm |
| AMBIGUITY | Wieloznaczność przepisu |
| LEGAL_GAP | Potencjalna luka prawna |
| BROKEN_REFERENCE | Nieaktualne lub błędne odesłanie |
| INCOMPLETE_PROCEDURE | Niekompletna procedura |
| SANCTION_INCONSISTENCY | Niespójność sankcji |
| TEMPORAL_INCONSISTENCY | Niespójność czasowa |
| SCOPE_INCONSISTENCY | Problem zakresu zastosowania |
| LEGISLATIVE_TECHNIQUE | Problem techniki legislacyjnej |

System musi pozwalać na dodawanie nowych typów bez migracji całej logiki aplikacji.

---

# 8. System agentów AI

## 8.1. Ogólna zasada

Agenci są wyspecjalizowanymi komponentami wykonującymi określone zadania.

Nie należy tworzyć jednego agenta, któremu przekazuje się cały korpus prawa z poleceniem znalezienia błędów.

Analiza musi być etapowa i kontrolowana.

## 8.2. Agent: Definition Analyzer

Zadania:

1. Wyszukiwanie definicji legalnych.
2. Identyfikacja terminów występujących w wielu ustawach.
3. Porównywanie zakresów definicji.
4. Wykrywanie potencjalnych niespójności.
5. Identyfikacja różnic w kontekście stosowania pojęć.

Wynik:

```json
{
  "issue_type": "DEFINITION_INCONSISTENCY",
  "term": "pomnik",
  "provisions": [],
  "differences": [],
  "potential_consequence": "",
  "confidence_score": 0
}
```

Agent musi sprawdzić, czy różne definicje dotyczą różnych zakresów regulacji.

Nie może automatycznie uznać odmiennych definicji za sprzeczność.

## 8.3. Agent: Conflict Detector

Zadania:

- wyszukiwanie potencjalnie kolidujących norm;
- analiza zakresów zastosowania;
- identyfikacja wyjątków;
- analiza relacji lex specialis;
- analiza relacji lex posterior;
- identyfikacja potencjalnych sprzeczności logicznych.

Agent powinien rozróżniać:

- sprzeczność logiczną;
- konflikt pozorny;
- regulację szczególną;
- regulację ogólną;
- odmienne zakresy zastosowania;
- problem wymagający interpretacji.

## 8.4. Agent: Reference Analyzer

Zadania:

- ekstrakcja odesłań;
- rozpoznawanie celu odesłania;
- weryfikacja istnienia jednostki docelowej;
- wykrywanie nieaktualnych odesłań;
- wykrywanie odesłań niejednoznacznych.

Nie każde odesłanie do uchylonego przepisu oznacza błąd.

Agent musi uwzględniać przepisy przejściowe, przepisy zastępujące i reguły intertemporalne.

## 8.5. Agent: Gap Analyzer

Zadania:

- analiza procedur;
- identyfikacja brakujących etapów;
- identyfikacja brakujących przesłanek;
- analiza wyjątków;
- analiza uprawnień i obowiązków;
- analiza konsekwencji prawnych.

Wykrycie luki wymaga wskazania konkretnego scenariusza, którego regulacja nie obejmuje, oraz wykazania, dlaczego nie jest on objęty innym przepisem.

Brak znalezionego przepisu nie stanowi samodzielnego dowodu luki.

## 8.6. Agent: Sanction Analyzer

Zadania:

- identyfikacja przepisów sankcyjnych;
- powiązanie sankcji z obowiązkami i zakazami;
- analiza przesłanek odpowiedzialności;
- identyfikacja niejednoznaczności sankcji;
- identyfikacja potencjalnych niespójności.

Agent nie może automatycznie uznawać różnic w wysokości sankcji za błąd legislacyjny.

## 8.7. Agent: Temporal Analyzer

Zadania:

- porównywanie wersji aktów;
- identyfikowanie zmian;
- analiza dat wejścia w życie;
- analiza utraty mocy;
- analiza przepisów przejściowych;
- identyfikacja potencjalnych niespójności czasowych.

Każda analiza musi mieć parametr `legal_as_of`.

Nie wolno mieszać treści różnych wersji aktu bez jawnego oznaczenia.

## 8.8. Agent: Legal Reviewer

To najważniejszy etap kontroli jakości.

Jego zadaniem jest próba obalenia wykrytej hipotezy.

Powinien:

1. Sprawdzić wszystkie dowody.
2. Zweryfikować cytaty.
3. Poszukać wyjątków.
4. Sprawdzić definicje legalne.
5. Sprawdzić przepisy szczególne.
6. Sprawdzić przepisy przejściowe.
7. Rozważyć odmienne interpretacje.
8. Wskazać argumenty przeciwko hipotezie.
9. Ocenić, czy problem nadal istnieje.
10. Zaproponować dalszą weryfikację, jeżeli materiał jest niewystarczający.

Możliwe rezultaty:

- CONFIRMED;
- LIKELY;
- PLAUSIBLE;
- UNCONFIRMED;
- REJECTED;
- NEEDS_HUMAN_REVIEW.

Reviewer nie może potwierdzić problemu bez dowodów źródłowych.

## 8.9. Priority Scoring Agent

Agent dostarcza oceny cząstkowe i uzasadnienia.

Końcowy wynik oblicza deterministyczny moduł Python.

LLM nie może bezpośrednio ustalać końcowego wyniku punktowego.

---

# 9. Workflow LangGraph

Workflow powinien mieć następujące węzły:

```text
START
  |
  v
Load Legal Corpus
  |
  v
Retrieve Relevant Provisions
  |
  v
Definition Analysis
  |
  v
Conflict Analysis
  |
  v
Reference Analysis
  |
  v
Gap Analysis
  |
  v
Sanction Analysis
  |
  v
Temporal Analysis
  |
  v
Merge Candidates
  |
  v
Deduplicate Issues
  |
  v
Legal Reviewer
  |
  v
Evidence Validation
  |
  v
Priority Scoring
  |
  v
Persist Results
  |
  v
END
```

Każdy węzeł powinien:

- mieć jasno określone wejście;
- mieć jasno określone wyjście;
- walidować dane przez Pydantic;
- obsługiwać błędy;
- zapisywać wynik pośredni;
- rejestrować czas wykonania i zużycie tokenów.

Nieudana analiza jednego typu nie może powodować utraty wyników pozostałych analiz.

Workflow powinien wspierać ponawianie nieudanych etapów.

---

# 10. Weryfikacja dowodów

Każdy problem musi zawierać dowody.

Minimalny zestaw:

- co najmniej jeden przepis źródłowy;
- drugi przepis porównywany, jeżeli problem dotyczy relacji między przepisami;
- oryginalny cytat;
- identyfikator aktu;
- identyfikator jednostki;
- wersja aktu;
- okres obowiązywania;
- URL źródłowy;
- wyjaśnienie znaczenia dowodu.

System musi automatycznie weryfikować, czy cytat rzeczywiście występuje w zapisanej wersji przepisu.

Jeżeli cytatu nie można zweryfikować, problem nie może otrzymać statusu CONFIRMED.

Nie wolno tworzyć cytatów na podstawie pamięci modelu.

---

# 11. Priorytetyzacja problemów

## 11.1. Cel

Ranking TOP 10 musi przedstawiać problemy, których rozwiązanie może przynieść największą korzyść społeczną, prawną i instytucjonalną.

## 11.2. Kryteria

Każde kryterium oceniane jest w skali 0–10.

| Kryterium | Waga |
|---|---:|
| Skutki prawne i społeczne | 25% |
| Zasięg oddziaływania | 20% |
| Ryzyko naruszenia praw obywatelskich | 20% |
| Niepewność prawna | 15% |
| Ryzyko praktycznego wystąpienia | 10% |
| Pilność rozwiązania | 10% |

## 11.3. Wzór

```python
priority_score = (
    legal_impact * 0.25
    + scope * 0.20
    + rights * 0.20
    + ambiguity * 0.15
    + likelihood * 0.10
    + urgency * 0.10
) * 10
```

Wynik końcowy mieści się w przedziale 0–100.

## 11.4. Klasy priorytetu

| Klasa | Wynik |
|---|---:|
| P0 – krytyczny | 85–100 |
| P1 – wysoki | 70–84 |
| P2 – średni | 40–69 |
| P3 – niski | 0–39 |

## 11.5. Confidence Score

Confidence Score jest niezależny od Priority Score.

Wartość 0–100 opisuje pewność, że wykryty problem rzeczywiście istnieje.

W ocenie należy uwzględnić:

- jakość źródeł;
- jakość parsowania;
- poprawność cytatów;
- kompletność materiału;
- spójność argumentacji;
- wyniki weryfikacji;
- dostępność orzecznictwa lub innych materiałów pomocniczych.

Wysoki priorytet i niska pewność nie mogą być prezentowane jako potwierdzony problem.

## 11.6. Reguły rankingu

Ranking musi:

- uwzględniać wyłącznie aktywne problemy;
- wykluczać problemy odrzucone;
- oznaczać problemy naprawione nowelizacją;
- uwzględniać datę obowiązywania prawa;
- pokazywać Confidence Score;
- umożliwiać filtrowanie po typie i statusie.

Problemy z wysokim priorytetem, ale niską pewnością, powinny trafiać do osobnej sekcji wymagającej weryfikacji, a nie być przedstawiane jako potwierdzone wady.

## 11.7. Dodatkowe zabezpieczenie

System powinien stosować kontrolę jakości przed publikacją w TOP 10.

Przykładowo:

- brak zweryfikowanego cytatu – brak publikacji jako potwierdzony problem;
- brak określonej wersji przepisu – ograniczenie statusu;
- nierozstrzygnięty konflikt interpretacyjny – oznaczenie jako wymagający weryfikacji;
- niekompletny korpus – oznaczenie analizy jako częściowej.

Progi Confidence Score muszą być konfigurowalne.

---

# 12. Zarządzanie problemami

## 12.1. Statusy

Każdy problem może mieć status:

- NEW;
- UNDER_REVIEW;
- CONFIRMED;
- LIKELY;
- NEEDS_HUMAN_REVIEW;
- REJECTED;
- RESOLVED;
- STALE.

## 12.2. Szczegóły problemu

Karta problemu powinna zawierać:

1. Tytuł.
2. Typ problemu.
3. Priorytet.
4. Poziom pewności.
5. Krótki opis.
6. Szczegółową analizę.
7. Dotknięte akty.
8. Dotknięte przepisy.
9. Cytaty.
10. Argumenty potwierdzające.
11. Argumenty przeciwne.
12. Potencjalne konsekwencje.
13. Propozycję rozwiązania.
14. Historię weryfikacji.
15. Datę stanu prawnego.
16. Historię zmian problemu.

## 12.3. Propozycje zmian legislacyjnych

System może przedstawiać propozycję zmiany przepisu, ale musi rozdzielać:

- opis problemu;
- interpretację problemu;
- proponowaną zmianę;
- uzasadnienie zmiany;
- potencjalne skutki uboczne.

Propozycja zmiany jest sugestią AI, a nie gotowym projektem legislacyjnym.

---

# 13. Backend API

API powinno być REST API w wersji `/api/v1`.

## 13.1. Akty prawne

```http
GET    /api/v1/acts
GET    /api/v1/acts/{id}
GET    /api/v1/acts/{id}/versions
GET    /api/v1/acts/{id}/provisions
POST   /api/v1/acts/sync
POST   /api/v1/acts/{id}/ingest
```

## 13.2. Analizy

```http
GET    /api/v1/analyses
GET    /api/v1/analyses/{id}
POST   /api/v1/analyses
POST   /api/v1/analyses/{id}/retry
```

## 13.3. Problemy

```http
GET    /api/v1/issues
GET    /api/v1/issues/top
GET    /api/v1/issues/{id}
PATCH  /api/v1/issues/{id}
GET    /api/v1/issues/{id}/evidence
GET    /api/v1/issues/{id}/reviews
GET    /api/v1/issues/{id}/history
```

## 13.4. Dashboard

```http
GET /api/v1/dashboard/summary
GET /api/v1/dashboard/top-issues
GET /api/v1/dashboard/issues-by-type
GET /api/v1/dashboard/issues-by-priority
GET /api/v1/dashboard/analysis-status
```

## 13.5. Konfiguracja

```http
GET /api/v1/config/corpus
PUT /api/v1/config/corpus
GET /api/v1/config/analysis
PUT /api/v1/config/analysis
```

API powinno używać paginacji, walidacji parametrów i spójnego formatu błędów.

Długotrwałe analizy nie powinny blokować żądania HTTP. Endpoint uruchamiający analizę zwraca identyfikator zadania i aktualny status.

---

# 14. Frontend

## 14.1. Dashboard

Strona główna musi prezentować:

- TOP 10 problemów;
- liczbę wykrytych problemów;
- liczbę problemów potwierdzonych;
- liczbę problemów wymagających weryfikacji;
- liczbę analizowanych aktów;
- status ostatniej analizy;
- rozkład problemów według typu;
- rozkład według priorytetu.

TOP 10 jest najważniejszym elementem interfejsu.

Każdy element rankingu powinien prezentować:

- pozycję;
- tytuł;
- typ;
- Priority Score;
- Confidence Score;
- status;
- krótkie uzasadnienie.

## 14.2. Widok problemów

Filtrowanie według:

- typu problemu;
- priorytetu;
- pewności;
- statusu;
- aktu prawnego;
- daty wykrycia;
- daty stanu prawnego.

## 14.3. Widok aktu prawnego

Powinien pokazywać:

- metadane aktu;
- wersje;
- daty obowiązywania;
- strukturę dokumentu;
- artykuły i jednostki redakcyjne;
- odesłania;
- wykryte problemy.

## 14.4. Widok analizy

Powinien prezentować:

- postęp workflow;
- wykonane etapy;
- nieudane etapy;
- wykorzystane modele;
- czas wykonania;
- koszt;
- logi diagnostyczne.

## 14.5. Zasady UI

Interfejs powinien być profesjonalny i czytelny.

Należy unikać nadmiernej liczby wykresów i efektów wizualnych.

Najważniejsza jest szybka identyfikacja istotnych problemów i możliwość przejścia do dowodów.

---

# 15. Struktura repozytorium

Docelowa struktura:

```text
polish-legal-audit-ai/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   │   ├── ingestion/
│   │   │   ├── parsing/
│   │   │   ├── references/
│   │   │   ├── search/
│   │   │   └── scoring/
│   │   ├── agents/
│   │   │   ├── definitions/
│   │   │   ├── conflicts/
│   │   │   ├── references/
│   │   │   ├── gaps/
│   │   │   ├── sanctions/
│   │   │   ├── temporal/
│   │   │   └── reviewer/
│   │   ├── workflows/
│   │   ├── integrations/
│   │   │   └── legal_sources/
│   │   └── main.py
│   │
│   ├── migrations/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── fixtures/
│   ├── pyproject.toml
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── lib/
│   │   └── types/
│   ├── tests/
│   ├── package.json
│   └── Dockerfile
│
├── config/
│   ├── legal_corpus.yaml
│   ├── analysis.yaml
│   └── scoring.yaml
│
├── docs/
│   ├── PROJECT_SPECIFICATION.md
│   ├── ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   ├── API_SPECIFICATION.md
│   ├── AGENT_DESIGN.md
│   ├── IMPLEMENTATION_PLAN.md
│   └── ADR/
│
├── scripts/
│   ├── init_db.py
│   ├── sync_legal_corpus.py
│   └── run_analysis.py
│
├── infra/
│   └── postgres/
│
├── tests/
│   └── e2e/
│
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Makefile
└── README.md
```

Moduły powinny być odseparowane logicznie. Nie należy tworzyć jednego dużego pliku zawierającego całą logikę aplikacji.

---

# 16. Docker Compose

Środowisko lokalne powinno zawierać:

| Usługa | Funkcja |
|---|---|
| postgres | Baza danych i pgvector |
| backend | FastAPI |
| frontend | Next.js |

Opcjonalnie w kolejnych etapach:

| Usługa | Funkcja |
|---|---|
| redis | Broker zadań |
| worker | Zadania asynchroniczne |
| adminer | Administracja bazą |
| prometheus | Metryki |

Wszystkie usługi powinny mieć healthchecki.

Baza danych musi korzystać z trwałego wolumenu.

Sekrety nie mogą być przechowywane w repozytorium.

Minimalne wymagane zmienne:

```env
DATABASE_URL=
OPENAI_API_KEY=
OPENAI_MODEL=
OPENAI_EMBEDDING_MODEL=
APP_ENV=development
LOG_LEVEL=INFO
```

Wartości rzeczywiste należy dostarczyć lokalnie przez `.env`.

---

# 17. Wymagania niefunkcjonalne

## 17.1. Jakość danych

- Oryginalny tekst źródłowy musi być zachowany.
- Każda wersja musi mieć hash.
- Każdy cytat musi być weryfikowalny.
- Błędnie sparsowane dokumenty muszą być oznaczane.
- Dane historyczne nie mogą być nadpisywane.

## 17.2. Bezpieczeństwo

- Klucze API wyłącznie w zmiennych środowiskowych.
- Brak sekretów w logach.
- Walidacja danych wejściowych.
- Ochrona endpointów administracyjnych.
- Ograniczenia wielkości przesyłanych dokumentów.
- Kontrola dostępu do operacji zmieniających dane.

## 17.3. Odporność

- Obsługa błędów źródeł zewnętrznych.
- Retry z ograniczonym backoffem.
- Idempotentny ingestion.
- Możliwość wznowienia analizy.
- Izolacja błędów agentów.
- Logowanie błędów i wyjątków.

## 17.4. Wydajność

System powinien:
- obsługiwać korpus 20–30 ustaw;
- umożliwiać przyrostowe aktualizacje;
- unikać wielokrotnego analizowania niezmienionych jednostek;
- wykorzystywać cache dla kosztownych operacji;
- ograniczać liczbę wywołań LLM;
- stosować wyszukiwanie hybrydowe tam, gdzie jest uzasadnione.

Nie należy zakładać, że wszystkie artykuły wszystkich ustaw muszą trafiać do jednego promptu.

## 17.5. Obserwowalność

Każdy przebieg analizy musi rejestrować:

- identyfikator analizy;
- czas rozpoczęcia i zakończenia;
- status;
- liczbę przetworzonych jednostek;
- liczbę wykrytych kandydatów;
- liczbę odrzuconych hipotez;
- liczbę potwierdzonych problemów;
- zużycie tokenów;
- koszt;
- błędy.

---

# 18. Testowanie i walidacja jakości

Jakość systemu nie może być mierzona liczbą wygenerowanych problemów.

Priorytetem jest precyzja.

## 18.1. Testy jednostkowe

Obejmują:

- parser;
- normalizację;
- ekstrakcję odesłań;
- rozpoznawanie definicji;
- wersjonowanie;
- scoring;
- walidację cytatów;
- walidację statusów.

## 18.2. Testy integracyjne

Obejmują:

- pobieranie aktu;
- zapis do PostgreSQL;
- odtworzenie wersji;
- budowanie relacji;
- uruchamianie workflow;
- zapis wyników;
- odczyt przez REST API.

## 18.3. Golden Dataset

Należy przygotować zestaw referencyjny zawierający:

1. Rzeczywiste, znane problemy legislacyjne.
2. Przepisy z różnymi definicjami tego samego pojęcia.
3. Przykłady pozornych sprzeczności.
4. Nieaktualne odesłania.
5. Przepisy, których znaczenie wyjaśnia orzecznictwo.
6. Przepisy poprawione nowelizacją.
7. Przykłady prawidłowych regulacji, które nie powinny zostać uznane za wadliwe.

Każdy przypadek powinien mieć oczekiwany wynik oceniony przez człowieka.

## 18.4. Metryki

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

## 18.5. Testy regresyjne

Każda zmiana:

- promptu;
- modelu;
- parsera;
- algorytmu scoringu;
- workflow;

powinna być oceniana na tym samym Golden Dataset.

Wyniki należy porównywać z poprzednią wersją.

---

# 19. Wersjonowanie analiz i promptów

Każda analiza musi zapisywać:

- wersję modelu;
- wersję promptu;
- wersję workflow;
- wersję parsera;
- wersję korpusu;
- datę stanu prawnego;
- parametry analizy.

Prompty powinny być przechowywane jako wersjonowane artefakty.

Przykładowa struktura:

```text
backend/app/agents/
    definitions/
        prompts/
            analyze_definition_v1.md
            analyze_definition_v2.md
```

Zmiana promptu nie może nadpisywać poprzedniej wersji.

Wyniki powinny być możliwe do porównania.

---

# 20. Zasady implementacji dla agenta AI

Agent implementujący projekt musi przestrzegać następujących zasad.

## 20.1. Praca na podstawie specyfikacji

Przed rozpoczęciem zadania agent powinien:

1. Przeczytać tę specyfikację.
2. Przeczytać odpowiednią dokumentację modułu.
3. Sprawdzić istniejącą implementację.
4. Sprawdzić testy.
5. Określić zakres zmian.

Nie wolno implementować funkcji sprzecznych ze specyfikacją bez zgłoszenia problemu.

## 20.2. Zasada małych zmian

Agent powinien realizować zadania jako małe, niezależne zmiany.

Każde zadanie powinno mieć:

- opis;
- zakres;
- kryteria akceptacji;
- testy;
- dokumentację.

## 20.3. Testy są obowiązkowe

Agent nie może uznać zadania za zakończone, jeśli:

- nie dodał wymaganych testów;
- istniejące testy nie przechodzą;
- nie sprawdził migracji bazy;
- nie zaktualizował dokumentacji.

## 20.4. Zakaz pozorowania implementacji

Agent nie może:

- zastępować prawdziwej integracji mockami bez wyraźnego oznaczenia;
- tworzyć fikcyjnych danych prawnych;
- generować nieistniejących identyfikatorów ELI;
- przedstawiać przykładowych wyników jako rzeczywistych;
- pomijać błędów źródeł;
- tworzyć fikcyjnych cytatów;
- deklarować działania funkcji, które nie zostały zaimplementowane.

Mocki są dopuszczalne w testach.

## 20.5. Obsługa niejasności specyfikacji

Jeżeli wymaganie jest niejednoznaczne, agent powinien:

1. wskazać niejednoznaczność;
2. przedstawić możliwe interpretacje;
3. wskazać konsekwencje każdej interpretacji;
4. zaproponować rozwiązanie;
5. nie podejmować istotnej decyzji architektonicznej bez jej udokumentowania.

Decyzje architektoniczne powinny być zapisywane jako ADR.

---

# 21. Plan implementacji

## Etap 1 – Fundament

- struktura repozytorium;
- Docker Compose;
- PostgreSQL;
- pgvector;
- FastAPI;
- Next.js;
- konfiguracja;
- logging;
- migracje;
- healthchecki.

**Rezultat:** działające środowisko lokalne.

## Etap 2 – Legal Ingestion

- integracja ze źródłami;
- manifest aktów;
- pobieranie metadanych;
- pobieranie treści;
- wersjonowanie;
- hashowanie;
- idempotentny import.

**Rezultat:** baza 20–30 aktów prawnych.

## Etap 3 – Legal Parser

- parsowanie HTML;
- parsowanie struktury;
- rozpoznawanie jednostek;
- zachowanie oryginalnego tekstu;
- raportowanie jakości.

**Rezultat:** strukturalna baza przepisów.

## Etap 4 – Legal Knowledge Graph

- ekstrakcja odesłań;
- rozwiązywanie referencji;
- ekstrakcja definicji;
- powiązania między przepisami;
- wyszukiwanie hybrydowe.

**Rezultat:** baza wiedzy o relacjach prawnych.

## Etap 5 – Analysis Agents

- Definition Analyzer;
- Conflict Detector;
- Reference Analyzer;
- Gap Analyzer;
- Sanction Analyzer;
- Temporal Analyzer.

**Rezultat:** zbiór potencjalnych problemów.

## Etap 6 – Legal Reviewer

- weryfikacja cytatów;
- analiza wyjątków;
- argumenty przeciwne;
- ocena kompletności;
- klasyfikacja wyniku.

**Rezultat:** zweryfikowane kandydatury problemów.

## Etap 7 – Priority Engine

- ocena kryteriów;
- wyliczanie wyniku;
- Confidence Score;
- klasy priorytetu;
- ranking TOP 10.

**Rezultat:** ranking najważniejszych problemów.

## Etap 8 – Dashboard

- TOP 10;
- szczegóły problemów;
- akty prawne;
- historia analiz;
- filtrowanie;
- statystyki.

**Rezultat:** działająca aplikacja użytkowa.

## Etap 9 – Walidacja

- Golden Dataset;
- testy regresyjne;
- pomiar Precision i Recall;
- analiza błędów;
- kalibracja scoringu.

**Rezultat:** raport jakości PoC.

---

# 22. Kryteria ukończenia PoC

PoC można uznać za ukończony, gdy:

1. Środowisko uruchamia się przez Docker Compose.
2. System potrafi pobrać i zapisać 20–30 wybranych ustaw.
3. Zachowuje wersje historyczne aktów.
4. Parser rozpoznaje strukturę dokumentów.
5. System rozpoznaje definicje legalne.
6. System ekstraktuje i rozwiązuje odesłania.
7. Działają co najmniej cztery rodzaje analiz problemów.
8. Każdy problem ma dowody źródłowe.
9. Działa etap weryfikacji hipotez.
10. Działa deterministyczny Priority Engine.
11. Dashboard prezentuje TOP 10.
12. Użytkownik może przejść od problemu do konkretnego przepisu.
13. System rozpoznaje problemy naprawione nowelizacją.
14. Działa historia analiz.
15. Istnieje Golden Dataset.
16. Dostępny jest raport jakości działania systemu.

Nie należy uznawać projektu za ukończony wyłącznie dlatego, że wszystkie endpointy odpowiadają lub interfejs wyświetla dane.

Najważniejszym kryterium jest wiarygodność wyników analizy prawnej.

---

# 23. Przyszłe rozszerzenia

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

---

# 24. Najważniejsze zasady projektowe – podsumowanie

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
