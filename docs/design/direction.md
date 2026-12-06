# Saturday OS visual direction — 2026-12-07

Status: owner-confirmed preferences; detailed design specification pending. Release issue #14. This is not approval of proposed colour tokens or a changed product contract.

## Confirmed by owner

- Floating sidebar with pill-shaped navigation; pill-shaped components are preferred.
- Spacious density.
- Muted visual treatment with frosted glass/blur and selectively brighter colours, inspired by the supplied ERP/POS reference.
- Operational dashboard as desired landing page.
- Accent colour and exact surface palette explicitly undecided.

## Proposed application (not yet approved)

- Use a lightly translucent floating shell/sidebar and occasional frosted surfaces; use opaque, readable forms and tables. A solid neutral fallback must preserve hierarchy when backdrop blur is unsupported or expensive. No decorative gradients, background artwork, animated blur or new effect dependencies. Check device performance before retaining blur.
- Pills for navigation, primary actions and selected filters; restrained radii for data-heavy fields and tables where appropriate. Generous spacing with responsive layouts, not wasted space. Explicit labels, visible keyboard focus, adequate contrast and comfortable mobile touch targets. Colour alone never communicates business status.
- A practical dashboard, with Stock Finder prominently available immediately (including variant selection and live availability if embedded), real quick actions and role-authorized operational figures only. Proposed examples: today's posted sales, released production, stock/materials needing attention and outstanding payments, only when verified native data and definitions exist. No fake data, growth percentages, decorative charts, or unavailable links. Do not calculate parallel financial or stock ledgers. Show explicit unavailable/offline states; no stale quantities as live.
- Current main PRODUCT.md requires Stock Finder first and neutral surfaces with one accent. The landing dashboard preference requires lead reconciliation of the product contract before changing default routing. Preserve direct Stock Finder access and release-critical workflows. Bright semantic statuses are not additional brand accents.

## Open decisions

Exact palette and primary accent, typography, surface opacity and blur/radius values, mobile navigation, dashboard data and layout, default route reconciliation. No mockups requested. Owner review required before finalizing detailed tokens and screens; implementation belongs to work/frontend and feature owners. UI-01 and device performance remain unverified.
