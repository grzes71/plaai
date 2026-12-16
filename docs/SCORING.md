# Priorytetyzacja i zarządzanie problemami

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

## Priorytetyzacja problemów

### Cel

Ranking TOP 10 musi przedstawiać problemy, których rozwiązanie może przynieść największą korzyść społeczną, prawną i instytucjonalną.

### Kryteria

Każde kryterium oceniane jest w skali 0–10.

| Kryterium | Waga |
|---|---:|
| Skutki prawne i społeczne | 25% |
| Zasięg oddziaływania | 20% |
| Ryzyko naruszenia praw obywatelskich | 20% |
| Niepewność prawna | 15% |
| Ryzyko praktycznego wystąpienia | 10% |
| Pilność rozwiązania | 10% |

### Rubryki ocen

Oceny cząstkowe nadaje Priority Scoring Agent według rubryk. Rubryki są przechowywane w `config/scoring.yaml` i wersjonowane razem z promptem. Każda rubryka ma opisane punkty zakotwiczenia 0, 5 i 10; oceny pośrednie są interpolacją.

| Kryterium (pole) | 0 | 5 | 10 |
|---|---|---|---|
| Skutki prawne i społeczne (`legal_impact`) | Brak praktycznych skutków, problem redakcyjny | Może prowadzić do rozbieżnych decyzji w części spraw | Może prowadzić do nieważnych decyzji, utraty praw lub odpowiedzialności karnej |
| Zasięg (`scope`) | Pojedyncze, rzadkie przypadki | Określona grupa zawodowa lub rodzaj spraw | Większość obywateli lub przedsiębiorców albo powszechnie stosowana procedura |
| Prawa obywatelskie (`rights`) | Nie dotyczy praw i wolności | Dotyczy uprawnień proceduralnych | Dotyczy wolności osobistej, własności lub prawa do sądu |
| Niepewność prawna (`ambiguity`) | Jedna rozsądna interpretacja | Dwie interpretacje, przeważa jedna | Interpretacje równorzędne i prowadzące do odmiennych rozstrzygnięć |
| Ryzyko wystąpienia (`likelihood`) | Sytuacja hipotetyczna | Sytuacja występuje okresowo | Sytuacja występuje codziennie w praktyce |
| Pilność (`urgency`) | Brak terminu | Problem narasta z czasem | Skutki występują teraz lub w najbliższym terminie wejścia w życie |

### Wzór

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

Wynik końcowy mieści się w przedziale 0–100 i jest zaokrąglany do jednego miejsca po przecinku. Wagi są przechowywane w `config/scoring.yaml`; ich suma musi wynosić 1,0, co sprawdza walidacja konfiguracji.

### Klasy priorytetu

| Klasa | Wynik |
|---|---:|
| P0 – krytyczny | 85–100 |
| P1 – wysoki | 70–84 |
| P2 – średni | 40–69 |
| P3 – niski | 0–39 |

### Confidence Score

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

Confidence Score liczy deterministyczny kod według wzoru:

```text
confidence = clamp(0, 100,
    base[reviewer_outcome]
  + adj_self_assessed[self_assessed_confidence]
  + adj_rule_based            (jeżeli kandydat wykryty regułą deterministyczną)
  + adj_parse_degraded        (jeżeli którakolwiek wersja ma parse_quality = DEGRADED)
  + adj_partial               (jeżeli is_partial = true)
)
```

Wartości początkowe (do kalibracji w etapie walidacji, przechowywane w `config/scoring.yaml`):

| Składnik | Wartość |
|---|---:|
| base: CONFIRMED / LIKELY / PLAUSIBLE / NEEDS_HUMAN_REVIEW / UNCONFIRMED / REJECTED | 80 / 65 / 45 / 40 / 30 / 0 |
| adj_self_assessed: HIGH / MEDIUM / LOW | +5 / 0 / −5 |
| adj_rule_based | +10 |
| adj_parse_degraded | −15 |
| adj_partial | −15 |

