# Saturday OS — distributor installation

Use the approved versioned server ZIP and its published SHA256SUMS. The ZIP contains exact registry image digests, the source revision, architecture, scripts and all nine guides. No Git checkout, build, database provisioning, passwords or image-digest entry is needed. Linux x86-64, Docker Engine with Compose v2, Python 3.11+, an already secured host and approved registry access are required.

Download the ZIP and the external checksum manifest over trusted HTTPS. Verify the ZIP entry against the approved manifest before extracting. In the extracted folder run `sha256sum --strict -c SHA256SUMS`. Install the extracted package to a stable root-owned directory such as /opt/saturday-os/releases/0.1.0. Do not run untrusted archives or substitute a floating image tag.

Choose the server guide and follow it before adding a public route:

1. [Dokploy on a bootstrapped Ubuntu 24.04 VPS](01-DOKPLOY.md)
2. [Plain Docker Compose with HTTPS](02-COMPOSE-HTTPS.md)
3. [Windows workspace connection](03-WINDOWS.md)
4. [Install the PWA](04-PWA.md)
5. [First business configuration](05-BUSINESS-SETUP.md)
6. [Backup and disaster recovery](06-BACKUP-RECOVERY.md)
7. [Server and desktop updates](07-UPDATES.md)
8. [Rollback](08-ROLLBACK.md)
9. [Troubleshooting](09-TROUBLESHOOTING.md)

Commands below use sudo and run from the verified extracted package. Keep the same Linux account, state path and Compose project for all lifecycle operations. Docker access is privileged. Separate PostgreSQL administrator, unprivileged application database role, Odoo master and first administrator secrets are generated once under the 0700 state directory and its 0700 secrets directory; individual files are mounted read-only into the required container. Do not make the state directory public, synchronize it to Git, or add it to release assets. Protect host backups and Docker access. No public production deployment until independent acceptance and owner approval.
