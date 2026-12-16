# ADR-0004: Kolejka zadań w PostgreSQL

**Status:** Przyjęta
**Data:** 2026-12-16

## Kontekst

Analizy trwają minuty i nie mogą blokować żądań HTTP. Specyfikacja 1.0 przewidywała Redis i worker dopiero „w kolejnych etapach”, co było sprzeczne z wymaganiem nieblokujących analiz już w PoC.

## Decyzja

Zadania w tle są przechowywane w tabeli `job` w PostgreSQL i wykonywane przez kontener `worker` (ten sam obraz co backend). Worker pobiera zadania przez `SELECT ... FOR UPDATE SKIP LOCKED`.

## Konsekwencje

- Brak dodatkowej usługi (Redis) do utrzymania na VPS.
- Stan zadań jest w tej samej bazie co wyniki i można go odczytać przez API.
- Przy dużej skali można przejść na dedykowany broker w osobnym ADR.

## Rozważane alternatywy

- Redis + Celery/RQ: dodatkowa usługa i konfiguracja bez korzyści przy jednym użytkowniku.
- `BackgroundTasks` FastAPI: zadania giną przy restarcie procesu.
