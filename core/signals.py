"""Сигналы индикаторов и их объединение в единую оценку.
Каждый индикатор превращается в оценку (score) от -1 до +1:
+1 - сильный сигнал на покупку, -1 - сильный сигнал на продажу, 0 - нейтрально.
Итоговая оценка - взвешенное среднее этих оценок. Веса зависят от режима рынка."""

import math

from core import config
from core.regime import is_trend


class Signal:
    """Сигнал одного индикатора."""
    def __init__(self, name, score, text, directional=True):
        self.name = name
        self.score = score
        self.text = text
        self.directional = directional


def clip(x):
    """Обрезает число до диапазона от -1 до +1."""
    if x > 1.0:
        return 1.0
    if x < -1.0:
        return -1.0
    return float(x)


def sign(x):
    """Знак числа: 1, -1 или 0."""
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0



def ema_signal(ind):
    """Быстрая EMA выше медленной - бычий сигнал, ниже - медвежий."""
    gap = (ind["ema_fast"] - ind["ema_slow"]) / ind["atr"]
    current = gap.iloc[-1]
    score = math.tanh(current)

    previous_gaps = gap.iloc[-4:-1]
    note = ""
    if current > 0 and (previous_gaps <= 0).any():
        score = max(score, 0.0) + 0.4
        note = " Недавно произошёл «золотой крест»."
    elif current < 0 and (previous_gaps >= 0).any():
        score = min(score, 0.0) - 0.4
        note = " Недавно произошёл «крест смерти»."

    if current > 0:
        side = "выше"
    else:
        side = "ниже"
    text = ("Быстрая EMA (" + format(ind["ema_fast"].iloc[-1], ".2f") + ") " + side
            + " медленной (" + format(ind["ema_slow"].iloc[-1], ".2f") + ")." + note)
    return Signal("EMA", clip(score), text)


def macd_signal(ind):
    """Гистограмма MACD выше нуля - бычий сигнал, ниже - медвежий"""
    hist = ind["macd_hist"]
    atr = ind["atr"].iloc[-1]
    current = hist.iloc[-1]
    previous = hist.iloc[-2]

    score = math.tanh(current / (0.3 * atr))
    score = score + 0.2 * sign(current - previous)

    if current > 0:
        position = "выше"
    else:
        position = "ниже"
    if current > previous:
        dynamics = "растёт"
    else:
        dynamics = "падает"
    text = ("Гистограмма MACD " + position + " нуля ("
            + format(current, "+.2f") + ") и " + dynamics + ".")
    return Signal("MACD", clip(score), text)


def rsi_signal(ind):
    """RSI выше 70 - перекупленность (продавать), ниже 30 - перепроданность (покупать)"""
    value = float(ind["rsi"].iloc[-1])

    if value >= 70:
        score = -min(1.0, 0.6 + (value - 70) / 15)
        state = "перекупленность"
    elif value <= 30:
        score = min(1.0, 0.6 + (30 - value) / 15)
        state = "перепроданность"
    else:
        score = -(value - 50) / 100
        state = "нейтральная зона"

    text = "RSI = " + format(value, ".1f") + " (" + state + ")."
    return Signal("RSI", clip(score), text)


def stochastic_signal(ind):
    """Стохастик: пересечение %K и %D в крайних зонах (ниже 20 / выше 80)"""
    k = float(ind["stoch_k"].iloc[-1])
    d = float(ind["stoch_d"].iloc[-1])
    k_prev = float(ind["stoch_k"].iloc[-2])
    d_prev = float(ind["stoch_d"].iloc[-2])

    crossed_up = k_prev <= d_prev and k > d
    crossed_down = k_prev >= d_prev and k < d

    if k < 20:
        if crossed_up or k > d:
            score = 1.0
        else:
            score = 0.5
        state = "зона перепроданности"
        if crossed_up:
            state = state + ", %K пересёк %D вверх"
    elif k > 80:
        if crossed_down or k < d:
            score = -1.0
        else:
            score = -0.5
        state = "зона перекупленности"
        if crossed_down:
            state = state + ", %K пересёк %D вниз"
    else:
        score = 0.2 * sign(k - d)
        state = "середина диапазона"

    text = ("%K = " + format(k, ".1f") + ", %D = " + format(d, ".1f")
            + " (" + state + ").")
    return Signal("Stochastic", clip(score), text)


