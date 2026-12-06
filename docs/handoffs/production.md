# Production — 2026-12-06

Branch: work/production; initial base 215b75ee. Review the current PR head for the implementation commit.

Native manufacturing orders carry the production date, responsible employee, request key/hash and loss/release metadata. Actual consumption is reserved and posted through native BOM moves, rejected and damaged pieces are native scrap, and good pieces remain in a separate internal holding location until a manufacturing manager releases them using a native stock move. No custom inventory ledger. The API uses native session CSRF, current company, MRP groups, one transaction, a unique company/request key and a same-MO write for release retry serialization.

Setup: Inventory manager creates a dedicated internal location outside every saleable stock subtree and sets Production holding location on the warehouse in Management. Configure one-step manufacturing, stockable untracked variants, stockable untracked BOM components, BOM in the product stock unit and no work orders/by-products; flexible BOM consumption is necessary for variances without a native approval wizard. Keep holding locations isolated from unrelated routes and manual transfers. Managers release after physical curing/quality inspection; no automatic curing duration assumed. Use HTTPS. No offline writes.

Shared edits: frontend/src/main.tsx (import, navigation, query entry), addon __init__.py (models), controllers/__init__.py, tests/__init__.py, manifest (warehouse configuration view). All other changes production-owned.

Verification: HTTP integration cases added for 1000/25, actual 1010 material, holding, manager authorization, replay, mismatch, insufficient-material rollback and invalid input. CI has not yet been inspected at the time this file was written. Concurrent independent transactions, cross-company fixtures, browser journey, lot/serial-tracked materials, additional quality losses after entry, and client configuration remain unverified or unsupported. Do not deploy until current-head CI and manual acceptance pass.
