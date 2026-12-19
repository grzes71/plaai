# ADR-0003: Model wersji aktu

**Status:** Przyjęta
**Data:** 2026-12-16

## Kontekst

Specyfikacja 1.0 wymagała rozróżnienia tekstu pierwotnego, jednolitego, ujednoliconego i historycznego brzmienia, ale nie określała, czym jest `LegalActVersion` ani jak wybrać tekst dla daty `legal_as_of`.

## Decyzja

- `LegalActVersion` to jeden konkretny tekst pobrany ze źródła, z rodzajem `text_kind`: ORIGINAL, CONSOLIDATED (tekst jednolity z obwieszczenia) lub UNIFIED (nieurzędowy tekst ujednolicony, jeżeli dostępny).
- Analiza dla `legal_as_of` używa najnowszego tekstu jednolitego obowiązującego w tej dacie, a gdy go nie ma, tekstu pierwotnego.
- Jeżeli po wybranym tekście weszły w życie nowelizacje, analiza jest oznaczana jako częściowa i jej wyniki nie mogą mieć statusu CONFIRMED.
- PoC nie odtwarza brzmienia na dowolną datę przez nakładanie nowelizacji.

## Konsekwencje

- Model jest prosty i oparty wyłącznie na tekstach urzędowych.
- Akty często nowelizowane, bez świeżego tekstu jednolitego, będą miały wyniki częściowe.
- Jeżeli weryfikacja API (ADR-0001) pokaże dostępność tekstów ujednoliconych, można je przyjąć jako podstawę analizy w osobnym ADR.

## Uzupełnienie po weryfikacji API (2026-12-19)

Weryfikacja ELI API (ADR-0001) pokazała, że najnowsze teksty jednolite często są dostępne tylko w PDF. Doprecyzowanie zasady wyboru:

- Podstawą analizy jest najnowszy tekst jednolity **z treścią HTML**, ogłoszony nie później niż `legal_as_of`.
- Nowsze teksty jednolite bez HTML są pomijane i zapisywane przy akcie (`version_selection.skipped_without_html`). Ich istnienie oznacza, że po wybranym tekście były nowelizacje, więc analiza aktu jest częściowa (`partial = true`).
- Nowelizacje wskazane przez źródło po wybranym tekście (`Nowelizacje po tekście jednolitym`) również oznaczają analizę jako częściową.
- Tekst pierwotny jest zawsze pobierany i przechowywany, ale nie jest podstawą analizy, gdy istnieje tekst jednolity z HTML.

Na 2026-12-19 wszystkie 6 aktów Fazy A ma wyniki częściowe (tekst z 2024 r.). Ustalenie aktualnego brzmienia wymaga parsera PDF albo nakładania nowelizacji, czyli rozszerzenia po PoC.

## Rozważane alternatywy

- Samodzielne nakładanie nowelizacji: bardzo trudne i podatne na błędy, poza zakresem PoC.
