"""График: свечи с индикаторами, MACD, RSI и стохастик"""

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QPainter, QPicture

from core.regime import TREND_DOWN, TREND_UP, regime_series

UP_COLOR = "#26a69a"
DOWN_COLOR = "#ef5350"
BLUE = "#1f77b4"
ORANGE = "#ff7f0e"
GRAY = "#888888"

VISIBLE_BARS = 150

pg.setConfigOptions(antialias=True, background="w", foreground="k")


class CandlestickItem(pg.GraphicsObject):
    def __init__(self, bars):
        super().__init__()
        self.bars = bars
        self.picture = QPicture()
        self.draw_picture()

    def draw_picture(self):
        painter = QPainter(self.picture)
        half_width = 0.35
        for index, open_, high, low, close in self.bars:
            if close >= open_:
                color = UP_COLOR
            else:
                color = DOWN_COLOR
            painter.setPen(pg.mkPen(color))
            painter.setBrush(pg.mkBrush(color))
            painter.drawLine(QPointF(index, low), QPointF(index, high))                # тень
            painter.drawRect(QRectF(index - half_width, open_, half_width * 2, close - open_))  # тело
        painter.end()

    def dataBounds(self, axis, frac=1.0, orthoRange=None):
        """Границы данных. Нужны, чтобы ось Y подгонялась только под видимые свечи."""
        if len(self.bars) == 0:
            return (None, None)
        if axis == 0:
            return (self.bars[0][0] - 1, self.bars[-1][0] + 1)
        lows = []
        highs = []
        for index, open_, high, low, close in self.bars:
            if orthoRange is None or (orthoRange[0] <= index <= orthoRange[1]):
                lows.append(low)
                highs.append(high)
        if len(lows) == 0:
            return (None, None)
        return (min(lows), max(highs))

    def paint(self, painter, *args):
        painter.drawPicture(0, 0, self.picture)

    def boundingRect(self):
        return QRectF(self.picture.boundingRect())


