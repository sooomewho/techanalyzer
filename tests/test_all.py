import numpy as np
import pandas as pd
import pytest

from core.analyzer import analyze
from core.data import DataError, generate_synthetic, preprocess, timeframe_to_seconds
from core.indicators import atr, bollinger, compute_all, ema, macd, rsi, sma, stochastic
from core.regime import RANGE, TREND_DOWN, TREND_UP, detect_regime, regime_series
from core.signals import aggregate, collect_signals, label_for


def test_timeframe_to_seconds():
    assert timeframe_to_seconds("15m") == 900
    assert timeframe_to_seconds("1h") == 3600
    assert timeframe_to_seconds("1d") == 86400
    with pytest.raises(DataError):
        timeframe_to_seconds("abc")


def _raw(n=10, step=3600_000, t0=1_700_000_000_000):
    return [[t0 + i * step, 100 + i, 102 + i, 99 + i, 101 + i, 5.0] for i in range(n)]


def test_preprocess_dedup_sort_and_gaps():
    raw = _raw(10)
    raw = raw[::-1] + [raw[3]]
    del raw[5]
    df = preprocess(raw, "1h", drop_last_unclosed=False)
    assert df.index.is_monotonic_increasing and df.index.is_unique
    assert len(df) == 10
    filled = df[df["volume"] == 0]
    assert len(filled) == 1 and (filled["open"] == filled["close"]).all()


def test_preprocess_drops_bad_rows_and_fixes_high_low():
    raw = _raw(5)
    raw[1][2] = 1.0
    raw[2][4] = -5
    raw[3][1] = None
    df = preprocess(raw, "1h", drop_last_unclosed=False)
    assert (df["high"] >= df[["open", "close"]].max(axis=1)).all()
    assert (df["low"] <= df[["open", "close"]].min(axis=1)).all()
    assert (df[["open", "high", "low", "close"]] > 0).all().all()


def test_preprocess_empty():
    with pytest.raises(DataError):
        preprocess([], "1h")


def test_preprocess_drops_unclosed_last_candle():
    now = pd.Timestamp.now(tz="UTC").floor("1h")
    raw = [[int((now - pd.Timedelta(hours=k)).timestamp() * 1000), 1, 2, 1, 2, 1] for k in (3, 2, 1, 0)]
    df = preprocess(raw, "1h")
    assert df.index[-1] == now - pd.Timedelta(hours=1)



@pytest.fixture(scope="module")
def df():
    return generate_synthetic(500, "1h", seed=7)


def test_ema_matches_manual(df):
    c, n = df["close"], 10
    a = 2 / (n + 1)
    manual = [c.iloc[0]]
    for x in c.iloc[1:]:
        manual.append(a * x + (1 - a) * manual[-1])
    got = ema(c, n)
    assert got.iloc[:n - 1].isna().all()
    assert np.allclose(got.iloc[n:], np.array(manual)[n:])


def test_sma_and_bollinger(df):
    c = df["close"]
    bb = bollinger(c, 20, 2)
    assert np.allclose(bb["bb_mid"].dropna(), sma(c, 20).dropna())
    std = c.rolling(20).std(ddof=0)
    assert np.allclose(bb["bb_up"].dropna(), (sma(c, 20) + 2 * std).dropna())
    assert (bb["bb_up"].dropna() >= bb["bb_low"].dropna()).all()


def test_rsi_bounds_and_extremes(df):
    r = rsi(df["close"]).dropna()
    assert r.between(0, 100).all()
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert rsi(up).iloc[-1] == pytest.approx(100)
    assert rsi(-up + 100).iloc[-1] == pytest.approx(0)
    assert rsi(pd.Series(np.ones(40))).iloc[-1] == 50


def test_stochastic_bounds(df):
    s = stochastic(df["high"], df["low"], df["close"]).dropna()
    assert s["stoch_k"].between(0, 100).all()
    assert s["stoch_d"].between(0, 100).all()


def test_atr_constant_range():
    n = 60
    close = pd.Series(100.0, index=range(n))
    high, low = close + 1, close - 1
    assert atr(high, low, close, 14).iloc[-1] == pytest.approx(2.0)


def test_macd_hist_identity(df):
    m = macd(df["close"])
    assert np.allclose(m["macd_hist"].dropna(), (m["macd"] - m["macd_signal"]).dropna())


def _share(kind, expected):
    """Средняя доля свечей (из последних 60)"""
    shares = []
    for seed in range(20):
        d = generate_synthetic(300, "1h", seed=seed, segments=[("range", 100), (kind, 200)])
        r = regime_series(compute_all(d))["regime"].iloc[-60:]
        shares.append((r == expected).mean())
    return float(np.mean(shares))


def test_regime_detection_on_synthetic_markets():
    assert _share("up", TREND_UP) > 0.6
    assert _share("down", TREND_DOWN) > 0.6
    assert _share("range", RANGE) > 0.85


def test_detect_regime_returns_last_bar(df):
    ind = compute_all(df)
    assert detect_regime(ind).regime == regime_series(ind)["regime"].iloc[-1]


def test_signals_in_range_and_aggregate(df):
    ind = compute_all(df)
    for reg in [TREND_UP, TREND_DOWN, RANGE]:
        sigs = collect_signals(ind, reg)
        assert all(-1 <= s.score <= 1 for s in sigs)
        agg = aggregate(sigs, reg)
        assert -1 <= agg.score <= 1 and 0 <= agg.consensus <= 1
        assert sum(agg.weights.values()) == pytest.approx(1.0)


def test_label_thresholds():
    assert label_for(0.7) == "Сильная покупка"
    assert label_for(0.3) == "Покупка"
    assert label_for(0.0) == "Нейтрально"
    assert label_for(-0.3) == "Продажа"
    assert label_for(-0.9) == "Сильная продажа"


@pytest.mark.parametrize("seed", range(20))
def test_end_to_end(seed):
    res = analyze(generate_synthetic(400, "1h", seed=seed))
    rec = res.recommendation
    assert 0 <= rec.risk_score <= 100
    assert rec.action in {"Купить", "Продать", "Воздержаться"}
    if rec.action == "Купить":
        assert rec.stop_loss < rec.entry < rec.take_profit
    if rec.action == "Продать":
        assert rec.take_profit < rec.entry < rec.stop_loss
    assert "Рекомендация" in res.report()


def test_not_enough_data():
    with pytest.raises(DataError):
        analyze(generate_synthetic(50, "1h"))
