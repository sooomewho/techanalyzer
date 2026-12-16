"""Фоновый поток: загрузка данных и анализ"""

import random

from PyQt6.QtCore import QThread, pyqtSignal

from core.analyzer import analyze
from core.data import DataError, fetch_ohlcv, generate_synthetic


class AnalysisWorker(QThread):
    done = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(self, symbol, timeframe, limit, exchange_id, demo):
        super().__init__()
        self.symbol = symbol
        self.timeframe = timeframe
        self.limit = limit
        self.exchange_id = exchange_id
        self.demo = demo

    def run(self):
        """Выполняется в отдельном потоке после вызова start()"""
        try:
            if self.demo:
                seed = random.randint(0, 100000)
                df = generate_synthetic(self.limit, self.timeframe, seed)
            else:
                df = fetch_ohlcv(self.symbol, self.timeframe, self.limit, self.exchange_id)
            result = analyze(df)
            self.done.emit(df, result)
        except DataError as error:
            self.failed.emit(str(error))
        except Exception as error:
            self.failed.emit("Непредвиденная ошибка: " + str(error))
