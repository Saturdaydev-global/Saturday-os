# Release workstream — 2026-12-07

Branch work/releases, starting commit 215b75ee4ee8be1bbd4b9a2b4342336c94a37a0a. RezSat verified. Read AGENTS, PRODUCT, HANDOFF, ACCEPTANCE, PARALLEL and relevant engineering skills. No shared frontend source, Odoo business files or shared handoff changed.

Baseline: Actions run 47685246031 successful; native stock tests 3/3, compressed JS 61.01 kB and CSS 1.18 kB. Artifact 16002557289 downloaded and inspected (72,417 byte ZIP). Recovered lockfile blob 62e243d6d69a955856392b48d04043736ea84698 byte-for-byte. Local npm 10.9.2 exists but npm/GitHub DNS fails and Docker is unavailable.

Changes: npm ci in Docker and workflow, actual Odoo browser smoke on desktop and mobile viewport, compressed bundle budget, Docker stats sample, approved release draft path with tested image digest and signed Windows artifacts, isolated backup/restore scripts and Dokploy compose. Tauri remote same-origin wrapper uses no remote IPC; native menu performs signed update check. PWA navigation remains network-only with explicit offline status. See deployment/README.md for exact owner configuration.

New checks and Windows builds: not yet verified at commit time. Cargo.lock must be recovered from Windows CI and committed, then enforce locked Rust builds. Owner must supply HTTPS origin, update hosting, signing key pair and release approval, and perform real device update/rollback, PWA installation, and restore drill. No production deployment, signature rejection, Windows performance or migration was verified. Repository API currently reports public visibility although docs say private; owner should verify intended visibility. Do not upload client data or credentials.

Next: inspect PR checks and artifacts, fix failures, commit Cargo.lock, run isolated backup restore and device acceptance before releasing. Do not merge own PR.

Follow-up: initial draft PR #7 head bc0fe717cfd0e4ef9a20dec4562c83d60fab13b3, run 47686669058 observed npm ci, npm test, TypeScript/Vite, compressed budget, Python compile and Docker image build successful; Odoo integration and Windows jobs still running at observation. Added version consistency check, hard release guard for committed Cargo.lock, digest-only deployment reference and automated isolated backup/restore verification of stock and an actual attachment. New checks require current PR CI evidence. Release and production remain blocked.
