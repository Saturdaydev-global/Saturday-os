## December 10 — direct implementation checkpoint
Owner requested a single reusable core and no agent dispatch. The reference addon, role-aware navigation and separately compiled React report are on a stacked branch from PR #59. No production installation or release. Host compatibility checks and lifecycle verification are being added; the reference is synthetic and excluded from the core Docker image. No independent reviewer or runtime success claimed.

Added independently versioned addon compatibility, image inventory and immutable core layer checks; host installation/upgrade uses native Odoo -i/-u with existing backup/maintenance/recovery. No extension removal, downgrade or automatic customer-specific update. Documentation bundled. Runtime rehearsal not yet executed.
