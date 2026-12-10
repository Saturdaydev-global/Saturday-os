# 8 — Failed upgrade and rollback

If upgrade fails, keep the failed stack private and stopped. Do not remove its volumes, clear the maintenance marker, run -u again, or switch only the image tag. Preserve the failed data and logs. Notify the owner and identify the verified pre-upgrade backup and exact previous package; any later committed writes must be reconciled before cutover.

From the verified previous package run:

    sudo python3 self_host.py --project restore-rollback --state /opt/saturday-os/restore-rollback rollback /secure/offsite/saturday-YYYYMMDDTHHMMSSZ

The command is an isolated restore, not an in-place downgrade. It refuses existing targets or different image references, verifies database/filestore and provenance checksums, restores both and leaves the clone in maintenance. To audit privately using its native shell, substitute the exact state/project:

    sudo env SAT_STATE_DIR=/opt/saturday-os/restore-rollback SAT_PROJECT_NAME=restore-rollback docker compose -p restore-rollback -f /opt/saturday-os/restore-rollback/compose.yaml run --rm -T --no-deps --entrypoint odoo odoo shell -c /etc/odoo/odoo.conf -d saturday --no-http --max-cron-threads=0

Check UUID, users, permissions, financial/stock records, attachment bytes, request references and the pre-upgrade boundary. Never run public routing or cron on the clone. For an approved production recovery, a qualified operator must verify the old authority is stopped, disable duplicate integrations, reconcile later writes and explicitly authorize promotion. No automatic cutover or destructive reset is included.
