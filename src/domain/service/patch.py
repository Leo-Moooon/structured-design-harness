"""범위 지정 패치. 연산은 JSON Pointer 경로에 add, replace, remove를 한다.

범위는 연산 단위로 좁게만 받는다. 범위 밖 연산은 직전 시도의 위반이 가리킨 경로일 때만 받는다.
범위와 위반 경로는 패치 전 문서의 좌표다. 앞 연산이 목록 위치를 밀어도, 뒤 연산은 원래 좌표로 되돌려 검사한다.
"""

import copy
import enum
import re
from typing import Any

from msgspec import Struct

from src.domain.model.base import DomainModel
from src.domain.model.violation import Layer, RuleId, Violation


class PatchTarget(enum.StrEnum):
    BRIEF = enum.auto()
    PAGE = enum.auto()


class OpKind(enum.StrEnum):
    ADD = enum.auto()
    REPLACE = enum.auto()
    REMOVE = enum.auto()


class PatchOp(DomainModel, frozen=True):
    target: PatchTarget
    op: OpKind
    path: str
    value: Any = None


class PatchError(Exception):
    pass


class Pointer(Struct, frozen=True):
    target: PatchTarget
    tokens: tuple[str, ...]

    def covers(self, other: "Pointer") -> bool:
        return (
            self.target == other.target
            and other.tokens[: len(self.tokens)] == self.tokens
        )

    def __str__(self) -> str:
        return f"{self.target}:/" + "/".join(self.tokens)


_JSONPATH_TOKEN = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]")


def parse_pointer(path: str) -> tuple[str, ...]:
    if path == "":
        return ()
    if not path.startswith("/"):
        raise PatchError(f"경로는 '/'로 시작해야 합니다: {path}")
    return tuple(t.replace("~1", "/").replace("~0", "~") for t in path[1:].split("/"))


def parse_scope(entry: str) -> Pointer:
    target, sep, path = entry.partition(":")
    if not sep or target not in PatchTarget.__members__.values():
        raise PatchError(
            f"범위는 'page:/경로'나 'brief:/경로' 형식이어야 합니다: {entry}"
        )
    return Pointer(PatchTarget(target), parse_pointer(path))


def from_violation_path(path: str) -> list[Pointer]:
    """위반 경로(`$.sections[1].blocks`, `$brief.prizes[0].name`)를 고쳐도 되는 경로로 바꾼다."""
    if path.startswith("$brief"):
        target, rest = PatchTarget.BRIEF, path[len("$brief") :]
    elif path.startswith("$"):
        target, rest = PatchTarget.PAGE, path[1:]
    else:
        return []
    if rest and rest[0] not in ".[":
        return []
    tokens = jsonpath_tokens(rest)
    if too_wide(Pointer(target, tokens)):
        return []
    pointers = [Pointer(target, tokens)]
    if target == PatchTarget.BRIEF:
        field = rest.lstrip(".")
        pointers += [
            Pointer(target, ("evidence", field)),
            Pointer(target, ("inferred",)),
        ]
    return pointers


def jsonpath_tokens(rest: str) -> tuple[str, ...]:
    """`.sections[1].blocks`를 ("sections", "1", "blocks")로 나눈다."""
    return tuple(name or index for name, index in _JSONPATH_TOKEN.findall(rest))


def too_wide(pointer: Pointer) -> bool:
    """문서 전체와 페이지의 섹션 목록 전체는 범위로 받지 않는다."""
    tokens = pointer.tokens
    return tokens in ((), ("",)) or (
        pointer.target == PatchTarget.PAGE
        and tokens in (("sections",), ("sections", ""))
    )


def parse_scopes(scope: list[str]) -> tuple[list[Pointer], list[Violation]]:
    violations: list[Violation] = []
    pointers: list[Pointer] = []
    for entry in scope:
        try:
            pointer = parse_scope(entry)
        except PatchError as exc:
            violations.append(_violation(RuleId.PATCH_INVALID, "$scope", str(exc)))
            continue
        if too_wide(pointer):
            violations.append(
                Violation(
                    rule=RuleId.PATCH_SCOPE_TOO_WIDE,
                    layer=Layer.SCHEMA,
                    path="$scope",
                    message=f"범위 '{entry}'가 너무 넓습니다.",
                    hint="범위는 바꿀 블록, 목록 끝, 섹션 하나, 칸 하나처럼 연산 단위로 좁게 잡으세요.",
                )
            )
            continue
        pointers.append(pointer)
    return pointers, violations


