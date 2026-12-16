"""Проверка окна без экрана (offscreen). Если PyQt6 не установлен - тесты пропускаются."""

import os
import time

import pytest

pytest.importorskip("PyQt6")
pytest.importorskip("pyqtgraph")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from gui.window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait_for_worker(app, window, seconds=30):
    start = time.time()
    while window.worker.isRunning() and time.time() - start < seconds:
        app.processEvents()
        time.sleep(0.02)
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)


def test_demo_analysis_fills_window(app):
    window = MainWindow()
    window.demo_box.setChecked(True)
    window.start_analysis()
    wait_for_worker(app, window)

    assert window.action_label.text() in ("КУПИТЬ", "ПРОДАТЬ", "ВОЗДЕРЖАТЬСЯ")
    assert window.signals_table.rowCount() == 6
    assert "Рекомендация" in window.report_text.toPlainText()
    assert window.analyze_button.isEnabled()
    assert window.statusBar().currentMessage().startswith("Готово")


def test_error_is_shown_not_crash(app, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args[2]))
    window = MainWindow()
    window.timeframe_box.setCurrentText("1h")
    window.exchange_box.setCurrentText("binance")
    window.demo_box.setChecked(False)
    window.symbol_box.setCurrentText("НЕТ/ТАКОЙ")

    from core import data
    monkeypatch.setattr(data, "fetch_ohlcv", lambda *a, **k: (_ for _ in ()).throw(data.DataError("нет связи")))
    import gui.worker
    monkeypatch.setattr(gui.worker, "fetch_ohlcv", lambda *a, **k: (_ for _ in ()).throw(data.DataError("нет связи")))

    window.start_analysis()
    wait_for_worker(app, window)

    assert shown == ["нет связи"]
    assert window.analyze_button.isEnabled()
