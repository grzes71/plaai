# Zasady implementacji dla agenta AI

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

Agent implementujący projekt musi przestrzegać następujących zasad.

## Praca na podstawie specyfikacji

Przed rozpoczęciem zadania agent powinien:

1. Przeczytać [SPEC.md](SPEC.md).
2. Przeczytać pliki tematyczne dotyczące zadania (mapa w SPEC.md).
3. Sprawdzić istniejącą implementację.
4. Sprawdzić testy.
5. Określić zakres zmian.

Nie wolno implementować funkcji sprzecznych ze specyfikacją bez zgłoszenia problemu.

## Zasada małych zmian

Agent powinien realizować zadania jako małe, niezależne zmiany.

Każde zadanie powinno mieć:

- opis;
- zakres;
- kryteria akceptacji;
- testy;
- dokumentację.

## Testy są obowiązkowe

Agent nie może uznać zadania za zakończone, jeśli:

- nie dodał wymaganych testów;
- istniejące testy nie przechodzą;
- nie sprawdził migracji bazy;
- nie zaktualizował dokumentacji.

## Zakaz pozorowania implementacji

Agent nie może:

- zastępować prawdziwej integracji mockami bez wyraźnego oznaczenia;
- tworzyć fikcyjnych danych prawnych;
- generować nieistniejących identyfikatorów ELI;
- przedstawiać przykładowych wyników jako rzeczywistych;
- pomijać błędów źródeł;
- tworzyć fikcyjnych cytatów;
- deklarować działania funkcji, które nie zostały zaimplementowane.

Mocki są dopuszczalne w testach.

## Obsługa niejasności specyfikacji

Jeżeli wymaganie jest niejednoznaczne, agent powinien:

1. wskazać niejednoznaczność;
2. przedstawić możliwe interpretacje;
3. wskazać konsekwencje każdej interpretacji;
4. zaproponować rozwiązanie;
5. nie podejmować istotnej decyzji architektonicznej bez jej udokumentowania.

Decyzje architektoniczne powinny być zapisywane jako ADR w `docs/ADR/` według szablonu [ADR/0000-template.md](ADR/0000-template.md).

## Język

- Dokumentacja i treści w interfejsie: polski.
- Kod, nazwy pól, enumy, komunikaty commitów: angielski.
- Etykiety enumów w UI są tłumaczone w jednym miejscu (słownik w `frontend/src/lib/`).
