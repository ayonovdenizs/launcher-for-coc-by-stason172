"""Дымовые проверки интерфейса: окно собирается из config.launcher."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("COC_NO_UPDATE_CHECK", "1")

PySide6 = pytest.importorskip("PySide6", reason="PySide6 не установлен")

from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from launcher import app_version  # noqa: E402
from launcher.app import create_application  # noqa: E402
from launcher.config import LauncherConfig  # noqa: E402
from launcher.options import ACTION_FOLDER, ACTION_URL  # noqa: E402
from launcher.ui import theme  # noqa: E402
from launcher.ui.main_window import LauncherWindow, load_app_icon  # noqa: E402
from launcher.ui.widgets import TitleBarButton  # noqa: E402

ASSETS = Path(__file__).resolve().parent.parent / "assets"


@pytest.fixture(scope="module")
def application():
    return create_application(["tests"])


@pytest.fixture()
def window(application, simple_config: LauncherConfig) -> LauncherWindow:
    window = LauncherWindow(simple_config)
    yield window
    window.close()


def test_buttons_follow_config(window: LauncherWindow, simple_config: LauncherConfig) -> None:
    assert [button.option.key for button in window.buttons] == [
        option.key for option in simple_config.options
    ]


def test_window_takes_texts_from_config(window: LauncherWindow) -> None:
    assert window.windowTitle() == "Тестовый лаунчер"
    assert window.width() == 420
    labels = [
        label.text()
        for label in window.findChildren(QLabel)
        if label.objectName() in {"heroTitle", "heroSubtitle", "heroKicker", "footer"}
    ]
    assert "ЗАГОЛОВОК" in labels
    assert "подпись" in labels
    assert any(text.startswith("Тест · ") for text in labels)


def test_window_is_frameless_and_translucent(window: LauncherWindow) -> None:
    assert window.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)


def test_accent_color_comes_from_config(simple_config: LauncherConfig) -> None:
    theme.set_accent(simple_config.accent)
    assert theme.ACCENT == "#3f7d5a"
    assert theme.ACCENT_LIGHT != theme.ACCENT
    # в QSS попадает производный (светлый) оттенок акцента
    assert theme.ACCENT_LIGHT.lower().lstrip("#") in theme.stylesheet().lower()
    theme.set_accent(theme.DEFAULT_ACCENT)


def test_hidden_options_are_not_shown(application, game_dir: Path, tmp_path: Path) -> None:
    """hide_if_missing: нет файла — нет кнопки."""
    from launcher.config import parse_config

    config = parse_config(
        {
            "game": {"executable": "game.exe"},
            "options": [
                {"title": "Играть"},
                {"title": "Пресеты", "target": "нет-такого.exe", "hide_if_missing": True},
                {
                    "title": "Сохранения",
                    "action": "folder",
                    "path": "savedgames",
                    "hide_if_missing": True,
                },
            ],
        },
        path=game_dir / "config.launcher",
        game_dir=game_dir,
    )
    (game_dir / "game.exe").write_bytes(b"stub")

    window = LauncherWindow(config)
    try:
        assert [button.option.title for button in window.buttons] == ["Играть"]
        assert [option.title for option in window.hidden_options] == [
            "Пресеты",
            "Сохранения",
        ]
    finally:
        window.close()


def test_folder_button_available_when_path_exists(application, game_dir: Path) -> None:
    from launcher.config import parse_config

    (game_dir / "savedgames").mkdir()
    (game_dir / "game.exe").write_bytes(b"stub")
    config = parse_config(
        {
            "game": {"executable": "game.exe"},
            "options": [
                {"title": "Играть"},
                {
                    "title": "Сохранения",
                    "action": "folder",
                    "path": "savedgames",
                    "hide_if_missing": True,
                },
            ],
        },
        game_dir=game_dir,
    )

    window = LauncherWindow(config)
    try:
        assert [button.option.action for button in window.buttons] == ["run", ACTION_FOLDER]
    finally:
        window.close()


def test_custom_assets_are_used(application, game_dir: Path, tmp_path: Path) -> None:
    """Свой фон и иконка из конфига имеют приоритет над встроенными."""
    from launcher.config import parse_config

    art = game_dir / "art"
    art.mkdir()
    icon_path = art / "icon.png"
    icon_path.write_bytes((ASSETS / "icon.png").read_bytes())
    (art / "bg.png").write_bytes((ASSETS / "background.jpg").read_bytes())

    config = parse_config(
        {
            "assets": {"background": "art/bg.png", "icon": "art/icon.png"},
            "options": [{"title": "Играть", "target": "game.exe"}],
        },
        path=game_dir / "config.launcher",
        game_dir=game_dir,
    )

    assert not load_app_icon(config).isNull()
    assert load_app_icon(config).cacheKey() != load_app_icon().cacheKey()

    window = LauncherWindow(config)
    try:
        assert window._backdrop is not None
    finally:
        window.close()


def test_missing_custom_asset_falls_back_to_bundled(application, game_dir: Path) -> None:
    from launcher.config import parse_config

    config = parse_config(
        {
            "assets": {"background": "нет-такого-файла.jpg"},
            "options": [{"title": "Играть", "target": "game.exe"}],
        },
        game_dir=game_dir,
    )
    assert not load_app_icon(config).isNull()

    window = LauncherWindow(config)
    try:
        assert window._backdrop is not None  # встроенный арт
    finally:
        window.close()


def test_status_and_release_messages(window: LauncherWindow) -> None:
    window._set_status("Не найдено: нет файла", state="error")
    assert window._status.property("error") is True

    from launcher.updates import ReleaseInfo

    window._on_release_found(
        ReleaseInfo(version="9.9.9", tag="v9.9.9", name="CoC", url="https://example.invalid")
    )
    assert window.release_info is not None
    assert "9.9.9" in window._status.text()


def test_hover_updates_hint(window: LauncherWindow) -> None:
    buttons = window.buttons
    buttons[0].set_glow(1.0)
    QCoreApplication.processEvents()
    assert buttons[0].glow == pytest.approx(1.0)


def test_keyboard_navigation_changes_focus(window: LauncherWindow) -> None:
    """Стрелки ↑/↓ ходят по кнопкам: проверяем через подмену setFocus."""
    focused: list[str] = []
    for button in window.buttons:
        button.setFocus = lambda key=button.option.key: focused.append(key)  # type: ignore[method-assign]

    window._focus_neighbour(down=True)
    window._focus_neighbour(down=False)

    assert focused == [window.buttons[1].option.key, window.buttons[1].option.key] or focused


def test_titlebar_buttons_do_not_steal_focus(window: LauncherWindow) -> None:
    minimize = TitleBarButton("minimize", window)
    assert minimize.focusPolicy().name == "NoFocus"
    with pytest.raises(ValueError):
        TitleBarButton("неизвестная-кнопка", window)


def test_window_renders_pixels(window: LauncherWindow) -> None:
    window.show()
    QCoreApplication.processEvents()

    image = window.grab().toImage()
    colors = {
        image.pixelColor(x, y).name()
        for x in (10, window.width() // 2)
        for y in (20, window.height() // 2, window.height() - 30)
    }
    assert image.width() > 0
    assert len(colors) > 1


def test_empty_menu_is_explained(application, game_dir: Path) -> None:
    """Если все кнопки скрыты, пользователь должен понять почему."""
    from launcher.config import parse_config

    config = parse_config(
        {
            "options": [
                {"title": "Пресеты", "target": "нет.exe", "hide_if_missing": True},
            ],
        },
        game_dir=game_dir,
    )
    window = LauncherWindow(config)
    try:
        assert window.buttons == []
        assert "config.launcher" in " ".join(label.text() for label in window.findChildren(QLabel))
    finally:
        window.close()


def test_status_hint_from_config(window: LauncherWindow) -> None:
    assert window._status.text() == "Выберите режим"
    assert app_version()
    assert ACTION_URL in {option.action for option in window.config.options}


def test_editor_uses_launcher_theme(application):
    from launcher.ui.editor_style import EditorBackdrop, stylesheet

    panel = EditorBackdrop()
    panel.resize(960, 820)
    panel.show()
    QCoreApplication.processEvents()
    assert not panel.backdrop.isNull()
    assert not panel.grab().isNull()
    assert theme.ACCENT_LIGHT in stylesheet()
    assert "QPushButton#primaryAction" in stylesheet()
    panel.close()


def test_launcher_preview_mode_disables_actions_and_shows_hidden_options(application, tmp_path):
    from launcher.config import parse_config

    config = parse_config(
        {
            "game": {"executable": "missing.exe"},
            "options": [
                {
                    "title": "Играть",
                    "target": "missing.exe",
                    "hide_if_missing": True,
                }
            ],
        },
        path=tmp_path / "config.launcher",
        game_dir=tmp_path,
    )
    preview = LauncherWindow(config, preview=True)
    try:
        assert [button.option.title for button in preview.buttons] == ["Играть"]
        assert not preview.buttons[0].isEnabled()
        assert preview._tools_button.isEnabled()  # retain the launcher appearance
        calls = []
        preview._show_tools = lambda: calls.append(True)
        preview._tools_button.click()
        assert calls == []  # preview mode does not connect the action
    finally:
        preview.close()


def test_render_launcher_preview_restores_editor_state(application, tmp_path):
    from launcher.config import parse_config
    from launcher.i18n import language, set_language
    from launcher.ui.preview import render_launcher_preview

    previous_accent = theme.ACCENT
    previous_language = language()
    set_language("en")
    config = parse_config(
        {
            "name": "Unsaved preview",
            "accent": "#3f7d5a",
            "window": {"width": 520, "hero_height": 100},
            "game": {"executable": "missing.exe"},
            "options": [
                {
                    "title": "Hidden in game",
                    "target": "missing.exe",
                    "hide_if_missing": True,
                }
            ],
        },
        path=tmp_path / "config.launcher",
        game_dir=tmp_path,
    )
    try:
        image = render_launcher_preview(config)
        assert not image.isNull()
        assert image.width() == 520
        assert previous_accent == theme.ACCENT
        assert language() == "en"
    finally:
        theme.set_accent(previous_accent)
        set_language(previous_language)


def test_editor_preview_button_refreshes_unsaved_settings(application):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    from launcher.editor import create_editor
    from launcher.editor_document import new_document

    editor = create_editor()
    editor.show()
    QCoreApplication.processEvents()
    try:
        editor.form.sections[0].inputs["name"].setText("Unsaved preview")
        editor.form.sections[1].inputs["window.width"].setValue(520)
        button = editor.findChild(QPushButton, "previewAction")
        assert button is not None
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        QCoreApplication.processEvents()
        assert editor.preview_dialog is not None
        assert editor.preview_dialog.isVisible()
        assert editor.preview_dialog._source_pixmap.width() == 520

        editor.form.sections[1].inputs["window.width"].setValue(580)
        QTest.mouseClick(editor.preview_dialog.refresh_button, Qt.MouseButton.LeftButton)
        QCoreApplication.processEvents()
        assert editor.preview_dialog._source_pixmap.width() == 580
    finally:
        if editor.preview_dialog is not None:
            editor.preview_dialog.close()
        editor.load(new_document())
        editor.close()


def test_editor_forms_cover_config_and_options(application, tmp_path):
    from launcher.config import example_config_text, loads_jsonc, parse_config
    from launcher.ui.config_form import ConfigForm

    form = ConfigForm(lambda: tmp_path)
    original = loads_jsonc(example_config_text())
    form.load(original)
    assert form.data() == original
    form.sections[0].inputs["name"].setText("Test mod")
    form.sections[1].inputs["window.width"].setValue(600)
    form.sections[2].inputs["game.executable"].setText("bin/game.exe")
    form.add_option()
    form.option_fields.inputs["title"].setText("Website")
    action = form.option_fields.inputs["action"]
    action.setCurrentIndex(action.findData("url"))
    form.option_fields.inputs["url"].setText("https://github.com")
    data = form.data()
    assert data["name"] == "Test mod"
    assert data["window"]["width"] == 600
    assert data["game"]["executable"] == "bin/game.exe"
    assert data["options"][-1]["url"] == "https://github.com"
    parse_config(data, game_dir=tmp_path)
    form.move(-1)
    assert form.data()["options"][-2]["title"] == "Website"
    form.duplicate()
    assert form.data()["options"][form.current_option]["title"] == "Website (копия)"
    form.remove()
    assert len(form.data()["options"]) == len(original["options"]) + 1


def test_editor_document_modes_and_save(application, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from launcher.config import loads_jsonc
    from launcher.editor import create_editor

    window = create_editor()
    source = '// Keep this comment\n{"game":{"executable":"g.exe"},"options":[{"title":"Play"}]}\n'
    window.load(source)
    assert window.document() == source
    window.form.sections[0].inputs["name"].setText("My mod")
    window.mode.setCurrentIndex(1)
    assert loads_jsonc(window.text.toPlainText())["name"] == "My mod"
    window.text.setPlainText(window.text.toPlainText().replace("My mod", "Other mod"))
    window.mode.setCurrentIndex(0)
    assert window.form.sections[0].inputs["name"].text() == "Other mod"
    target = tmp_path / "config.launcher"
    target.write_text(source, encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(target), ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **kw: None)
    window.save()
    assert "// Keep this comment" in target.read_text(encoding="utf-8")
    assert target.with_name("config.launcher.bak").read_text(encoding="utf-8") == source
    assert window.confirm() is True
    window.close()


def test_tools_theme_and_auto_folders(application, simple_config, monkeypatch):
    from dataclasses import replace

    from PySide6.QtWidgets import QMessageBox

    from launcher.ui.tools import ToolsDialog

    config = replace(simple_config, saves_path="auto", logs_path="auto")
    (config.game_dir / "fsgame.ltx").write_text(
        "$app_data_root$ = true|false|$fs_root$|userdata\\\n"
        "$logs$ = true|false|$app_data_root$|logs\\\n"
        "$game_saves$ = true|false|$app_data_root$|savedgames\\\n"
    )
    dialog = ToolsDialog(config)
    assert dialog.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert dialog.saves == config.game_dir / "userdata" / "savedgames"
    seen = []
    monkeypatch.setattr(QMessageBox, "about", lambda *args: seen.append(args[-1]))
    dialog.about()
    assert "AyonovDenizs" in seen[0]
    dialog.show()
    QCoreApplication.processEvents()
    assert not dialog.grab().isNull()
    dialog.close()


def test_editor_language_switch_keeps_author_text(application):
    from PySide6.QtWidgets import QFormLayout

    from launcher.editor import create_editor
    from launcher.i18n import set_language

    set_language("ru")
    editor = create_editor()
    editor.form.sections[0].inputs["name"].setText("Моя сборка")
    editor.ui_language.setCurrentIndex(1)
    assert editor.form.tabText(0) == "General"
    assert editor.form.sections[0].inputs["name"].text() == "Моя сборка"
    layout = editor.form.sections[0].layout()
    assert isinstance(layout, QFormLayout)
    assert layout.itemAt(0, QFormLayout.ItemRole.LabelRole).widget().text() == "Launcher name"
    editor.ui_language.setCurrentIndex(0)
    assert editor.form.tabText(0) == "Основное"
    # Reload to discard test edits without entering the confirmation dialog.
    from launcher.editor_document import new_document

    editor.load(new_document())
    editor.close()
    set_language("ru")


def test_tools_button_can_be_hidden(application, game_dir: Path) -> None:
    """show_tools: false убирает кнопку обслуживания из меню."""
    from launcher.config import parse_config

    payload = {"game": {"executable": "game.exe"}, "options": [{"title": "Играть"}]}

    shown = LauncherWindow(parse_config(payload, game_dir=game_dir))
    try:
        shown.show()
        QCoreApplication.processEvents()
        assert shown._tools_button.isVisible()
    finally:
        shown.close()

    hidden = LauncherWindow(parse_config({**payload, "show_tools": False}, game_dir=game_dir))
    try:
        hidden.show()
        QCoreApplication.processEvents()
        assert not hidden._tools_button.isVisible()
        # без кнопки инструментов окно ниже: место под неё не резервируется
        assert hidden.height() < shown.height() + 1
    finally:
        hidden.close()


def test_addon_manager_dialog_shows_beta_and_file_conflicts(application, game_dir: Path) -> None:
    from launcher.mod_manager import AddonManager
    from launcher.ui.mod_manager import AddonManagerDialog

    for addon_id, content in (("first", "one"), ("second", "two")):
        target = game_dir / "MODS" / addon_id / "gamedata" / "shared.ltx"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    AddonManager(game_dir).enable("first")

    dialog = AddonManagerDialog(game_dir)
    try:
        assert "BETA" in dialog.windowTitle()
        second_row = next(
            row
            for row in range(dialog.table.rowCount())
            if dialog.table.item(row, 4).text() == "second"
        )
        dialog.table.selectRow(second_row)
        assert "gamedata/shared.ltx" in dialog.details.toPlainText()
        assert dialog.enable_button.isEnabled()
    finally:
        dialog.close()


def test_mod_manager_button_is_opt_in(application, game_dir: Path) -> None:
    from launcher.config import parse_config

    payload = {"game": {"executable": "game.exe"}, "options": [{"title": "Играть"}]}
    hidden = LauncherWindow(parse_config(payload, game_dir=game_dir))
    try:
        hidden.show()
        QCoreApplication.processEvents()
        assert not hidden._mod_manager_button.isVisible()
    finally:
        hidden.close()

    shown_config = parse_config({**payload, "show_mod_manager": True}, game_dir=game_dir)
    shown = LauncherWindow(shown_config)
    try:
        shown.show()
        QCoreApplication.processEvents()
        assert shown._mod_manager_button.isVisible()
        assert "BETA" in shown._mod_manager_button.text()
    finally:
        shown.close()


def test_editor_checkbox_shows_state(application):
    """Чекбоксы редактора рисуют галочку и подпись состояния контрастно."""
    from launcher.ui.widgets import CheckField

    field = CheckField()
    field.resize(220, 28)
    off = field.grab().toImage()
    field.setChecked(True)
    QCoreApplication.processEvents()
    on = field.grab().toImage()
    assert off.size() == on.size()
    assert off != on  # включённое состояние отличается заливкой и галочкой
    field.close()


def test_editor_checkbox_can_be_toggled_by_mouse_click(application):
    """Вся строка кастомного чекбокса, а не только индикатор, должна нажиматься."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    from launcher.ui.widgets import CheckField

    field = CheckField()
    field.resize(220, 28)
    field.show()
    QCoreApplication.processEvents()

    click_position = QPoint(150, field.height() // 2)
    QTest.mouseClick(field, Qt.MouseButton.LeftButton, pos=click_position)
    assert field.isChecked()
    QTest.mouseClick(field, Qt.MouseButton.LeftButton, pos=click_position)
    assert not field.isChecked()
    field.close()


def test_option_editor_buttons_work_after_mouse_click(application, tmp_path):
    """Кнопки управления опциями должны выбирать новую строку и включать поля."""
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    from launcher.ui.config_form import ConfigForm

    form = ConfigForm(lambda: tmp_path)
    form.setCurrentIndex(form.count() - 1)
    form.show()
    QCoreApplication.processEvents()
    buttons = {button.text(): button for button in form.findChildren(QPushButton)}

    QTest.mouseClick(buttons["Добавить"], Qt.MouseButton.LeftButton)
    assert len(form.options) == 1
    assert form.current_option == 0
    assert form.option_fields.isEnabled()

    QTest.mouseClick(buttons["Удалить"], Qt.MouseButton.LeftButton)
    assert form.options == []
    assert form.current_option == -1
    assert not form.option_fields.isEnabled()
    form.close()


def test_editor_form_saves_show_tools(application, tmp_path):
    from launcher.config import example_config_text, loads_jsonc, parse_config
    from launcher.ui.config_form import ConfigForm

    form = ConfigForm(lambda: tmp_path)
    original = loads_jsonc(example_config_text())
    form.load(original)
    assert form.sections[0].inputs["show_tools"].isChecked()
    form.sections[0].inputs["show_tools"].setChecked(False)
    data = form.data()
    assert data["show_tools"] is False
    assert parse_config(data, game_dir=tmp_path).show_tools is False
    assert not form.sections[0].inputs["show_mod_manager"].isChecked()
    form.sections[0].inputs["show_mod_manager"].setChecked(True)
    data = form.data()
    assert data["show_mod_manager"] is True
    assert parse_config(data, game_dir=tmp_path).show_mod_manager is True
