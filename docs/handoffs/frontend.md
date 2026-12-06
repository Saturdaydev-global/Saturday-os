# Frontend handoff — 2026-12-07

Branch: work/frontend. Base: bd42b6e5433840b3deb206f4ba125c0c58005e0d. See current PR head for exact revision.

Extracted the existing shared shell into frontend/src/components/AppShell.tsx with a navigation landmark, keyboard skip link and focusable main region. Existing destinations and styling retained; no links to incomplete modules. Main content now aligns to the top; narrow filters and pagination can wrap. Browser offline events unmount the read-only Stock Finder, hiding old stock and aborting its requests; reconnect remounts and fetches fresh stock. Filters reset on reconnect deliberately. Do not use this unmount strategy for future write forms with unsaved drafts. Browser online state does not guarantee server reachability; existing API failure handling remains.

Shared seams: frontend/src/main.tsx and style.css; new connection.ts, AppShell.tsx, tests/connection.test.mjs. No feature-owned files, API contracts, dependencies, Odoo or release files changed. No approved docs/design/ on base; no new visual direction or Layro dependencies. Native elements suffice.

Verification: local Node 22.16.0, reconstructed exact connection.ts and test: node --experimental-strip-types --test ../tests/connection.test.mjs (1 passed); tsc --noEmit --strict --target ES2022 --lib ES2022,DOM src/connection.ts (passed using locally installed compiler, not pinned project compiler). Git clone and npm registry DNS failed; full local build and browser journey not run. Existing PR Verify workflow runs npm test, build and native Odoo integration. CI result not known at commit time.

Next: verify exact PR CI, coordinate QA browser checks for Tab → skip link, desktop/mobile navigation, offline hiding and reconnect fetching, including server unreachable while browser reports online. Integrate approved design and real feature navigation once feature routes and access contracts exist. UI-01, PWA/Windows and performance gates remain open. Do not merge before review and applicable checks.
