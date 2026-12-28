"""Application UI language, separate from author-controlled mod text."""

from __future__ import annotations

import os
import re

_language = os.environ.get("COC_LANGUAGE", "ru")

# Source strings are stable keys; paths, mod names and configuration contents
# are not translated. Dynamic messages use explicit placeholder templates.
TEXTS = {
    "Выберите режим запуска": "Choose a launch mode",
    "Нет доступных кнопок — проверьте config.launcher": "No available actions — check config.launcher",
    "Свернуть": "Minimize",
    "Закрыть": "Close",
    "Инструменты / Tools": "Tools",
    "Менеджер аддонов · BETA / Add-on manager · BETA": "Add-on manager · BETA",
    "Менеджер аддонов · BETA": "Add-on manager · BETA",
    "Упаковщик аддона · BETA": "Add-on packager · BETA",
    "Упаковка аддона в ZIP / Package an add-on as ZIP": "Package an add-on as ZIP",
    "Упаковать ZIP аддона": "Package add-on ZIP",
    "Упаковать ZIP аддона / Package add-on ZIP": "Package add-on ZIP",
    "Новая версия / New version": "New version",
    "Установка ZIP и включение файлов непосредственно в папку игры. Это не виртуальная файловая система.": "Install ZIP packages and deploy files directly into the game folder. This is not a virtual file system.",
    "БЕТА · Перед изменениями закройте игру и сделайте резервную копию. При конфликте верхним становится последний включённый аддон.": "BETA · Close the game and make a backup before making changes. When files conflict, the last enabled add-on takes priority.",
    "Установить из ZIP / Install ZIP": "Install ZIP",
    "Открыть MODS / Open MODS": "Open MODS",
    "Обновить список / Refresh list": "Refresh list",
    "Включить / Enable": "Enable",
    "Отключить / Disable": "Disable",
    "Удалить / Remove": "Remove",
    "Состояние": "Status",
    "Аддон": "Add-on",
    "Версия": "Version",
    "Автор": "Author",
    "ID": "ID",
    "Включён": "Enabled",
    "Выключен": "Disabled",
    "Выберите аддон, чтобы увидеть описание / Select an add-on": "Select an add-on to see its description",
    "Выберите ZIP аддона / Select add-on ZIP": "Select add-on ZIP",
    "Несовместимый конфликт / Incompatible conflict": "Incompatible conflict",
    "Конфликты аддонов / Add-on conflicts": "Add-on conflicts",
    "Конфликты файлов / File conflicts:": "File conflicts:",
    " · несовместимый путь": " · incompatible path",
    "Пути конфликтуют как файл и каталог; сначала отключите несовместимый аддон.": "The paths conflict as a file and a directory; disable the incompatible add-on first.",
    "Не удалось проверить конфликты / Cannot check conflicts": "Cannot check conflicts",
    "Отключить аддон / Disable add-on": "Disable add-on",
    "Удалить аддон / Remove add-on": "Remove add-on",
    "Упаковщик аддона · BETA / Add-on packager · BETA": "Add-on packager · BETA",
    "Выберите папку, где файлы уже расположены относительно корня игры. В ZIP автоматически добавится mod_data.launcher в корень.": "Choose a folder whose files are already arranged relative to the game root. mod_data.launcher will be added to the ZIP root.",
    "Папка исходников / Source folder": "Source folder",
    "Выбрать папку / Choose folder": "Choose folder",
    "ID аддона / Add-on ID": "Add-on ID",
    "Название / Name": "Name",
    "Название аддона / Add-on name": "Add-on name",
    "Версия / Version": "Version",
    "Автор / Author": "Author",
    "Описание / Description": "Description",
    "ZIP-файл / ZIP file": "ZIP file",
    "Отмена / Cancel": "Cancel",
    "Создать ZIP / Create ZIP": "Create ZIP",
    "Краткое описание / Short description": "Short description",
    "Выберите папку / Select folder": "Select folder",
    "Сохранить ZIP аддона / Save add-on ZIP": "Save add-on ZIP",
    "Файл уже существует / File exists": "File exists",
    "Аддон упакован / Add-on packaged": "Add-on packaged",
    "Логи, диагностика и обслуживание сборки / Game maintenance": "Logs, diagnostics and game maintenance",
    "Здесь появится лог или результат операции / Operation output": "Logs and operation results appear here",
    "Выполняется… / Working…": "Working…",
    "Только Windows exe / Windows exe only": "Windows executable only",
    "Нет новой версии / No new version": "No new version available",
    "Ошибка / Error": "Error",
    "Готово / Done": "Done",
    "Проверьте отчёт перед отправкой / Review before sharing": "Review the report before sharing",
    "Обновить лог движка": "Refresh engine log",
    "Диагностика": "Diagnostics",
    "Резервная копия сохранений": "Back up saves",
    "Восстановить сохранения": "Restore saves",
    "Очистить кэш загрузок": "Clean download cache",
    "Обновить сам лаунчер": "Update launcher itself",
    "О программе": "About",
    "Закройте игру. Совпадающие файлы будут перезаписаны. Сначала будет создана копия текущих сохранений.\nClose game. Overwrite matching saves after safety backup?": "Close the game. Matching save files will be overwritten after a safety backup. Continue?",
    "Удалить только кэш проверки и незавершённые загрузки?\nDelete update cache and partial downloads only?": "Delete update-check cache and partial downloads only?",
    "Скачать проверенное обновление лаунчера из официального репозитория и перезапустить?\nDownload verified launcher update and restart?": "Download a verified launcher update from the official repository and restart?",
    "Launcher Config Editor — отдельное приложение": "Launcher Config Editor — standalone application",
    "ИНСТРУМЕНТЫ АВТОРА СБОРКИ": "MOD AUTHOR TOOLS",
    "Редактор конфигурации": "Configuration editor",
    "Настройте свой лаунчер — без изменения исходного кода.": "Customize your launcher without changing source code.",
    "Новый config.launcher": "New config.launcher",
    "Конструктор": "Builder",
    "Исходный JSONC": "JSONC source",
    "Дополнительный режим редактирования исходного JSONC": "Optional JSONC source editing mode",
    "Настройте поля и кнопки во вкладках конструктора. Комментарии сохраняются; предыдущий файл копируется в .bak.": "Use the builder tabs to configure fields and buttons. Comments are retained; the previous file is backed up as .bak.",
    "Новый / New": "New",
    "Открыть / Open": "Open",
    "Проверить / Validate": "Validate",
    "Сохранить как / Save as": "Save as",
    "Предпросмотр / Preview": "Preview",
    "Предпросмотр лаунчера": "Launcher preview",
    "Показаны текущие настройки, включая несохранённые. Кнопки лаунчера не запускают действия.": "Current settings are shown, including unsaved changes. Launcher buttons are disabled.",
    "Обновить предпросмотр / Refresh preview": "Refresh preview",
    "Закрыть / Close": "Close",
    "Сохранить config.launcher": "Save config.launcher",
    "Отбросить несохранённые изменения? / Discard unsaved changes?": "Discard unsaved changes?",
    "Ошибка JSONC": "JSONC error",
    "Основное": "General",
    "Оформление": "Appearance",
    "Игра и обновления": "Game and updates",
    "Кнопки": "Buttons",
    "Добавить": "Add",
    "Дублировать": "Duplicate",
    "Удалить": "Delete",
    "Кнопки в порядке отображения в лаунчере. Выберите кнопку для настройки.": "Buttons in launcher order. Select a button to configure it.",
    "Название лаунчера": "Launcher name",
    "Подсказка": "Hint",
    "Подпись внизу ({version}, {name})": "Footer ({version}, {name})",
    "Акцентный цвет": "Accent color",
    "Язык интерфейса": "Launcher language",
    "Кнопка «Инструменты» в меню (для разработчиков)": "Tools button in menu (for developers)",
    "Бета-кнопка «Менеджер аддонов» в лаунчере": "Show beta add-on manager button in the launcher",
    "Включено": "On",
    "Выключено": "Off",
    "Сохранения (auto — из fsgame.ltx)": "Saves (auto — from fsgame.ltx)",
    "Логи (auto — из fsgame.ltx)": "Logs (auto — from fsgame.ltx)",
    "Надзаголовок": "Kicker",
    "Заголовок": "Title",
    "Подзаголовок": "Subtitle",
    "Ширина окна": "Window width",
    "Высота шапки (0 — скрыть)": "Header height (0 — hide)",
    "Фоновое изображение": "Background image",
    "Иконка": "Icon",
    "Файл файловой системы (auto — из -fsltx)": "Filesystem file (auto — from -fsltx)",
    "Исполняемый файл игры": "Game executable",
    "Обязательные файлы (по одному на строку)": "Required files (one per line)",
    "Проверять обновления мода": "Check mod updates",
    "GitHub: владелец/репозиторий": "GitHub: owner/repository",
    "Таймаут проверки, секунд": "Check timeout, seconds",
    "Название кнопки": "Button title",
    "Уникальный ключ (можно оставить пустым)": "Unique key (optional)",
    "Описание": "Description",
    "Действие": "Action",
    "Файл запуска (пусто — файл игры)": "Executable (blank — game default)",
    "Аргументы (один аргумент на строку)": "Arguments (one argument per line)",
    "Ссылка http(s)": "HTTP(S) URL",
    "Открываемый путь": "Path to open",
    "Оставить лаунчер открытым": "Keep launcher open",
    "Выделить кнопку": "Accent button",
    "Скрывать при отсутствии файла/папки": "Hide if file/folder is missing",
    "Запуск через UAC (Windows)": "Run elevated via UAC (Windows)",
    "Запуск файла": "Run file",
    "Ссылка": "URL",
    "Папка / файл": "Folder / file",
    "Обновления": "Updates",
    "Каждая строка — отдельный элемент": "One item per line",
    "Выберите папку": "Select folder",
    "Выберите файл": "Select file",
    "Не получилось": "Operation failed",
    "Не хватает файлов": "Missing files",
    "Не хватает файлов сборки — смотрите список": "Required game files are missing — see the list",
    "Обновления выключены": "Updates disabled",
    "Обновление": "Update",
    "В config.launcher стоит update.enabled: false — проверка обновлений отключена автором сборки.": "The mod author disabled update checks (update.enabled: false in config.launcher).",
    "Открыл страницу релизов в браузере": "Opened releases in the browser",
    "Создать пример": "Create example",
    "Открыть папку": "Open folder",
    "Открыть файл": "Open file",
    "Выход": "Exit",
    "Проблема с config.launcher": "Configuration problem",
    "Файл создан": "File created",
    "Запуск с повышенными правами отменён или не удался": "Elevated launch was cancelled or failed",
    "Нет SHA-256: автоматическая установка запрещена": "No SHA-256: automatic installation is blocked",
    "Некорректная контрольная сумма": "Invalid checksum",
    "Неизвестен размер обновления": "Unknown update size",
    "Размер обновления не совпадает": "Update size does not match",
    "SHA-256 или размер не совпадает": "SHA-256 or size does not match",
    "Самообновление доступно только в Windows exe": "Self-update is available only in a Windows executable",
    "Недостаточно свободного места / Not enough disk space": "Not enough free disk space",
}
TEMPLATES = {
    "Логи не найдены / No logs: {path}": "No logs found: {path}",
    "Папка сохранений не найдена: {path}": "Save directory not found: {path}",
    "В релизе нет {name}": "Release asset not found: {name}",
    "Новая версия / New version: {version}": "New version: {version}",
    "Доступна версия {version} — нажмите «ОБНОВЛЕНИЕ»": "Version {version} available — click the update button",
    "{title}: готово": "{title}: done",
    "Свежую версию можно скачать здесь:\n{url}": "Download the latest version here:\n{url}",
    "Не удалось прочитать настройки лаунчера.\n\n{location}": "Could not read launcher configuration.\n\n{location}",
    "Не удалось запустить {name}:\n{error}": "Could not launch {name}:\n{error}",
    "Не удалось открыть:\n{path}": "Could not open:\n{path}",
    "Для кнопки «{title}» не задан файл запуска (target).": 'No executable (target) is configured for button "{title}".',
    "У кнопки «{title}» не задана ссылка (url).": 'No URL is configured for button "{title}".',
    "У кнопки «{title}» не задан путь (path).": 'No path is configured for button "{title}".',
    'Не найдено: {path}\n\nПроверьте, что лаунчер лежит в корневой папке игры, а поле "{target}" указано верно.': 'Not found: {path}\n\nPlace the launcher in the game root and check target "{target}".',
    'Путь не найден:\n{path}\n\nПроверьте поле "path" в config.launcher.': 'Path not found:\n{path}\n\nCheck "path" in config.launcher.',
    "Не удалось открыть ссылку:\n{url}\n\nПроверьте её вручную — браузер по умолчанию не ответил.": "Could not open URL:\n{url}\n\nCheck it manually — the default browser did not respond.",
}


