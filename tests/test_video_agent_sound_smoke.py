from __future__ import annotations

import pytest

from scripts.video_agent_sound_smoke import _parse_audio_levels


def test_parse_audio_levels_reports_mean_and_peak() -> None:
    result = _parse_audio_levels(
        "mean_volume: -18.4 dB\nmax_volume: -1.2 dB\n"
    )

    assert result == {"mean": -18.4, "peak": -1.2}


def test_parse_audio_levels_rejects_silence() -> None:
    with pytest.raises(ValueError, match="no measurable audio signal"):
        _parse_audio_levels(
            "mean_volume: -inf dB\nmax_volume: -inf dB\n"
        )


def test_parse_audio_levels_rejects_clipping() -> None:
    with pytest.raises(ValueError, match="clips at 0.00 dBFS"):
        _parse_audio_levels(
            "mean_volume: -9.0 dB\nmax_volume: 0.0 dB\n"
        )


def test_parse_audio_levels_rejects_incomplete_ffmpeg_output() -> None:
    with pytest.raises(ValueError, match="did not report finite"):
        _parse_audio_levels("mean_volume: -18.4 dB\n")
