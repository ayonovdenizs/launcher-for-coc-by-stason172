"""Minimal JSONC patcher: unchanged text is retained, comments are never discarded."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .config import loads_jsonc

TOKEN = re.compile(
    r'\s+|//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|[{}\[\],:]|true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?'
)


@dataclass
class Node:
    start: int
    end: int
    children: dict = field(default_factory=dict)


def tree(text):
    tokens = [
        (m.group(), m.start(), m.end())
        for m in TOKEN.finditer(text)
        if not m.group().isspace() and not m.group().startswith(("//", "/*"))
    ]
    index = 0

    def value():
        nonlocal index
        token, start, end = tokens[index]
        index += 1
        children = {}
        if token in ("{", "["):
            closing = "}" if token == "{" else "]"
            while tokens[index][0] != closing:
                if tokens[index][0] == ",":
                    index += 1
                    continue
                if token == "{":
                    key = json.loads(tokens[index][0])
                    index += 2  # key and colon
                else:
                    key = len(children)
                children[key] = value()
            end = tokens[index][2]
            index += 1
        return Node(start, end, children)

    return value()


def patch_document(text: str, data: dict, *, option_order: list[int | None] | None = None) -> str:
    old = loads_jsonc(text)
    root = tree(text)

    def render(node, before, after, path=()):
        if before == after:
            return text[node.start : node.end]
        replacements = []
        if isinstance(before, dict) and isinstance(after, dict) and before.keys() <= after.keys():
            for key in before:
                child = node.children[key]
                replacements.append(
                    (child.start, child.end, render(child, before[key], after[key], (*path, key)))
                )
            added = {key: value for key, value in after.items() if key not in before}
            if added:
                # Insert before the closing brace, respecting a pre-existing trailing comma.
                significant = [
                    m.group()
                    for m in TOKEN.finditer(text[node.start : node.end - 1])
                    if not m.group().isspace() and not m.group().startswith(("//", "/*"))
                ]
                comma = "" if significant[-1] in ("{", ",") else ","
                content = json.dumps(added, ensure_ascii=False, indent=2)[1:-1].strip()
                replacements.append((node.end - 1, node.end - 1, comma + "\n" + content + "\n"))
        elif (
            isinstance(before, list)
            and isinstance(after, list)
            and path == ("options",)
            and option_order is not None
        ):
            if len(option_order) != len(after):
                raise ValueError("Invalid option identity map")
            leading = {}
            trailing = dict.fromkeys(range(len(before)), "")

            def without_comma(gap):
                for token in TOKEN.finditer(gap):
                    if token.group() == ",":
                        return gap[: token.start()] + gap[token.end() :]
                return gap

            previous_end = node.start + 1
            for i in range(len(before)):
                child = node.children[i]
                gap = without_comma(text[previous_end : child.start])
                first_line, separator, rest = gap.partition("\n")
                if i and any(
                    m.group().startswith(("//", "/*")) for m in TOKEN.finditer(first_line)
                ):
                    # An inline comment on the preceding element travels with it.
                    trailing[i - 1] = first_line + separator
                    leading[i] = rest
                else:
                    leading[i] = gap
                previous_end = child.end
            closing = without_comma(text[previous_end : node.end - 1])
            pieces = ["["]
            used = set()
            for index, (old_index, item) in enumerate(zip(option_order, after, strict=True)):
                if old_index is None:
                    prefix, content, suffix = (
                        "\n    ",
                        json.dumps(item, ensure_ascii=False, indent=2),
                        "",
                    )
                else:
                    if old_index in used or old_index not in node.children:
                        raise ValueError("Invalid option identity")
                    used.add(old_index)
                    prefix = leading[old_index]
                    content = render(
                        node.children[old_index], before[old_index], item, (*path, index)
                    )
                    suffix = trailing[old_index]
                pieces.extend([prefix, content, "," if index + 1 < len(after) else "", suffix])
            # Keep comments belonging to deleted items in a separate orphan block.
            orphan = []
            for i in range(len(before)):
                if i not in used:
                    chunk = (
                        leading[i]
                        + text[node.children[i].start : node.children[i].end]
                        + trailing[i]
                    )
                    orphan.extend(
                        m.group()
                        for m in TOKEN.finditer(chunk)
                        if m.group().startswith(("//", "/*"))
                    )
            if orphan:
                pieces.append("\n" + "\n".join(orphan) + "\n")
            pieces.extend([closing, "\n]" if not closing.endswith("\n") else "]"])
            return "".join(pieces)
        elif isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                child = node.children[i]
                replacements.append((child.start, child.end, render(child, a, b)))
        else:
            # Structural deletion/reordering may invalidate positions. Keep comments
            # immediately before the rewritten value rather than silently losing them.
            comments = [
                m.group()
                for m in TOKEN.finditer(text[node.start : node.end])
                if m.group().startswith(("//", "/*"))
            ]
            return "".join(comment + "\n" for comment in comments) + json.dumps(
                after, ensure_ascii=False, indent=2
            )
        result = text[node.start : node.end]
        for start, end, replacement in sorted(replacements, reverse=True):
            result = result[: start - node.start] + replacement + result[end - node.start :]
        return result

    result = text[: root.start] + render(root, old, data) + text[root.end :]
    if loads_jsonc(result) != data:
        raise ValueError("Не удалось безопасно сохранить JSONC")
    return result


def new_document() -> str:
    """A mod-neutral starting point, rather than the bundled CoC configuration."""
    return """// Создано в Launcher Config Editor. Настройте поля во вкладках конструктора.
{
  "name": "Моя сборка",
  "hero": {"title": "МОЯ СБОРКА", "subtitle": ""},
  "game": {
    // Выберите исполняемый файл игры на вкладке «Игра и обновления».
    "executable": "game.exe"
  },
  "options": [
    // Дополнительные кнопки добавляются на вкладке «Кнопки».
    {"title": "ИГРАТЬ", "action": "run", "accent": true}
  ]
}
"""
