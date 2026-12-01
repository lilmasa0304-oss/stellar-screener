"""終値未確定（NaN）行の除外（2026-12-02）のユニットテスト。

Yahooファイナンスが直近営業日の終値を None のまま返す間、最終行基準の
テクニカル判定がすべて無効になり、朝スキャンが「取得成功なのに
全モード0件」になっていた問題の修正を検証する：
- 末尾の Close=NaN 行だけが落ちること
- 正常なデータ・途中の欠損行は変わらないこと
- DataFetcher.fetch_ticker_bundle 経由でも最終行の終値が有効になること
"""

import sys
from unittest.mock import MagicMock

try:
    import tenacity  # noqa: F401
except ModuleNotFoundError:
    sys.modules["tenacity"] = MagicMock()

import pandas as pd

import screener.data_fetcher as data_fetcher
from screener.data_fetcher import DataFetcher, drop_unfinalized_tail

NAN = float("nan")


def _make_df(closes):
    idx = pd.date_range("2026-11-25", periods=len(closes), freq="B")
    return pd.DataFrame(
        {
            "Open": list(closes),
            "High": list(closes),
            "Low": list(closes),
            "Close": list(closes),
            "Volume": [500000] * len(closes),
        },
        index=pd.DatetimeIndex(idx, name="Date"),
    )


def test_trailing_nan_dropped():
    out = drop_unfinalized_tail(_make_df([100.0, 101.0, 102.0, NAN]))
    assert len(out) == 3
    assert out["Close"].iloc[-1] == 102.0


def test_two_trailing_nan_dropped():
    out = drop_unfinalized_tail(_make_df([100.0, 101.0, NAN, NAN]))
    assert len(out) == 2
    assert out["Close"].iloc[-1] == 101.0


def test_valid_df_unchanged():
    out = drop_unfinalized_tail(_make_df([100.0, 101.0, 102.0]))
    assert len(out) == 3
    assert out["Close"].iloc[-1] == 102.0


def test_interior_nan_preserved():
    out = drop_unfinalized_tail(_make_df([100.0, NAN, 102.0]))
    assert len(out) == 3


def test_all_nan_becomes_empty():
    out = drop_unfinalized_tail(_make_df([NAN, NAN]))
    assert len(out) == 0


def test_none_and_empty_passthrough():
    assert drop_unfinalized_tail(None) is None
    assert len(drop_unfinalized_tail(_make_df([]))) == 0


class _FakeTicker:
    def __init__(self, df):
        self._df = df
        self.info = {"longName": "テスト株式会社"}

    def history(self, period=None, start=None, end=None, interval=None):
        return self._df.copy()


def test_fetcher_returns_finalized_last_row():
    raw = _make_df([100.0] * 80 + [105.0, NAN])
    original = data_fetcher.create_yfinance_ticker
    data_fetcher.create_yfinance_ticker = lambda symbol: _FakeTicker(raw)
    try:
        fetcher = DataFetcher(delay_seconds=0, history_period="6mo")
        df, name, _info = fetcher.fetch_ticker_bundle("9999.T")
    finally:
        data_fetcher.create_yfinance_ticker = original
    assert df is not None and not df.empty
    assert df["Close"].iloc[-1] == 105.0
    assert name == "テスト株式会社"


if __name__ == "__main__":
    test_trailing_nan_dropped()
    test_two_trailing_nan_dropped()
    test_valid_df_unchanged()
    test_interior_nan_preserved()
    test_all_nan_becomes_empty()
    test_none_and_empty_passthrough()
    test_fetcher_returns_finalized_last_row()
    print("OK: test_unfinalized_tail all passed")
