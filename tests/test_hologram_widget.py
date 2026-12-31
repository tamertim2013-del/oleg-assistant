from __future__ import annotations

import random
from collections import Counter
from types import SimpleNamespace

from app.ui.particle_cloud import FacePoint, ParticleCloudWidget


class _PointCloudModel:
    """Pure-Python stand-in: test the generated geometry without creating QWidget."""

    def __init__(self):
        self._rng = random.Random(20261226)

    def _add(self, out, x, y, z, feature="skin", size=None):
        out.append(FacePoint(
            x=x, y=y, z=z,
            size=size if size is not None else self._rng.uniform(0.7, 1.9),
            phase=self._rng.uniform(0.0, 6.283185307179586),
            brightness=self._rng.uniform(0.38, 1.0),
            feature=feature,
        ))


def test_hologram_geometry_contains_bald_head_and_facial_landmarks():
    model = _PointCloudModel()
    points = ParticleCloudWidget._make_points(model, 900)
    features = Counter(point.feature for point in points)
    sizes = {round(point.size, 2) for point in points}

    assert features["beard"] > 100
    assert len(sizes) >= 5
    assert len(points) > 3000
    assert features["skin"] > 500
    assert features["eye"] > 100
    assert features["iris"] == 36
    assert features["pupil"] == 36
    assert features["nose"] > 20
    assert features["mouth"] > 20
    assert features["brow"] > 20
    assert not any(point.feature in {"hair", "hairline"} for point in points)
