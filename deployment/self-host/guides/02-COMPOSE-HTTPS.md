# 2 — Standard Docker Compose with HTTPS

On a secured Linux x86-64 host with Docker Compose v2 and Python 3.11+, verify the server package. For the default project and state path, run:

    sudo python3 self_host.py install
    sudo python3 self_host.py health
    sudo python3 self_host.py admin

The package starts only private containers. There is no host port mapping for either database or app. Repeating install with the same package and state checks the installed DB and never resets credentials or runs addon migration. Use a unique --project and --state for each customer; never share volumes.

Use the host's existing HTTPS reverse proxy. For a Docker-based proxy on the same host, connect its container to the Saturday OS project network, for example `sudo docker network connect saturday-os_default YOUR_PROXY_CONTAINER`. Keep the database on its private network and use the Odoo container DNS name saturday-os-odoo-1:8069 as upstream (inspect `docker compose -p saturday-os -f /opt/saturday-os/state/compose.yaml ps` for the actual service name). For Caddy on that network, a site configuration is:

    your-domain.example {
        @management path /web/database /web/database/*
        respond @management 404
        reverse_proxy saturday-os-odoo-1:8069
    }

Configure the real domain and a valid certificate using the existing proxy's certificate mechanism. Keep this route private/IP-restricted until first login and password change. Preserve Host and forwarded HTTPS scheme; do not expose direct Odoo or PostgreSQL host ports. If the existing proxy runs directly on the host instead of Docker, have the server administrator configure a private upstream network or supported loopback-only forwarding; do not open Odoo to the internet.

Check `https://your-domain/sat/api/desktop-identity` returns product saturday-os, protocol 1 and the expected instance UUID from the private state/control/identity file. Verify login, HTTPS redirect, a denied /web/database/manager route, no open public 5432/8069, no demo data, role isolation and backup restoration. Change the initial password, then remove the stored initial-admin file when no longer needed. Follow 05 and 06 before admitting users.
