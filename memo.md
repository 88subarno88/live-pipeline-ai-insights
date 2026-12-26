# Memo: self-serve daily crypto market metrics

**To:** VP, Data · **Re:** Can stakeholders self-serve daily metrics and ask questions in plain English?

**Bottom line.** The daily dashboard is ready to rely on. The plain-English "Ask
your data" feature is not: it answers about 7 in 10 test questions correctly, and
only 56% of questions it wasn't tuned on. Ship it as an exploration aid that
shows its SQL, not as a source of numbers.

**What runs every day, with no one involved**
- 01:17 UTC: pull the top 250 coins, global totals and sector tags; store each pull
  as a new file (nothing is overwritten, so any day can be replayed).
- Build a tested star schema (dbt, 54 checks): unique keys, valid values,
  relationships, non-negative money, stablecoins near $1, and a cross-check between
  two API endpoints.
- If data is stale, a check fails, or a coin's volume jumps to ≥ 3× its normal level
  (and is statistically unusual), a GitHub Issue opens automatically.

**Why the numbers can be trusted**
- The tests already caught two real problems that would have reached the dashboard:
  1. A timezone bug that shifted dates by a day on some machines.
  2. The vendor's "total market" figure is about $65B *smaller* than the sum of its
     own top coins, most likely because it leaves out tokenized real-world assets
     (about $45B of the gap).
     We now tag those assets separately rather than mixing two definitions.
- Market totals are computed over a fixed set of 100 coins, so they don't jump when
  the coverage of the source changes.

**The AI layer, honestly**
- 40 test questions with known answers: 70% correct overall (easy 90%, hard 60%);
  56% on questions not used to tune the prompt.
- Safety held: it never produced harmful SQL in 10 deliberate attempts. Separately,
  a SQL filter and a read-only database connection block writes, file access and
  any tables outside the reporting layer.
- The real risk is *quietly wrong* answers. Half of its errors were about which
  days a question covers ("latest day" vs "all days").

**Decisions needed**
1. Approve the dashboard as the daily source of truth (no cost: free API, free CI).
2. Keep "Ask your data" labelled experimental, with the SQL always visible.
3. Fund one follow-up: pre-built "latest day" / "last N days" views for the model,
   then re-run the same 40-question test. Target: ≥ 80% on held-out questions before
   wider rollout.
