from datetime import timedelta, timezone

from app.core.time_utils import format_local_datetime, parse_stored_datetime


def test_utc_timestamp_is_converted_to_requested_local_timezone():
    displayed = format_local_datetime(
        "2026-12-18T16:00:00+00:00",
        timezone(timedelta(hours=5)),
    )
    assert displayed == "18.12.2026 21:00"


def test_z_suffix_is_parsed_as_utc():
    parsed = parse_stored_datetime("2026-12-18T16:00:00Z")
    assert parsed.utcoffset() == timedelta(0)


def test_legacy_naive_timestamp_is_treated_as_utc():
    parsed = parse_stored_datetime("2026-12-18T16:00:00")
    assert parsed.utcoffset() == timedelta(0)
