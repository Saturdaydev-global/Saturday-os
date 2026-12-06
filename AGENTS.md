# Saturday OS — engineering instructions

Repository: https://github.com/Saturdaydev-global/Saturday-os. Always use the RezSat GitHub connection for repository operations.

Read docs/HANDOFF.md, docs/PRODUCT.md and docs/ACCEPTANCE.md, then inspect the current branch, open issues and real tests before editing. The repository is the source of truth, not a previous chat. Target first factory release: 2026-12-11 (Asia/Colombo).

The owner manually activates the nine specialist agents. Main-chat lead follows [docs/LEAD.md](docs/LEAD.md) and [docs/RELEASE-11.md](docs/RELEASE-11.md), creates scoped GitHub tasks and supplies exact activation prompts. A role-free `Continue Saturday OS` is the lead role unless the owner explicitly requests a worker. Workers follow RESUME.md for safe recovery. Do not require old chats.

## Engineering rules
- Reuse Odoo Community's native stock, manufacturing, order, accounting, purchase and HR workflows. Extend with the smallest addon/controller needed; never write to Odoo tables directly or invent a second ledger. Check upstream APIs at the pinned release before invoking them. Keep one PostgreSQL authority per deployment.
- Use existing React/Vite code, native HTML and plain CSS for simple controls. No ornamental charts, gradients, stock images, dashboard filler, decorative badges, dead controls, verbose in-app help, multiple component libraries or unnecessary dependencies. Design for nontechnical workers, phone and desktop. LKR, Asia/Colombo, clear quantity units. English first; structure labels for Sinhala localization.
- Preserve native permissions and company isolation. No sudo() to bypass access checks, shared admin token, credentials or personal/client records in source. Use fake fixtures only, even in this private repository.
- Every business mutation must use one native transaction; validate input, enforce authorization, protect against duplicate submission using durable idempotency where applicable, and test rollback/retry/concurrency. Odoo order confirmation is not necessarily a full reservation; never present a backorder as available stock.
- No offline financial/inventory writes until a durable queue and conflict rules pass tests. Never sync raw Odoo database tables bidirectionally. Offline status must be obvious; no false success or stale stock represented as live.
- No unnecessary servers, Redis, Kubernetes, framework changes or client forks. One UI codebase; PWA first, Tauri wrapper for Windows, upstream signed updater. Release automation must pass checks before deployment. Backend schema migration requires backup, compatibility and rollback plan.
- Work in small real vertical slices. Prefer one concise commit per working slice, natural sentence-case commit subjects, not Conventional Commit prefixes. Do not call something finished without evidence from the actual app boundary.

## Agent skills
Read applicable source from [RezSat/agent-skills](https://github.com/RezSat/agent-skills): skills/rezsat/engineering-delivery/SKILL.md, engineering-style/SKILL.md, frontend-engineering/SKILL.md, typescript-quality/SKILL.md, react-quality/SKILL.md, python-quality/SKILL.md. Use Layro only if a genuinely reusable component is needed; inspect its source and dependencies first. Native desktop UI migration to Rune is out of scope because Windows is a wrapper for the web UI. Don't copy skills blindly or install global tools without approval. The project rules above take precedence.

## End of every session
For parallel feature branches follow the latest main version of docs/PARALLEL.md; update the assigned docs/handoffs/<workstream>.md instead of editing the shared handoff. The integration lead updates docs/HANDOFF.md on main. Record branch/commit, actual commands/results, incomplete paths, blockers and next executable step. Keep docs short and avoid re-planning settled architecture. Never fabricate CI, tests, benchmarks or deployed behavior. Design direction requires owner approval; QA and independent reviewer report evidence tied to the exact PR revision. A shared RezSat identity is not a separate GitHub approval identity. Prefer a reviewable commit or PR; don't merge or deploy unverified code. Preserve user changes.
