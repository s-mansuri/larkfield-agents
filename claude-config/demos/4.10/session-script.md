# Lesson 4.10 live session script (Claude Code, interactive)

Target: **`saleor/saleor`** (https://github.com/saleor/saleor), pinned at commit
**`a31848549f5dc5843fe9e66422bf34a915559ee5`** (main on 2026-10-12, 10:59 UTC). Checked from the repo
itself on 2026-10-12:

- **Licence:** BSD 3-Clause (`LICENSE` at that commit; GitHub reports `BSD-3-Clause`). It allows
  showing and redistributing the code in a commercial course, provided the copyright notice and
  licence are kept and Saleor's or Mirumee's names are not used to endorse the course.
- **Size:** 4,359 Python files, 856,407 lines of Python (202,491 outside tests and migrations).
- **The flow the phases target:** refund entry points are GraphQL mutations
  (`saleor/graphql/payment/mutations/payment/payment_refund.py` `PaymentRefund`,
  `saleor/graphql/order/mutations/order_refund.py` `OrderRefund`,
  `saleor/graphql/order/mutations/fulfillment_refund_products.py`, the granted-refund mutations);
  they reach the gateway through `saleor/payment/gateway.py` `refund()`. Refund amounts are computed
  in `saleor/order/actions.py` `_calculate_refund_amount()` and checked in
  `saleor/payment/gateway.py` `_validate_refund_amount()`. Gift cards (`saleor/giftcard/`) and
  refund webhooks (`saleor/webhook/`, `saleor/plugins/webhook/`) exist for Run A's follow-ups, and
  19 test files have "refund" in their path. `explore_manifest.py`'s `PHASES` fit as written.
- **Already in the repo:** a 657-line `CLAUDE.md` (and an identical `AGENTS.md`) plus project skills
  under `.claude/skills/`. They load into every session, so the first `/context` reading is not
  empty. Append the compact section to that `CLAUDE.md`; do not replace it.

Clone: `git clone https://github.com/saleor/saleor /tmp/rec/target/saleor && git -C
/tmp/rec/target/saleor checkout a31848549f5dc5843fe9e66422bf34a915559ee5`.

**Attribution to show on screen** (lower third for the whole take, and in the lesson's source list):

> Code shown: Saleor (github.com/saleor/saleor), commit a318485. BSD 3-Clause License.
> © 2020–2023 Saleor Commerce, © 2010–2020 Mirumee Software. Not affiliated with or endorsed by Saleor.

Model: the session default (`/model` shows it). Record `/context` at each marked point.

## Run A: the BEFORE (one long session, no structure)

1. `claude -n explore-before`
2. `Read through the payment and order code and explain how refunds work.`
3. `/context`  (record: how much is messages and tool results)
4. Ask three follow-ups that each cause wide reads:
   - `Which tests cover partial refunds?`
   - `Where are gift cards handled during a refund?`
   - `How do webhooks report a failed refund back?`
5. `/context`  (record)
6. Ask a question whose answer was established in step 2:
   `Which function computes the refundable amount? Give the file path.`
   (Saleor does this in functions, not a class; the real answers are listed under Target above.)
   Planted failure to look for: a generic answer ("typically a RefundService...") or a path that does
   not exist. Check the path with `ls`.

## Run B: the AFTER (scratchpad, subagents, summary between phases, /compact)

1. Append `CLAUDE-compact-section.md` to the target repo's CLAUDE.md. Copy
   `agents/refund-tracer.md` to the target repo's `.claude/agents/`.
2. `claude -n explore-after`
3. Phase map:
   `Use the Explore subagent (medium thoroughness) to find every test file that touches refunds or payments, and the public entry points that start a refund. Write the results to .exploration/SCRATCHPAD.md under "map".`
4. `/context`  (record: the Explore subagent's file reads are not in this context)
5. Summary before the next phase:
   `Summarise the map phase in ten lines or fewer at the top of the scratchpad. Then use the refund-tracer subagent to trace the refund flow from the entry point to the gateway call, giving it that summary in its brief.`
6. `/compact Keep confirmed paths and symbols, the current phase and open questions; drop search output.`
7. `/context`  (record)
8. The same question as Run A step 6. Expected: the answer cites the scratchpad entry and a path that exists.

## Run C: crash recovery and changed files

1. In a terminal (not in Claude Code): `python explore_manifest.py --repo /tmp/rec/target/saleor` with `LIVE=1`,
   interrupt it with Ctrl-C during the `trace` phase.
2. Run it again: expected `[resume] ... skipped` for finished questions and only the remainder run.
3. Edit a file the trace cited, commit, run again: expected only the findings citing that file re-run,
   each prompt naming the changed file.
4. Back in Claude Code: `claude --resume explore-after`, then
   `Files changed since we last spoke: <path>. Re-check only what depends on it, using the scratchpad.`
