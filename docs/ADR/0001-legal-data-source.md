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

## Wyniki weryfikacji (do uzupełnienia w etapie 2)

- [ ] Które akty korpusu mają `textHTML = true`.
- [ ] Jakie typy plików występują w `texts`.
- [ ] Jak oznaczone są teksty jednolite w `references`.
- [ ] Limity zapytań i warunki korzystania.

## Rozważane alternatywy

- Scraping ISAP: brak stabilnego interfejsu, większe ryzyko zmian strony.
- Wszystkie trzy źródła od początku: zbyt duży zakres dla PoC.
