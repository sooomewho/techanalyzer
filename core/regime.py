"""Определение режима рынка.
Используются две величины:
  1. Коэффициент эффективности Кауфмана KER = |итоговое изменение цены| / (сумма всех движений цены).
  Если цена идёт почти по прямой - ER близок к 1, если почти остается на месте - KER близок к 0.
  2. Разрыв между быстрой и медленной EMA, измеренный в единицах ATR.
Тренд считается найденным, только если выполнены ОБА условия."""

import pandas as pd

from core import config

TREND_UP = "TREND_UP"
TREND_DOWN = "TREND_DOWN"
RANGE = "RANGE"

REGIME_TITLES = {
    TREND_UP: "восходящий тренд",
    TREND_DOWN: "нисходящий тренд",
    RANGE: "боковое движение (флэт)",
}


def is_trend(regime):
    """True, если режим - любой из трендов."""
    return regime == TREND_UP or regime == TREND_DOWN


class RegimeResult:
    """Результат определения режима для последней свечи."""

    def __init__(self, regime, efficiency, gap_atr):
        self.regime = regime
        self.efficiency = efficiency
        self.gap_atr = gap_atr

    def description(self):
        title = REGIME_TITLES[self.regime]
        return ("Режим рынка: " + title
                + " (коэффициент эффективности " + format(self.efficiency, ".2f")
                + ", разрыв EMA " + format(self.gap_atr, "+.2f") + " ATR).")


def efficiency_ratio(close, period):
    """Коэффициент эффективности Кауфмана для каждой свечи."""
    net_change = (close - close.shift(period)).abs()
    path = close.diff().abs().rolling(period, min_periods=period).sum()
    path_not_zero = path.where(path != 0)
    return net_change / path_not_zero


def regime_series(ind):
    """Режим рынка для каждой свечи"""
    ker = efficiency_ratio(ind["close"], config.ER_PERIOD)
    gap = (ind["ema_fast"] - ind["ema_slow"]) / ind["atr"]

    regimes = []
    for ker_value, gap_value in zip(ker, gap):
        if pd.isna(ker_value) or pd.isna(gap_value):
            regimes.append(None)
        elif ker_value >= config.KER_THRESHOLD and abs(gap_value) >= config.MIN_EMA_GAP_ATR:
            if gap_value > 0:
                regimes.append(TREND_UP)
            else:
                regimes.append(TREND_DOWN)
        else:
            regimes.append(RANGE)

    return pd.DataFrame({"regime": regimes, "ker": ker, "gap_atr": gap}, index=ind.index)


def detect_regime(ind):
    """Режим рынка по последней свече"""
    last = regime_series(ind).iloc[-1]
    if pd.isna(last["regime"]):
        raise ValueError("Недостаточно данных для определения режима рынка")
    return RegimeResult(last["regime"], float(last["ker"]), float(last["gap_atr"]))
