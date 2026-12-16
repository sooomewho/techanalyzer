"""Главное окно приложения."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFontDatabase
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QGroupBox,
                             QHBoxLayout, QHeaderView, QLabel, QMainWindow, QMessageBox,
                             QProgressBar, QPushButton, QSpinBox, QSplitter, QTableWidget,
                             QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

from gui.chart import ChartWidget
from gui.worker import AnalysisWorker

SYMBOLS = ["BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT", "XRP/USDT", "DOGE/USDT"]
TIMEFRAMES = ["15m", "30m", "1h", "4h", "1d"]
EXCHANGES = ["binance", "bybit", "okx", "kucoin", "bingx"]

GREEN = "#1b873f"
RED = "#c62828"
GRAY = "#666666"
ORANGE = "#e08a00"

STYLE = """
QMainWindow, QWidget { background: #f4f6f8; font-size: 13px; }
QLabel { background: transparent; }
QGroupBox { background: white; border: 1px solid #d0d7de; border-radius: 6px;
            margin-top: 14px; padding: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #444; }
QComboBox {
    background: white;
    border: 1px solid #c8cfd6;
    border-radius: 4px;
    padding: 3px 6px;
}

QSpinBox {
    background: white;
    border: 1px solid #c8cfd6;
    border-radius: 4px;
    padding: 3px 28px 3px 6px;
}


QPushButton#analyze { background: #1f6feb; color: white; border: none; border-radius: 4px;
                      padding: 7px 20px; font-weight: bold; }
QPushButton#analyze:disabled { background: #9db7e8; }
QTableWidget, QTextEdit { background: white; border: 1px solid #d0d7de; }
QProgressBar { border: 1px solid #c8cfd6; border-radius: 4px; text-align: center;
               background: white; height: 18px; }
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Анализ состояния рынка криптовалют")
        self.resize(1400, 860)
        self.setStyleSheet(STYLE)

        self.worker = None      # поток загрузки и анализа

        self.build_ui()
        self.statusBar().showMessage("Выберите пару и таймфрейм, затем нажмите «Анализировать»")

    def build_ui(self):
        central = QWidget()
        main_layout = QVBoxLayout(central)
        main_layout.addLayout(self.build_top_bar())

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.chart = ChartWidget()
        splitter.addWidget(self.chart)
        splitter.addWidget(self.build_right_panel())
        splitter.setStretchFactor(0, 1)     # график растягивается
        splitter.setStretchFactor(1, 0)     # правая панель - нет
        splitter.setSizes([1000, 380])
        main_layout.addWidget(splitter)

        self.setCentralWidget(central)

    def build_top_bar(self):
        bar = QHBoxLayout()

        self.symbol_box = QComboBox()
        self.symbol_box.setEditable(True)       # можно вписать свою пару
        self.symbol_box.addItems(SYMBOLS)

        self.timeframe_box = QComboBox()
        self.timeframe_box.addItems(TIMEFRAMES)
        self.timeframe_box.setCurrentText("1h")

        self.exchange_box = QComboBox()
        self.exchange_box.addItems(EXCHANGES)

        self.limit_box = QSpinBox()
        self.limit_box.setRange(150, 1000)
        self.limit_box.setSingleStep(50)
        self.limit_box.setValue(500)
        self.limit_box.setFixedWidth(100)

        self.demo_box = QCheckBox("Демо-режим (без интернета)")
        self.demo_box.setStyleSheet("""
            QCheckBox {
                color: #1b873f;
                font-weight: bold;
            }
            QCheckBox::indicator:checked {
                background-color: #1b873f;
                border: 1px solid #1b873f;
            }
        """)

        self.analyze_button = QPushButton("Анализировать")
        self.analyze_button.setObjectName("analyze")
        self.analyze_button.clicked.connect(self.start_analysis)

        bar.addWidget(QLabel("Пара:"))
        bar.addWidget(self.symbol_box)
        bar.addWidget(QLabel("Таймфрейм:"))
        bar.addWidget(self.timeframe_box)
        bar.addWidget(QLabel("Биржа:"))
        bar.addWidget(self.exchange_box)
        bar.addWidget(QLabel("Свечей:"))
        bar.addWidget(self.limit_box)
        bar.addWidget(self.demo_box)
        bar.addStretch()
        bar.addWidget(self.analyze_button)
        return bar

    def build_right_panel(self):
        panel = QWidget()
        panel.setMinimumWidth(340)
        panel.setMaximumWidth(460)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        box = QGroupBox("Рекомендация")
        box_layout = QVBoxLayout(box)
        self.action_label = QLabel("—")
        self.action_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.action_label.setStyleSheet("font-size: 26px; font-weight: bold; color: " + GRAY)
        self.summary_label = QLabel("Данных пока нет")
        self.summary_label.setWordWrap(True)
        box_layout.addWidget(self.action_label)
        box_layout.addWidget(self.summary_label)
        layout.addWidget(box)

        box = QGroupBox("Состояние рынка")
        box_layout = QVBoxLayout(box)
        self.regime_label = QLabel("Режим: —")
        self.score_label = QLabel("Итоговая оценка: —")
        self.risk_label = QLabel("Риск входа: —")
        self.risk_bar = QProgressBar()
        self.risk_bar.setRange(0, 100)
        self.risk_bar.setValue(0)
        self.risk_bar.setFormat("%v / 100")
        box_layout.addWidget(self.regime_label)
        box_layout.addWidget(self.score_label)
        box_layout.addWidget(self.risk_label)
        box_layout.addWidget(self.risk_bar)
        layout.addWidget(box)

        box = QGroupBox("Сигналы индикаторов")
        box_layout = QVBoxLayout(box)
        self.signals_table = QTableWidget(0, 3)
        self.signals_table.setHorizontalHeaderLabels(["Индикатор", "Оценка", "Вес"])
        self.signals_table.verticalHeader().setVisible(False)
        self.signals_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.signals_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.signals_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.signals_table.setFixedHeight(235)
        self.signals_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box_layout.addWidget(self.signals_table)
        layout.addWidget(box)

        box = QGroupBox("Обоснование")
        box_layout = QVBoxLayout(box)
        self.report_text = QTextEdit()
        self.report_text.setReadOnly(True)
        self.report_text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        box_layout.addWidget(self.report_text)
        layout.addWidget(box, 1)    # эта часть забирает всё свободное место

        return panel

    def start_analysis(self):
        if self.worker is not None and self.worker.isRunning():
            return      # предыдущий анализ ещё идёт

        symbol = self.symbol_box.currentText().strip().upper()
        timeframe = self.timeframe_box.currentText()
        exchange = self.exchange_box.currentText()
        limit = self.limit_box.value()
        demo = self.demo_box.isChecked()

        self.set_busy(True)
        if demo:
            self.statusBar().showMessage("Генерация демо-данных и анализ...")
        else:
            self.statusBar().showMessage("Загрузка данных с биржи " + exchange + "...")

        self.worker = AnalysisWorker(symbol, timeframe, limit, exchange, demo)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def set_busy(self, busy):
        self.analyze_button.setEnabled(not busy)
        if busy:
            self.analyze_button.setText("Загрузка...")
        else:
            self.analyze_button.setText("Анализировать")

    def on_done(self, df, result):
        """Вызывается, когда поток успешно закончил"""
        self.set_busy(False)
        self.show_result(df, result)

    def on_failed(self, message):
        """Вызывается, если в потоке произошла ошибка"""
        self.set_busy(False)
        self.statusBar().showMessage("Ошибка: " + message)
        QMessageBox.warning(self, "Не удалось выполнить анализ", message)


    def show_result(self, df, result):
        rec = result.recommendation
        agg = result.aggregate

        if rec.action == "Купить":
            color = GREEN
        elif rec.action == "Продать":
            color = RED
        else:
            color = GRAY
        self.action_label.setText(rec.action.upper())
        self.action_label.setStyleSheet("font-size: 26px; font-weight: bold; color: " + color)
        self.summary_label.setText(rec.summary)

        self.regime_label.setText(result.regime.description())
        self.regime_label.setWordWrap(True)
        self.score_label.setText("Итоговая оценка: " + agg.label + " ("
                                 + format(agg.score, "+.2f") + "), согласованность "
                                 + format(agg.consensus * 100, ".0f") + "%")
        self.score_label.setWordWrap(True)
        self.risk_label.setText("Риск входа: " + rec.risk_level)
        self.risk_bar.setValue(int(round(rec.risk_score)))
        if rec.risk_level == "Низкий":
            chunk = GREEN
        elif rec.risk_level == "Средний":
            chunk = ORANGE
        else:
            chunk = RED
        self.risk_bar.setStyleSheet("QProgressBar::chunk { background: " + chunk + "; }")

        self.fill_signals_table(result)
        self.report_text.setPlainText(result.report())
        self.chart.show_result(result.indicators, rec)

        self.statusBar().showMessage(
            "Готово: " + self.symbol_box.currentText() + " " + self.timeframe_box.currentText()
            + ", последняя цена " + format(df["close"].iloc[-1], ".2f")
            + ", свечей: " + str(len(df)))

    def fill_signals_table(self, result):
        signals = result.signals
        weights = result.aggregate.weights
        self.signals_table.setRowCount(len(signals))

        for row in range(len(signals)):
            signal = signals[row]
            name_item = QTableWidgetItem(signal.name)
            name_item.setToolTip(signal.text)

            if signal.directional:
                score_item = QTableWidgetItem(format(signal.score, "+.2f"))
                if signal.score > 0.1:
                    score_item.setForeground(QColor(GREEN))
                elif signal.score < -0.1:
                    score_item.setForeground(QColor(RED))
                weight_item = QTableWidgetItem(format(weights[signal.name] * 100, ".0f") + "%")
            else:
                score_item = QTableWidgetItem("—")
                weight_item = QTableWidgetItem("—")
            score_item.setToolTip(signal.text)

            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            weight_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.signals_table.setItem(row, 0, name_item)
            self.signals_table.setItem(row, 1, score_item)
            self.signals_table.setItem(row, 2, weight_item)

    # ------------------------------------------------------------------
    def closeEvent(self, event):
        """При закрытии окна дожидаемся потока, чтобы программа не упала"""
        if self.worker is not None and self.worker.isRunning():
            self.worker.wait(15000)
        event.accept()
