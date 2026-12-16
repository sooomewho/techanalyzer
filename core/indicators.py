"""Расчёт технических индикаторов."""

import pandas as pd

from core import config


def sma(prices, period):
    """Простая скользящая средняя: среднее за последний период свечей."""
    return prices.rolling(period, min_periods=period).mean()


def ema(prices, period):
    """Экспоненциальная скользящая средняя: свежие цены весят больше."""
    return prices.ewm(span=period, adjust=False, min_periods=period).mean()


def macd(close, fast=12, slow=26, signal=9):
    """MACD = EMA(быстрая) - EMA(медленная).
    Сигнальная линия - EMA от самого MACD,
    гистограмма - разница между ними."""
    macd_line = ema(close, fast) - ema(close, slow)
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    histogram = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line,
                         "macd_signal": signal_line,
                         "macd_hist": histogram})


def rsi(close, period=14):
    """RSI по Уайлдеру: 0..100, выше 70 - перекупленность, ниже 30 - перепроданность."""
    change = close.diff()
    gains = change.clip(lower=0)
    losses = -change.clip(upper=0)

    avg_gain = gains.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = losses.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    total = avg_gain + avg_loss
    total_not_zero = total.where(total != 0)
    result = 100 * avg_gain / total_not_zero

    result = result.where(total != 0, 50.0)
    return result


def stochastic(high, low, close, k_period=14, d_period=3):
    """Стохастик: %K - где закрытие находится между минимумом и максимумом периода."""
    highest = high.rolling(k_period, min_periods=k_period).max()
    lowest = low.rolling(k_period, min_periods=k_period).min()

    price_range = highest - lowest
    range_not_zero = price_range.where(price_range != 0)
    percent_k = 100 * (close - lowest) / range_not_zero
    flat = range_not_zero.isna() & highest.notna()
    percent_k = percent_k.where(~flat, 50.0)

    percent_d = sma(percent_k, d_period)
    return pd.DataFrame({"stoch_k": percent_k, "stoch_d": percent_d})


def bollinger(close, period=20, k=2.0):
    """Полосы Боллинджера: средняя линия и две границы на k отклонений."""
    middle = sma(close, period)
    deviation = close.rolling(period, min_periods=period).std(ddof=0)
    upper = middle + k * deviation
    lower = middle - k * deviation

    width = (upper - lower) / middle
    band = upper - lower
    band_not_zero = band.where(band != 0)
    percent_b = (close - lower) / band_not_zero
    percent_b = percent_b.fillna(0.5)
    percent_b = percent_b.where(middle.notna())

    return pd.DataFrame({"bb_mid": middle, "bb_up": upper, "bb_low": lower,
                         "bb_width": width, "bb_pctb": percent_b})


def true_range(high, low, close):
    """Истинный диапазон: наибольшее из трёх расстояний."""
    prev_close = close.shift(1)
    first = high - low
    second = (high - prev_close).abs()
    third = (low - prev_close).abs()
    result = pd.concat([first, second, third], axis=1).max(axis=1)
    result.iloc[0] = first.iloc[0]
    return result


def atr(high, low, close, period=14):
    """ATR - средний истинный диапазон (показывает волатильность)."""
    tr = true_range(high, low, close)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


def compute_all(df):
    """Копия таблицы df с добавленными колонками всех индикаторов."""
    result = df.copy()
    close = result["close"]
    high = result["high"]
    low = result["low"]

    result["ema_fast"] = ema(close, config.EMA_FAST)
    result["ema_slow"] = ema(close, config.EMA_SLOW)
    result = result.join(macd(close, config.MACD_FAST, config.MACD_SLOW, config.MACD_SIGNAL))
    result["rsi"] = rsi(close, config.RSI_PERIOD)
    result = result.join(stochastic(high, low, close, config.STOCH_K, config.STOCH_D))
    result = result.join(bollinger(close, config.BB_PERIOD, config.BB_K))
    result["atr"] = atr(high, low, close, config.ATR_PERIOD)
    return result
