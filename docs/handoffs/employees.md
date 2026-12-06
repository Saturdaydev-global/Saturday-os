# Employees — work/employees

Starting commit: 215b75ee4ee8be1bbd4b9a2b4342336c94a37a0a. See current PR head for changes.

Native hr.employee and hr.attendance, same-origin authenticated employee search, date history and explicit arrival/departure. Manage-all attendance officer role required; current-company only. Arrival UUID and native unique open-attendance index prevent duplicate open sessions; departure targets an existing attendance ID. CSRF-protected POST. Employee creation/edit remains native Management.

OCA/payroll 19.0 manifests reviewed: payroll 19.0.1.0.2 depends on hr_holidays and mail; payroll_account 19.0.1.0.0 depends on payroll and account. No pinned-image install proof and no confirmed Sri Lankan wage/OT/advance policy. Do not install or compute statutory payroll yet.

Shared edits: addon __init__, controllers/__init__, tests/__init__, frontend main.tsx (Employees route/link). No dependency, release or shared handoff changes.

Verification: local git ls-remote cannot resolve github.com; Docker unavailable. HTTP tests added, not run locally. CI and browser journey pending. Check concurrent arrival/retry, native index migration against existing attendance data, manager role setup and mobile use before release. HR-01 incomplete until approved wage/advance/payment workflow and policy verification.
