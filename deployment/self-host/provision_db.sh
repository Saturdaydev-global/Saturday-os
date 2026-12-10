#!/usr/bin/env bash
set -euo pipefail
# Run only against the newly created, private PostgreSQL service. No secret
# appears in process arguments; psql's password command sends an encrypted verifier.
docker compose exec -T db sh -ec '
    test "$(psql -U postgres -d postgres -Atqc "SELECT count(*) FROM pg_roles WHERE rolname = '\''odoo'\''")" = 0
    test "$(psql -U postgres -d postgres -Atqc "SELECT count(*) FROM pg_database WHERE datname = '\''saturday'\''")" = 0
    psql -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE odoo LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION"
    { cat /run/secrets/pg-password; cat /run/secrets/pg-password; } |
        psql -U postgres -d postgres -v ON_ERROR_STOP=1 -c "\\password odoo"
    createdb -U postgres -O odoo saturday
'
