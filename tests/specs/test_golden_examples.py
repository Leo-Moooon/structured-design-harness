import json
from pathlib import Path

from src.domain.service.validator import validate_page
from tests.builders import brief, context, page, spec

REPO = Path(__file__).resolve().parents[2]


def test_golden_example_passes_every_layer() -> None:
    assert validate_page(page(), brief(), context()) == []


def test_golden_example_is_approved_against_the_current_spec_version() -> None:
    meta = json.loads(
        (REPO / "specs/golden/ranking_with_participation/meta.json").read_text(
            encoding="utf-8"
        )
    )

    assert meta["spec_version"] == spec().version
