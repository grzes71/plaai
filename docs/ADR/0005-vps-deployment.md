# ADR-0005: Wdrożenie na VPS z Docker Compose i Caddy

**Status:** Przyjęta
**Data:** 2026-12-16

## Kontekst

Aplikacja ma działać na prywatnym VPS (OVH), dostępna tylko dla właściciela. Specyfikacja 1.0 opisywała wyłącznie środowisko lokalne.

## Decyzja

- Na VPS działa ten sam Docker Compose co lokalnie, z nakładką `docker-compose.prod.yml`.
- Caddy jest reverse proxy i automatycznie zarządza certyfikatem TLS. *(Uzupełnienie 2026-12-19: używamy instancji Caddy, która już działa na serwerze i obsługuje inne witryny; druga nie mogłaby zająć portów 80 i 443. PLAAI dodaje do niej tylko własny blok witryny.)*
- Dostęp chroni logowanie jednego użytkownika w aplikacji (sesja w cookie).
- Kopie zapasowe bazy są wykonywane codziennie przez `pg_dump`.

## Konsekwencje

- Jedno środowisko do utrzymania, łatwe odtworzenie lokalnie.
- Brak automatycznego wdrożenia w PoC; aktualizacja ręczna przez `git pull` i `docker compose up`.

## Rozważane alternatywy

- Nginx + certbot: więcej konfiguracji ręcznej.
- Ochrona tylko przez basic auth w proxy: prostsza, ale bez wylogowania i limitu prób w aplikacji.
