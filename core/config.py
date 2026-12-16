"""Все настройки программы в одном месте.

Хочешь поменять период индикатора или порог риска - меняй число здесь.
"""

MIN_BARS = 120


EMA_FAST = 20
EMA_SLOW = 50
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
RSI_PERIOD = 14
STOCH_K = 14
STOCH_D = 3
BB_PERIOD = 20
BB_K = 2.0
ATR_PERIOD = 14


ER_PERIOD = 20
KER_THRESHOLD = 0.30
MIN_EMA_GAP_ATR = 0.5


ATR_STOP_MULT = 1.5
ATR_TAKE_MULT = 3.0
VOL_LOOKBACK = 100
MAX_RISK_TO_ACT = 75
MIN_SCORE_TO_ACT = 0.20


WEIGHTS_TREND = {"EMA": 0.30, "MACD": 0.30, "RSI": 0.10, "Stochastic": 0.10, "Bollinger": 0.20}
WEIGHTS_RANGE = {"EMA": 0.10, "MACD": 0.10, "RSI": 0.30, "Stochastic": 0.25, "Bollinger": 0.25}
