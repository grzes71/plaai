# ADR-0006: Provider AI konfigurowany w `.env`

**Status:** Przyjęta
**Data:** 2026-12-16
**Zastępuje:** założenie „wyłącznie OpenAI” ze specyfikacji 1.1

## Kontekst

Specyfikacja zakładała wyłącznie OpenAI API, a modele w `config/analysis.yaml`. Właściciel chce móc zmieniać providera i model (np. DeepSeek, Gemini) bez zmian w kodzie, żeby dopasować koszt i jakość do budżetu 10 USD miesięcznie.

Wielu providerów udostępnia API zgodne z OpenAI Chat Completions pod własnym adresem (np. `https://api.deepseek.com`, `https://generativelanguage.googleapis.com/v1beta/openai/`).

## Decyzja

- Backend korzysta z API zgodnego z OpenAI Chat Completions przez SDK `openai` z parametrem `base_url`.
- Provider, klucz, adres i model są ustawiane w `.env`: `AI_PROVIDER`, `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL`, opcjonalnie `AI_REVIEWER_MODEL`.
- Embeddingi mają osobne, opcjonalne zmienne `AI_EMBEDDING_*`, które domyślnie dziedziczą z `AI_*`. Pozwala to użyć np. DeepSeek do czatu i innego providera do embeddingów.
- Cennik jest w `config/analysis.yaml` pod kluczem `<AI_PROVIDER>/<model>`. Model bez ceny nie może zostać użyty, bo strażnik budżetu nie policzyłby jego kosztu.

## Konsekwencje

- Zmiana providera to zmiana `.env` i wpisu w cenniku, bez zmian w kodzie.
- Każde wywołanie i `AnalysisRun` zapisują providera i model, a cache uwzględnia je w kluczu.
- Funkcje specyficzne dla jednego providera (np. tryb strukturalnych odpowiedzi tylko w OpenAI) nie mogą być wymagane. Kod korzysta z odpowiedzi JSON i waliduje je przez Pydantic.
- Zmiana modelu embeddingów wymaga przeliczenia wektorów.
- Zmiana providera lub modelu wymaga regresji na Golden Dataset.

## Rozważane alternatywy

- Biblioteka pośrednicząca (np. LiteLLM): więcej możliwości, ale dodatkowa zależność, a wybrani providerzy i tak udostępniają API zgodne z OpenAI.
- Modele w `config/analysis.yaml`: klucz API i tak musi być w `.env`, a podział konfiguracji jednego providera na dwa pliki utrudnia zmianę.
