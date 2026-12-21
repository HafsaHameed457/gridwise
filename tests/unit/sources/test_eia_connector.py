import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from gridwise.sources.connectors.eia import (
    EiaParseError,
    parse_eia_v2_response,
    payload_checksum,
)

FIXTURE = Path(__file__).parents[2] / "fixtures" / "eia" / "electricity_rto_monthly.json"


@pytest.fixture
def payload() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return loaded


def test_parses_fixture(payload: dict[str, Any]) -> None:
    release = parse_eia_v2_response(payload)

    assert release.frequency == "monthly"
    assert release.date_format == "YYYY-MM"
    assert len(release.observations) == 4

    first = release.observations[0]
    assert first.period == "2024-01"
    assert first.value == Decimal("1234.5")
    assert first.units == "megawatthours"
    assert first.metadata["fueltype"] == "NG"
    assert "value" not in first.metadata


def test_missing_value_is_none(payload: dict[str, Any]) -> None:
    release = parse_eia_v2_response(payload)

    assert release.observations[2].value is None


def test_checksum_is_stable_and_payload_specific(payload: dict[str, Any]) -> None:
    original = payload_checksum(payload)
    assert original == payload_checksum(payload)

    payload["response"]["data"].pop()
    assert payload_checksum(payload) != original


def test_invalid_payload_raises() -> None:
    with pytest.raises(EiaParseError):
        parse_eia_v2_response({})
    with pytest.raises(EiaParseError):
        parse_eia_v2_response({"response": {"data": [{"value": "1"}]}})
    with pytest.raises(EiaParseError):
        parse_eia_v2_response({"response": {"data": [{"period": "2024-01", "value": "abc"}]}})


def test_fetch_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    from gridwise.config import Settings
    from gridwise.sources.connectors import eia

    monkeypatch.setattr(eia, "get_settings", lambda: Settings(eia_api_key=None))

    with pytest.raises(eia.EiaApiError, match="not set"):
        eia.fetch_eia_v2("electricity/rto/fuel-type-data/data/")
