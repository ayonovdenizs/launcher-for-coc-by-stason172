import pytest

from launcher.config import example_config_text, loads_jsonc
from launcher.editor_document import patch_document


def test_unchanged_document_byte_for_byte():
    text = example_config_text()
    assert patch_document(text, loads_jsonc(text)) == text


def test_patch_nested_leaf_preserves_comments():
    text = '// heading\n{ "game": {"executable": "a.exe" /* engine */}, "options": [] } // end\n'
    data = loads_jsonc(text)
    data["game"]["executable"] = "b.exe"
    result = patch_document(text, data)
    assert result == text.replace("a.exe", "b.exe")


@pytest.mark.parametrize("text", ['{"name":"a"}', '{"name":"a", // tail\n}', "{}"])
def test_add_fields_with_and_without_trailing_comma(text):
    data = loads_jsonc(text)
    data["game"] = {"executable": "game.exe"}
    result = patch_document(text, data)
    assert loads_jsonc(result) == data
    if "// tail" in text:
        assert "// tail" in result


def test_structural_list_change_keeps_all_comments():
    text = '{"options": [/* first */ {"title":"A"}, // second\n{"title":"B"}]} '
    data = loads_jsonc(text)
    data["options"].pop(0)
    result = patch_document(text, data)
    assert loads_jsonc(result) == data
    assert "/* first */" in result and "// second" in result


def test_unknown_fields_and_comment_like_strings():
    text = '{"custom": "https://example/*not-comment*/", /*real*/ "name":"a"}'
    data = loads_jsonc(text)
    data["name"] = "new"
    result = patch_document(text, data)
    assert "https://example/*not-comment*/" in result
    assert "/*real*/" in result


def test_comment_adjacent_to_number():
    text = '{"window":{"width":470/* keep */},"options":[]}'
    data = loads_jsonc(text)
    data["window"]["width"] = 600
    assert patch_document(text, data) == text.replace("470", "600")


def test_roundtrip_all_form_sections():
    text = example_config_text()
    data = loads_jsonc(text)
    data["hero"]["title"] = "Новый мод"
    data["window"] = {"width": 650, "hero_height": 140}
    data["language"] = "en"
    data["options"].append({"title": "Сайт", "action": "url", "url": "https://github.com"})
    result = patch_document(text, data)
    assert loads_jsonc(result) == data
    from launcher.editor_document import TOKEN

    for token in TOKEN.finditer(text):
        if token.group().startswith(("//", "/*")):
            assert token.group() in result


def test_new_document_is_mod_neutral_and_valid():
    from launcher.config import parse_config
    from launcher.editor_document import new_document

    data = loads_jsonc(new_document())
    config = parse_config(data)
    assert config.game.executable == "game.exe"
    assert len(config.options) == 1
    assert not config.update.repo
