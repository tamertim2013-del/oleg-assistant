from collections import Counter

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication

from app.ui.particle_cloud import ParticleCloudWidget


def test_hologram_contains_bald_head_and_facial_landmarks():
    app = QApplication.instance() or QApplication([])
    widget = ParticleCloudWidget(point_count=900)
    # This test advances animation manually; disable the live Qt timer so
    # teardown/rendering is deterministic on Windows headless runners.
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
    # Keep this unit test focused on deterministic geometry and state.
    # Native QWidget raster rendering is covered by the interactive Windows
    # smoke test; QWidget.render() can terminate headless Qt runners without
    # a Python exception on some Windows image configurations.
    widget.resize(QSize(520, 520))
    assert widget.size() == QSize(520, 520)
    widget.close()
    widget.deleteLater()
    app.sendPostedEvents()
    app.processEvents()

