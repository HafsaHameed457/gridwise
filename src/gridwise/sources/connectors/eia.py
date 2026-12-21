"""Parser for EIA API v2 JSON responses.

Only payload parsing lives here: fetching and persistence are separate steps so
the connector can be tested against recorded fixtures.
"""

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

EIA_V2_SCHEMA_VERSION = "eia-v2"


class EiaParseError(ValueError):
    """Raised when an EIA payload does not match the expected v2 shape."""


@dataclass(frozen=True)
class EiaObservation:
    period: str
    value: Decimal | None
    units: str | None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EiaRelease:
    frequency: str | None
    date_format: str | None
    observations: tuple[EiaObservation, ...]
    checksum: str


def payload_checksum(payload: dict[str, Any]) -> str:
    """Stable SHA-256 over the payload, used to detect unchanged source data."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _parse_value(raw: Any) -> Decimal | None:
    if raw is None or raw == "" or raw == "NA":
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation as exc:
        raise EiaParseError(f"Invalid EIA value: {raw!r}") from exc


def parse_eia_v2_response(payload: dict[str, Any]) -> EiaRelease:
    response = payload.get("response")
    if not isinstance(response, dict):
        raise EiaParseError("Missing 'response' object")
    data = response.get("data")
    if not isinstance(data, list):
        raise EiaParseError("Missing 'response.data' list")

    observations: list[EiaObservation] = []
    for index, record in enumerate(data):
        if not isinstance(record, dict):
            raise EiaParseError(f"Record {index} is not an object")
        period = record.get("period")
        if not isinstance(period, str) or not period:
            raise EiaParseError(f"Record {index} has no period")
        units = record.get("units")
        metadata = {
            key: value for key, value in record.items() if key not in {"period", "value", "units"}
        }
        observations.append(
            EiaObservation(
                period=period,
                value=_parse_value(record.get("value")),
                units=units if isinstance(units, str) else None,
                metadata=metadata,
            )
        )

    frequency = response.get("frequency")
    date_format = response.get("dateFormat")
    return EiaRelease(
        frequency=frequency if isinstance(frequency, str) else None,
        date_format=date_format if isinstance(date_format, str) else None,
        observations=tuple(observations),
        checksum=payload_checksum(payload),
    )
