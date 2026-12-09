# December 10 independent factory-day extension

This test-only change extends the existing committed receipt, manufacture, curing,
reservation, invoice, payment and dispatch scenario without replacing its native
transaction assertions. CI sets `SAT_QA_FACTORY_FULL_DAY=1` for the main factory
journey only. The historical upgrade fixture and its audit remain unchanged when
the flag is absent. The existing receipt evidence and independent contention
tests are preserved.

The new scenario adds actual attendance and duplicate-arrival rejection before
purchasing, a new customer in the competing sales transaction, a lot-specific
partial return (3 good, 2 damaged), partial refund and native credit, nine
synthetic utility accounts and a partially paid bill, approved wage and overtime
amounts, advance and settlement, independently posted native payments and salary
matching, departure, and daily report readback. Fresh authenticated sessions
exercise request replay. CI restarts Odoo before a new ORM shell verifies native
stock, lots, accounts, payments and HR allocations. No client policies are inferred.

Verification is pending execution on the exact PR head. Do not mark this
scenario passed from prior CI, or interpret synthetic operator tests as client
UAT. Related issues #16, #17, #18. No production deployment.


First execution (48346615846, Linux job 148455358074) reached native salary payment posting after return/refund and utility checks. The HTTP RPC test adapter assumed every successful method returned a result field; native action_post has no return value. Accept the empty successful JSON-RPC envelope only for that explicit call and immediately verify paid state, exact amount and posted native journal entry before matching. No product rule or acceptance assertion weakened. Rerun full CI on updated branch including merged PR #55.
