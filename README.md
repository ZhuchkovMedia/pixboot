# Pixboot

**Android system installation assistant**

*Your device. Your system. Your choice.*

Pixboot is an open-source desktop utility that aims to simplify Android device diagnostics, firmware selection and alternative system installation without requiring command-line experience.

**Current version: Alpha 0.6.0 · Windows x64**

> [!IMPORTANT]
> This alpha is a diagnostic and preparation assistant with an optional Fastboot reboot. It does not unlock bootloaders, flash partitions or install operating systems. Treble and DSU detection do not establish firmware compatibility.

## Features

- Android device detection via ADB.
- Device, Android version, CPU architecture and bootloader diagnostics.
- Preliminary Project Treble, dynamic partition and DSU checks.
- USB debugging authorization guidance and automatic retry.
- Device-dependent preparation instructions.
- Firmware research links for PixelOS (including unofficial GSI sources) and Google AOSP GSI.
- English and Russian interface (partial localization).
- Persistent ADB path and language settings.
- Optional Platform Tools download from Google.
- Fastboot reboot (with confirmation) and read-only bootloader queries.
- Local firmware SHA-256 calculation and optional comparison with publisher-provided checksum.
- Local GSI preparation from IMG, IMG.XZ, IMG.GZ or single-image ZIP.
- Basic filesystem or sparse-header detection (not a full validation).
- DSU preflight with estimated device storage requirements. Installation remains disabled.
- Local unencrypted backup of selected shared-storage folders and third-party package list.
- SHA-256 manifest verification and media restore to a new folder on a matching model/codename.
- No private app data, APKs, accounts or system partitions are backed up. A partial backup is explicitly reported.

PixelOS is the primary target. AOSP GSI is retained as a reference for compatibility testing.

## Download and run

1. Open [GitHub Actions](https://github.com/ZhuchkovMedia/pixboot/actions).
2. Select a successful Build Pixboot run and download the Windows x64 artifact.
3. Extract the entire archive and launch Pixboot.exe.
4. Use Tools to download Google Platform Tools, or select adb.exe from an existing installation.
5. Enable USB debugging, connect the device and approve the USB debugging prompt on its screen.
6. Scan the device and review Compatibility, Preparation and ROM library.

## Development

Python 3.12 and PySide6. Windows is the current development priority.

```powershell
python -m pip install -r requirements.txt
python -m unittest -v
python app.py
```

## Device testing

POCO Pad C1 (2603APC14G, guitar): read-only diagnostics confirmed on Alpha 0.1.0. ARM64, Treble, dynamic partitions and DSU service detected. Bootloader locked. PixelOS installation and boot compatibility remain unverified.

## Roadmap

- [x] Read-only ADB diagnostics
- [x] Preparation guidance and firmware source directory
- [x] Optional Platform Tools setup
- [x] Local image extraction and optional SHA-256 comparison
- [x] Preliminary DSU storage and device checks
- [x] Local shared-storage backup and non-overwriting media restore
- [ ] Firmware download and full image compatibility validation
- [ ] Validated DSU installation
- [ ] Device-specific flashing and recovery workflows

Bootloader unlocking can erase all user data. Never flash an unverified image or relock a device running incompatible firmware.

## License

See [LICENSE](LICENSE). Pixboot is an independent project, not affiliated with Google, Xiaomi or the listed ROM projects.

---

## Русский

Pixboot — бесплатная утилита с открытым исходным кодом для диагностики Android-устройств и подготовки к установке альтернативной системы. Сейчас доступны диагностика, рекомендации по подготовке и каталог ссылок на прошивки. Можно распаковать локальный GSI и проверить предварительные требования DSU. Доступно локальное незашифрованное резервное копирование общих папок и списка приложений, проверка SHA-256 и возврат файлов в новую папку. Это не полный снимок устройства. Установка и разблокировка пока отключены.

Для запуска скачайте успешную сборку Windows из [Actions](https://github.com/ZhuchkovMedia/pixboot/actions), распакуйте архив, скачайте Platform Tools во вкладке «Инструменты» или укажите adb.exe, подключите устройство и подтвердите запрос USB-отладки на его экране.
