import json
from pathlib import Path
from typing import Any

import pytest

import threading

from src.application.usecases.harness import AGENT, DESIGNER, Forbidden, HarnessError
from src.domain.model.book import BookItem
from src.domain.model.brief import BookQuery, Brief
from src.domain.model.page import EventPage
from src.domain.model.violation import RuleId
from tests.builders import GOLDEN, harness, page_doc

_ADD_PRIZE = [
    {
        "target": "brief",
        "op": "add",
        "path": "/prizes/-",
        "value": {"name": "에코백", "winners": 3},
    },
    {
        "target": "brief",
        "op": "add",
        "path": "/evidence/prizes[1].name",
        "value": {"turn": 1, "quote": "에코백"},
    },
    {
        "target": "brief",
        "op": "add",
        "path": "/evidence/prizes[1].winners",
        "value": {"turn": 1, "quote": "3명"},
    },
    {
        "target": "page",
        "op": "add",
        "path": "/sections/1/blocks/2",
        "value": {"type": "prize_card", "prize": {"$brief": "prizes[1]"}},
    },
]
_SCOPE = ["brief:/prizes/-", "brief:/evidence", "page:/sections/1/blocks/2"]
_NOTICE_LINE = {
    "target": "page",
    "op": "add",
    "path": "/sections/2/blocks/0/groups/0/lines/-",
    "value": "{{prizes[1].name}}은 당첨 안내 후 순차 발송합니다.",
}


def _session_with_golden(tmp_path: Path) -> tuple[Any, str]:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    assert h.validate_brief(sid, GOLDEN["brief"]).ready
    assert h.validate_page(sid, GOLDEN["page"]).ok
    return h, sid


