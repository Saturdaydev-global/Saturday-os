# 7 — Server and desktop updates

Keep the previous verified package and pre-update backup. Use the restricted host runner, not the web application or an unrestricted Dokploy webhook. Do not enable floating tags or automatic Dokploy git deployments.

## Promote a release

An operator with the offline Ed25519 release-signing key reviews the exact CI-verified server ZIP, image references and compatibility. Create a JSON manifest with the following fields (all are mandatory):

- schema: 1; server_version, desktop_version, min_server_version, min_desktop_version: numeric three-part versions.
- channel: stable or beta; notes: release notes.
- image and postgres_image: full digest-pinned references from the ZIP release.json.
- odoo_major: 19; postgres_major: 16; migration_required and security: JSON booleans.
- bundle_url: direct HTTPS URL on the same origin as the manifest; bundle_sha256: SHA256 of the exact ZIP.
- expires_at: UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format.

Sign the exact bytes only after explicit release approval:

    openssl pkeyutl -sign -inkey OFFLINE-PRIVATE-KEY.pem -rawin -in release.json -out release.sig

Publish ZIP, JSON and raw 64-byte signature over HTTPS (no redirects). Publish only approved releases, retain old packages, and keep the private key offline. Provision the corresponding public PEM on each host through an independently trusted channel. Do not use a key downloaded with the manifest. A separate channel URL is required for each channel.

## Configure and operate

Create /etc/saturday-os/updates.json owned by the host operator, not writable by others. Example (replace every example value with the deployment's actual configuration):

    {
      "manifest_url": "https://updates.example.invalid/stable/release.json",
      "signature_url": "https://updates.example.invalid/stable/release.sig",
      "public_key": "/etc/saturday-os/release-public.pem",
      "channel": "stable",
      "policy": "manual",
      "maintenance_hour_utc": 2
    }

From the trusted installed package:

    sudo python3 server_updates.py check
    sudo python3 server_updates.py apply --approve EXACT_MANIFEST_SHA256

The approval binds to the signed manifest bytes printed by check, not a mutable tag. For scheduled checks, set policy to scheduled or security and invoke server_updates.py scheduled from a host-owned systemd timer or cron (e.g. once per hour). The packaged saturday-update.service and saturday-update.timer are for the default Compose installation only. Copy the verified package into /opt/saturday-os/updater (root-owned, not web-writable), install both unit files under /etc/systemd/system, then run systemctl daemon-reload and systemctl enable --now saturday-update.timer. For nondefault state/project, use a root-owned service override. Disable the timer during manual recovery. Only the configured UTC hour permits automatic application. Migration-marked releases always require manual approval. Use --state and --project before the action for nondefault installs. Do not give the web process access to this script, configuration, Docker or host credentials. Status/history are private files in the installation state directory; the last completed pre-upgrade snapshot is retained in status. The layer_delta.py utility compares compressed OCI blob descriptor bytes for two digest references; it does not measure wire transfer overhead.

The runner verifies signatures, expiry, channel, versions, exact PostgreSQL pin, bundle hash and package metadata before invoking the existing host installation upgrade. The restricted runner refuses Compose changes other than the application image digest and verifies the actual Odoo major version. Docker Compose pulls only the application image's missing layers, backs up database and filestore, verifies identity/health and stops on failure. For no-migration releases the candidate must recognize the existing installed addon version before the upgrade; explicit migrations use native Odoo -u. On failure follow 08-ROLLBACK.md; never automatically overwrite newer writes.

For Dokploy, leave Dokploy's own Auto Deploy disabled. On the same host add a dokploy object to updates.json: api_url (HTTPS Dokploy origin), compose_id (exact service ID), workspace_url (HTTPS Saturday OS origin), api_key_file (root-owned mode 0600). Grant the dedicated credential access to this one service, service update and deployment create/read only. The adapter checks Raw Compose, fixed local App Name, exact state/project environment, disabled auto-deploy and HTTPS database identity before backup, then updates only the approved Compose file and requests a deployment with freshVolumes false. It waits for its own deployment record and verifies public HTTPS identity and local image health. It refuses unconfigured recognized Dokploy networks. No token is mounted or sent to the web application. If the API fails, keep maintenance active and follow recovery; do not blindly redeploy or automatically roll back newer writes. API contract is source-reviewed and unit-tested, not a real Dokploy acceptance test. Enable only after a disposable rehearsal of the installed Dokploy version.

The administrator Updates view displays host-reported status, available version, notes, policy, schedule, backup and recent history. It cannot execute host commands or approve deployments; use the authorized host runner.

Windows remains separate: the Verify workflow release input builds a server-only draft; desktop_release builds a signed Windows draft with its own desktop-v tag and version from Tauri/Cargo. Ordinary server releases never require signed Windows packaging. Publish a compatible signed installer and signature to the approved HTTPS desktop endpoint before changing its latest.json. The client checks at startup, downloads through the pinned signed Tauri updater and asks before installing/restarting; the manual Check for updates menu remains available. Declining discards the in-memory package; it never forces a restart. Physical Windows compatibility and pending-request recovery must still be verified.
