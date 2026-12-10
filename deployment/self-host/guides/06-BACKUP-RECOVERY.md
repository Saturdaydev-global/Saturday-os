# 6 — Backups and disaster recovery

Approve downtime, local retention and real off-server encrypted storage with the owner. Mount the remote filesystem separately and provision two private 0700 directories, one on local storage and one at the separately mounted off-server root. Use real remote storage, not a second directory on the same disk.

From the installed verified package, with the same --state and --project options used at install, configure and run:

    sudo python3 self_host.py backup-config /secure/local /secure/offsite 7 30
    sudo python3 self_host.py backup

The sample counts are examples, not a business policy. The script validates the separate mount and retention, stops Odoo for a consistent native database dump and filestore archive, records exact image references, checks payload and provenance, mirrors atomically, and only then rotates backups. It restarts the app for ordinary scheduled backups. Missing mount, corrupt data or failed copy must report failure. Check the result and restore periodically.

The package includes saturday-backup.service, saturday-backup.timer and saturday-backup-alert.service. Install them in /etc/systemd/system only after adapting the service: set WorkingDirectory to the installed package; remove the old EnvironmentFile line; set ExecStart to /usr/bin/python3 /opt/saturday-os/releases/VERSION/self_host.py --state /opt/saturday-os/state --project saturday-os backup (use your actual paths/project). Keep OnFailure. Set the timer to the approved timezone/window. Run systemctl daemon-reload, systemctl start saturday-backup.service, inspect journalctl -u saturday-backup.service, configure external monitoring to deliver the daemon.err failure notification and test alert delivery. Enable --now saturday-backup.timer only after successful rehearsal. Keep the verified package and a secured separately backed-up copy of private installation configuration. Never upload backups or credentials to GitHub.

For disaster recovery, extract the exact version from the snapshot's images.json and matching approved release. Verify package and backup checksums. Use a unique new restore-* project and new absolute state path:

    sudo python3 self_host.py --project restore-drill --state /opt/saturday-os/restore-drill restore /secure/offsite/saturday-YYYYMMDDTHHMMSSZ

The command refuses existing containers/volumes/state and mismatched or tampered backups. It generates isolated DB/master credentials, restores the actual database and filestore, checks UUID and leaves the app stopped in maintenance. Restored administrator accounts keep their backed-up passwords. With the isolated instance's matching Compose and state, an authorized administrator can run native Odoo shell privately (see 08) to audit native record counts, balances, stock, permissions and actual attachment bytes. Do not enable cron, mail or integrations in a cloned database. A controlled cutover requires explicit owner approval and reconciliation; the script never overwrites live data or automatically exposes a restored copy.
