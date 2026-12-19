import shutil
import sys
from html import escape
from pathlib import Path
from PySide6.QtCore import QSettings, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from diagnostics import assess, scan
from firmware import CATALOG, image_hint, preparation


LABELS_RU = {
    "Manufacturer": "Производитель",
    "Model": "Модель",
    "Codename": "Кодовое имя",
    "Android": "Android",
    "SDK": "SDK",
    "CPU ABI": "Архитектура",
    "Treble": "Project Treble",
    "Dynamic partitions": "Динамические разделы",
    "A/B updates": "Обновления A/B",
    "Bootloader locked": "Блокировка загрузчика",
    "Verified boot": "Verified Boot",
    "Vendor SDK": "Vendor SDK",
    "DSU service": "Служба DSU",
    "Bootloader": "Загрузчик",
    "Installation": "Установка",
    "Next step": "Следующий шаг",
}

VALUES_RU = {
    "true": "Да",
    "false": "Нет",
    "Unknown": "Неизвестно",
    "Locked": "Заблокирован",
    "Unlocked": "Разблокирован",
    "Candidate; image compatibility unverified": "Возможна; совместимость образа не проверена",
    "Service detected; installation unverified": "Служба найдена; запуск не проверен",
    "Not detected or unavailable": "Не обнаружена или недоступна",
    "Disabled in this alpha": "Отключена в этой версии",
    "Unknown or unsupported": "Неизвестно или не поддерживается",
    "Check official unlock eligibility; backup before unlocking": "Проверить возможность официальной разблокировки; сделать резервную копию",
    "Verify exact GSI and recovery options before installation": "Проверить конкретный GSI и способ восстановления до установки",
}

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
        self.setWindowTitle("Pixboot | Alpha 0.3.1")
        self.resize(820, 560)
        self.settings = QSettings("ZhuchkovMedia", "Pixboot")
        saved = self.settings.value("adb", "", str)
        self.adb = saved if saved and Path(saved).is_file() else shutil.which("adb")
        self.data = {}
        self.retry = 0
        self.worker = None
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.addWidget(QLabel("<h1>Pixboot</h1>Android System Installer · Alpha 0.3.1"))
        bar = QHBoxLayout()
        self.refresh = QPushButton()
        self.refresh.clicked.connect(self.manual_scan)
        self.choose = QPushButton()
        self.choose.clicked.connect(self.select_adb)
        self.lang = QComboBox()
        self.lang.addItems(["English", "Русский"])
        self.lang.setCurrentIndex(self.settings.value("language", 0, int))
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
        self.prep = QTextBrowser()
        self.prep.setOpenExternalLinks(True)
        self.roms = QTextBrowser()
        self.roms.setOpenExternalLinks(True)
        for widget in (self.device, self.compat, self.prep, self.roms, self.logs, self.about):
            self.tabs.addTab(widget, "")
        self.translate()
        if self.adb:
            QTimer.singleShot(300, self.start)

    def table(self):
        t = QTableWidget(0, 2)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        return t

    def translate(self):
        ru = self.lang.currentIndex() == 1
        self.settings.setValue("language", self.lang.currentIndex())
        self.refresh.setText("Проверить устройство" if ru else "Scan device")
        self.choose.setText("Выбрать ADB" if ru else "Locate ADB")
        for i, title in enumerate(["Устройство", "Совместимость", "Подготовка", "Прошивки", "Журнал", "О программе"] if ru else ["Device", "Compatibility", "Preparation", "ROM library", "Logs", "About"]):
            self.tabs.setTabText(i, title)
        for t in (self.device, self.compat):
            t.setHorizontalHeaderLabels(["Параметр", "Значение"] if ru else ["Property", "Value"])
        self.about.setText("Только диагностика. Установка отключена." if ru else "Read-only diagnostics. Installation disabled.")
        if self.data:
            self.fill(self.device, self.data)
            self.fill(self.compat, assess(self.data))
        self.update_guidance()
        self.status.setText(("ADB: " + self.adb) if self.adb else ("Выберите ADB из Platform Tools." if ru else "Locate ADB from Google Platform Tools."))

    def update_guidance(self):
        ru = self.lang.currentIndex() == 1
        self.prep.setPlainText(preparation(self.data, ru))
        if self.data.get("Manufacturer", "").lower() in ("xiaomi", "poco", "redmi"):
            self.prep.append('<a href="https://en.miui.com/unlock/">Mi Unlock — Xiaomi</a>')
        heading = "Источники прошивок (совместимость не подтверждена)" if ru else "Firmware sources (compatibility unverified)"
        hints = (
            "Официальные сборки для конкретных устройств.",
            "Неофициальный проект; проверьте образ и источник.",
            "Эталонный GSI, без Pixel UI.",
        )
        items = []
        for (name, url, note), hint in zip(CATALOG, hints, strict=True):
            description = hint if ru else note
            items.append(
                f'<li><a href="{escape(url)}">{escape(name)}</a>'
                f' — {escape(description)}</li>'
            )

        self.roms.setHtml(
            f"<h2>{heading}</h2>"
            f"<p>{escape(image_hint(self.data, ru))}</p>"
            f"<ul>{''.join(items)}</ul>"
        )

    def select_adb(self):
        path, _ = QFileDialog.getOpenFileName(self, "Locate adb / adb.exe")
        if path:
            self.adb = path
            self.settings.setValue("adb", path)
            self.translate()
            self.retry = 0
            self.start()

    def manual_scan(self):
        self.retry = 0
        self.start()

    def start(self):
        if self.worker and self.worker.isRunning():
            return
        self.refresh.setEnabled(False)
        self.choose.setEnabled(False)
        self.data = {}
        self.device.setRowCount(0)
        self.compat.setRowCount(0)
        self.update_guidance()
        self.status.setText("Проверка… Подтвердите USB-отладку на устройстве." if self.lang.currentIndex() == 1 else "Scanning… Approve USB debugging on the device.")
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
        ru = self.lang.currentIndex() == 1
        for row, (key, value) in enumerate(data.items()):
            table.setItem(row, 0, QTableWidgetItem(LABELS_RU.get(key,key) if ru else key))
            table.setItem(row, 1, QTableWidgetItem(VALUES_RU.get(value,value) if ru else value))

    def show_data(self, data):
        self.data = data
        self.retry = 0
        self.fill(self.device, data)
        self.fill(self.compat, assess(data))
        self.update_guidance()
        self.logs.appendPlainText("Диагностика завершена. Данные не изменены." if self.lang.currentIndex() == 1 else "Read-only scan completed.")
        self.status.setText("Scan complete / Проверка завершена")

    def show_error(self, message):
        ru = self.lang.currentIndex() == 1
        if "unauthorized" in message:
            message = "Разблокируйте экран и нажмите OK в запросе разрешения USB-отладки." if ru else "Unlock the screen and tap OK in the USB debugging prompt."
            if self.retry < 10:
                self.retry += 1
                QTimer.singleShot(3000, self.start)
        elif "No devices detected" in message and ru:
            message = "Устройство не найдено. Проверьте USB-кабель, драйвер и отладку по USB."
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
