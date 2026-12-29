from __future__ import annotations

from dataclasses import dataclass
import math


def _finite_number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field} must be a finite number")
    return result


@dataclass(frozen=True, slots=True)
class MotionPoint:
    """One normalized 2D landmark in the reference frame."""
    name: str
    x: float
    y: float
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 64:
            raise ValueError("landmark name must be a non-empty string of at most 64 characters")
        x = _finite_number(self.x, "landmark x")
        y = _finite_number(self.y, "landmark y")
        confidence = _finite_number(self.confidence, "landmark confidence")
        if not 0.0 <= x <= 1.0 or not 0.0 <= y <= 1.0:
            raise ValueError("normalized landmark coordinates must be between 0 and 1")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("landmark confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class MotionFrame:
    """Timestamped pose landmarks; timestamps are relative to the source clip."""
    timestamp_seconds: float
    points: tuple[MotionPoint, ...]

    def __post_init__(self) -> None:
        timestamp = _finite_number(self.timestamp_seconds, "frame timestamp")
        if timestamp < 0:
            raise ValueError("frame timestamp must not be negative")
        if not isinstance(self.points, tuple) or not self.points:
            raise ValueError("motion frame must contain a non-empty tuple of landmarks")
        names = [point.name for point in self.points]
        if len(names) != len(set(names)):
            raise ValueError("motion frame landmark names must be unique")


@dataclass(frozen=True, slots=True)
class MotionReferenceProfile:
    """Provider-neutral motion data extracted from a user-supplied reference video.

    This model intentionally contains no video decoder or pose-estimation dependency.
    Extraction adapters must produce this validated representation before transfer.
    """
    source_fps: float
    duration_seconds: float
    frames: tuple[MotionFrame, ...]
    skeleton: str = "normalized-2d-v1"

    def __post_init__(self) -> None:
        fps = _finite_number(self.source_fps, "source FPS")
        duration = _finite_number(self.duration_seconds, "source duration")
        if not 1.0 <= fps <= 120.0:
            raise ValueError("source FPS must be between 1 and 120")
        if not 0.1 <= duration <= 3600.0:
            raise ValueError("source duration must be between 0.1 and 3600 seconds")
        if not isinstance(self.frames, tuple) or not self.frames or len(self.frames) > 250_000:
            raise ValueError("motion profile must contain between 1 and 250000 frames")
        if not isinstance(self.skeleton, str) or not self.skeleton.strip() or len(self.skeleton) > 80:
            raise ValueError("skeleton identifier must be a non-empty string of at most 80 characters")
        previous = -1.0
        for frame in self.frames:
            if frame.timestamp_seconds <= previous:
                raise ValueError("motion frame timestamps must be strictly increasing")
            if frame.timestamp_seconds > duration + 1e-6:
                raise ValueError("motion frame timestamp exceeds source duration")
            previous = frame.timestamp_seconds


@dataclass(frozen=True, slots=True)
class MotionTransferSettings:
    """User-controlled limits for applying reference motion to a target animation."""
    intensity: float = 1.0
    temporal_scale: float = 1.0
    smoothing_frames: int = 2
    minimum_confidence: float = 0.5
    allowed_keypoints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        intensity = _finite_number(self.intensity, "motion intensity")
        temporal_scale = _finite_number(self.temporal_scale, "temporal scale")
        confidence = _finite_number(self.minimum_confidence, "minimum confidence")
        if not 0.0 <= intensity <= 1.0:
            raise ValueError("motion intensity must be between 0 and 1")
        if not 0.25 <= temporal_scale <= 4.0:
            raise ValueError("temporal scale must be between 0.25 and 4")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("minimum confidence must be between 0 and 1")
        if isinstance(self.smoothing_frames, bool) or not isinstance(self.smoothing_frames, int) or not 0 <= self.smoothing_frames <= 30:
            raise ValueError("smoothing_frames must be an integer between 0 and 30")
        if not isinstance(self.allowed_keypoints, tuple) or any(
            not isinstance(name, str) or not name.strip() or len(name) > 64
            for name in self.allowed_keypoints
        ):
            raise ValueError("allowed_keypoints must be a tuple of non-empty landmark names")
        if len(self.allowed_keypoints) != len(set(self.allowed_keypoints)):
            raise ValueError("allowed_keypoints must not contain duplicates")


def sample_motion_profile(
    profile: MotionReferenceProfile,
    target_time_seconds: float,
    settings: MotionTransferSettings = MotionTransferSettings(),
) -> tuple[MotionPoint, ...]:
    """Linearly sample a reference pose at target time after temporal retiming.

    Low-confidence and disallowed landmarks are omitted. Sampling outside the
    reference interval clamps to the nearest endpoint; it never extrapolates.
    """
    target_time = _finite_number(target_time_seconds, "target time")
    if target_time < 0:
        raise ValueError("target time must not be negative")
    source_time = min(profile.duration_seconds, target_time / settings.temporal_scale)
    frames = profile.frames
    if source_time <= frames[0].timestamp_seconds:
        left = right = frames[0]
        blend = 0.0
    elif source_time >= frames[-1].timestamp_seconds:
        left = right = frames[-1]
        blend = 0.0
    else:
        right_index = next(i for i, frame in enumerate(frames) if frame.timestamp_seconds >= source_time)
        left, right = frames[right_index - 1], frames[right_index]
        span = right.timestamp_seconds - left.timestamp_seconds
        blend = (source_time - left.timestamp_seconds) / span

    left_points = {point.name: point for point in left.points}
    right_points = {point.name: point for point in right.points}
    names = left_points.keys() & right_points.keys()
    if settings.allowed_keypoints:
        allowed = set(settings.allowed_keypoints)
        names = names & allowed
    sampled: list[MotionPoint] = []
    for name in sorted(names):
        a, b = left_points[name], right_points[name]
        confidence = a.confidence + (b.confidence - a.confidence) * blend
        if confidence < settings.minimum_confidence:
            continue
        sampled.append(MotionPoint(
            name=name,
            x=a.x + (b.x - a.x) * blend,
            y=a.y + (b.y - a.y) * blend,
            confidence=confidence,
        ))
    return tuple(sampled)


def blend_motion_pose(
    target_pose: tuple[MotionPoint, ...],
    reference_pose: tuple[MotionPoint, ...],
    settings: MotionTransferSettings = MotionTransferSettings(),
) -> tuple[MotionPoint, ...]:
    """Blend normalized reference landmarks into a target pose conservatively.

    Only landmarks present in both poses are changed; missing target landmarks
    are never synthesized. Confidence is the lower of both source confidences.
    """
    if not isinstance(target_pose, tuple) or not isinstance(reference_pose, tuple):
        raise ValueError("target and reference poses must be tuples")
    target = {point.name: point for point in target_pose}
    reference = {point.name: point for point in reference_pose}
    allowed = set(settings.allowed_keypoints) if settings.allowed_keypoints else None
    output: list[MotionPoint] = []
    for name, point in target.items():
        motion = reference.get(name)
        if motion is None or (allowed is not None and name not in allowed):
            output.append(point)
            continue
        if min(point.confidence, motion.confidence) < settings.minimum_confidence:
            output.append(point)
            continue
        output.append(MotionPoint(
            name=name,
            x=point.x + (motion.x - point.x) * settings.intensity,
            y=point.y + (motion.y - point.y) * settings.intensity,
            confidence=min(point.confidence, motion.confidence),
        ))
    return tuple(output)
