import os
from collections import Counter

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
import pytest

from app.ui.particle_cloud import ParticleCloudWidget


# Keep one QApplication alive for the entire test module; repeated native Qt
# application construction/teardown is unstable on Windows CI runners.
_APP = (QApplication.instance() or QApplication([])) if os.name != "nt" else None


@pytest.mark.skipif(os.name == "nt", reason="Hosted Windows runners are headless; UIA-X covers native UI integration.")
def test_hologram_contains_bald_head_and_facial_landmarks():
    app = _APP
    widget = ParticleCloudWidget(point_count=900)
    widget._timer.stop()
    features = Counter(point.feature for point in widget._points)
    sizes = {round(point.size, 2) for point in widget._points}
    assert features["beard"] > 100
    assert len(sizes) >= 5
    assert len(widget._points) > 3000
    assert features["skin"] > 500
    assert features["eye"] > 100
    assert features["iris"] == 36
    assert features["pupil"] == 36
    assert features["nose"] > 20
    assert features["mouth"] > 20
    assert features["brow"] > 20
    assert not any(point.feature in {"hair", "hairline"} for point in widget._points)
    widget.set_state("speaking")
    widget._last_tick -= 0.05
    widget._tick()
    assert widget.audio_level > 0
    widget.set_state("listening")
    widget.set_audio_level(0.8)
    widget._last_tick -= 0.05
    widget._tick()
    assert widget.audio_level > 0
    widget.resize(QSize(520, 520))
    if os.name != "nt":
        image = QImage(widget.size(), QImage.Format.Format_ARGB32)
        image.fill(0)
        widget.render(image)
        assert not image.isNull()
        assert any(image.pixelColor(x, y).alpha() for x in range(0, image.width(), 8)
                   for y in range(0, image.height(), 8))
    # Windows offscreen Qt raster rendering is unstable in hosted runners;
    # the dedicated UIA-X job covers the native Windows UI integration.
    widget._timer.stop()
    widget.close()
    widget.deleteLater()
    app.processEvents()