def set_language(language):
    global _language
    _language = "en" if language == "en" else "ru"
    install_qt_translation()


def language():
    return _language


def tr(text, selected=None):
    selected = selected or _language
    if selected != "en":
        # Existing bilingual strings become Russian without exposing English UI.
        if text in TEXTS and " / " in text:
            return text.split(" / ", 1)[0]
        return {
            "Error": "Ошибка",
            "Editor": "Редактор",
            "Validate": "Проверка",
            "Open": "Открыть",
            "Save": "Сохранить",
            "Restore": "Восстановление",
            "Cleanup": "Очистка",
            "Diagnostics": "Диагностика",
            "Update launcher": "Обновление лаунчера",
            "About": "О программе",
        }.get(text, text)
    if text in TEXTS:
        return TEXTS[text]
    for source, translated in TEMPLATES.items():
        names = re.findall(r"\{(\w+)\}", source)
        pattern = re.escape(source)
        for name in names:
            pattern = pattern.replace(re.escape("{" + name + "}"), "(?P<" + name + ">.*?)", 1)
        match = re.fullmatch(pattern, text, re.S)
        if match:
            values = match.groupdict()
            if "type" in values:
                values["type"] = {
                    "строка": "string",
                    "число": "number",
                    "список": "list",
                    "объект": "object",
                    "логическое значение": "boolean",
                }.get(values["type"], values["type"])
            if "hint" in values:
                values["hint"] = tr(values["hint"], selected)
            return translated.format(**values)
    return text


