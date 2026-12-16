"""Получение и предварительная обработка биржевых данных (задача 1)."""

import time

import numpy as np
import pandas as pd

COLUMNS = ["open", "high", "low", "close", "volume"]

SECONDS_IN_UNIT = {"m": 60, "h": 3600, "d": 86400, "w": 604800}


class DataError(Exception):
    """Ошибка получения или обработки данных."""


def timeframe_to_seconds(timeframe):

    unit = timeframe[-1]
    number = timeframe[:-1]
    if unit not in SECONDS_IN_UNIT or not number.isdigit():
        raise DataError("Неизвестный таймфрейм: " + timeframe)
    return int(number) * SECONDS_IN_UNIT[unit]


def fetch_ohlcv(symbol="ETH/USDT", timeframe="1h", limit=500,
                exchange_id="bingX", retries=3, exchange=None):
    """Скачивает свечи с биржи через ccxt и возвращает очищенную таблицу.
    exchange - готовый объект биржи (только для тестов)."""
    import ccxt

    if exchange is None:
        if exchange_id not in ccxt.exchanges:
            raise DataError("Биржа " + exchange_id + " не поддерживается ccxt")
        exchange_class = getattr(ccxt, exchange_id)
        exchange = exchange_class({"enableRateLimit": True})

    raw = None
    last_error = None
    attempt = 1
    while attempt <= retries:
        try:
            raw = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
            break
        except (ccxt.NetworkError, ccxt.ExchangeNotAvailable) as error:
            last_error = error
            time.sleep(min(2 ** attempt, 8))
            attempt += 1
        except ccxt.BadSymbol:
            raise DataError("Пара " + symbol + " не найдена на бирже " + exchange_id)
        except ccxt.BaseError as error:
            raise DataError("Ошибка биржи: " + str(error))

    if raw is None:
        raise DataError("Не удалось загрузить данные за " + str(retries)
                        + " попытки: " + str(last_error))

    return preprocess(raw, timeframe)



def make_table(raw):
    """Превращает сырые данные в таблицу с временным индексом."""
    if isinstance(raw, pd.DataFrame):
        table = raw.copy()
        if "timestamp" in table.columns:
            table = table.set_index("timestamp")
    else:
        table = pd.DataFrame(raw, columns=["timestamp"] + COLUMNS)
        table = table.set_index("timestamp")

    if table.empty:
        raise DataError("Биржа вернула пустой набор данных")

    if not isinstance(table.index, pd.DatetimeIndex):
        table.index = pd.to_datetime(table.index, unit="ms", utc=True)
    elif table.index.tz is None:
        table.index = table.index.tz_localize("UTC")
    table.index.name = "time"

    table = table[COLUMNS].apply(pd.to_numeric, errors="coerce")
    return table


def clean_table(table):
    """Убирает дубли и некорректные строки, исправляет High и Low."""
    table = table[~table.index.duplicated(keep="last")]
    table = table.sort_index()

    table = table.dropna()

    prices_ok = (table[["open", "high", "low", "close"]] > 0).all(axis=1)
    volume_ok = table["volume"] >= 0
    table = table[prices_ok & volume_ok]
    if table.empty:
        raise DataError("После очистки не осталось корректных свечей")

    prices = table[["open", "high", "low", "close"]]
    table["high"] = prices.max(axis=1)
    table["low"] = prices.min(axis=1)
    return table


def fill_gaps(table, step):
    """Добавляет пропущенные свечи: цены = предыдущее закрытие, объём = 0."""
    full_index = pd.date_range(table.index[0], table.index[-1],
                               freq=pd.Timedelta(seconds=step))
    if len(full_index) == len(table):
        return table

    table = table.reindex(full_index)
    table.index.name = "time"
    table["close"] = table["close"].ffill()
    for column in ["open", "high", "low"]:
        table[column] = table[column].fillna(table["close"])
    table["volume"] = table["volume"].fillna(0.0)
    return table


def preprocess(raw, timeframe, drop_last_unclosed=True):
    """Приводит сырые данные к чистому ряду свечей."""
    step = timeframe_to_seconds(timeframe)

    table = make_table(raw)
    table = clean_table(table)
    table = fill_gaps(table, step)

    if drop_last_unclosed and len(table) > 1:
        now = pd.Timestamp.now(tz="UTC")
        last_candle_end = table.index[-1] + pd.Timedelta(seconds=step)
        if last_candle_end > now:
            table = table.iloc[:-1]

    return table



def make_segments(n, rng):
    """Тест в условиях без интернета. Случайный список участков рынка: рост, флэт, падение, флэт, ..."""
    kinds = ["up", "range", "down", "range"]
    segments = []
    total = 0
    while total < n:
        length = int(rng.integers(80, 141))
        kind = kinds[len(segments) % 4]
        segments.append((kind, length))
        total = total + length
    return segments


def generate_synthetic(n=600, timeframe="1h", seed=42, start_price=30000.0,
                       segments=None, end=None):
    """Генерирует свечи."""
    rng = np.random.default_rng(seed)
    step = timeframe_to_seconds(timeframe)

    if segments is None:
        segments = make_segments(n, rng)


    price = start_price
    closes = []
    for kind, length in segments:
        anchor = price
        for i in range(length):
            noise = rng.standard_normal()
            if kind == "up":
                change = 0.0025 + 0.006 * noise
            elif kind == "down":
                change = -0.0025 + 0.006 * noise
            else:
                change = -0.15 * (price / anchor - 1) + 0.004 * noise
            price = price * (1 + change)
            closes.append(price)

    close = np.array(closes[:n])
    open_ = np.concatenate([[start_price], close[:-1]])


    wick = np.abs(rng.standard_normal((2, len(close)))) * 0.002
    high = np.maximum(open_, close) * (1 + wick[0])
    low = np.minimum(open_, close) * (1 - wick[1])
    volume = rng.lognormal(mean=6.0, sigma=0.5, size=len(close))

    if end is None:
        end = pd.Timestamp.now(tz="UTC").floor(pd.Timedelta(seconds=step))
    index = pd.date_range(end=end, periods=len(close),
                          freq=pd.Timedelta(seconds=step), name="time")

    table = pd.DataFrame({"open": open_, "high": high, "low": low,
                          "close": close, "volume": volume}, index=index)
    return table
