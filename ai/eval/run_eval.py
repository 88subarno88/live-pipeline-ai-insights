"""Execution-accuracy evaluation of the text-to-SQL layer.

For each question: run the gold SQL and the model's SQL on the same read-only
database and compare the RESULTS (not the SQL text).

Comparison rules:
  * floats rounded to 4 significant digits, dates/timestamps as ISO strings;
  * column names and column order are ignored: each gold column must match a
    distinct predicted column with the same values (extra predicted columns
    are allowed, e.g. the model also returned the symbol);
  * row order matters only when the question is marked ordered (top-N).

Run: python -m ai.eval.run_eval [--only q01,q02]
"""
import argparse
import json
import math
import time
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

from ai import llm
from ai.db import connect_readonly
from ai.text_to_sql import ask

HERE = Path(__file__).parent
OUT = HERE / "results"


def _norm(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(f"{float(v):.4g}")
    if isinstance(v, (date, datetime, pd.Timestamp)):
        return pd.Timestamp(v).strftime("%Y-%m-%d") if pd.Timestamp(v) == pd.Timestamp(v).normalize() \
            else pd.Timestamp(v).isoformat()
    if hasattr(v, "item"):  # numpy scalar
        return _norm(v.item())
    return str(v)


def _columns(df: pd.DataFrame) -> list[list]:
    return [[_norm(v) for v in df.iloc[:, j].tolist()] for j in range(df.shape[1])]


def results_match(gold: pd.DataFrame, pred: pd.DataFrame, ordered: bool) -> tuple[bool, str]:
    if len(gold) != len(pred):
        return False, f"row count {len(pred)} vs gold {len(gold)}"
    g_cols, p_cols = _columns(gold), _columns(pred)
    if len(p_cols) < len(g_cols):
        return False, f"{len(p_cols)} columns vs gold {len(g_cols)}"

    def key(col):  # multiset fingerprint of a column
        return sorted(map(repr, col))

    # candidate predicted columns for each gold column
    cands = [[j for j, pc in enumerate(p_cols) if key(pc) == key(gc)] for gc in g_cols]
    if any(not c for c in cands):
        return False, "values differ"
    # try assignments (tiny search: results have few columns)
    for combo in _assignments(cands):
        g_rows = list(zip(*g_cols)) if g_cols else []
        p_rows = list(zip(*[p_cols[j] for j in combo])) if combo else []
        if ordered and g_rows == p_rows:
            return True, ""
        if not ordered and Counter(map(repr, g_rows)) == Counter(map(repr, p_rows)):
            return True, ""
    return False, "row order differs" if ordered else "values differ"


def _assignments(cands, used=()):
    if not cands:
        yield ()
        return
    for j in cands[0]:
        if j not in used:
            for rest in _assignments(cands[1:], used + (j,)):
                yield (j,) + rest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    if not llm.is_available():
        raise SystemExit(f"LLM endpoint {llm.BASE_URL} not reachable")

    questions = yaml.safe_load((HERE / "questions.yaml").read_text())
    if args.only:
        keep = set(args.only.split(","))
        questions = [q for q in questions if q["id"] in keep]

    con = connect_readonly()
    data_max = str(con.execute("select max(obs_date) from marts.fct_coin_daily").fetchall()[0][0])
    rows = []
    for q in questions:
        gold = con.execute(q["gold_sql"]).df()
        ans = ask(q["question"], con=con, repair=True)

        def outcome(stage, error, result):
            if stage != "ok":
                return stage, error
            ok, why = results_match(gold, result, q.get("ordered", False))
            return ("correct", "") if ok else ("wrong_result", why)

        o1, d1 = outcome(ans.first_stage, ans.first_error, ans.first_result)
        o2, d2 = outcome(ans.stage, ans.error, ans.result)
        rows.append({
            "id": q["id"], "difficulty": q["difficulty"], "question": q["question"],
            "outcome_first_try": o1, "detail_first_try": d1,
            "outcome": o2, "detail": d2, "attempts": ans.attempts, "seconds": ans.seconds,
            "pred_sql": ans.sql, "first_sql": ans.first_sql, "gold_sql": q["gold_sql"].strip(),
        })
        print(f"{q['id']} [{q['difficulty']:<6}] first={o1:<17} final={o2:<17} {d2[:60]}")
    con.close()

    df = pd.DataFrame(rows)
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "results.csv", index=False)
    n = len(df)
    summary = {
        "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "model": llm.MODEL,
        "data_max_date": data_max,
        "n_questions": n,
        "accuracy_first_try": round((df.outcome_first_try == "correct").mean(), 4),
        "accuracy_with_repair": round((df.outcome == "correct").mean(), 4),
        "by_difficulty": {d: round((g.outcome == "correct").mean(), 4)
                          for d, g in df.groupby("difficulty")},
        "outcomes_final": df.outcome.value_counts().to_dict(),
        "outcomes_first_try": df.outcome_first_try.value_counts().to_dict(),
        "median_seconds": float(df.seconds.median()),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
