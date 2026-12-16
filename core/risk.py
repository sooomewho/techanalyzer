"""Оценка риска входа в сделку и рекомендация пользователю """

from core import config
from core.regime import RANGE, TREND_UP, TREND_DOWN



class RiskFactor:
    """Один фактор риска."""

    def __init__(self, name, value, weight, text):
        self.name = name
        self.value = value
        self.weight = weight
        self.text = text


class Recommendation:
    """Итоговая рекомендация."""

    def __init__(self, action, direction, risk_score, risk_level, entry,
                 stop_loss, take_profit, risk_reward, factors, summary):
        self.action = action            # "Купить" / "Продать" / "Воздержаться"
        self.direction = direction      # "long" / "short" / None
        self.risk_score = risk_score    # риск от 0 до 100
        self.risk_level = risk_level    # "Низкий" / "Средний" / "Высокий"
        self.entry = entry              # цена входа (последнее закрытие)
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.risk_reward = risk_reward  # соотношение прибыли к риску
        self.factors = factors          # список факторов риска
        self.summary = summary          # текст рекомендации


def risk_level(score):
    if score < 35:
        return "Низкий"
    if score < 60:
        return "Средний"
    return "Высокий"



def volatility_factor(ind, price, atr):
    """Насколько волатильность сейчас высока по сравнению с недавней историей"""
    atr_percent = (ind["atr"] / ind["close"]).iloc[-config.VOL_LOOKBACK:].dropna()
    current = atr_percent.iloc[-1]
    value = float((atr_percent <= current).mean())
    text = ("ATR составляет " + format(atr / price * 100, ".2f") + "% цены и выше, чем в "
            + format(value * 100, ".0f") + "% недавних свечей.")
    return RiskFactor("Волатильность", value, 0.28, text)


def overextension_factor(last, direction, word):
    """Не находится ли цена на уровне "перегретости" """
    percent_b = float(last["bb_pctb"])
    if percent_b < 0:
        percent_b = 0.0
    if percent_b > 1:
        percent_b = 1.0

    rsi_part = (float(last["rsi"]) - 30) / 40
    if rsi_part < 0:
        rsi_part = 0.0
    if rsi_part > 1:
        rsi_part = 1.0

    value = 0.6 * percent_b + 0.4 * rsi_part
    if direction == "short":
        value = 1 - value

    if value > 0.6:
        edge = "близок к краю движения"
    else:
        edge = "не у самого края"
    text = ("Цена на " + format(percent_b * 100, ".0f") + "% ширины канала Боллинджера, RSI = "
            + format(float(last["rsi"]), ".0f") + ": для " + word + " вход " + edge + ".")
    return RiskFactor("Перегретость цены", value, 0.27, text)


def regime_factor(regime, direction):
    """Совпадает ли сделка с режимом рынка"""
    if regime.regime == RANGE:
        value = 0.4
        text = "Рынок во флэте, пробой и ложные сигналы вероятнее."
    elif regime.regime == TREND_UP and direction == "long":
        value = 0.1
        text = "Сделка по направлению тренда."
    elif regime.regime == TREND_DOWN and direction == "short":
        value = 0.1
        text = "Сделка по направлению тренда."
    else:
        value = 0.9
        text = "Сделка против текущего тренда."
    return RiskFactor("Согласие с режимом", value, 0.22, text)


def signal_factor(agg):
    """Чем слабее итоговая оценка и чем меньше согласие индикаторов, тем выше риск"""
    weakness = 0.5 * (1 - abs(agg.score)) + 0.5 * (1 - agg.consensus)
    text = ("Итоговая оценка " + format(agg.score, "+.2f") + ", с ней согласны "
            + format(agg.consensus * 100, ".0f") + "% индикаторов.")
    return RiskFactor("Качество сигнала", weakness, 0.23, text)



def assess(ind, regime, agg):
    """Оценивает риск входа и формирует рекомендацию"""
    last = ind.iloc[-1]
    price = float(last["close"])
    atr = float(last["atr"])

    if agg.score > 0:
        direction = "long"     # покупка
        side = 1
        word = "покупки"
    else:
        direction = "short"    # продажа
        side = -1
        word = "продажи"

    factors = []
    factors.append(volatility_factor(ind, price, atr))
    factors.append(overextension_factor(last, direction, word))
    factors.append(regime_factor(regime, direction))
    factors.append(signal_factor(agg))

    risk_score = 0.0
    for factor in factors:
        risk_score = risk_score + factor.value * factor.weight
    risk_score = risk_score * 100
    level = risk_level(risk_score)

    stop_loss = price - side * config.ATR_STOP_MULT * atr
    take_profit = price + side * config.ATR_TAKE_MULT * atr
    risk_reward = config.ATR_TAKE_MULT / config.ATR_STOP_MULT

    if abs(agg.score) < config.MIN_SCORE_TO_ACT:
        action = "Воздержаться"
        summary = ("Сигналы индикаторов противоречат друг другу или слабы, чёткого "
                   "направления нет. Лучше дождаться подтверждения.")
        direction = None
        stop_loss = None
        take_profit = None
        risk_reward = None
    elif risk_score >= config.MAX_RISK_TO_ACT:
        action = "Воздержаться"
        summary = ("Сигнал на " + word + " есть, но риск входа слишком высок ("
                   + format(risk_score, ".0f") + "/100). Лучше дождаться более удачной точки.")
        direction = None
        stop_loss = None
        take_profit = None
        risk_reward = None
    else:
        if direction == "long":
            action = "Купить"
        else:
            action = "Продать"
        summary = ("Рекомендуется " + action.lower() + " с риском «" + level.lower() + "» ("
                   + format(risk_score, ".0f") + "/100). Стоп-лосс " + format(stop_loss, ".2f")
                   + ", тейк-профит " + format(take_profit, ".2f")
                   + " (соотношение 1:" + format(risk_reward, ".0f") + ").")

    return Recommendation(action, direction, float(risk_score), level, price,
                          stop_loss, take_profit, risk_reward, factors, summary)
