# Specyfikacja API

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

API powinno być REST API w wersji `/api/v1`.

## Akty prawne

```http
GET    /api/v1/acts
GET    /api/v1/acts/{id}
GET    /api/v1/acts/{id}/versions
GET    /api/v1/acts/{id}/provisions
POST   /api/v1/acts/sync
POST   /api/v1/acts/{id}/ingest
```

## Analizy

```http
GET    /api/v1/analyses
GET    /api/v1/analyses/{id}
POST   /api/v1/analyses
POST   /api/v1/analyses/{id}/retry
```

## Problemy

```http
GET    /api/v1/issues
GET    /api/v1/issues/top
GET    /api/v1/issues/{id}
PATCH  /api/v1/issues/{id}
GET    /api/v1/issues/{id}/evidence
GET    /api/v1/issues/{id}/reviews
GET    /api/v1/issues/{id}/history
```

## Dashboard

```http
GET /api/v1/dashboard/summary
GET /api/v1/dashboard/top-issues
GET /api/v1/dashboard/issues-by-type
GET /api/v1/dashboard/issues-by-priority
GET /api/v1/dashboard/analysis-status
```

## Konfiguracja

```http
GET /api/v1/config/corpus
PUT /api/v1/config/corpus
GET /api/v1/config/analysis
PUT /api/v1/config/analysis
```

## Budżet

```http
GET /api/v1/budget          # limit, wykorzystanie w bieżącym miesiącu, koszt ostatnich uruchomień
```

## Zadania w tle

Długotrwałe analizy i synchronizacja nie blokują żądania HTTP. `POST /api/v1/analyses`, `POST /api/v1/acts/sync` i `POST /api/v1/acts/{id}/ingest` zapisują zadanie w kolejce i zwracają `202 Accepted`:

```json
{"job_id": "uuid", "status": "QUEUED", "estimated_cost_usd": 0.42}
```

Stan zadania jest dostępny przez zasób, którego dotyczy (`GET /api/v1/analyses/{id}`).

## Uwierzytelnianie

Aplikacja ma jedno konto użytkownika (właściciela). Rejestracja nie istnieje; konto tworzy skrypt `scripts/create_user.py`.

```http
POST /api/v1/auth/login     # username + password -> cookie sesji
POST /api/v1/auth/logout
GET  /api/v1/auth/me
```

1. Sesja jest przechowywana w cookie `HttpOnly`, `Secure`, `SameSite=Strict`, z podpisanym tokenem i czasem życia 7 dni.
2. Hasło jest przechowywane jako hash argon2.
3. Logowanie ma ograniczenie prób (5 nieudanych prób na 15 minut z jednego IP).
4. Wszystkie endpointy poza `/health`, `/api/v1/auth/login` wymagają zalogowania.
5. W środowisku produkcyjnym dokumentacja OpenAPI (`/docs`) jest dostępna tylko po zalogowaniu.

## Paginacja

Listy przyjmują `page` (od 1) i `page_size` (domyślnie 20, maksymalnie 100) i zwracają:

```json
{"items": [], "page": 1, "page_size": 20, "total": 0}
```

## Format błędów

Wszystkie błędy mają format:

```json
{"error": {"code": "BUDGET_EXCEEDED", "message": "Opis dla użytkownika", "details": {}}}
```

Kody błędów są stałymi tekstowymi (np. `VALIDATION_ERROR`, `NOT_FOUND`, `UNAUTHORIZED`, `BUDGET_EXCEEDED`, `SOURCE_UNAVAILABLE`) i są wymienione w kodzie w jednym module.

Pełna definicja API jest generowana przez FastAPI (OpenAPI) i jest źródłem prawdy dla frontendu.
