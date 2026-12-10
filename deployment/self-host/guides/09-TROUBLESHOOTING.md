# 9 — Troubleshooting

Start with `sudo python3 self_host.py health` using the original --state and --project. Inspect Docker service status and limited private logs using the state Compose file and exact project:

    sudo env SAT_STATE_DIR=/opt/saturday-os/state SAT_PROJECT_NAME=saturday-os docker compose -p saturday-os -f /opt/saturday-os/state/compose.yaml ps
    sudo env SAT_STATE_DIR=/opt/saturday-os/state SAT_PROJECT_NAME=saturday-os docker compose -p saturday-os -f /opt/saturday-os/state/compose.yaml logs --tail 100 odoo db

Do not share private logs or configuration unredacted. Image pull: check registry authentication, approved digest, architecture and disk space; never substitute a tag. Missing or inconsistent credential files: stop and recover the original protected state from a trusted private backup; do not generate new secrets over existing volumes. Existing partial database or filestore: retain it for inspection and recovery. A failed initial install before the first admin transaction is deliberately not resumed blindly. If the installer confirms no business data exists, arrange a new isolated project and retain the failed project until explicitly approved for cleanup.

Health failure: verify both services, module readiness, UUID and private configuration. 502/TLS: check proxy target odoo:8069, network membership, forwarded HTTPS and certificates. Dokploy: confirm exact App Name and unchanged volume labels. Login: use the current admin password, not the initial file after rotation; use native administrator recovery through an authorized maintenance session, never database password or SQL edits to user records. DB credential rotation requires a separately approved maintenance procedure and coordinated PostgreSQL role/config update; never edit just one file. Restore failure: verify the pair and exact image provenance, select a new restore-* target. If an upgrade failed, leave maintenance active and use the prior package and backup.

Never run docker compose down -v on a real installation. Never enable auto-deploy or apply an unreviewed migration. Escalate missing credentials, mismatched database identity, incomplete migration and failed recovery to the release engineer.
