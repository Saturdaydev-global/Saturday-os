## December 10 — direct implementation checkpoint
Owner requested a single reusable core and no agent dispatch. The reference addon, role-aware navigation and separately compiled React report are on a stacked branch from PR #59. No production installation or release. Host compatibility checks and lifecycle verification are being added; the reference is synthetic and excluded from the core Docker image. No independent reviewer or runtime success claimed.

Added independently versioned addon compatibility, image inventory and immutable core layer checks; host installation/upgrade uses native Odoo -i/-u with existing backup/maintenance/recovery. No extension removal, downgrade or automatic customer-specific update. Documentation bundled. Runtime rehearsal not yet executed.

Added native Settings flag and an actual disposable Docker/Playwright extension job: two independent databases, core-only versus enabled extension, same-core native install and version upgrade, permission/foreign-company denial, deactivation, preserved record and rejected downgrade/removal/replay. CI pending; no actual test pass yet. Release gate includes the extension job.
