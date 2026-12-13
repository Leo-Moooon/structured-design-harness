"""브리프 칸 경로(`prizes[0].name`)를 값으로 풀고, 자유 문구의 `{{경로}}` 자리를 찾는다."""

import re
from typing import Any

_TOKEN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]")
TEMPLATE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def split_path(path: str) -> list[str | int] | None:
    """`prizes[0].name`를 ["prizes", 0, "name"]으로 나눈다. 형식이 틀리면 None."""
    tokens: list[str | int] = []
    pos = 0
    while pos < len(path):
        if path[pos] == "." and tokens:
            pos += 1
        match = _TOKEN.match(path, pos)
        if match is None:
            return None
        name, index = match.groups()
        tokens.append(name if name is not None else int(index))
        pos = match.end()
    return tokens or None


def resolve(doc: Any, path: str) -> Any:
    """경로가 가리키는 값. 없거나 형식이 틀리면 None."""
    tokens = split_path(path)
    if tokens is None:
        return None
    current = doc
    for token in tokens:
        if isinstance(token, int):
            if not isinstance(current, list) or token >= len(current):
                return None
            current = current[token]
        else:
            if not isinstance(current, dict) or token not in current:
                return None
            current = current[token]
    return current


def template_paths(text: str) -> list[str]:
    return [m.group(1) for m in TEMPLATE.finditer(text)]


def strip_templates(text: str) -> str:
    return TEMPLATE.sub(" ", text)
