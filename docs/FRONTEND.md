# Frontend

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

## Dashboard

Strona główna musi prezentować:

- TOP 10 problemów;
- sekcję „Wymaga weryfikacji” (zob. [SCORING.md](SCORING.md#reguły-rankingu));
- wykorzystanie budżetu AI w bieżącym miesiącu;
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

## Widok problemów

Filtrowanie według:

- typu problemu;
- priorytetu;
- pewności;
- statusu;
- aktu prawnego;
- daty wykrycia;
- daty stanu prawnego.

## Widok aktu prawnego

Powinien pokazywać:

- metadane aktu;
- wersje;
- daty obowiązywania;
- strukturę dokumentu;
- artykuły i jednostki redakcyjne;
- odesłania;
- wykryte problemy.

## Widok analizy

Powinien prezentować:

- postęp workflow;
- wykonane etapy;
- nieudane etapy;
- wykorzystane modele;
- czas wykonania;
- koszt;
- logi diagnostyczne.

## Logowanie

Strona logowania jest jedyną stroną dostępną bez sesji. Po wygaśnięciu sesji użytkownik wraca do logowania.

## Budżet

Dashboard pokazuje wykorzystanie miesięcznego budżetu AI oraz aktualnego providera i model. Formularz uruchomienia analizy pokazuje szacowany koszt przed startem.

## Zasady UI

Interfejs powinien być profesjonalny i czytelny.

Należy unikać nadmiernej liczby wykresów i efektów wizualnych.

Najważniejsza jest szybka identyfikacja istotnych problemów i możliwość przejścia do dowodów.