TEXTS.update(
    {
        'В конфиге нет списка "options" — лаунчеру нечего показывать.': 'The configuration has no "options" list to display.',
        'Список "options" пуст — нужна хотя бы одна кнопка.': 'The "options" list is empty — add at least one button.',
        "language: ожидается ru или en": "language: expected ru or en",
        "Не закрыт блочный комментарий /* ... */": "Unclosed block comment /* ... */",
        "Закройте комментарий символами */.": "Close the comment with */.",
        "Подойдёт любой hex-цвет из трёх или шести цифр.": "Use a three- or six-digit hexadecimal color.",
        "Лаунчер настраивается файлом config.launcher — положите его рядом с лаунчером (в корне игры). Готовый образец: --create-config.": "Place config.launcher beside the launcher in the game root. Create a template with --create-config.",
        "Удалите его или укажите другой путь, чтобы не потерять настройки.": "Remove it or choose another path to avoid losing your settings.",
        "Проверьте кавычки, запятые и скобки рядом с указанным местом.": "Check quotes, commas and brackets near this location.",
        'Либо задайте "game.executable" — тогда "target" можно не писать.': 'Set "game.executable" to use it as the default target.',
        '"key" должен быть уникальным — задайте его вручную.': 'Each "key" must be unique — set it manually.',
        "Файл должен быть в кодировке UTF-8 и доступен на чтение.": "The file must be readable and UTF-8 encoded.",
        'Пример: "url": "https://vk.com/scoc174"': 'Example: "url": "https://vk.com/scoc174"',
        'Пример: "path": "savedgames" — папка внутри игры.': 'Example: "path": "savedgames" — a folder inside the game directory.',
        'Добавьте "update": {"repo": "владелец/репозиторий"} — оттуда лаунчер возьмёт свежий релиз.': 'Add "update": {"repo": "owner/repository"} to select the release repository.',
        "Ожидаемая структура файла:\n\n": "Expected file structure:\n\n",
        "Не удалось безопасно сохранить JSONC": "Could not safely save the JSONC document",
        "-fsltx: укажите файл в аргументах запуска": "-fsltx requires a filename in launch arguments",
        "Несколько -fsltx: выберите файл явно в fsgame_path": "Multiple -fsltx files: select one explicitly in fsgame_path",
        "Error": "Error",
        "Editor": "Editor",
        "Validate": "Validate",
        "Open": "Open",
        "Save": "Save",
    }
)
TEMPLATES.update(
    {
        'Поле "{field}" должно быть объектом {...}, а не {type}.': 'Field "{field}" must be an object, not {type}.',
        'Поле "{field}" должно быть строкой, а не {type}.': 'Field "{field}" must be a string, not {type}.',
        'Поле "{field}" должно быть true или false, а не {type}.': 'Field "{field}" must be true or false, not {type}.',
        'Поле "{field}" должно быть целым числом, а не {type}.': 'Field "{field}" must be an integer, not {type}.',
        'Поле "{field}" должно быть от {minimum} до {maximum}, а указано {value}.': 'Field "{field}" must be between {minimum} and {maximum}; got {value}.',
        'Поле "{field}" должно быть числом, а не {type}.': 'Field "{field}" must be a number, not {type}.',
        'Поле "{field}" не может быть меньше {minimum}.': 'Field "{field}" cannot be less than {minimum}.',
        'Поле "{field}" должно быть списком строк, а не {type}.': 'Field "{field}" must be a list of strings, not {type}.',
        'Поле "{field}" должно содержать только строки, а не {type}.': 'Field "{field}" must contain strings only, not {type}.',
        'Поле "update.repo" должно выглядеть как "владелец/репозиторий", а указано "{repo}".': 'Field "update.repo" must use "owner/repository" format; got "{repo}".',
        'У кнопки {where} не задан "title" — это надпись на кнопке.': 'Button {where} has no "title" label.',
        'У кнопки «{title}» неизвестное действие "{action}".': 'Button "{title}" has unknown action "{action}".',
        'Поле "options" должно быть списком кнопок [...], а не {type}.': 'Field "options" must be a list of buttons, not {type}.',
        'Поле "accent" должно быть цветом вида "#c9821f", а указано "{accent}".': 'Field "accent" must be a hex color such as "#c9821f"; got "{accent}".',
        "Файл настройки не найден: {path}": "Configuration file not found: {path}",
        "Файл уже существует: {path}": "File already exists: {path}",
        "Синтаксическая ошибка JSON: {error}": "JSON syntax error: {error}",
        "Не удалось прочитать файл: {error}": "Could not read file: {error}",
        'У кнопки «{title}» не задано, что запускать: поле "target".': 'Button "{title}" has no executable "target".',
        'Ключ кнопки "{key}" повторяется («{first}» и «{second}»).': 'Duplicate button key "{key}" ("{first}" and "{second}").',
        'У кнопки «{title}» действие "url", но не заполнено поле "url".': 'Button "{title}" uses action "url" but has no URL.',
        'Поле "url" у кнопки «{title}» должно начинаться с http:// или https://.': 'Button "{title}" URL must start with http:// or https://.',
        'У кнопки «{title}» действие "folder", но не заполнено поле "path".': 'Button "{title}" uses action "folder" but has no path.',
        "Кнопка «{title}» проверяет обновления, но не указан репозиторий.": 'Button "{title}" checks updates but no repository is configured.',
        "Например: {value}": "Example: {value}",
        "Доступны: {actions}.": "Available actions: {actions}.",
        "Скопируйте образец: --create-config, либо примеры в {file}.": "Create a template with --create-config or use examples in {file}.",
        "Подсказка: {hint}": "Hint: {hint}",
        "Для «{title}» в папке игры нет:\n{files}\n\nПроверьте, что лаунчер лежит в корне сборки, а список required_files в config.launcher верен.": 'Missing files for "{title}":\n{files}\n\nPlace the launcher in the game root and check required_files in config.launcher.',
        "Заполните {file} и запустите лаунчер снова.": "Edit {file} and restart the launcher.",
    }
)


def install_qt_translation():
    """Translate standard Qt dialogs/buttons too, without importing Qt in CLI mode."""
    import sys

    if "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6.QtCore import QTranslator
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return

    from PySide6.QtCore import QLibraryInfo

    previous = getattr(app, "_launcher_translator", None)
    if previous:
        app.removeTranslator(previous)
    app._launcher_translator = QTranslator(app)
    if _language == "ru":
        directory = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if app._launcher_translator.load("qtbase_ru", directory):
            app.installTranslator(app._launcher_translator)


TEMPLATES.update(
    {
        "{where}: неизвестные поля {fields} — они проигнорированы": "{where}: unknown fields {fields} — ignored",
        'Кнопка «{title}» (действие "{action}") выполняется лаунчером напрямую.': 'Button "{title}" (action "{action}") is handled directly by the launcher.',
    }
)
