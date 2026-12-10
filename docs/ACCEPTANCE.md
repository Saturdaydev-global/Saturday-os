# Release verification

Record each test's command, environment, result and evidence. Unrun tests are not passes.

| ID | Observable requirement |
|---|---|
| ST-01 | Select size/colour/type; exactly the matching native variants appear. Excluded combinations return no rows. Changing filters cannot display results from the previous filter. |
| ST-02 | Check quantity equal to available, one above, zero, invalid and no stock; never create a reservation just by searching. |
| ST-03 | Two simultaneous orders for the last stock: no two full allocations; native reserved/free quantities reconcile, partial/backorder obvious. Cancellation frees unused reservation; delivery reduces physical stock. |
| ST-04 | Reject unauthorized inventory API access and cross-company records. Network interruption must not present stale data as live. |
| MFG-01 | Record 1,000 produced, 25 rejected: exactly 975 saleable after approved release; no duplicate result on retry. Material issue/return balances reconcile with native movements. |
| BUY-01 | Receive a supplier delivery, record two partial payments and receiver evidence, reconcile quantity and payable; duplicate request does not post twice. |
| SALE-01 | Generate a bill with two valid variants, correct native totals in LKR, partial and full payments, print/download and re-open posted record. Invoicing is not automatic dispatch. Reject invalid quantity and unauthorized price changes. |
| SALE-02 | Cancel/retry/timeout concurrent writes; no duplicated invoices, payments or stock movement; failed mutations rollback. |
| HR-01 | Attendance and departure, approved OT, advances across periods and actual paid salary reconcile; verify wage policy, privacy and role restrictions. |
| UTIL-01 | Four water and five electricity accounts; two partial payments, due/paid dates and balance match native accounts. |
| UI-01 | Stock check, production entry, bill creation, receiving and attendance tested by a nontechnical operator on phone and desktop; keyboard and accessible labels. |
| REL-01 | PWA install, offline status, update with no lost data; signed Windows update, wrong-signature rejection, restart and compatible API. Verify actual Windows WebView process tree and low-end phone performance. |
| OPS-01 | Database and filestore backup restored on a new instance; credentials rotated; production HTTPS, role isolation, rollback documented. |

Test data must be synthetic. Keep client identities, actual account IDs and supplier NICs out of the repository and CI logs. Do not weaken tests to meet the deadline.

## Self-hosting release gates — December 10
| ID | Observable requirement |
|---|---|
| OPS-02 | Download checksum-verified versioned deployment package; both image refs are literal verified registry digests. Install on clean disposable Docker Compose and real Dokploy without manual DB/volume/config/digest provisioning. Native addon ready; protected first admin; HTTPS route and no public DB/management exposure. |
| OPS-03 | Repeat install, restart and recreate containers; same credentials, DB UUID, committed synthetic business records and attachment. Concurrent/interrupted bootstrap and missing/inconsistent secrets fail closed or safely resume; no defaults, regenerated credentials, data overwrite or log/artifact leakage. |
| OPS-04 | Execute health and backup setup, verified offsite copy/retention/failure reporting, version upgrade with backup and replay, injected failure and rollback/restore into isolated project. Verify matching image/data/filestore, records and attachments; reject tampered backup and unsafe targets; no automatic loss of newer writes. |
| REL-02 | Distributor follows all nine packaged guides without source familiarity; generic Windows client connects to independent HTTPS workspaces, secure origin and session isolation; physical Windows signed updater and PWA acceptance per REL-01. |
Record exact candidate SHA, package checksum, actual image digests, infrastructure, commands and results. A missing disposable Dokploy or device test is a blocker, not a pass. #13 implements; #16 independently verifies; #17 reviews; #18 integrates.
