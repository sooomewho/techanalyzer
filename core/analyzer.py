"""Связывает все модули: данные -> индикаторы -> режим -> сигналы -> риск."""

from core import config
from core.data import DataError
from core.indicators import compute_all
from core.regime import detect_regime
from core.risk import assess
from core.signals import aggregate, collect_signals

class AnalysisResult:
    """Всё, что получилось в результате анализа."""
    def __init__(self, indicators, regime, signals, aggregate_result, recommendation):
        self.indicators = indicators
        self.regime = regime
        self.signals = signals
        self.aggregate = aggregate_result
        self.recommendation = recommendation

    def report(self):
        """Текстовое обоснование вывода - то, что видит пользователь."""
        agg = self.aggregate
        rec = self.recommendation

        lines = []
        lines.append(self.regime.description())
        lines.append("")
        lines.append("Сигналы индикаторов:")
        for s in self.signals:
            if s.directional:
                score_text = format(s.score, "+.2f")
            else:
                score_text = " n/a"
            weight_text = ""
            if s.name in agg.weights:
                weight_text = " (вес " + format(agg.weights[s.name] * 100, ".0f") + "%)"
            lines.append("  " + s.name.ljust(11) + score_text + weight_text + ": " + s.text)

        lines.append("")
        lines.append("Итоговая оценка рынка: " + agg.label + " (" + format(agg.score, "+.2f")
                     + "), согласованность индикаторов " + format(agg.consensus * 100, ".0f") + "%.")
        lines.append("")
        lines.append("Риск входа: " + rec.risk_level + " (" + format(rec.risk_score, ".0f") + "/100)")
        for factor in rec.factors:
            lines.append("  - " + factor.name + ": " + factor.text)
        lines.append("")
        lines.append("Рекомендация: " + rec.action + ". " + rec.summary)
        lines.append("")
        return "\n".join(lines)


def analyze(df):
    """Полный анализ по очищенной таблице свечей"""
    if len(df) < config.MIN_BARS:
        raise DataError("Для анализа нужно минимум " + str(config.MIN_BARS)
                        + " свечей, получено " + str(len(df)))

    ind = compute_all(df)
    regime = detect_regime(ind)
    signals = collect_signals(ind, regime.regime)
    agg = aggregate(signals, regime.regime)
    rec = assess(ind, regime, agg)
    return AnalysisResult(ind, regime, signals, agg, rec)
