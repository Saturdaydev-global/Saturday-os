# 7 — Server and desktop updates

Do not use floating tags, automatic Dokploy deployment or normal startup migrations. Download and verify the next approved versioned server ZIP. Retain the current verified package. Rehearse the new image and migration on a restored disposable instance with native records, attachments and request replay before approving production.

Restrict the existing HTTPS route, notify users, finish transactions and verify offsite backup configuration. From the current installed package run:

    sudo python3 self_host.py upgrade /opt/saturday-os/releases/NEXT_VERSION

Supply the existing --state and --project before upgrade if nondefault. The command checks a newer version, pulls the pinned candidate, takes a verified offsite pre-upgrade backup and stops Odoo, blocks startup during explicit native addon migration, verifies identity and health, and preserves volumes. A PostgreSQL image change is refused pending a separate database migration rehearsal. Keep the printed pre-upgrade snapshot and exact prior package outside automatic retention until the owner accepts the upgrade.

For Dokploy, update Raw Compose from the new package only after the host upgrade, preserve App Name and state path, redeploy with route restricted, then verify health and HTTPS before restoring access. For plain Compose reattach the private proxy if container recreation requires it. Reconfigure scheduled backup to the new verified package. If migration or readiness fails, do not retry blindly: follow 08-ROLLBACK.md.

Update Windows only after the compatible server is verified. The release's signed installer and signature must be published to the approved HTTPS update channel before latest.json is changed. Use Saturday OS > Check for updates, review the update, close outstanding work, install and restart. Wrong signatures/downgrades must be rejected. Verify server identity, login and transactions. Browser/PWA users accept the update/reload after finishing work. No unsigned production installers or automatic update promotion.
