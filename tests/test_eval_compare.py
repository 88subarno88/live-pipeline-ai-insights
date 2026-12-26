import pandas as pd

from ai.eval.run_eval import results_match

GOLD = pd.DataFrame({"coin": ["bitcoin", "ethereum"], "vol": [3.123456e10, 1.5e10]})


def test_same_result_different_names_and_extra_column():
    pred = pd.DataFrame({"symbol": ["btc", "eth"], "volume_usd": [3.1234561e10, 1.5e10],
                         "name": ["bitcoin", "ethereum"]})
    assert results_match(GOLD, pred, ordered=True)[0]


def test_order_matters_only_when_ordered():
    pred = GOLD.iloc[::-1].reset_index(drop=True)
    assert results_match(GOLD, pred, ordered=False)[0]
    assert not results_match(GOLD, pred, ordered=True)[0]


def test_wrong_values_and_wrong_row_count():
    assert not results_match(GOLD, GOLD.assign(vol=[1.0, 2.0]), ordered=False)[0]
    assert not results_match(GOLD, GOLD.head(1), ordered=False)[0]


def test_columns_must_stay_paired_row_by_row():
    # Same column value multisets, but pairs swapped: must NOT match.
    pred = pd.DataFrame({"coin": ["bitcoin", "ethereum"], "vol": [1.5e10, 3.123456e10]})
    assert not results_match(GOLD, pred, ordered=False)[0]
