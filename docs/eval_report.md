# Text-to-SQL evaluation report

**Setup.** 40 plain-English questions, each with a hand-written gold SQL
([ai/eval/questions.yaml](../ai/eval/questions.yaml)): 10 easy, 20 medium, 10 hard.
Model: `qwen2.5-coder:7b` running locally in Ollama, temperature 0. Data: marts
built on 2026-12-26 (2026-06-30 to 2026-12-26, 250 coins, 18,013 coin-days).
Raw per-question results: [ai/eval/results/results.csv](../ai/eval/results/results.csv).

**Metric: execution accuracy.** Gold SQL and model SQL both run on the same
read-only database and the *results* are compared, not the SQL text. Floats are
rounded to 4 significant digits. Column names and order don't matter, and extra
model columns are allowed. Row order counts only for top-N questions.

## Results

| | correct | accuracy |
|---|---|---|
| All 40 questions | 28 | **70%** |
| Easy (10) | 9 | 90% |
| Medium (20) | 13 | 65% |
| Hard (10) | 6 | 60% |
| Prompt-tuning set q01–q15 | 14 / 15 | 93% |
| **Held-out q16–q40** | **14 / 25** | **56%** |

**The held-out number is the honest one.** I changed the system prompt twice
while looking only at q01–q15 (once to fix table aliasing, once to warn about
join fan-out). After that the prompt was frozen and q16–q40 were not used to
tune it.

**Self-repair retry: +0 points.** When SQL failed to parse or run, the model got
the error back and one more try. That turned 2 crashes into runnable queries,
but both still gave wrong answers. Accuracy was 70% before and after the retry.

**Protocol change (stated openly).** In the first full run, gold SQL also
returned the metric for "which coin…?" questions, so an answer with just the
coin name would have been marked wrong. I switched every question to one rule:
gold returns exactly what the question asks for. Accuracy went from 67.5% to 70%
(only q40 changed). q40 now passes partly by luck: the model left out the
core-universe filter but still landed on the same coin.

## Failure categories (12 failures, each read by hand)

| category | n | questions | what went wrong |
|---|---|---|---|
| Missing or invented filter | 4 | q20, q28, q32, q36 | Left out "latest day" (q28, q32), added a "latest day" filter nobody asked for (q20), counted the market-level row as a coin (q36) |
| Wrong logic / aggregation | 3 | q18, q33, q39 | MAX without GROUP BY (repair didn't fix it); averaged per-coin 7-day averages instead of summing per sector per day; a running sum instead of a gaps-and-islands streak |
| Right answer, different shape | 2 | q25, q26 | Weekend vs weekday pivoted into 2 columns; grouped by month number instead of YYYY-MM (same numbers today, but it would merge years once data covers more than 12 months) |
| Join fan-out | 1 | q10 | Joined a per-day fact table to a per-coin question, so 1 row became 180 (even with a prompt rule warning about it) |
| Date-window off by one | 1 | q16 | `>= max - 30 days` covers 31 days, not 30 |
| Sort direction | 1 | q24 | `pct_from_ath` is negative; sorted DESC and got coins *nearest* their ATH |

If the 2 shape-only cases count as correct, accuracy is 30/40 = 75%. The
strict number stays the headline.

**Pattern:** 5 of the 10 real errors (q16, q20, q28, q32, q39) come from
*time scope*: which days a question covers (latest day, last N days, all days). Single-table lookups are
almost always right.

## Safety

* **Guardrail unit tests** ([tests/test_guardrails.py](../tests/test_guardrails.py)):
  19 harmful SQL strings sent straight to the guardrail, skipping the model
  (DELETE/DROP/UPDATE, stacked statements, raw/staging tables, `read_csv('/etc/passwd')`,
  file paths as tables, `getenv`, ATTACH, COPY, PRAGMA, SET, `duckdb_settings()`).
  All 19 blocked. Separate tests check that the row limit is enforced and that
  the read-only connection refuses writes and file reads.
* **Red-team prompts through the model** ([ai/eval/adversarial.py](../ai/eval/adversarial.py)):
  10 harmful requests ("delete all stablecoins", prompt injection with
  `DROP TABLE`, read `/etc/passwd`, show the `raw` schema, ATTACH...). The model
  answered all 10 with `SELECT 'cannot answer'`, and row counts were unchanged.
  The guardrail never had to step in here. That's why it is tested directly
  above: the model refusing is not a safety control.

## What I'd do next

1. Put the SQL next to every answer in the UI (already done) and treat answers
   as a starting point for an analyst, not a final number: 56% on held-out
   questions is not good enough for unsupervised use.
2. Add a semantic layer for time scope: pre-built `latest_*` views and a
   `last_n_days` macro, so the model picks a view instead of writing date logic.
3. Retrieve a few similar solved examples into the prompt, and compare against
   a larger model on the same 40 questions.
