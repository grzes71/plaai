# Źródła danych i parsowanie

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

## Źródła danych prawnych

### Źródło danych PoC: ELI API Sejmu

Jedynym źródłem danych w PoC jest publiczne [ELI API Sejmu](https://api.sejm.gov.pl/eli.html) (`https://api.sejm.gov.pl/eli`, definicja OpenAPI: `https://api.sejm.gov.pl/eli/openapi/`). Decyzję opisuje [ADR-0001](ADR/0001-legal-data-source.md).

ISAP (https://isap.sejm.gov.pl/) i Rządowe Centrum Legislacji (https://legislacja.gov.pl/) są rozszerzeniami po PoC. eli.gov.pl służy jako źródło trwałych identyfikatorów i linków dla użytkownika.

Endpointy wykorzystywane w PoC (według definicji OpenAPI, stan na 2026-12):

| Endpoint | Zastosowanie |
|---|---|
| `GET /acts/{publisher}/{year}/{position}` | Metadane aktu: `ELI`, `title`, `type`, `status`, `inForce`, `promulgation`, `announcementDate`, `entryIntoForce`, `validFrom`, `repealDate`, `changeDate`, flagi `textHTML` i `textPDF`, lista `texts`, mapa `references` |
| `GET /acts/{publisher}/{year}/{position}/text.html` | Treść aktu w HTML – podstawowe wejście parsera |
| `GET /acts/{publisher}/{year}/{position}/struct` | Struktura aktu udostępniana przez API – do porównania z wynikiem parsera |
| `GET /acts/{publisher}/{year}/{position}/references` | Powiązania z innymi aktami (np. „Akty zmieniające”, „Akty uchylające”) |
| `GET /acts/{publisher}/{year}/{position}/text.pdf` | PDF – tylko do zachowania kopii, nie jest parsowany w PoC |
| `GET /changes/acts` | Akty zmienione od podanej daty – do przyrostowej synchronizacji |
| `GET /references`, `/statuses`, `/types` | Słowniki typów powiązań, statusów i typów aktów |

Wyniki weryfikacji tych endpointów (2026-12-19) są w [ADR-0001](ADR/0001-legal-data-source.md#wyniki-weryfikacji-2026-12-19-zadanie-d-01). Sprawdzone zostały:

- dla których aktów korpusu `textHTML` ma wartość `true`;
- jakie typy plików występują w `texts` i czy wśród nich są teksty ujednolicone;
- jak w `references` oznaczane są teksty jednolite (obwieszczenia) wskazujące na akt bazowy;
- czy API ma limity zapytań lub warunki korzystania.

Nie wolno zakładać istnienia endpointu ani pola bez potwierdzenia w definicji OpenAPI lub w odpowiedzi API. Klient musi stosować ograniczenie szybkości zapytań (domyślnie 1 zapytanie na sekundę) i cache odpowiedzi.

Akt, który nie ma treści HTML, jest oznaczany jako `ingestion_status = NO_HTML_TEXT` i nie trafia do analizy w PoC.

### Model wersji aktu

Wersję aktu (`LegalActVersion`) stanowi jeden konkretny tekst pobrany ze źródła. Decyzję opisuje [ADR-0003](ADR/0003-act-version-model.md).

| Rodzaj tekstu (`text_kind`) | Co to jest | Rola w PoC |
|---|---|---|
| `ORIGINAL` | Tekst pierwotny ogłoszony w Dz.U. | Zawsze pobierany |
| `CONSOLIDATED` | Tekst jednolity ogłoszony obwieszczeniem jako osobna pozycja Dz.U. | Podstawa analizy, jeżeli istnieje |
| `UNIFIED` | Tekst ujednolicony (nieurzędowy), jeżeli API go udostępnia | Pobierany, jeżeli dostępny; oznaczany jako nieurzędowy |

Zasady:

1. Analiza z datą `legal_as_of` używa najnowszego tekstu jednolitego z treścią HTML ogłoszonego nie później niż ta data, a gdy go nie ma, tekstu pierwotnego. Nowsze teksty jednolite bez HTML są pomijane i oznaczają analizę jako częściową (ADR-0003, uzupełnienie).
2. Jeżeli po wybranym tekście jednolitym weszły w życie nowelizacje (z `references`), analiza dotycząca tego aktu jest oznaczana jako częściowa (`partial = true`), a problemy z niej nie mogą otrzymać statusu CONFIRMED bez sprawdzenia nowelizacji.
3. PoC nie odtwarza samodzielnie brzmienia aktu na dowolną datę przez nakładanie nowelizacji. To rozszerzenie po PoC.
4. Każda wersja ma `valid_from` i `valid_until` wyznaczone z metadanych źródła. Brak daty jest zapisywany jako `NULL`, nie zgadywany.

### Abstrakcja źródła danych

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

    async def get_act_references(self, identifier):
        ...
```

W PoC jedyną implementacją jest `SejmEliProvider`. Kolejne (`IsapProvider`, `RclProvider`) mogą zostać dodane później.

Nie wszystkie źródła muszą implementować wszystkie metody. Brak funkcji musi być jawnie sygnalizowany wyjątkiem `NotSupportedBySource`.

### Wymagania dotyczące źródeł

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

System musi rozróżniać tekst pierwotny, tekst jednolity i tekst ujednolicony (zob. „Model wersji aktu”).

### Integralność danych

Dla każdego pobranego dokumentu należy obliczać SHA-256.

Jeżeli treść zmieniła się względem poprzednio pobranej wersji, system powinien:

1. zachować poprzednią treść;
2. zapisać nową wersję;
3. oznaczyć dokument jako zmieniony;
4. zidentyfikować zmienione jednostki redakcyjne;
5. unieważnić lub oznaczyć jako wymagające ponownej weryfikacji analizy zależne od zmienionych przepisów.

---

## Parsowanie aktów prawnych

### Cel

Dokument prawny nie może być przechowywany wyłącznie jako zwykły tekst.

System musi odtworzyć jego strukturę.

Wejściem parsera w PoC jest wyłącznie HTML z endpointu `text.html`. Struktura z endpointu `struct` służy do kontroli jakości: rozbieżność liczby artykułów między parserem a `struct` jest raportowana jako ostrzeżenie.

### Hierarchia dokumentu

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

### Identyfikacja jednostki redakcyjnej

Każda jednostka ma dwa identyfikatory:

- `id` – klucz techniczny rekordu w danej wersji aktu;
- `logical_provision_id` – stabilny identyfikator logiczny, wspólny dla tej samej jednostki we wszystkich wersjach aktu.

`logical_provision_id` jest ścieżką zbudowaną z adresu ELI aktu i numeracji jednostek od korzenia, bez jednostek systematyzujących (księga, część, tytuł, dział, rozdział, oddział):

```text
DU/1997/553:art-261:par-1
DU/1994/89:art-5a:ust-2:pkt-3:lit-b
DU/1994/89:zal-1
```

Zasady:

1. Identyfikator zależy od numeracji, a nie od treści. Zmiana brzmienia przepisu nie zmienia identyfikatora.
2. Jednostki wstawione (np. art. 5a, ust. 2b) dostają identyfikator z pełnym oznaczeniem literowym (`art-5a`).
3. Jednostka uchylona zachowuje identyfikator i dostaje `is_repealed = true`. Tekst „(uchylony)” jest zapisywany jako jej oryginalny tekst.
4. Numer jednostki nie jest używany ponownie dla innej treści w obrębie jednego aktu (zasada techniki prawodawczej). Jeżeli parser wykryje taki przypadek, raportuje ostrzeżenie.
5. Jednostki systematyzujące mają własne identyfikatory (`DU/1997/553:rozdz-XX`), ale nie są częścią ścieżki przepisów.
6. Normalizacja numeracji: małe litery, bez spacji i kropek, cyfry rzymskie bez zmian (`art-5a`, `rozdz-iia`).
7. Numer z indeksem górnym (art. 5¹, w HTML `data-id="arti_5_1"`) ma segment `art-5_1`. Jednostki systematyzujące mają identyfikator złożony z nadrzędnych jednostek systematyzujących (`DU/1960/168:dzial-ii:rozdz-2`), bo numeracja rozdziałów powtarza się w działach.
8. Załączniki: `DU/1994/414:zal-1`. Jeżeli źródło zawiera dwie jednostki o tym samym numerze (np. uchylona i nowa lit. c), druga dostaje przyrostek `~2` i parser raportuje ostrzeżenie.
9. Ustęp bez numeru (`data-id="pass_"`, np. część wspólna po wyliczeniu w tekście jednolitym) nie dostaje własnego identyfikatora: jego tekst jest doklejany do poprzedniej jednostki tego samego rodzica. Defekty źródła, np. dwa punkty w jednym elemencie HTML (Prawo budowlane, art. 57 ust. 1 pkt 6 i 6a), nie są naprawiane: parser nie zgaduje struktury.

Implementacja: `backend/app/services/parser.py` (parser oparty na znacznikach `div.unit` z HTML ELI API, zob. ADR-0001). `original_text` jednostki to jej własny tekst: nagłówek i treść poza jednostkami podrzędnymi, bez przypisów. Tekst po jednostkach podrzędnych (część wspólna wyliczenia) należy do jednostki nadrzędnej.

### Zachowanie oryginalnego tekstu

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

### Jakość parsowania

Parser musi raportować:

- liczbę rozpoznanych artykułów;
- liczbę rozpoznanych ustępów;
- liczbę jednostek nierozpoznanych;
- potencjalne błędy hierarchii;
- nieciągłości numeracji;
- ostrzeżenia dotyczące niejednoznacznego formatowania.

Wersja aktu jest gotowa do analizy (`parse_quality = OK`), gdy:

- liczba artykułów zgadza się z endpointem `struct` lub różnica jest wyjaśniona ostrzeżeniem;
- jednostki nierozpoznane stanowią mniej niż 1% tekstu;
- nie ma błędów hierarchii.

Pozostałe wersje mają `parse_quality = DEGRADED` lub `FAILED`. Wersja `DEGRADED` może być analizowana, ale problemy z niej nie mogą otrzymać statusu CONFIRMED. Wersja `FAILED` nie jest analizowana.