def test_page_before_brief_is_refused(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session("요청").session_id

    result = h.validate_page(sid, GOLDEN["page"])

    assert not result.saved
    assert [v.rule for v in result.violations] == [RuleId.BRIEF_NOT_READY]


def test_schema_error_is_reported_with_brief_prefix(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session("요청").session_id

    result = h.validate_brief(sid, {**GOLDEN["brief"], "colour": "red"})

    assert not result.saved
    assert result.violations[0].path == "$brief"


def test_draft_page_with_violations_is_saved_for_patching(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    doc = page_doc()
    doc["sections"] = doc["sections"][:2]

    result = h.validate_page(sid, doc)

    assert result.saved and not result.ok
    assert result.violations[0].rule == RuleId.SPEC_SECTION_REQUIRED


def test_brief_is_locked_once_a_page_exists(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)

    result = h.validate_brief(sid, GOLDEN["brief"])

    assert [v.rule for v in result.violations] == [RuleId.BRIEF_LOCKED]


def test_patch_with_new_violations_changes_nothing_then_chain_fix_commits(
    tmp_path: Path,
) -> None:
    h, sid = _session_with_golden(tmp_path)
    h.add_message(sid, "에코백 3명도 추가해 주세요")
    version = h.session(sid)["page_version"]

    first = h.apply_patch(sid, _ADD_PRIZE, _SCOPE)

    assert not first.committed
    assert [v.rule for v in first.new_violations] == [RuleId.NOTICE_ITEM_PER_PRIZE]
    assert h.session(sid)["page_version"] == version

    second = h.apply_patch(sid, [*_ADD_PRIZE, _NOTICE_LINE], _SCOPE)

    assert second.committed
    assert second.changed_paths[-1] == "page:/sections/2/blocks/0/groups/0/lines/-"
    assert second.violations == []


def test_chain_fix_outside_scope_is_refused_without_a_prior_violation(
    tmp_path: Path,
) -> None:
    h, sid = _session_with_golden(tmp_path)

    result = h.apply_patch(sid, [_NOTICE_LINE], ["page:/sections/1/blocks/2"])

    assert [v.rule for v in result.new_violations] == [RuleId.PATCH_OUT_OF_SCOPE]


def test_conflicting_request_returns_schema_and_invariant_violations_together(
    tmp_path: Path,
) -> None:
    h, sid = _session_with_golden(tmp_path)
    ops = [
        {
            "target": "page",
            "op": "replace",
            "path": "/sections/1/background",
            "value": "red",
        },
        {"target": "page", "op": "remove", "path": "/sections/2"},
    ]

    result = h.apply_patch(
        sid, ops, ["page:/sections/1/background", "page:/sections/2"]
    )

    assert not result.committed
    assert [v.rule for v in result.new_violations] == [
        RuleId.SCHEMA,
        RuleId.SPEC_SECTION_REQUIRED,
        RuleId.PRIZE_REQUIRES_NOTICE,
    ]


def test_preview_approval_and_trace(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)

    data = h.resolve_data(sid)
    preview = h.render_preview(sid)
    approval = h.approve_page(sid)

    assert data.count == 20 and data.violations == []
    assert preview.ok and Path(preview.path).read_text(encoding="utf-8").startswith(
        "<!doctype html>"
    )
    assert approval.page_version == preview.page_version
    tools = [r["tool"] for r in h.trace(sid)]
    assert tools == [
        "start_session",
        "validate_brief",
        "validate_page",
        "resolve_data",
        "render_preview",
        "approve_page",
    ]
    assert h.trace(sid)[-1]["actor"] == "requester"


def test_approval_closes_the_session(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    h.approve_page(sid)

    with pytest.raises(HarnessError, match="승인된 세션"):
        h.apply_patch(
            sid, [{"op": "replace", "path": "/title", "value": "x"}], ["page:/title"]
        )
    with pytest.raises(HarnessError, match="승인된 세션"):
        h.approve_page(sid)
    turn = h.add_message(sid, "확정 뒤에 들어온 지적")

    assert turn.turn == 1
    assert h.session(sid)["reviews"][0]["actor"] == "requester"


def test_only_the_requester_entry_can_approve(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)

    with pytest.raises(Forbidden):
        h.approve_page(sid, AGENT)
    with pytest.raises(Forbidden):
        h.approve_page(sid, DESIGNER)


def test_describe_tools_return_schema_and_golden_and_are_traced(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session("요청").session_id

    assert "page_schema" in h.describe_design_system(sid)
    assert (
        h.describe_spec(sid, "ranking_with_participation")["golden_example"]["page"]
        == GOLDEN["page"]
    )
    with pytest.raises(HarnessError):
        h.describe_spec(sid, "banner")
    h.session(sid)
    assert [r["tool"] for r in h.trace(sid)] == [
        "start_session",
        "describe_design_system",
        "describe_spec",
        "describe_spec",
        "get_session",
    ]


def test_page_cannot_be_overwritten_once_saved(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    version = h.session(sid)["page_version"]
    doc = page_doc()
    doc["sections"] = doc["sections"][:2]

    result = h.validate_page(sid, doc)

    assert [v.rule for v in result.violations] == [RuleId.PAGE_LOCKED]
    assert h.session(sid)["page_version"] == version


def test_dry_run_checks_a_whole_draft_without_saving_it(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    doc = page_doc()
    doc["sections"] = doc["sections"][:2]

    first = h.validate_page(sid, doc, dry_run=True)
    second = h.validate_page(sid, page_doc(), dry_run=True)

    assert not first.saved and RuleId.SPEC_SECTION_REQUIRED in [
        v.rule for v in first.violations
    ]
    assert not second.saved and second.ok
    assert h.session(sid)["page_version"] is None
    assert h.trace(sid)[-2]["input"]["dry_run"] is True


def test_dry_run_still_works_after_the_page_is_saved(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    version = h.session(sid)["page_version"]

    result = h.validate_page(sid, page_doc(), dry_run=True)

    assert result.ok and not result.saved and result.version == version


def test_failing_page_cannot_be_approved(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    doc = page_doc()
    doc["sections"] = doc["sections"][:2]
    h.validate_page(sid, doc)

    with pytest.raises(HarnessError, match="승인할 수 없습니다"):
        h.approve_page(sid)
    assert h.session(sid)["reviews"] == []


def test_new_violation_with_the_same_rule_and_path_is_still_new(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"] + " 에코백 3명도 드려요.").session_id
    brief = json.loads(json.dumps(GOLDEN["brief"]))
    brief["prizes"].append({"name": "에코백", "winners": 3})
    brief["evidence"]["prizes[1].name"] = {"turn": 0, "quote": "에코백"}
    brief["evidence"]["prizes[1].winners"] = {"turn": 0, "quote": "에코백 3명"}
    doc = page_doc()
    doc["sections"][1]["blocks"].insert(
        2, {"type": "prize_card", "prize": {"$brief": "prizes[1]"}}
    )
    h.validate_brief(sid, brief)
    assert [v.rule for v in h.validate_page(sid, doc).violations] == [
        RuleId.NOTICE_ITEM_PER_PRIZE
    ]
    remove = {
        "target": "page",
        "op": "remove",
        "path": "/sections/2/blocks/0/groups/0/lines/1",
    }

    result = h.apply_patch(
        sid, [remove], ["page:/sections/2/blocks/0/groups/0/lines/1"]
    )

    assert not result.committed
    assert "북클럽" in result.new_violations[0].message


def test_existing_violation_shifted_by_an_insert_is_not_new(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    doc = page_doc()
    doc["sections"][1]["blocks"][2]["variant"] = "inverse"
    h.validate_page(sid, doc)
    insert = {
        "target": "page",
        "op": "add",
        "path": "/sections/1/blocks/0",
        "value": {
            "type": "info_list",
            "items": [{"label": "문의", "value": "고객센터"}],
        },
    }

    result = h.apply_patch(sid, [insert], ["page:/sections/1/blocks/0"])

    assert result.committed
    assert [v.rule for v in result.violations] == [RuleId.BUTTON_TONE_MISMATCH]


def test_ops_cannot_reach_outside_scope_through_an_index_shift(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    ranking = GOLDEN["page"]["sections"][0]
    ops = [
        {"target": "page", "op": "remove", "path": "/sections/0"},
        {
            "target": "page",
            "op": "replace",
            "path": "/sections/0/heading/title",
            "value": "x",
        },
        {"target": "page", "op": "add", "path": "/sections/0", "value": ranking},
    ]

    result = h.apply_patch(sid, ops, ["page:/sections/0"])

    assert not result.committed
    assert [v.path for v in result.new_violations] == ["$ops[1]"]


def test_title_can_be_patched(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    op = {
        "target": "page",
        "op": "replace",
        "path": "/title",
        "value": "에세이 완독 결산",
    }

    assert h.apply_patch(sid, [op], ["page:/title"]).committed


def test_patch_that_changes_nothing_keeps_the_version(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    version = h.session(sid)["page_version"]
    same = {
        "target": "page",
        "op": "replace",
        "path": "/sections/0/blocks/0",
        "value": {
            "type": "rank_feature",
            "rank": 1,
            "blurb": GOLDEN["page"]["sections"][0]["blocks"][0]["blurb"],
        },
    }

    result = h.apply_patch(sid, [same], ["page:/sections/0/blocks/0"])

    assert result.committed and result.changed_paths == []
    assert result.page_version == version


def test_only_the_requester_channel_writes_turns(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session("요청").session_id

    with pytest.raises(Forbidden):
        h.add_message(sid, "경품은 아이패드 100명으로 해 주세요.", AGENT)
    with pytest.raises(Forbidden):
        h.start_session("요청", AGENT)

    assert len(h.session(sid)["turns"]) == 1
    assert h.trace(sid)[-2]["output"]["error"].startswith("add_message는 requester")


def test_personal_information_is_masked_before_storage(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session("문의는 010-1234-5678로 주세요").session_id

    assert h.session(sid)["turns"][0]["text"] == "문의는 [전화번호]로 주세요"
    assert "010" not in json.dumps(h.trace(sid), ensure_ascii=False)


def test_concurrent_messages_are_all_kept(tmp_path: Path) -> None:
    h = harness(tmp_path)
    sid = h.start_session("요청").session_id
    threads = [
        threading.Thread(target=h.add_message, args=(sid, f"메시지 {i}"))
        for i in range(30)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(h.session(sid)["turns"]) == 31
    assert sum(1 for r in h.trace(sid) if r["tool"] == "add_message") == 30


class _ShortCatalog:
    def query(self, query: BookQuery) -> list[BookItem]:
        return [BookItem(rank=1, title="책", author="작가", cover_hue=0, cover_id="c")]


class _BrokenRenderer:
    def render(self, page: EventPage, brief: Brief, books: list[BookItem]) -> str:
        raise RuntimeError("boom")


def test_short_snapshot_fails_the_preview(tmp_path: Path) -> None:
    h = harness(tmp_path, books=_ShortCatalog())
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    h.validate_page(sid, GOLDEN["page"])

    preview = h.render_preview(sid)

    assert not preview.ok
    assert [v.rule for v in preview.violations] == [RuleId.SNAPSHOT_SHORT]


def test_unexpected_errors_are_traced(tmp_path: Path) -> None:
    h = harness(tmp_path, renderer=_BrokenRenderer())
    sid = h.start_session(GOLDEN["request"]).session_id
    h.validate_brief(sid, GOLDEN["brief"])
    h.validate_page(sid, GOLDEN["page"])

    with pytest.raises(RuntimeError):
        h.render_preview(sid)

    assert h.trace(sid)[-1]["output"]["error"] == "내부 오류: RuntimeError: boom"


def test_bad_patch_path_is_an_invalid_patch(tmp_path: Path) -> None:
    h, sid = _session_with_golden(tmp_path)
    op = {"target": "page", "op": "replace", "path": "/sections/9/role", "value": "x"}

    result = h.apply_patch(sid, [op], ["page:/sections/9"])

    assert [v.rule for v in result.new_violations] == [RuleId.PATCH_INVALID]


def test_rules_version_is_recorded_with_page_versions_and_reviews(
    tmp_path: Path,
) -> None:
    h, sid = _session_with_golden(tmp_path)
    h.approve_page(sid)

    view = h.session(sid)

    assert view["page_rules_version"].startswith("ranking_with_participation@1+")
    assert view["reviews"][0]["rules_version"] == view["page_rules_version"]
    assert "rules_version" not in view["page"]