class _Node:
    """패치 전 문서의 모양을 따라가며, 지금 위치의 노드가 원래 어디였는지 기억한다. path가 None이면 패치가 만든 노드다."""

    __slots__ = ("children", "orig_len", "path")

    def __init__(self, path: tuple[str, ...] | None, doc: Any = None) -> None:
        self.path = path
        self.orig_len = 0
        self.children: Any = None
        if path is None:
            return
        if isinstance(doc, dict):
            self.children = {k: _Node((*path, k), v) for k, v in doc.items()}
        elif isinstance(doc, list):
            self.orig_len = len(doc)
            self.children = [_Node((*path, str(i)), v) for i, v in enumerate(doc)]


NEW = ("<new>",)


class ScopeTracker:
    """연산 경로를 패치 전 문서의 좌표로 되돌려 범위 안인지 본다."""

    def __init__(self, docs: dict[PatchTarget, Any], allowed: list[Pointer]) -> None:
        self._roots = {target: _Node((), doc) for target, doc in docs.items()}
        self._allowed = [self._resolve_end(p, docs.get(p.target)) for p in allowed]

    @staticmethod
    def _resolve_end(pointer: Pointer, doc: Any) -> Pointer:
        tokens: list[str] = []
        node = doc
        for token in pointer.tokens:
            if token == "-" and isinstance(node, list):
                token = str(len(node))
            tokens.append(token)
            if isinstance(node, list) and _is_index(token) and int(token) < len(node):
                node = node[int(token)]
            elif isinstance(node, dict):
                node = node.get(token)
            else:
                node = None
        return Pointer(pointer.target, tuple(tokens))

    def origin(
        self, target: PatchTarget, tokens: tuple[str, ...], adding: bool
    ) -> tuple[str, ...]:
        """지금 문서의 경로가 패치 전 어디였는지. 패치가 만든 노드 안이면 NEW."""
        node = self._roots[target]
        for depth, token in enumerate(tokens):
            path = node.path
            if path is None:
                return NEW
            last = depth == len(tokens) - 1
            if isinstance(node.children, list):
                if last and adding:
                    return (*path, self._insert_origin(node, token))
                if not _is_index(token) or int(token) >= len(node.children):
                    return (*path, *tokens[depth:])
                node = node.children[int(token)]
            elif isinstance(node.children, dict):
                if token not in node.children:
                    return (*path, *tokens[depth:])
                node = node.children[token]
            else:
                return (*path, *tokens[depth:])
        return NEW if node.path is None else node.path

    @staticmethod
    def _insert_origin(node: _Node, token: str) -> str:
        """끼워 넣는 자리를 패치 전 좌표로: 바로 앞의 원래 항목 다음 자리, 끝에 붙이면 원래 길이."""
        if token == "-" or not _is_index(token) or int(token) >= len(node.children):
            return str(node.orig_len)
        for child in reversed(node.children[: int(token)]):
            if child.path is not None:
                return str(int(child.path[-1]) + 1)
        return "0"

    def allows(self, op: PatchOp) -> bool:
        tokens = parse_pointer(op.path)
        origin = self.origin(op.target, tokens, op.op == OpKind.ADD)
        if origin == NEW:
            return True
        here = Pointer(op.target, origin)
        return any(p.covers(here) for p in self._allowed)

    def record(self, op: PatchOp) -> None:
        """적용에 성공한 연산을 반영한다. 새로 들어온 값은 NEW 노드가 된다."""
        tokens = parse_pointer(op.path)
        node = self._roots[op.target]
        for token in tokens[:-1]:
            if node.path is None:
                return
            node = (
                node.children[int(token)]
                if isinstance(node.children, list)
                else node.children[token]
            )
        if node.path is None:
            return
        last = tokens[-1]
        if isinstance(node.children, list):
            if op.op == OpKind.ADD:
                index = len(node.children) if last == "-" else int(last)
                node.children.insert(index, _Node(None))
            elif op.op == OpKind.REPLACE:
                node.children[int(last)] = _Node(None)
            else:
                node.children.pop(int(last))
        elif op.op == OpKind.REMOVE:
            node.children.pop(last, None)
        else:
            node.children[last] = _Node(None)

    def violation_origin(self, path: str) -> str:
        """위반 경로를 패치 전 좌표로 바꾼다. 패치가 만든 노드의 위반이면 그대로 둔다."""
        if path.startswith("$brief"):
            target, rest = PatchTarget.BRIEF, path[len("$brief") :]
        elif path.startswith("$"):
            target, rest = PatchTarget.PAGE, path[1:]
        else:
            return path
        if target not in self._roots:
            return path
        origin = self.origin(target, jsonpath_tokens(rest), adding=False)
        return path if origin == NEW else f"{target}:/" + "/".join(origin)


