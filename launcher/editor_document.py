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


def patch_document(text: str, data: dict) -> str:
    old = loads_jsonc(text)
    root = tree(text)

    def render(node, before, after):
        if before == after:
            return text[node.start : node.end]
        replacements = []
        if isinstance(before, dict) and isinstance(after, dict) and before.keys() <= after.keys():
            for key in before:
                child = node.children[key]
                replacements.append(
                    (child.start, child.end, render(child, before[key], after[key]))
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
