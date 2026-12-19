# ADR-0007: Modele Fazy A i szacunek kosztu

**Status:** Proponowana (do zatwierdzenia przez właściciela w PR M3)
**Data:** 2026-12-19
**Zadanie:** A-02

## Kontekst

Budżet AI to 10 USD miesięcznie, a pełna analiza Fazy A powinna kosztować do 5 USD, żeby zostawić zapas na regresję na Golden Dataset. Provider jest wybierany w `.env` ([ADR-0006](0006-ai-provider-configuration.md)). Właściciel wybrał DeepSeek. DeepSeek nie udostępnia API embeddingów.

## Cenniki (sprawdzone 2026-12-19, USD za 1 mln tokenów)

| Provider / model | Wejście | Wyjście | Uwagi |
|---|---:|---:|---|
| DeepSeek `deepseek-flash` | 0,30 | 1,20 | cena w godzinach szczytu; poza szczytem 0,15 / 0,60; trafienie w cache providera 0,006 |
| DeepSeek `deepseek-v4-pro` | 1,32 | 3,96 | szczyt; poza szczytem 0,66 / 1,98 |
| OpenAI `gpt-6-luna` | 0,10 | 0,50 | najtańszy model tekstowy OpenAI (krótki kontekst) |
| Gemini `gemini-2.5-flash-lite` | 0,10 | 0,40 | ma darmowy plan, ale dane z niego mogą trafiać do Google |
| OpenAI `text-embedding-3-small` | 0,02 | – | embeddingi |
| Gemini `gemini-embedding-001` | 0,15 | – | embeddingi |

Źródła: https://api-docs.deepseek.com/quick_start/pricing, https://developers.openai.com/api/docs/pricing, https://developers.openai.com/api/docs/models/text-embedding-3-small, https://ai.google.dev/gemini-api/docs/pricing.

Godziny szczytu DeepSeek: 01:00–04:00 i 06:00–10:00 UTC w dni robocze. Cennik w `config/analysis.yaml` używa ceny szczytowej bez rabatu za cache, więc koszt liczony przez strażnika budżetu jest górnym oszacowaniem.

## Decyzja

| Rola | Model | Zmienna `.env` |
|---|---|---|
| Ocena kandydatów (A-03, A-06) i Priority Scoring (A-08) | `deepseek-flash` | `AI_MODEL` |
| Legal Reviewer (A-07) | `deepseek-v4-pro` | `AI_REVIEWER_MODEL` |
| Embeddingi (A-05) | OpenAI `text-embedding-3-small` (1536 wymiarów) | `AI_EMBEDDING_*` |

Reviewer ma mocniejszy model, bo to on decyduje o statusie problemu, a próba obalenia hipotezy wymaga najwięcej rozumowania. Pozostałe etapy dostają tańszy model.

## Szacunek kosztu

Pomiar: workflow uruchomiony na zapisanych tekstach 6 aktów (fixtures z 2026-12-19) z atrapą providera, która zapisuje rozmiar promptów. Tokeny liczone jako znaki / 3 (tekst polski), odpowiedzi przyjęte z zapasem.

| Etap | Wywołania (6 aktów) | Wejście / wywołanie | Wyjście / wywołanie | Koszt |
|---|---:|---:|---:|---:|
| Ocena odesłań (flash) | 7 | ~2 150 | 700 | 0,01 USD |
| Porównanie definicji (flash) | 25 | ~1 500 | 800 | 0,04 USD |
| Legal Reviewer (v4-pro) | 32 | ~3 650 | 1 200 | 0,31 USD |
| Priority Scoring (flash) | 32 | ~950 | 700 | 0,04 USD |
| Embeddingi przepisów i terminów | ~7 500 tekstów | ~430 tys. łącznie | – | 0,01 USD |
| **Razem, pierwsza pełna analiza** | | | | **~0,40 USD** |

Liczba kandydatów odesłań spadła z 20 do 7 po regule A-09 (łańcuch odesłań, po którym stoi nazwa innego aktu, nie jest odesłaniem wewnętrznym). Pomiar z 2026-12-19, po tej zmianie.

Na 2 aktach startowych (Prawo budowlane, KPA): 3 kandydatów odesłań, 0 par definicji, koszt ok. 0,04 USD plus embeddingi.

- Pełna analiza Fazy A zużywa ok. 8% limitu 5 USD i ok. 4% miesięcznego budżetu.
- Powtórna analiza niezmienionych przepisów kosztuje 0 USD (cache po `input_hash`, embeddingi raz na `content_hash`).
- Z `deepseek-flash` także jako Reviewer koszt spada do ok. 0,17 USD, kosztem jakości weryfikacji.
- Regresja na Golden Dataset (20–30 przypadków) kosztuje mniej niż jedna pełna analiza.

Rzeczywisty koszt zapisuje każde wywołanie w tabeli `ai_call`; po pierwszej analizie z prawdziwym kluczem szacunki w API zaczynają korzystać ze średnich z tej tabeli zamiast wartości z `config/analysis.yaml` (`estimates.tokens`).

## Konsekwencje

- Potrzebne są dwa klucze: DeepSeek (czat) i OpenAI (embeddingi). Bez embeddingów analiza działa, ale wyszukiwanie jest tylko pełnotekstowe, a pary definicji wybiera tylko lemat terminu.
- Przejście na innego providera to zmiana `.env`; ceny alternatyw są już w cenniku.
- Zmiana modelu wymaga regresji na Golden Dataset ([QUALITY.md](../QUALITY.md#testy-regresyjne)).

## Rozważane alternatywy

- Jeden model do wszystkiego (`deepseek-flash`): najtaniej, ale Reviewer jest kluczowy dla precyzji.
- `gpt-6-luna` lub `gemini-2.5-flash-lite`: tańsze od `deepseek-flash`, ale właściciel wybrał DeepSeek; można je porównać na Golden Dataset bez zmian w kodzie.
- Darmowy plan Gemini: dane z darmowego planu mogą służyć do ulepszania produktów Google; nie jest to problem dla tekstów ustaw, ale limity zapytań są niskie.
