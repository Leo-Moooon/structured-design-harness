"""DSL로 주고받는 도메인 모델의 공통 설정. 모르는 필드는 버리지 않고 거부한다."""

from msgspec import Struct


class DomainModel(Struct, frozen=True, kw_only=True, forbid_unknown_fields=True):
    pass
