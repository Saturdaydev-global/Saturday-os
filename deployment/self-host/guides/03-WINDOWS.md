# 3 — Connect Windows to a workspace

Use an approved Windows x64 NSIS installer from the release, not the unsigned PR artifact. Verify the download checksum and follow your organization's Windows publisher/SmartScreen policy. Tauri update signatures and Windows Authenticode signing are different controls.

1. Run the installer on a supported Windows machine with WebView2 available.
2. Open Saturday OS. At Connect to your workspace enter your business's exact HTTPS address, for example https://factory.example.com/sat/. Do not enter an Odoo master or database password.
3. The desktop validates product, protocol, TLS and instance identity. Confirm the workspace, then log in with your own Odoo user credentials.
4. Sign out and reopen the app to verify session behavior. Use the application's workspace change control if moving to another independent server; verify the new identity and that sessions do not transfer. The app is an online client, not a local financial database.

Stop if TLS, product/protocol or identity checks fail. Never bypass them or use an untrusted HTTP URL. The distributor must test Windows installation, server switch, login/logout, restart, printing and signed update/rejection on real hardware before release.
