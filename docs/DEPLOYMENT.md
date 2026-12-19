# Wdrożenie na VPS

> Część specyfikacji PLAAI. Dokument główny: [SPEC.md](SPEC.md).

Aplikacja działa na prywatnym VPS (OVH) dla jednego użytkownika, w Docker Compose, za współdzielonym reverse proxy Caddy z automatycznym certyfikatem TLS. Decyzję opisuje [ADR-0005](ADR/0005-vps-deployment.md).

## Wymagania serwera

| Zasób | Minimum | Uwagi |
|---|---|---|
| CPU | 2 vCPU | Parsowanie i embeddingi są lekkie; LLM działa w chmurze providera AI |
| RAM | 4 GB | PostgreSQL, backend, worker, frontend i Caddy |
| Dysk | 40 GB SSD | Korpus 20–30 ustaw z wersjami to setki MB; reszta na kopie zapasowe i obrazy |
| System | Ubuntu LTS | Docker Engine i Docker Compose v2 |

### Serwer produkcyjny

| Zasób | Wartość | Ocena |
|---|---|---|
| System | Ubuntu 26.04.1 LTS, wirtualizacja KVM | Spełnia wymagania |
| CPU | 4 vCPU (Intel Haswell) | Z zapasem |
| RAM | 7,6 GiB | Z zapasem; wystarcza także na budowanie obrazu Next.js na serwerze |
| Dysk | 72 GB (69 GB wolne) | Z zapasem na korpus, obrazy i 7+4 kopie bazy |

Limity pamięci kontenerów (`mem_limit`): postgres 2 GB, backend 1 GB, worker 1,5 GB, frontend 1 GB. Reszta zostaje dla systemu i budowania obrazów.

## Nazwa hosta i TLS

1. Domena właściciela: `v-app.pl`. Aplikacja działa pod subdomeną `plaai.v-app.pl`, żeby domena główna pozostała wolna dla innych usług.
2. W DNS domeny trzeba dodać rekord `A` (oraz `AAAA`, jeżeli VPS ma IPv6) `plaai.v-app.pl` wskazujący na adres VPS.
3. Nazwa jest ustawiana w zmiennej `PUBLIC_HOSTNAME=plaai.v-app.pl` oraz w bloku witryny Caddy (`deploy/caddy/plaai.caddy`).
4. Caddy automatycznie uzyskuje i odnawia certyfikat Let's Encrypt.
5. Ruch HTTP jest przekierowywany na HTTPS.

## Usługi i sieć

- Publicznie otwarte są tylko porty 22 (SSH), 80 i 443.
- Na serwerze działa już jedna instancja Caddy (`/opt/stacks/caddy`), która obsługuje także inne witryny w domenie `v-app.pl` i zajmuje porty 80 i 443. PLAAI nie uruchamia własnego Caddy: dodaje blok witryny `deploy/caddy/plaai.caddy` do wspólnego `Caddyfile`, a kontenery backend i frontend dołączają do sieci Docker `caddy_default`.
- Caddy kieruje `/api/*`, `/health`, `/docs` i `/openapi.json` do backendu (dokumentacja API wymaga zalogowania), pozostałe ścieżki do frontendu.
- PostgreSQL, backend, worker i frontend są dostępne tylko w sieciach Docker; żaden port PLAAI nie jest publikowany na serwerze.
- Zapora: `ufw` z regułami tylko dla portów 22, 80, 443.
- SSH: logowanie wyłącznie kluczem, bez logowania hasłem na konto root.

## Konfiguracja produkcyjna

- `docker-compose.prod.yml` nadpisuje środowisko lokalne: obrazy produkcyjne (bez zależności deweloperskich), `restart: unless-stopped`, limity pamięci, rotacja logów, brak mapowania portów, sieć `caddy_default`.
- Kod leży w `/opt/stacks/plaai`. Plik `.env` ustawia `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml`, więc zwykłe `docker compose` używa na serwerze obu plików.
- Sekrety (`AI_API_KEY`, `AI_EMBEDDING_API_KEY`, `SESSION_SECRET`, hasło bazy) są w pliku `.env` na serwerze z uprawnieniami `600`, nigdy w repozytorium.
- Konto użytkownika tworzy się raz: `docker compose exec backend python scripts/create_user.py`.

## Aktualizacja

1. `git pull` na serwerze z gałęzi `main`.
2. `sudo docker compose up -d --build`.
3. Migracje Alembic uruchamiają się automatycznie przy starcie backendu (`alembic upgrade head`), przed przyjęciem ruchu.
4. Po aktualizacji sprawdzenie `https://<PUBLIC_HOSTNAME>/health`.

Automatyczne wdrożenie z GitHub Actions jest rozszerzeniem po PoC.

## Kopie zapasowe

- Codziennie o 03:00 skrypt `scripts/backup_db.sh` wykonuje `pg_dump` w formacie custom do katalogu `/var/backups/plaai/` (`deploy/cron/plaai-backup` w `/etc/cron.d/`, log w `/var/log/plaai-backup.log`).
- Przechowywanych jest 7 kopii dziennych i 4 tygodniowe.
- Co najmniej raz w miesiącu kopia jest kopiowana poza VPS (np. OVH Object Storage lub komputer właściciela).
- Procedura odtworzenia (`pg_restore`) jest opisana w README i sprawdzona raz w etapie 1.

## Monitorowanie

- Healthchecki Docker dla wszystkich usług.
- Logi w formacie JSON, rotowane przez Docker (`max-size: 10m`, `max-file: 5`).
- Dashboard pokazuje status ostatniej analizy i wykorzystanie budżetu.
