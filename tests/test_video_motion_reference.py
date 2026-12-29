from __future__ import annotations

import pytest

from app.agents.video.motion_reference import (
    MotionFrame,
    MotionPoint,
    MotionReferenceProfile,
    MotionTransferSettings,
    blend_motion_pose,
    sample_motion_profile,
)


def _profile() -> MotionReferenceProfile:
    return MotionReferenceProfile(
        source_fps=30,
        duration_seconds=2,
        frames=(
            MotionFrame(0.0, (
                MotionPoint("hip", 0.2, 0.3),
                MotionPoint("hand", 0.1, 0.2, 0.9),
            )),
            MotionFrame(1.0, (
                MotionPoint("hip", 0.6, 0.7),
                MotionPoint("hand", 0.9, 0.8, 0.9),
            )),
            MotionFrame(2.0, (
                MotionPoint("hip", 0.8, 0.9),
                MotionPoint("hand", 0.7, 0.6, 0.9),
            )),
        ),
    )


def test_sample_motion_profile_interpolates_landmarks() -> None:
    pose = sample_motion_profile(_profile(), 0.5)
    assert [(point.name, point.x, point.y) for point in pose] == [
        ("hand", pytest.approx(0.5), pytest.approx(0.5)),
        ("hip", pytest.approx(0.4), pytest.approx(0.5)),
    ]


def test_temporal_scale_changes_reference_sampling_rate() -> None:
    pose = sample_motion_profile(
        _profile(), 1.0, MotionTransferSettings(temporal_scale=2.0)
    )
    hip = next(point for point in pose if point.name == "hip")
    assert hip.x == pytest.approx(0.4)


def test_sampling_clamps_to_reference_endpoints() -> None:
    pose = sample_motion_profile(_profile(), 20.0)
    hip = next(point for point in pose if point.name == "hip")
    assert hip.x == pytest.approx(0.8)


def test_sampling_filters_keypoints_and_low_confidence() -> None:
    pose = sample_motion_profile(
        _profile(),
        0.5,
        MotionTransferSettings(allowed_keypoints=("hip",), minimum_confidence=0.95),
    )
    assert pose == ()


def test_blend_motion_pose_respects_intensity_and_allowlist() -> None:
    target = (MotionPoint("hip", 0.0, 0.0), MotionPoint("hand", 0.0, 0.0))
    reference = (MotionPoint("hip", 1.0, 0.5), MotionPoint("hand", 1.0, 1.0))
    result = blend_motion_pose(
        target, reference, MotionTransferSettings(intensity=0.5, allowed_keypoints=("hip",))
    )
    assert result[0].x == pytest.approx(0.5)
    assert result[0].y == pytest.approx(0.25)
    assert result[1].x == 0.0
    assert result[1].y == 0.0


def test_blend_never_synthesizes_missing_target_landmarks() -> None:
    result = blend_motion_pose(
        (MotionPoint("hip", 0.2, 0.3),),
        (MotionPoint("hip", 0.8, 0.9), MotionPoint("hand", 0.4, 0.5)),
    )
    assert [point.name for point in result] == ["hip"]


def test_invalid_coordinates_and_confidence_are_rejected() -> None:
    with pytest.raises(ValueError):
        MotionPoint("hip", 1.1, 0.5)
    with pytest.raises(ValueError):
        MotionPoint("hip", 0.5, 0.5, 1.1)


def test_duplicate_landmarks_and_non_monotonic_frames_are_rejected() -> None:
    with pytest.raises(ValueError):
        MotionFrame(0, (MotionPoint("hip", 0.2, 0.2), MotionPoint("hip", 0.3, 0.3)))
    with pytest.raises(ValueError):
        MotionReferenceProfile(
            source_fps=30,
            duration_seconds=2,
            frames=(
                MotionFrame(1, (MotionPoint("hip", 0.2, 0.2),)),
                MotionFrame(1, (MotionPoint("hip", 0.3, 0.3),)),
            ),
        )


@pytest.mark.parametrize(
    "settings",
    [
        {"intensity": -0.1},
        {"intensity": 1.1},
        {"temporal_scale": 0.1},
        {"temporal_scale": 5.0},
        {"smoothing_frames": 31},
        {"minimum_confidence": -0.1},
    ],
)
def test_invalid_transfer_settings_are_rejected(settings: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        MotionTransferSettings(**settings)
