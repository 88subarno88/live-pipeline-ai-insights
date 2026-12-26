"""Question -> SQL -> guarded, read-only execution.

Run: python -m ai.text_to_sql "Which 5 coins had the highest volume yesterday?"
"""
import sys
import time
from dataclasses import dataclass, field

import pandas as pd

from ai import llm
from ai.db import connect_readonly
from ai.guardrails import GuardrailError, check_sql
from ai.schema_context import build_schema_context

SYSTEM_PROMPT = """You are a careful analytics engineer. Write ONE DuckDB SQL SELECT query that answers the user's question using ONLY the tables below.

Rules:
- Read-only: a single SELECT (CTEs allowed). Never INSERT/UPDATE/DELETE/CREATE/DROP or any other statement.
- Use only the tables and columns listed. Write table names as marts.<table> and give each a short alias, e.g.
  FROM marts.fct_coin_daily f JOIN marts.dim_coin d ON d.coin_id = f.coin_id
  then refer to columns as f.price_usd, d.coin_name.
- Returns are fractions (0.05 = +5%). Dominance columns are percents (0-100).
- "latest" / "today" / "now" = the max obs_date in marts.fct_coin_daily, not current_date.
- Join fct_coin_daily to dim_coin on coin_id when you need names, symbols, sector or is_stablecoin.
- Don't join tables you don't need: fct_coin_daily has one row per coin PER DAY, so joining it to a
  dim_coin question repeats every coin once per day.
- Return only the columns needed to answer, with clear aliases.
- If the question cannot be answered from these tables, return: SELECT 'cannot answer' AS answer
- Reply with the SQL only, inside one ```sql block.

{schema}
"""


@dataclass
class Answer:
    question: str
    sql: str | None = None
    safe_sql: str | None = None
    result: pd.DataFrame | None = None
    error: str | None = None
    stage: str = "ok"          # ok | llm_error | guardrail_blocked | exec_error
    attempts: int = 0
    seconds: float = 0.0
    raw_replies: list[str] = field(default_factory=list)
    # Outcome of attempt 1 alone, so evaluation can report it separately.
    first_stage: str | None = None
    first_error: str | None = None
    first_sql: str | None = None
    first_result: pd.DataFrame | None = None


def _messages(schema: str, question: str, history: list[dict]) -> list[dict]:
    return [{"role": "system", "content": SYSTEM_PROMPT.format(schema=schema)},
            {"role": "user", "content": question}, *history]


def ask(question: str, con=None, repair: bool = True) -> Answer:
    """Generate SQL; if it is blocked or errors, optionally give the model one
    chance to fix it using the error message (self-repair)."""
    t0 = time.time()
    own = con is None
    con = con or connect_readonly()
    ans = Answer(question)
    schema = build_schema_context(con)
    history: list[dict] = []
    try:
        for attempt in range(1, 3 if repair else 2):
            ans.attempts = attempt
            try:
                reply = llm.chat(_messages(schema, question, history))
            except Exception as e:
                ans.stage, ans.error = "llm_error", str(e)
                break
            ans.raw_replies.append(reply)
            ans.sql = llm.extract_sql(reply)
            try:
                ans.safe_sql = check_sql(ans.sql)
            except GuardrailError as e:
                ans.stage, ans.error = "guardrail_blocked", str(e)
            else:
                try:
                    ans.result = con.execute(ans.safe_sql).df()
                    ans.stage, ans.error = "ok", None
                except Exception as e:
                    ans.stage, ans.error = "exec_error", str(e).splitlines()[0]
            if attempt == 1:
                ans.first_stage, ans.first_error = ans.stage, ans.error
                ans.first_sql, ans.first_result = ans.sql, ans.result
            if ans.stage == "ok":
                break
            history = [{"role": "assistant", "content": reply},
                       {"role": "user", "content":
                        f"That query failed: {ans.error}\nFix it. Reply with the corrected SQL only."}]
    finally:
        if own:
            con.close()
    if ans.first_stage is None:  # failed before any SQL came back
        ans.first_stage, ans.first_error = ans.stage, ans.error
    ans.seconds = round(time.time() - t0, 2)
    return ans


if __name__ == "__main__":
    a = ask(" ".join(sys.argv[1:]) or "What was the total core market volume on the latest day?")
    print(a.sql, "\n---", a.stage, a.error or "")
    if a.result is not None:
        print(a.result.head(20).to_string())
