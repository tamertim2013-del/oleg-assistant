from __future__ import annotations

import math
from dataclasses import dataclass

MIN_VIDEO_DURATION_SECONDS = 1
MAX_VIDEO_DURATION_SECONDS = 60 * 60
DEFAULT_RENDER_SEGMENT_SECONDS = 5 * 60


def validate_video_duration(seconds: float) -> float:
    """Validate the supported video duration: 1 second to 60 minutes."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        raise ValueError("video duration must be a finite number of seconds")
    value = float(seconds)
    if not math.isfinite(value) or value < MIN_VIDEO_DURATION_SECONDS or value > MAX_VIDEO_DURATION_SECONDS:
        raise ValueError(
            f"video duration must be between {MIN_VIDEO_DURATION_SECONDS} and "
            f"{MAX_VIDEO_DURATION_SECONDS} seconds"
        )
    return value


@dataclass(frozen=True, slots=True)
class RenderSegment:
    """A deterministic render chunk using half-open [start, end) time bounds."""

    index: int
    start_seconds: float
    end_seconds: float

    @property
    def duration_seconds(self) -> float:
        return self.end_seconds - self.start_seconds


def build_render_segments(
    duration_seconds: float,
    segment_seconds: int = DEFAULT_RENDER_SEGMENT_SECONDS,
) -> tuple[RenderSegment, ...]:
    """Split a validated video timeline into bounded chunks for resilient rendering."""
    duration = validate_video_duration(duration_seconds)
    if not isinstance(segment_seconds, int) or isinstance(segment_seconds, bool) or segment_seconds < 1:
        raise ValueError("segment_seconds must be a positive integer")
    segments: list[RenderSegment] = []
    cursor = 0.0
    while cursor < duration:
        end = min(duration, cursor + float(segment_seconds))
        segments.append(RenderSegment(len(segments) + 1, cursor, end))
        cursor = end
    return tuple(segments)
