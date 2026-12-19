# ADR-0009: Workflow Fazy A bez LangGraph

**Status:** Proponowana (do zatwierdzenia przez właściciela w PR M3)
**Data:** 2026-12-19
**Zastępuje:** zapis „Workflow agentów: LangGraph” w ARCHITECTURE.md dla Fazy A

## Kontekst

Specyfikacja zakładała orkiestrację agentów w LangGraph. W M2 workflow miał jedną gałąź i nie korzystał z LangGraph. W M3 workflow ma dwie niezależne gałęzie analizy i trzy etapy LLM. Wszystkie węzły działają w jednym procesie workera na jednej sesji SQLAlchemy, która nie jest bezpieczna wątkowo, a LangGraph uruchamia równoległe gałęzie w wątkach.

## Decyzja

Workflow Fazy A jest zwykłym kodem Pythona w `backend/app/workflows/phase_a.py`. Każdy węzeł ma jasno określone wejście i wyjście (modele Pydantic z `app/agents/schemas.py`), zapisuje `AnalysisArtifact`, a czas i zużycie tokenów trafiają do `AnalysisRun.stats.nodes` i `token_usage`. Gałęzie odesłań i definicji wykonują się kolejno, ale niezależnie: błąd jednej jest zapisywany w `stats.errors` i nie usuwa wyników drugiej.

Ponawianie nieudanych etapów zapewnia cache wywołań (`ai_call.input_hash`): ponowne uruchomienie analizy (`POST /analyses/{id}/retry` albo nowa analiza) nie płaci drugi raz za etapy, które się udały.

## Konsekwencje

- Mniej zależności i prostsze testy (atrapa providera w `tests/fake_ai.py`).
- Brak równoległego wykonania gałęzi; przy 6 aktach i kilkudziesięciu kandydatach czas analizy wyznaczają wywołania modelu, nie kod.
- Jeżeli Faza B będzie potrzebować równoległości lub punktów kontrolnych, węzły można przenieść do LangGraph bez zmiany ich kontraktów.

## Rozważane alternatywy

- LangGraph z osobną sesją bazy w każdym węźle: więcej kodu bez korzyści przy obecnej skali.
- LangGraph z sekwencyjnym grafem: dodatkowa zależność (langchain-core) dla przepływu, który mieści się w jednej funkcji.
