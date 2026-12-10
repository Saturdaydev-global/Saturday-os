# Saturday OS 0.1.0 — Release candidate

Not yet authorized for public distribution or production deployment. Requires owner approval, signing, exact-main verification and device acceptance.

Reusable Odoo Community 19 / PostgreSQL 16 business operations system with one React frontend for browser, PWA and Windows Tauri. Native modules cover stock, production, purchasing, sales/invoices/payments, attendance/wages, utility bills and operational reports.

Generic Windows setup checks the HTTPS server product, protocol and database UUID before connecting. The client saves the approved server locally, isolates each server's WebView session and grants remote pages no native IPC capabilities. Tauri updater signing is distinct from Windows Authenticode code signing.

Bundle targets: Windows x64 installer, GHCR image and immutable digest, pinned PostgreSQL image, Compose, environment/configuration examples, guarded initializer, backup/restore scripts, Dokploy guide, signed updater manifest and checksums. No offline inventory/financial writes or automatic database migrations. Physical signed update, logout/restart and invalid-signature tests remain unverified.
