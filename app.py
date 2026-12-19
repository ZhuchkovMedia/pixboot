import sys
from html import escape
from pathlib import Path
from PySide6.QtCore import QSettings, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QMainWindow,
    QMessageBox,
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
from android_tools import find_adb, install_tools, fastboot_scan, reboot_fastboot, image_digest
from firmware import CATALOG, image_hint, preparation
from gsi import prepare_image, preflight
from backup import FOLDERS, create_backup, verify_backup, restore_backup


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


class ToolWorker(QThread):
    success = Signal(object)
    failure = Signal(str)
    progress = Signal(object)

    def __init__(self, task):
        super().__init__()
        self.task = task

    def run(self):
        try:
            self.success.emit(self.task())
        except Exception as exc:
            self.failure.emit(str(exc))


class Window(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Pixboot | Alpha 0.6.0")
        self.resize(820, 560)
        self.settings = QSettings("ZhuchkovMedia", "Pixboot")
        saved = self.settings.value("adb", "", str)
        self.adb = saved if saved and Path(saved).is_file() else find_adb()
        self.data = {}
        self.retry = 0
        self.worker = None
        self.tool_worker = None
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.addWidget(QLabel("<h1>Pixboot</h1>Android System Installer · Alpha 0.6.0"))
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
        self.tools = QWidget()
        tools_layout = QVBoxLayout(self.tools)
        self.download_tools = QPushButton()
        self.download_tools.clicked.connect(self.setup_tools)
        self.enter_fastboot = QPushButton()
        self.enter_fastboot.clicked.connect(self.request_fastboot)
        self.check_fastboot = QPushButton()
        self.check_fastboot.clicked.connect(self.inspect_fastboot)
        self.check_image = QPushButton()
        self.check_image.clicked.connect(self.hash_image)
        self.tools_result = QPlainTextEdit()
        self.tools_result.setReadOnly(True)
        for widget in (self.download_tools, self.enter_fastboot, self.check_fastboot,
                       self.check_image, self.tools_result):
            tools_layout.addWidget(widget)
        self.tabs.insertTab(4, self.tools, "")
        self.install_page = QWidget()
        install_layout = QVBoxLayout(self.install_page)
        self.image_path = None
        self.image_label = QLabel()
        self.image_label.setWordWrap(True)
        self.expected_hash = QLineEdit()
        self.prepare_button = QPushButton()
        self.prepare_button.clicked.connect(self.choose_image)
        self.preflight_button = QPushButton()
        self.preflight_button.clicked.connect(self.check_install)
        self.install_button = QPushButton()
        self.install_button.setEnabled(False)
        self.install_progress = QProgressBar()
        self.install_progress.setRange(0, 1)
        self.install_result = QPlainTextEdit()
        self.install_result.setReadOnly(True)
        for widget in (self.image_label, self.expected_hash, self.prepare_button,
                       self.preflight_button, self.install_button,
                       self.install_progress, self.install_result):
            install_layout.addWidget(widget)
        self.tabs.insertTab(5, self.install_page, "")
        self.backup_page = QWidget()
        backup_layout = QVBoxLayout(self.backup_page)
        self.backup_note = QLabel()
        self.backup_note.setWordWrap(True)
        backup_layout.addWidget(self.backup_note)
        self.backup_checks = {}
        row = QHBoxLayout()
        for folder in FOLDERS:
            box = QCheckBox(folder)
            box.setChecked(True)
            self.backup_checks[folder] = box
            row.addWidget(box)
        backup_layout.addLayout(row)
        self.backup_apps = QCheckBox()
        self.backup_apps.setChecked(True)
        self.backup_create = QPushButton()
        self.backup_create.clicked.connect(self.make_backup)
        self.backup_verify = QPushButton()
        self.backup_verify.clicked.connect(self.check_backup)
        self.backup_restore = QPushButton()
        self.backup_restore.clicked.connect(self.recover_backup)
        self.backup_progress = QProgressBar()
        self.backup_progress.setRange(0, 1)
        self.backup_result = QPlainTextEdit()
        self.backup_result.setReadOnly(True)
        for widget in (self.backup_apps, self.backup_create, self.backup_verify,
                       self.backup_restore, self.backup_progress, self.backup_result):
            backup_layout.addWidget(widget)
        self.tabs.insertTab(5, self.backup_page, "")
        self.translate()
        if self.adb:
            QTimer.singleShot(300, self.start)

    def table(self):
        t = QTableWidget(0, 2)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.setWordWrap(True)
        t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        return t

    def translate(self):
        ru = self.lang.currentIndex() == 1
        self.settings.setValue("language", self.lang.currentIndex())
        self.backup_note.setText(
            "Локальная незашифрованная копия общих папок. Не сохраняет систему, APK, аккаунты или данные приложений. Восстановление — в новую папку."
            if ru else "Local unencrypted shared-folder backup. No OS, APKs, accounts or private app data. Restore to a new folder.")
        self.backup_apps.setText("Список приложений" if ru else "Application list")
        self.backup_create.setText("Создать копию" if ru else "Create backup")
        self.backup_verify.setText("Проверить копию" if ru else "Verify backup")
        self.backup_restore.setText("Восстановить файлы" if ru else "Restore files")
        self.image_label.setText(str(self.image_path) if self.image_path else (
            "Выберите локальный GSI. Установка пока отключена." if ru
            else "Select a local GSI. Installation is currently disabled."))
        self.expected_hash.setPlaceholderText(
            "SHA-256 от автора (необязательно)" if ru else "Publisher SHA-256 (optional)")
        self.prepare_button.setText("Выбрать и подготовить образ" if ru else "Select and prepare image")
        self.preflight_button.setText("Проверить требования DSU" if ru else "Check DSU requirements")
        self.install_button.setText("Установка не подтверждена" if ru else "Installation not validated")
        self.download_tools.setText("Скачать ADB и Fastboot (Google)" if ru else "Download ADB and Fastboot (Google)")
        self.enter_fastboot.setText("Перезагрузить в Fastboot" if ru else "Reboot to Fastboot")
        self.check_fastboot.setText("Проверить Fastboot" if ru else "Inspect Fastboot")
        self.check_image.setText("SHA-256 файла прошивки" if ru else "Firmware file SHA-256")
        self.refresh.setText("Проверить устройство" if ru else "Scan device")
        self.choose.setText("Выбрать ADB" if ru else "Locate ADB")
        for i, title in enumerate(["Устройство", "Совместимость", "Подготовка", "Прошивки", "Инструменты", "Резервная копия", "Установка", "Журнал", "О программе"] if ru else ["Device", "Compatibility", "Preparation", "ROM library", "Tools", "Backup", "Installation", "Logs", "About"]):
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
            self.prep.append('<a href="https://en.miui.com/unlock/download_en.html">Mi Unlock — Xiaomi</a>')
            self.prep.append('<a href="https://miuirom.org/ru/updates/mi-flash-unlock">Mi Unlock — MIUIROM (archive)</a>')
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

    def run_tool(self, task, callback=None):
        if (self.worker and self.worker.isRunning()) or (
            self.tool_worker and self.tool_worker.isRunning()
        ):
            return
        self.set_tool_busy(True)
        self.tools_result.setPlainText("Working… / Выполняется…")
        self.tool_worker = ToolWorker(task)
        self.tool_worker.success.connect(callback or self.display_tool_result)
        self.tool_worker.failure.connect(self.display_tool_result)
        self.tool_worker.finished.connect(lambda: self.set_tool_busy(False))
        self.tool_worker.start()

    def set_tool_busy(self, busy):
        for widget in (self.download_tools, self.enter_fastboot,
                       self.check_fastboot, self.check_image,
                       self.refresh, self.choose, self.prepare_button,
                       self.preflight_button, self.backup_create,
                       self.backup_verify, self.backup_restore):
            widget.setEnabled(not busy)

    def display_tool_result(self, result):
        if isinstance(result, dict):
            result = "\n".join(f"{key}: {value}" for key, value in result.items())
        self.tools_result.setPlainText(str(result))

    def setup_tools(self):
        self.run_tool(install_tools, self.tools_installed)

    def tools_installed(self, path):
        self.adb = path
        self.settings.setValue("adb", path)
        self.translate()
        self.display_tool_result("Platform Tools ready / Инструменты установлены")

    def request_fastboot(self):
        if not self.adb:
            self.display_tool_result("ADB required / Требуется ADB")
            return
        ru = self.lang.currentIndex() == 1
        question = ("Перезагрузить устройство в Fastboot? Для выхода удерживайте кнопку питания."
                    if ru else "Reboot into Fastboot? Hold Power to exit.")
        if QMessageBox.question(self, "Pixboot", question) == QMessageBox.StandardButton.Yes:
            adb = self.adb
            self.run_tool(lambda: reboot_fastboot(adb))

    def inspect_fastboot(self):
        if not self.adb:
            self.display_tool_result("ADB required / Требуется ADB")
            return
        adb = self.adb
        self.run_tool(lambda: fastboot_scan(adb))

    def hash_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Firmware file")
        if path:
            self.run_tool(lambda: "SHA-256: " + image_digest(path)
                          + "\nCompare with the publisher checksum / Сравните с контрольной суммой автора.")

    def choose_image(self):
        source, _ = QFileDialog.getOpenFileName(
            self, "GSI", "", "System images (*.img *.img.xz *.img.gz *.zip)")
        if not source:
            return
        destination, _ = QFileDialog.getSaveFileName(
            self, "Extract system image", "", "System image (*.img)")
        if not destination:
            return
        expected = self.expected_hash.text()
        self.image_path = None
        self.image_label.setText(source)
        self.run_install_task(
            lambda: prepare_image(source, destination, expected,
                                  self.tool_worker.progress.emit),
            self.image_prepared,
        )

    def run_install_task(self, task, callback):
        if (self.worker and self.worker.isRunning()) or (
            self.tool_worker and self.tool_worker.isRunning()
        ):
            return
        self.set_tool_busy(True)
        self.install_progress.setRange(0, 0)
        self.install_result.setPlainText("Working… / Выполняется…")
        self.tool_worker = ToolWorker(task)
        self.tool_worker.success.connect(callback)
        self.tool_worker.failure.connect(self.install_error)
        self.tool_worker.progress.connect(self.image_progress)
        self.tool_worker.finished.connect(self.install_finished)
        self.tool_worker.start()

    def image_progress(self, count):
        self.install_progress.setFormat(f"{count / 1024**2:.0f} MiB")

    def install_finished(self):
        self.set_tool_busy(False)
        self.install_progress.setRange(0, 1)
        self.install_progress.setValue(0)
        self.install_progress.setFormat("%p%")

    def install_error(self, message):
        self.install_result.setPlainText(message)

    def image_prepared(self, result):
        self.image_path = result["File"]
        self.image_label.setText(self.image_path)
        self.show_install_result(result)

    def show_install_result(self, result):
        self.install_result.setPlainText(
            "\n".join(f"{key}: {value}" for key, value in result.items())
        )

    def check_install(self):
        if not self.adb:
            self.install_error("ADB required / Требуется ADB")
            return
        adb, image = self.adb, self.image_path
        self.run_install_task(lambda: preflight(adb, image), self.show_install_result)

    def backup_task(self, task):
        if (self.worker and self.worker.isRunning()) or (
            self.tool_worker and self.tool_worker.isRunning()
        ):
            return
        self.set_tool_busy(True)
        self.backup_progress.setRange(0, 0)
        self.backup_result.setPlainText("Working… / Выполняется…")
        self.tool_worker = ToolWorker(task)
        self.tool_worker.success.connect(self.backup_done)
        self.tool_worker.failure.connect(self.backup_result.setPlainText)
        self.tool_worker.progress.connect(self.backup_stage)
        self.tool_worker.finished.connect(self.backup_finished)
        self.tool_worker.start()

    def backup_stage(self, stage):
        self.backup_result.appendPlainText(str(stage))

    def backup_done(self, result):
        self.backup_result.appendPlainText(
            "\n".join(f"{key}: {value}" for key, value in result.items()))

    def backup_finished(self):
        self.backup_progress.setRange(0, 1)
        self.backup_progress.setValue(0)
        self.set_tool_busy(False)

    def make_backup(self):
        parent = QFileDialog.getExistingDirectory(self, "Backup destination")
        if parent:
            folders = [name for name, box in self.backup_checks.items() if box.isChecked()]
            adb, apps = self.adb, self.backup_apps.isChecked()
            self.backup_task(lambda: create_backup(
                adb, parent, folders, apps, self.tool_worker.progress.emit))

    def check_backup(self):
        root = QFileDialog.getExistingDirectory(self, "Select Pixboot backup folder")
        if root:
            def check():
                manifest = verify_backup(root)
                return {"Integrity": "Matched manifest", "Status": manifest["status"],
                        "Files": len(manifest["files"])}
            self.backup_task(check)

    def recover_backup(self):
        root = QFileDialog.getExistingDirectory(self, "Select Pixboot backup folder")
        if not root:
            return
        ru = self.lang.currentIndex() == 1
        question = ("Скопировать проверенные файлы в новую папку на устройстве? Система и приложения не восстанавливаются."
                    if ru else "Copy verified files to a new folder on the device? OS and apps are not restored.")
        if QMessageBox.question(self, "Pixboot", question) == QMessageBox.StandardButton.Yes:
            adb = self.adb
            self.backup_task(lambda: restore_backup(
                adb, root, self.tool_worker.progress.emit))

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
        if (self.worker and self.worker.isRunning()) or (self.tool_worker and self.tool_worker.isRunning()):
            return
        self.set_tool_busy(True)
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
        self.set_tool_busy(False)

    def fill(self, table, data):
        table.setRowCount(len(data))
        ru = self.lang.currentIndex() == 1
        for row, (key, value) in enumerate(data.items()):
            if key == "Bootloader locked":
                value = {"1": "Locked", "0": "Unlocked"}.get(value, "Unknown")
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
        if (self.worker and self.worker.isRunning()) or (self.tool_worker and self.tool_worker.isRunning()):
            event.ignore()
        else:
            event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())