Problem, którego dowód ma cytat `NOT_FOUND`, nie jest oceniany (zob. [AGENT_DESIGN.md](AGENT_DESIGN.md#weryfikacja-dowodów)).

### Reguły rankingu

Do TOP 10 trafiają problemy, które jednocześnie:

1. mają status CONFIRMED lub LIKELY;
2. mają Confidence Score ≥ `thresholds.top10_confidence` (domyślnie 60);
3. nie mają `is_partial = true`.

Są sortowane malejąco po Priority Score, a przy remisie po Confidence Score.

Sekcja „Wymaga weryfikacji” zawiera problemy z Priority Score ≥ `thresholds.review_priority` (domyślnie 70), które nie spełniają warunków TOP 10 i nie mają statusu REJECTED, RESOLVED ani STALE.

Ranking musi:

- uwzględniać wyłącznie aktywne problemy;
- wykluczać problemy odrzucone;
- oznaczać problemy naprawione nowelizacją;
- uwzględniać datę obowiązywania prawa;
- pokazywać Confidence Score;
- umożliwiać filtrowanie po typie i statusie.

Problemy z wysokim priorytetem, ale niską pewnością, powinny trafiać do osobnej sekcji wymagającej weryfikacji, a nie być przedstawiane jako potwierdzone wady.

### Dodatkowe zabezpieczenie

System powinien stosować kontrolę jakości przed publikacją w TOP 10.

Przykładowo:

- brak zweryfikowanego cytatu – brak publikacji jako potwierdzony problem;
- brak określonej wersji przepisu – ograniczenie statusu;
- nierozstrzygnięty konflikt interpretacyjny – oznaczenie jako wymagający weryfikacji;
- niekompletny korpus – oznaczenie analizy jako częściowej.

Progi Confidence Score muszą być konfigurowalne.

---

## Zarządzanie problemami

### Statusy

| Status | Znaczenie | Kto nadaje |
|---|---|---|
| NEW | Kandydat zapisany, przed weryfikacją | System |
| UNDER_REVIEW | Trwa weryfikacja przez Legal Reviewera | System |
| CONFIRMED | Problem potwierdzony dowodami | Reviewer lub użytkownik |
| LIKELY | Problem prawdopodobny | Reviewer lub użytkownik |
| NEEDS_HUMAN_REVIEW | Wymaga oceny człowieka | Reviewer lub użytkownik |
| REJECTED | Hipoteza odrzucona | Reviewer lub użytkownik |
| RESOLVED | Przepisy zmieniono i problem nie występuje (naprawiony nowelizacją) | System |
| STALE | Problem nie został ponownie wykryty, a przepisy się nie zmieniły | System |

Użytkownik może zmienić status ręcznie przez API (`PATCH /issues/{id}`), podając powód. Decyzja użytkownika ma pierwszeństwo przed kolejnymi wynikami Reviewera dla tych samych dowodów.

### Mapowanie wyników Reviewera

| Wynik Reviewera | Status problemu |
|---|---|
| CONFIRMED | CONFIRMED, jeżeli wszystkie cytaty są `VERIFIED`, `is_partial = false` i żadna wersja nie ma `parse_quality = DEGRADED`; w przeciwnym razie LIKELY |
| LIKELY | LIKELY |
| PLAUSIBLE | NEEDS_HUMAN_REVIEW |
| UNCONFIRMED | NEEDS_HUMAN_REVIEW |
| NEEDS_HUMAN_REVIEW | NEEDS_HUMAN_REVIEW |
| REJECTED | REJECTED |

Pełny wynik Reviewera (w tym PLAUSIBLE i UNCONFIRMED) jest zawsze zapisywany w `LegalIssueReview` i widoczny na karcie problemu.

### Szczegóły problemu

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

### Propozycje zmian legislacyjnych

System może przedstawiać propozycję zmiany przepisu, ale musi rozdzielać:

- opis problemu;
- interpretację problemu;
- proponowaną zmianę;
- uzasadnienie zmiany;
- potencjalne skutki uboczne.

Propozycja zmiany jest sugestią AI, a nie gotowym projektem legislacyjnym.
