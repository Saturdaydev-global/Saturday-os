# Saturday OS visual direction — 2026-12-07

Status: owner-confirmed preferences; detailed design specification pending. Release issue #14. The five source brand colours are approved by owner instruction; derived UI treatments and changed default routing are not yet approved.

## Confirmed by owner

- Floating sidebar with pill-shaped navigation; pill-shaped components are preferred.
- Spacious density.
- Muted visual treatment with frosted glass/blur and selectively brighter colours, inspired by the supplied ERP/POS reference.
- Operational dashboard as desired landing page.
- Adopt the five exact brand colours from the owner-provided corporate proposal; Terracotta primary accent, Warm Cream primary background.

## Owner-approved colour palette

Source: owner-provided corporate website and factory management proposal, section 3, p. 4; owner explicitly directed adoption. Only generic colours and interface roles are recorded here, not the confidential proposal or client records.

| Colour | Hex | Interface role |
|---|---|---|
| Warm Cream | #FCFCF9 | Primary page background and clean light surfaces |
| Deep Charcoal | #1F2421 | Primary headings and body text |
| Stone Grey | #6B726E | Secondary labels, borders and structural dividers |
| Muted Olive Green | #4A6352 | Status indicators and natural visual balance |
| Terracotta | #C85A32 | Primary action buttons, active states and key highlights |

Terracotta is the sole primary brand accent. The previous lime/periwinkle/tangerine suggestions are superseded. Keep colour tokens centralized and configurable for future deployments.

### Proposed accessible application (derived tokens, not additional source brand colours)

- `--color-background: #FCFCF9`; `--color-text: #1F2421`; `--color-muted: #6B726E`; `--color-olive: #4A6352`; `--color-accent: #C85A32`.
- `--color-accent-action: #B34B29` for filled buttons with Warm Cream text (5.17:1 contrast); exact Terracotta with Cream is 4.12:1 and with white 4.23:1, insufficient for normal-size text at WCAG AA. Use exact Terracotta for non-text accents, outlines, large text meeting contrast, and pale accent surfaces paired with dark text. Proposed darker hover/pressed token #AC4726 (5.55:1 with Cream).
- Proposed frosted shell: `rgba(252,252,249,0.85)` over solid neutral background, opaque Cream fallback. Proposed subtle neutral, olive and terracotta tints derived by mixing the approved colours with Cream; no independent pastel palette. Confirm contrast against actual composited surfaces, including focus and disabled states. Avoid applying Stone Grey at reduced opacity to essential labels. Cream/Charcoal 15.33:1, Cream/Stone Grey 4.80:1, Cream/Olive 6.39:1, computed for opaque colours only.
- Olive is used for positive indicators with explicit text; warning/error/disabled states require distinct readable labels/icons, not colour alone. Exact semantic variants and surface opacity still subject to design and actual browser/device verification.
- The source also specifies keyboard-friendly forms and high-density spreadsheet-style admin tables (p. 4). Reconcile with owner preference for spacious shell: compact data rows where useful, comfortable entry controls and touch targets; no unnecessary dashboard density. This is a proposed implementation, not a new owner decision.

## Proposed application (not yet approved)

- Use a lightly translucent floating shell/sidebar and occasional frosted surfaces; use opaque, readable forms and tables. A solid neutral fallback must preserve hierarchy when backdrop blur is unsupported or expensive. No decorative gradients, background artwork, animated blur or new effect dependencies. Check device performance before retaining blur.
- Pills for navigation, primary actions and selected filters; restrained radii for data-heavy fields and tables where appropriate. Generous spacing with responsive layouts, not wasted space. Explicit labels, visible keyboard focus, adequate contrast and comfortable mobile touch targets. Colour alone never communicates business status.
- A practical dashboard, with Stock Finder prominently available immediately (including variant selection and live availability if embedded), real quick actions and role-authorized operational figures only. Proposed examples: today's posted sales, released production, stock/materials needing attention and outstanding payments, only when verified native data and definitions exist. No fake data, growth percentages, decorative charts, or unavailable links. Do not calculate parallel financial or stock ledgers. Show explicit unavailable/offline states; no stale quantities as live.
- Current main PRODUCT.md requires Stock Finder first and neutral surfaces with one accent. The landing dashboard preference requires lead reconciliation of the product contract before changing default routing. Preserve direct Stock Finder access and release-critical workflows. Bright semantic statuses are not additional brand accents.

## Open decisions

Typography, derived semantic/surface colours, surface opacity and blur/radius values, mobile navigation, dashboard data and layout, default route reconciliation. No mockups requested. Owner review required before finalizing detailed tokens and screens; implementation belongs to work/frontend and feature owners. UI-01 and device performance remain unverified.
