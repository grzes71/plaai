# ADR-0001: ELI API Sejmu jako jedyne źródło danych PoC

**Status:** Przyjęta
**Data:** 2026-12-16

## Kontekst

Specyfikacja 1.0 wymieniała trzy źródła (eli.gov.pl, ISAP, RCL) bez wskazania, z którego system faktycznie pobiera dane. Obsługa trzech źródeł w PoC realizowanym przez jedną osobę zwiększa zakres bez wpływu na główny cel.

Sejm udostępnia publiczne ELI API (`https://api.sejm.gov.pl/eli`) z definicją OpenAPI. Według tej definicji API zwraca metadane aktów (m.in. `ELI`, `status`, `inForce`, `entryIntoForce`, `validFrom`, `repealDate`, `changeDate`), treść w HTML i PDF, strukturę aktu (`struct`), powiązania z innymi aktami (`references`) oraz listę zmian od podanej daty (`/changes/acts`).

## Decyzja

W PoC jedynym źródłem danych jest ELI API Sejmu, obsługiwane przez `SejmEliProvider` za interfejsem `LegalSourceProvider`. ISAP i RCL są rozszerzeniami po PoC.

## Konsekwencje

- Parser obsługuje tylko HTML z API. Akty bez treści HTML nie są analizowane w PoC.
- Pierwsze zadanie etapu 2 to weryfikacja API na aktach z manifestu. Wyniki należy dopisać poniżej.
- Klient ogranicza liczbę zapytań i cache'uje odpowiedzi.

## Wyniki weryfikacji (2026-12-19, zadanie D-01)

Sprawdzone bezpośrednio w API (`/eli/openapi/`, metadane i treść aktów korpusu). Nagrane odpowiedzi dla 2 aktów startowych są w `backend/tests/fixtures/eli/` (skrypt `make eli-fixtures`).

- [x] **Identyfikatory aktów Fazy A** (wyszukiwanie `/acts/search` po tytule, typ „Ustawa”, potwierdzone metadanymi): KPA `DU/1960/168`, Prawo budowlane `DU/1994/414`, ustawa o ochronie zabytków `DU/2003/1568`, ustawa o planowaniu i zagospodarowaniu przestrzennym `DU/2003/717`, ustawa o gospodarce nieruchomościami `DU/1997/741`, ustawa o samorządzie gminnym `DU/1990/95`. Wszystkie mają status „akt posiada tekst jednolity” i `inForce = IN_FORCE`.
- [x] **`textHTML`**: wszystkie 6 aktów bazowych ma `textHTML = true`, ale `text.html` aktu bazowego to **tekst pierwotny** (np. Prawo budowlane w brzmieniu z 1994 r., bez późniejszych rozdziałów 5a–5d).
- [x] **Typy plików w `texts`**: `H` (HTML), `O` i `I` (PDF ogłoszenia), `T` (PDF tekstu jednolitego w obwieszczeniu), `U` (PDF tekstu ujednoliconego). **Tekst ujednolicony jest dostępny tylko jako PDF**, więc w PoC nie jest używany (parser obsługuje HTML).
- [x] **Teksty jednolite** są osobnymi aktami typu „Obwieszczenie”. Akt bazowy wskazuje je w `references["Inf. o tekście jednolitym"]` (od najnowszego), obwieszczenie wskazuje akt bazowy w `references["Tekst jednolity dla aktu"]`, a nowelizacje po jego ogłoszeniu w `references["Nowelizacje po tekście jednolitym"]` (z datami). Treść ustawy jest w HTML obwieszczenia, w sekcji `part_2` („Załącznik – Tekst jednolity ustawy…”).
- [x] **Najnowsze teksty jednolite (2025–2026) nie mają HTML** (`textHTML = false`, `text.html` zwraca 200 z pustą treścią). Najnowsze teksty jednolite z HTML na 2026-12-19: Prawo budowlane `DU/2024/725`, KPA `DU/2024/572`, zabytki `DU/2024/1292`, planowanie `DU/2024/1130`, gospodarka nieruchomościami `DU/2024/1145`, samorząd gminny `DU/2024/609`.
- [x] **Limity**: nagłówki `RateLimit-Policy: default;q=60;w=1` (60 zapytań na sekundę) i `Cache-Control: public, max-age=86400`. Klient zostaje przy 1 zapytaniu na sekundę i cache'uje odpowiedzi. W definicji OpenAPI nie ma warunków korzystania ani uwierzytelniania.
- [x] **HTML ma stabilną strukturę**: jednostki to elementy `div.unit` z klasami `unit_chpt`, `unit_arti`, `unit_pass`, `unit_pint` itd. i atrybutami `id`/`data-id` (np. `chpt_1-arti_2-pass_1`), zgodnymi z `struct`. To podstawa parsera (D-04).

Konsekwencja dla wyboru wersji: zob. uzupełnienie w [ADR-0003](0003-act-version-model.md).

## Rozważane alternatywy

- Scraping ISAP: brak stabilnego interfejsu, większe ryzyko zmian strony.
- Wszystkie trzy źródła od początku: zbyt duży zakres dla PoC.
