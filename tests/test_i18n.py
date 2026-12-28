import pytest

from launcher.i18n import TEXTS, set_language, tr


@pytest.fixture(autouse=True)
def restore_language():
    yield
    set_language("ru")


def test_catalog_english_and_russian():
    assert tr("Дублировать", "en") == "Duplicate"
    assert tr("Дублировать", "ru") == "Дублировать"
    assert tr("Инструменты / Tools", "ru") == "Инструменты"
    assert tr("Предпросмотр / Preview", "en") == "Preview"
    assert tr("Предпросмотр лаунчера", "en") == "Launcher preview"
    assert tr("Менеджер аддонов · BETA / Add-on manager · BETA", "en") == "Add-on manager · BETA"
    assert (
        tr("Бета-кнопка «Менеджер аддонов» в лаунчере", "en")
        == "Show beta add-on manager button in the launcher"
    )
    assert tr("Включить / Enable", "en") == "Enable"
    assert tr("C:/Моя игра/game.exe", "en") == "C:/Моя игра/game.exe"
    assert all(TEXTS.values())


def test_translated_error_keeps_user_values():
    text = 'Поле "window.width" должно быть целым числом, а не строка.'
    assert tr(text, "en") == 'Field "window.width" must be an integer, not string.'
    assert (
        tr('У кнопки «Моя игра» не задано, что запускать: поле "target".', "en")
        == 'Button "Моя игра" has no executable "target".'
    )


def test_config_error_summary_in_english(tmp_path):
    from launcher.config import ConfigError, read_config

    set_language("en")
    with pytest.raises(ConfigError) as caught:
        read_config(tmp_path / "missing.launcher")
    summary = caught.value.summary()
    assert "Configuration file not found" in summary
    assert "Hint:" in summary
    assert "--create-config" in summary


def test_object_error_translation():
    assert (
        tr('Поле "game" должно быть объектом {...}, а не строка.', "en")
        == 'Field "game" must be an object, not string.'
    )