def bollinger_signal(ind, regime):
    """Полосы Боллинджера: смысл сигнала зависит от режима рынка"""
    b = float(ind["bb_pctb"].iloc[-1])
    width = float(ind["bb_width"].iloc[-1])

    if is_trend(regime):

        score = (b - 0.5) * 1.2
        how = "в тренде положение выше средней линии трактуется как бычье, ниже - как медвежье"
    else:
        score = -(b - 0.5) * 2.0
        how = "во флэте касание границы чаще даёт возврат к средней линии"

    if b > 1:
        place = "вышла за верхнюю границу"
    elif b < 0:
        place = "ниже нижней границы"
    else:
        place = "находится на " + format(b * 100, ".0f") + "% ширины канала"

    text = ("Цена " + place + "; ширина канала " + format(width * 100, ".1f")
            + "% (" + how + ").")
    return Signal("Bollinger", clip(score), text)


def atr_signal(ind):
    """ATR направление не показывает, нужен для оценки риска и стоп-лосса"""
    atr = float(ind["atr"].iloc[-1])
    price = float(ind["close"].iloc[-1])
    text = ("ATR = " + format(atr, ".2f") + " (" + format(atr / price * 100, ".2f")
            + "% от цены); используется для оценки риска и уровней стоп-лосса.")
    return Signal("ATR", 0.0, text, directional=False)


def collect_signals(ind, regime):
    """Список сигналов всех шести индикаторов"""
    signals = []
    signals.append(ema_signal(ind))
    signals.append(macd_signal(ind))
    signals.append(rsi_signal(ind))
    signals.append(stochastic_signal(ind))
    signals.append(bollinger_signal(ind, regime))
    signals.append(atr_signal(ind))
    return signals



class Aggregate:
    """Итог объединения сигналов"""

    def __init__(self, score, label, consensus, weights, contributions):
        self.score = score                  # итоговая оценка от -1 до +1
        self.label = label                  # словесная оценка
        self.consensus = consensus          # доля индикаторов, согласных с итогом (0..1)
        self.weights = weights              # использованные веса (в сумме 1)
        self.contributions = contributions  # вклад каждого индикатора


def label_for(score):
    """Словесная оценка по числу"""
    if score >= 0.6:
        return "Сильная покупка"
    if score >= 0.2:
        return "Покупка"
    if score > -0.2:
        return "Нейтрально"
    if score > -0.6:
        return "Продажа"
    return "Сильная продажа"


def aggregate(signals, regime):
    """Взвешенное среднее оценок индикаторов. Веса зависят от режима рынка."""
    if is_trend(regime):
        weights = config.WEIGHTS_TREND
    else:
        weights = config.WEIGHTS_RANGE

    used = []
    for s in signals:
        if s.directional and s.name in weights:
            used.append(s)

    total_weight = 0.0
    for s in used:
        total_weight = total_weight + weights[s.name]

    normalized_weights = {}
    contributions = {}
    score = 0.0
    for s in used:
        w = weights[s.name] / total_weight
        normalized_weights[s.name] = w
        contributions[s.name] = w * s.score
        score = score + w * s.score
    score = clip(score)

    direction = sign(score)
    if direction == 0:
        consensus = 0.0
    else:
        agree = 0
        for s in used:
            if sign(s.score) == direction:
                agree = agree + 1
        consensus = agree / len(used)

    return Aggregate(score, label_for(score), consensus, normalized_weights, contributions)