def out_of_scope(idx: int, op: PatchOp) -> Violation:
    return Violation(
        rule=RuleId.PATCH_OUT_OF_SCOPE,
        layer=Layer.SCHEMA,
        path=f"$ops[{idx}]",
        message=f"연산 경로 '{op.target}:{op.path}'가 선언한 범위 밖입니다. 범위는 패치 전 문서의 위치로 봅니다.",
        hint="요청한 부분만 범위로 잡으세요. 규칙 때문에 함께 바꿔야 하는 곳은 위반이 알려 준 뒤에만 고칠 수 있습니다. "
        "앞 연산이 목록 위치를 밀었다면, 밀리기 전 위치가 범위 안이어야 합니다.",
    )


def apply_op(doc: Any, op: PatchOp) -> Any:
    tokens = parse_pointer(op.path)
    if not tokens:
        raise PatchError("문서 전체를 바꾸는 연산은 받지 않습니다.")
    result = copy.deepcopy(doc)
    parent = result
    for token in tokens[:-1]:
        parent = _child(parent, token)
    last = tokens[-1]
    if isinstance(parent, list):
        _apply_to_list(parent, last, op)
    elif isinstance(parent, dict):
        _apply_to_dict(parent, last, op)
    else:
        raise PatchError(f"'{op.path}'의 부모가 목록이나 객체가 아닙니다.")
    return result


def _child(node: Any, token: str) -> Any:
    if isinstance(node, list):
        index = _index(token, len(node) - 1)
        return node[index]
    if isinstance(node, dict) and token in node:
        return node[token]
    raise PatchError(f"경로에 '{token}'가 없습니다.")


def _apply_to_list(parent: list[Any], token: str, op: PatchOp) -> None:
    if op.op == OpKind.ADD:
        if token == "-":
            parent.append(op.value)
        else:
            parent.insert(_index(token, len(parent)), op.value)
    elif op.op == OpKind.REPLACE:
        parent[_index(token, len(parent) - 1)] = op.value
    else:
        parent.pop(_index(token, len(parent) - 1))


def _apply_to_dict(parent: dict[str, Any], token: str, op: PatchOp) -> None:
    if op.op == OpKind.ADD:
        parent[token] = op.value
    elif token not in parent:
        raise PatchError(f"'{token}' 칸이 없어 {op.op}할 수 없습니다.")
    elif op.op == OpKind.REPLACE:
        parent[token] = op.value
    else:
        del parent[token]


def _is_index(token: str) -> bool:
    return re.fullmatch(r"[0-9]+", token) is not None


def _index(token: str, upper: int) -> int:
    if not _is_index(token) or int(token) > upper:
        raise PatchError(f"목록 위치 '{token}'가 범위를 벗어났습니다.")
    return int(token)


def _violation(rule: RuleId, path: str, message: str) -> Violation:
    return Violation(
        rule=rule,
        layer=Layer.SCHEMA,
        path=path,
        message=message,
        hint="연산 형식을 확인하세요: target(brief|page), op(add|replace|remove), path(JSON Pointer).",
    )
