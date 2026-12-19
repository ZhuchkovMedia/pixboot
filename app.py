import sys
import shutil
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QTabWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QPlainTextEdit, QFileDialog, QComboBox)
from diagnostics import scan, assess

class Worker(QThread):
    success = Signal(dict)
    failure = Signal(str)
    def __init__(self, adb):
        super().__init__()
        self.adb = adb
    def run(self):
        try:
            self.success.emit(scan(self.adb))
        except Exception as exc:
            self.failure.emit(str(exc))

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Pixboot | Alpha 0.1.0")
        self.resize(820, 560)
        self.adb = shutil.which("adb")
        self.worker = None
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.addWidget(QLabel("<h1>Pixboot</h1>Android System Installer · Alpha 0.1.0"))
        bar = QHBoxLayout()
        self.refresh = QPushButton()
        self.refresh.clicked.connect(self.start)
        self.choose = QPushButton()
        self.choose.clicked.connect(self.select_adb)
        self.lang = QComboBox()
        self.lang.addItems(["English", "Русский"])
        self.lang.currentIndexChanged.connect(self.translate)
        for widget in (self.refresh, self.choose, self.lang):
            bar.addWidget(widget)
        layout.addLayout(bar)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.device = self.table()
        self.compat = self.table()
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        self.about = QLabel()
        self.about.setWordWrap(True)
        for widget in (self.device, self.compat, self.logs, self.about):
            self.tabs.addTab(widget, "")
        self.translate()
    def table(self):
        t = QTableWidget(0, 2)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        return t
    def translate(self):
        ru = self.lang.currentIndex() == 1
        self.refresh.setText("Проверить устройство" if ru else "Scan device")
        self.choose.setText("Выбрать ADB" if ru else "Locate ADB")
        for i, title in enumerate(["Устройство", "Совместимость", "Журнал", "О программе"] if ru else ["Device", "Compatibility", "Logs", "About"]):
            self.tabs.setTabText(i, title)
        for t in (self.device, self.compat):
            t.setHorizontalHeaderLabels(["Параметр", "Значение"] if ru else ["Property", "Value"])
        self.about.setText("Только диагностика. Установка отключена." if ru else "Read-only diagnostics. Installation disabled.")
        self.status.setText(("ADB: " + self.adb) if self.adb else ("Выберите ADB из Platform Tools." if ru else "Locate ADB from Google Platform Tools."))
    def select_adb(self):
        path, _ = QFileDialog.getOpenFileName(self, "Locate adb / adb.exe")
        if path:
            self.adb = path
            self.translate()
    def start(self):
        if self.worker and self.worker.isRunning():
            return
        self.refresh.setEnabled(False)
        self.choose.setEnabled(False)
        self.device.setRowCount(0)
        self.compat.setRowCount(0)
        self.status.setText("Scanning…")
        self.worker = Worker(self.adb)
        self.worker.success.connect(self.show_data)
        self.worker.failure.connect(self.show_error)
        self.worker.finished.connect(self.finished)
        self.worker.start()
    def finished(self):
        self.refresh.setEnabled(True)
        self.choose.setEnabled(True)
    def fill(self, table, data):
        table.setRowCount(len(data))
        for row, (key, value) in enumerate(data.items()):
            table.setItem(row, 0, QTableWidgetItem(key))
            table.setItem(row, 1, QTableWidgetItem(value))
    def show_data(self, data):
        self.fill(self.device, data)
        self.fill(self.compat, assess(data))
        self.logs.appendPlainText("Read-only scan completed.")
        self.status.setText("Scan complete / Проверка завершена")
    def show_error(self, message):
        self.status.setText(message)
        self.logs.appendPlainText(message)
    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            event.ignore()
        else:
            event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())
