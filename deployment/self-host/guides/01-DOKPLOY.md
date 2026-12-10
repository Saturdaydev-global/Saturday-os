# 1 — Ubuntu 24.04 VPS with Dokploy

Use the existing secured Contabo/equivalent VPS and Dokploy installation. Do not rerun VPS bootstrap or install another control panel. Confirm Docker Compose v2, Python 3.11+, registry access, disk capacity, approved maintenance window and DNS.

1. Verify and extract the approved server ZIP as described in INSTALL.md. In Dokploy create a Project > Environment > Docker Compose service (not Stack), choose Raw, disable Auto Deploy and do not add a domain yet. Save the raw compose.yaml without deploying. Note the exact generated App Name shown below the service name; Dokploy uses this as its Compose project name (`docker compose -p <appName>`).
2. SSH to the host. Choose a unique absolute private state path for this workspace (example /opt/saturday-os/factory-state). From the verified package run:

       sudo python3 self_host.py --state /opt/saturday-os/factory-state --project EXACT_APP_NAME install
       sudo python3 self_host.py --state /opt/saturday-os/factory-state --project EXACT_APP_NAME health

   This creates credentials, native volumes, a no-demo database and a randomized initial admin privately. Do not start Dokploy first. Do not guess the project name; use the exact App Name or stop and confirm the deployment command.

3. In the Dokploy Environment tab set only SAT_STATE_DIR=/opt/saturday-os/factory-state and SAT_PROJECT_NAME=EXACT_APP_NAME. These are paths/identifiers, not credentials. Keep the literal image references unchanged. Deploy without a domain. Check the actual container and volume labels with `docker ps --filter label=com.docker.compose.project=EXACT_APP_NAME` and `docker volume ls --filter label=com.docker.compose.project=EXACT_APP_NAME`. Run the health command again. If the names differ, stop; never start a second database.
4. Run the admin command using the same state/project. Retrieve the initial password through the restricted SSH terminal (sudo cat the reported file, never paste it into Dokploy or a ticket). Establish the initial HTTPS route privately/restricted to the administrator's IP. Add DNS and a Dokploy domain targeting service odoo, port 8069; enable HTTPS and HTTP redirect. Restrict /web/database/* through the existing reverse proxy. Do not publish ports 5432 or 8069. Redeploy the same Compose and confirm the same database identity.
5. Sign in as admin, change the initial password through native Odoo Settings, transfer the password to the approved password manager and securely remove the initial-admin file after verifying the new login. Configure business settings, users and the offsite backup schedule; test an isolated restore. Only then remove the temporary routing restriction and admit users.

Dokploy modifies Compose for its domain network. Do not enable Auto Deploy. During upgrade, remove/restrict the route, use 07-UPDATES.md on the host, then replace the Raw Compose with the exact new version, preserve App Name and SAT_STATE_DIR, redeploy, and repeat health/HTTPS checks before reopening access. A host-level recreation may remove Dokploy-added routing labels; reapply the Dokploy domain rather than editing the pinned Compose.

Official references: https://docs.dokploy.com/docs/core/docker-compose and https://docs.dokploy.com/docs/core/docker-compose/domains. Actual Dokploy HTTPS acceptance remains a separate deployment test.
