from typing import Any

import pytest

from src.domain.model.violation import RuleId
from src.domain.service.patch import (
    OpKind,
    PatchError,
    PatchOp,
    PatchTarget,
    ScopeTracker,
    apply_op,
    from_violation_path,
    parse_scopes,
)


def _op(
    path: str,
    op: OpKind = OpKind.ADD,
    value: object = "x",
    target: PatchTarget = PatchTarget.PAGE,
) -> PatchOp:
    return PatchOp(target=target, op=op, path=path, value=value)


def _page() -> dict[str, Any]:
    return {
        "title": "t",
        "sections": [
            {"role": "ranking", "blocks": ["a", "b"]},
            {"role": "event", "blocks": ["c", "d", "e"]},
        ],
    }


def _run(doc: Any, ops: list[PatchOp], scope: list[str]) -> list[bool]:
    """연산마다 범위 안인지 보고 적용한다."""
    pointers, errors = parse_scopes(scope)
    assert errors == []
    tracker = ScopeTracker({PatchTarget.PAGE: doc}, pointers)
    allowed = []
    for op in ops:
        ok = tracker.allows(op)
        allowed.append(ok)
        if ok:
            doc = apply_op(doc, op)
            tracker.record(op)
    return allowed


def test_add_replace_remove_on_lists_and_objects() -> None:
    doc = {"items": ["a", "b"], "title": "t"}

    doc = apply_op(doc, _op("/items/-", value="c"))
    doc = apply_op(doc, _op("/items/0", OpKind.REPLACE, "A"))
    doc = apply_op(doc, _op("/title", OpKind.REMOVE))

    assert doc == {"items": ["A", "b", "c"]}


def test_missing_path_raises() -> None:
    with pytest.raises(PatchError):
        apply_op({"items": []}, _op("/items/3", OpKind.REPLACE))


def test_whole_document_and_whole_section_list_are_too_wide() -> None:
    _, errors = parse_scopes(["page:/", "page:/sections", "brief:/"])

    assert [v.rule for v in errors] == [RuleId.PATCH_SCOPE_TOO_WIDE] * 3


def test_title_and_hero_are_narrow_enough() -> None:
    pointers, errors = parse_scopes(["page:/title", "page:/hero"])

    assert errors == [] and len(pointers) == 2


def test_op_outside_scope_is_rejected() -> None:
    ops = [_op("/sections/1/blocks/-"), _op("/sections/0/role", OpKind.REPLACE)]

    assert _run(_page(), ops, ["page:/sections/1/blocks/-"]) == [True, False]


def test_scope_follows_the_original_position_when_an_earlier_op_shifts_a_list() -> None:
    ops = [
        _op("/sections/0", OpKind.REMOVE),
        _op("/sections/0/role", OpKind.REPLACE, "changed"),
    ]

    assert _run(_page(), ops, ["page:/sections/0"]) == [True, False]


def test_inserted_value_can_be_edited_by_later_ops() -> None:
    ops = [
        _op("/sections/1/blocks/1", value="new"),
        _op("/sections/1/blocks/1", OpKind.REPLACE, "newer"),
        _op("/sections/1/blocks/2", OpKind.REPLACE, "d2"),
    ]

    assert _run(_page(), ops, ["page:/sections/1/blocks/1"]) == [True, True, True]


def test_path_named_by_a_violation_opens_the_scope() -> None:
    doc = {"sections": [{}, {}, {"blocks": [{"groups": [{"lines": ["l"]}]}]}]}
    opened = from_violation_path("$.sections[2].blocks[0].groups[0].lines")
    tracker = ScopeTracker({PatchTarget.PAGE: doc}, opened)

    assert tracker.allows(_op("/sections/2/blocks/0/groups/0/lines/-"))


def test_violation_path_is_mapped_back_to_the_original_position() -> None:
    doc = _page()
    pointers, _ = parse_scopes(["page:/sections/1/blocks/0"])
    tracker = ScopeTracker({PatchTarget.PAGE: doc}, pointers)
    op = _op("/sections/1/blocks/0", value="new")
    apply_op(doc, op)
    tracker.record(op)

    assert (
        tracker.violation_origin("$.sections[1].blocks[3]")
        == "page:/sections/1/blocks/2"
    )
    assert (
        tracker.violation_origin("$.sections[1].blocks[0]") == "$.sections[1].blocks[0]"
    )


def test_brief_violation_also_opens_its_evidence() -> None:
    opened = [str(p) for p in from_violation_path("$brief.prizes[1].name")]

    assert opened == [
        "brief:/prizes/1/name",
        "brief:/evidence/prizes[1].name",
        "brief:/inferred",
    ]


def test_title_violation_opens_the_title() -> None:
    assert [str(p) for p in from_violation_path("$.title")] == ["page:/title"]


def test_non_ascii_digit_index_is_a_patch_error() -> None:
    with pytest.raises(PatchError):
        apply_op({"items": ["a"]}, _op("/items/²", OpKind.REPLACE))


def test_paths_of_patch_input_errors_open_nothing() -> None:
    assert from_violation_path("$ops[0]") == []
    assert from_violation_path("$scope") == []