class TimeAxis(pg.AxisItem):
    """Ось X: вместо номера свечи подписывает дату и время."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.times = []
        self.date_format = "%d.%m %H:%M"

    def set_times(self, times):
        self.times = list(times)
        if len(self.times) > 1 and (self.times[1] - self.times[0]).total_seconds() >= 86400:
            self.date_format = "%d.%m.%y"
        else:
            self.date_format = "%d.%m %H:%M"

    def tickStrings(self, values, scale, spacing):
        labels = []
        for value in values:
            index = int(round(value))
            if 0 <= index < len(self.times):
                labels.append(self.times[index].strftime(self.date_format))
            else:
                labels.append("")
        return labels


class ChartWidget(pg.GraphicsLayoutWidget):
    """Четыре графика друг под другом с общей осью X"""

    def __init__(self):
        super().__init__()
        self.time_axis = TimeAxis(orientation="bottom")

        self.price = self.addPlot(row=0, col=0)
        self.macd = self.addPlot(row=1, col=0)
        self.rsi = self.addPlot(row=2, col=0)
        self.stoch = self.addPlot(row=3, col=0, axisItems={"bottom": self.time_axis})
        self.plots = [self.price, self.macd, self.rsi, self.stoch]

        self.ci.layout.setRowStretchFactor(0, 5)
        self.ci.layout.setRowStretchFactor(1, 2)
        self.ci.layout.setRowStretchFactor(2, 2)
        self.ci.layout.setRowStretchFactor(3, 2)

        titles = ["Цена", "MACD", "RSI", "Стохастик"]
        for plot, title in zip(self.plots, titles):
            plot.showGrid(x=True, y=True, alpha=0.25)
            plot.setMouseEnabled(x=True, y=False)
            plot.getAxis("left").setWidth(60)
            plot.setLabel("left", title)
            if plot is not self.stoch:
                plot.hideAxis("bottom")
            if plot is not self.price:
                plot.setXLink(self.price)
        self.stoch.setLabel("bottom", "Время (UTC)")

        self.price.addLegend(offset=(10, 10))
        self.price.vb.setAutoVisible(y=True)
        self.price.enableAutoRange(axis="y")
        self.macd.vb.setAutoVisible(y=True)
        self.macd.enableAutoRange(axis="y")

    # ------------------------------------------------------------------
    def show_result(self, ind, recommendation):
        """Рисует графики по таблице ind"""
        for plot in self.plots:
            plot.clear()

        count = len(ind)
        x = np.arange(count)
        self.time_axis.set_times(ind.index)

        self.draw_price(ind, x, recommendation)
        self.draw_macd(ind, x)
        self.draw_rsi(ind, x)
        self.draw_stochastic(ind, x)

        left = max(0, count - VISIBLE_BARS)
        self.price.setXRange(left, count + 8, padding=0)

    # ------------------------------------------------------------------
    def line(self, plot, x, values, color, name=None, width=1.5, style=None):
        """Добавляет линию на график. Пустые значения (NaN) пропускаются"""
        pen = pg.mkPen(color, width=width, style=style or Qt.PenStyle.SolidLine)
        item = pg.PlotDataItem(x, np.asarray(values, dtype=float), pen=pen,
                               connect="finite", name=name)
        plot.addItem(item)

    def level(self, plot, value, color, label=None):
        """Горизонтальная линия уровня"""
        pen = pg.mkPen(color, width=1.2, style=Qt.PenStyle.DashLine)
        line = pg.InfiniteLine(pos=value, angle=0, pen=pen, label=label,
                               labelOpts={"position": 0.98, "color": color,
                                           "anchors": [(1, 1), (1, 1)]})
        plot.addItem(line, ignoreBounds=True)

    def draw_price(self, ind, x, recommendation):
        regimes = regime_series(ind)["regime"].tolist()
        start = 0
        for i in range(1, len(regimes) + 1):
            if i == len(regimes) or regimes[i] != regimes[start]:
                if regimes[start] == TREND_UP:
                    self.shade(start, i - 1, (38, 166, 154, 35))
                elif regimes[start] == TREND_DOWN:
                    self.shade(start, i - 1, (239, 83, 80, 35))
                start = i

        bars = list(zip(x, ind["open"], ind["high"], ind["low"], ind["close"]))
        self.price.addItem(CandlestickItem(bars))

        self.line(self.price, x, ind["ema_fast"], BLUE, "EMA быстрая")
        self.line(self.price, x, ind["ema_slow"], ORANGE, "EMA медленная")
        self.line(self.price, x, ind["bb_up"], GRAY, "Боллинджер", 1.0)
        self.line(self.price, x, ind["bb_low"], GRAY, None, 1.0)
        self.line(self.price, x, ind["bb_mid"], GRAY, None, 1.0, Qt.PenStyle.DotLine)

        if recommendation.stop_loss is not None:
            self.level(self.price, recommendation.stop_loss, DOWN_COLOR,
                       "Стоп-лосс {value:.2f}")
            self.level(self.price, recommendation.take_profit, UP_COLOR,
                       "Тейк-профит {value:.2f}")
            last = len(x) - 1
            helper = pg.PlotDataItem([last, last],
                                     [recommendation.stop_loss, recommendation.take_profit],
                                     pen=None)
            self.price.addItem(helper)

    def shade(self, start, end, color):
        region = pg.LinearRegionItem(values=(start - 0.5, end + 0.5), movable=False,
                                     brush=pg.mkBrush(color))
        for border in region.lines:
            border.setPen(pg.mkPen(None))
        region.setZValue(-10)
        self.price.addItem(region, ignoreBounds=True)

    def draw_macd(self, ind, x):
        hist = ind["macd_hist"].to_numpy(dtype=float)
        positive = hist > 0
        negative = hist < 0
        self.macd.addItem(pg.BarGraphItem(x=x[positive], height=hist[positive], width=0.7,
                                          brush=UP_COLOR, pen=None))
        self.macd.addItem(pg.BarGraphItem(x=x[negative], height=hist[negative], width=0.7,
                                          brush=DOWN_COLOR, pen=None))
        self.line(self.macd, x, ind["macd"], BLUE)
        self.line(self.macd, x, ind["macd_signal"], ORANGE)
        self.macd.addItem(pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen(GRAY)), ignoreBounds=True)

    def draw_rsi(self, ind, x):
        self.line(self.rsi, x, ind["rsi"], "#8e44ad")
        self.level(self.rsi, 70, DOWN_COLOR)
        self.level(self.rsi, 30, UP_COLOR)
        self.rsi.setYRange(0, 100, padding=0)

    def draw_stochastic(self, ind, x):
        self.line(self.stoch, x, ind["stoch_k"], BLUE)
        self.line(self.stoch, x, ind["stoch_d"], ORANGE)
        self.level(self.stoch, 80, DOWN_COLOR)
        self.level(self.stoch, 20, UP_COLOR)
        self.stoch.setYRange(0, 100, padding=0)
