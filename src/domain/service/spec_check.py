"""유형별 스펙 검사: 섹션 순서, 필수 섹션, 섹션마다 쓸 수 있는 블록."""

from src.domain.model.brief import Brief
from src.domain.model.page import EventPage
from src.domain.model.spec import EventSpec, Requirement
from src.domain.model.violation import Layer, RuleId, Violation


def block_tag(block: object) -> str:
    return str(type(block).__struct_config__.tag)  # type: ignore[attr-defined]


def check_spec(page: EventPage, brief: Brief, spec: EventSpec) -> list[Violation]:
    if page.event_type != spec.event_type:
        return [
            _violation(
                RuleId.SPEC_UNKNOWN_TYPE,
                "$.event_type",
                f"이 스펙은 {spec.event_type} 유형입니다. 페이지 유형은 {page.event_type}입니다.",
                "브리프의 event_type과 같은 유형으로 맞추세요.",
            )
        ]
    order = [rule.role for rule in spec.sections]
    rules = {rule.role: rule for rule in spec.sections}
    violations: list[Violation] = []

    last = -1
    for s_idx, section in enumerate(page.sections):
        pos = order.index(section.role)
        if pos <= last:
            violations.append(
                _violation(
                    RuleId.SPEC_SECTION_ORDER,
                    f"$.sections[{s_idx}].role",
                    f"'{section.role}' 섹션의 순서가 맞지 않거나 같은 역할이 두 번 나옵니다.",
                    f"섹션은 {' → '.join(order)} 순서로 한 번씩만 두세요.",
                )
            )
        last = max(last, pos)
        allowed = rules[section.role].blocks
        for b_idx, block in enumerate(section.blocks):
            tag = block_tag(block)
            if tag not in allowed:
                violations.append(
                    _violation(
                        RuleId.SPEC_BLOCK_NOT_ALLOWED,
                        f"$.sections[{s_idx}].blocks[{b_idx}]",
                        f"'{section.role}' 섹션에는 {tag} 블록을 쓸 수 없습니다.",
                        f"이 섹션에서 쓸 수 있는 블록: {', '.join(allowed)}",
                    )
                )

    present = {section.role for section in page.sections}
    for rule in spec.sections:
        needed = rule.requirement == Requirement.ALWAYS or (
            rule.requirement == Requirement.IF_PRIZES and bool(brief.prizes)
        )
        if needed and rule.role not in present:
            violations.append(
                _violation(
                    RuleId.SPEC_SECTION_REQUIRED,
                    "$.sections",
                    f"'{rule.role}' 섹션이 필요합니다.",
                    f"'{rule.role}' 역할의 섹션을 스펙 순서에 맞게 추가하세요.",
                )
            )
    for s_idx, section in enumerate(page.sections):
        if (
            rules[section.role].requirement == Requirement.IF_PRIZES
            and not brief.prizes
        ):
            violations.append(
                _violation(
                    RuleId.SPEC_SECTION_NOT_ALLOWED,
                    f"$.sections[{s_idx}]",
                    f"브리프에 경품이 없는데 '{section.role}' 섹션이 있습니다.",
                    "경품이 있다면 브리프의 prizes에 근거와 함께 먼저 넣으세요. 없으면 이 섹션을 지우세요.",
                )
            )
    return violations


def _violation(rule: RuleId, path: str, message: str, hint: str) -> Violation:
    return Violation(rule=rule, layer=Layer.SPEC, path=path, message=message, hint=hint)
