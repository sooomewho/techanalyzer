"""Консольный запуск программы.

Примеры:
    python main.py                           # BTC/USDT, часовые свечи, биржа Binance
    python main.py --symbol ETH/USDT --timeframe 4h
    python main.py --demo                    # сгенерированные данные, интернет не нужен
"""

import argparse
import sys

from core.analyzer import analyze
from core.data import DataError, fetch_ohlcv, generate_synthetic


def main():
    parser = argparse.ArgumentParser(description="Анализ состояния рынка криптовалют")
    parser.add_argument("--symbol", default="BTC/USDT", help="торговая пара")
    parser.add_argument("--timeframe", default="1h", help="таймфрейм: 15m, 1h, 4h, 1d ...")
    parser.add_argument("--limit", type=int, default=500, help="сколько свечей загрузить")
    parser.add_argument("--exchange", default="binance", help="биржа (название в ccxt)")
    parser.add_argument("--demo", action="store_true", help="демо-режим (синтетические данные)")
    parser.add_argument("--seed", type=int, default=42, help="seed для демо-данных")
    args = parser.parse_args()

    try:
        if args.demo:
            df = generate_synthetic(args.limit, args.timeframe, args.seed)
            print("[демо-режим: синтетические данные]")
            print()
        else:
            df = fetch_ohlcv(args.symbol, args.timeframe, args.limit, args.exchange)
        result = analyze(df)
    except DataError as error:
        print("Ошибка: " + str(error), file=sys.stderr)
        return 1

    print(args.symbol + " " + args.timeframe + " | последняя цена "
          + format(df["close"].iloc[-1], ".2f") + " | свечей: " + str(len(df)))
    print()
    print(result.report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
