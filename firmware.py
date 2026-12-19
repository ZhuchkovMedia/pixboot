"""Conservative preparation guidance and firmware research links."""
CATALOG = [
    ("PixelOS", "https://pixelos.net/download", "Device-specific official builds; check codename."),
    ("PixelOS GSI (unofficial)", "https://github.com/mytja/treble_pixelos/releases", "Community project; verify release, architecture and provenance."),
    ("Google AOSP GSI", "https://developer.android.com/topic/generic-system-image/releases", "Reference GSI; not Pixel UI."),
    ("LineageOS", "https://wiki.lineageos.org/devices/", "Device-specific official builds."),
    ("Evolution X", "https://evolution-x.org/", "Check device-specific support."),
]
def preparation(data, ru=False):
    if not data:
        return "Сначала подключите устройство и выполните диагностику." if ru else "Connect a device and run diagnostics first."
    locked = data.get("Bootloader locked")
    xiaomi = data.get("Manufacturer", "").lower() in ("xiaomi", "poco", "redmi")
    lines = []
    if ru:
        lines.append("1. Сделайте резервную копию данных и проверьте наличие заводской прошивки для точной модели и региона.")
        if locked == "1":
            lines.append("2. Загрузчик заблокирован. Разблокировка стирает данные. Не продолжайте без резервной копии.")
            if xiaomi:
                lines.append("Xiaomi/POCO: проверьте право на разблокировку в Xiaomi Community, раздел Mi Unlock status в настройках разработчика и официальную утилиту Mi Unlock. Доступность зависит от региона, аккаунта и модели.")
        elif locked == "0":
            lines.append("2. Загрузчик сообщает, что разблокирован. Это не подтверждает совместимость прошивки.")
        else:
            lines.append("2. Статус загрузчика неизвестен. Установка заблокирована.")
        lines.append("3. Архитектура: " + data.get("CPU ABI", "Unknown") + "; кодовое имя: " + data.get("Codename", "Unknown"))
        lines.append("4. Treble и наличие службы DSU — только предварительные признаки. Проверьте конкретный образ, требования vendor/VNDK и возможность восстановления.")
        lines.append("5. Для неподписанного GSI обычно нужен разблокированный загрузчик. Наличие DSU не гарантирует запуск. В этой версии установка отключена.")
    else:
        lines.append("1. Back up data and identify exact stock firmware and recovery procedure.")
        if locked == "1":
            lines.append("2. Bootloader locked. Unlocking wipes data.")
            if xiaomi:
                lines.append("Xiaomi/POCO: check Xiaomi Community eligibility, Mi Unlock status and official Mi Unlock tool. Availability varies.")
        elif locked == "0":
            lines.append("2. Bootloader reports unlocked; this does not establish image compatibility.")
        else:
            lines.append("2. Bootloader status unknown; installation blocked.")
        lines.append("3. ABI: " + data.get("CPU ABI", "Unknown") + "; codename: " + data.get("Codename", "Unknown"))
        lines.append("4. Treble and DSU service are preliminary indicators only. Verify image, vendor requirements and recovery.")
        lines.append("5. Unsigned GSI generally requires an unlocked bootloader. DSU launch is unverified. Installation disabled in this version.")
    return "\n\n".join(lines)

def image_hint(data, ru=False):
    if data.get("Treble") == "true" and data.get("CPU ABI") == "arm64-v8a":
        return ("Кандидат: ARM64 GSI. Тип разделов образа и совместимость не подтверждены; A/B OTA не определяет формат GSI." if ru else "Candidate: ARM64 GSI. Image layout and compatibility unverified; A/B OTA alone does not determine GSI format.")
    return "Недостаточно данных для подбора GSI." if ru else "Insufficient evidence to select a GSI."
