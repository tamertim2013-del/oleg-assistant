from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient, QBrush
from PySide6.QtWidgets import QWidget


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True)
class CloudPoint:
    x: float
    y: float
    z: float
    size: float
    phase: float
    brightness: float


class ParticleCloudWidget(QWidget):
    """A lightweight 3-D particle cloud that reacts to live microphone amplitude.

    It intentionally contains no face/avatar. The point cloud grows brighter and expands
    with the user's voice level; it settles to a quiet, dim cloud when the microphone is
    idle or the user pauses. Rendering is CPU-only through QPainter.
    """

    def __init__(self, parent: QWidget | None = None, point_count: int = 980) -> None:
        super().__init__(parent)
        self.setMinimumSize(360, 320)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        self._rng = random.Random(20261219)
        self._points = self._make_points(max(400, min(1800, point_count)))
        self._state = "idle"
        self._audio_target = 0.0
        self._audio_level = 0.0
        self._started = time.monotonic()
        self._last_tick = self._started
        self._rotation = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 fps, modest CPU use.
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _make_points(self, count: int) -> list[CloudPoint]:
        points: list[CloudPoint] = []
        golden_angle = math.pi * (3.0 - math.sqrt(5.0))
        for index in range(count):
            # Fibonacci sphere with a little volumetric noise: a cloud, not a wireframe.
            y = 1.0 - (index / max(1, count - 1)) * 2.0
            ring = math.sqrt(max(0.0, 1.0 - y * y))
            angle = golden_angle * index
            radius = self._rng.uniform(0.68, 1.02)
            x = math.cos(angle) * ring * radius
            z = math.sin(angle) * ring * radius
            y *= radius
            # A small central population makes the cloud feel volumetric rather than hollow.
            if index % 5 == 0:
                x *= self._rng.uniform(0.24, 0.70)
                y *= self._rng.uniform(0.24, 0.70)
                z *= self._rng.uniform(0.24, 0.70)
            points.append(CloudPoint(
                x=x,
                y=y,
                z=z,
                size=self._rng.uniform(0.65, 2.2),
                phase=self._rng.uniform(0.0, math.tau),
                brightness=self._rng.uniform(0.35, 1.0),
            ))

        # Add sparse motes around the main sphere for a soft projected-cloud silhouette.
        for _ in range(max(100, count // 4)):
            angle = self._rng.uniform(0.0, math.tau)
            z_angle = self._rng.uniform(-1.0, 1.0)
            ring = math.sqrt(max(0.0, 1.0 - z_angle * z_angle))
            radius = self._rng.uniform(0.94, 1.28)
            points.append(CloudPoint(
                x=math.cos(angle) * ring * radius,
                y=z_angle * radius,
                z=math.sin(angle) * ring * radius,
                size=self._rng.uniform(0.35, 1.25),
                phase=self._rng.uniform(0.0, math.tau),
                brightness=self._rng.uniform(0.15, 0.55),
            ))
        return points

    @property
    def audio_level(self) -> float:
        return self._audio_level

    @property
    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        if state not in {"idle", "listening", "thinking", "error"}:
            state = "idle"
        self._state = state
        if state != "listening":
            self._audio_target = 0.0
        self.update()

    def set_audio_level(self, level: float) -> None:
        """Accept a normalized 0..1 microphone level from the PortAudio callback."""
        try:
            value = float(level)
        except (TypeError, ValueError):
            value = 0.0
        self._audio_target = _clamp(value, 0.0, 1.0) if self._state == "listening" else 0.0

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.08, now - self._last_tick)
        self._last_tick = now
        elapsed = now - self._started
        self._audio_level += (self._audio_target - self._audio_level) * min(1.0, dt * 11.0)
        if self._state == "listening":
            self._rotation += dt * (0.18 + self._audio_level * 0.42)
        elif self._state == "thinking":
            self._rotation += dt * 0.12
        else:
            self._rotation += dt * 0.045
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)

        width, height = self.width(), self.height()
        cx, cy = width * 0.5, height * 0.49
        base_scale = min(width, height) * 0.305
        elapsed = time.monotonic() - self._started
        audio = self._audio_level if self._state == "listening" else 0.0
        idle_breath = (0.5 + 0.5 * math.sin(elapsed * 1.25)) if self._state == "idle" else 0.0
        energy = audio if self._state == "listening" else (0.10 if self._state == "thinking" else 0.025)
        global_pulse = (0.012 * idle_breath) + (0.105 * audio)
        scale = base_scale * (0.90 + global_pulse + (0.035 if self._state == "thinking" else 0.0))

        # Soft cyan-blue aura grows with the real-time mic level.
        aura_radius = base_scale * (1.22 + audio * 0.28 + idle_breath * 0.025)
        aura = QRadialGradient(QPointF(cx, cy), aura_radius)
        aura.setColorAt(0.0, QColor(55, 165, 255, int(7 + 35 * energy + 3 * idle_breath)))
        aura.setColorAt(0.48, QColor(27, 111, 215, int(5 + 16 * energy)))
        aura.setColorAt(1.0, QColor(8, 24, 52, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(aura))
        painter.drawEllipse(QPointF(cx, cy), aura_radius, aura_radius)

        cos_a, sin_a = math.cos(self._rotation), math.sin(self._rotation)
        projected: list[tuple[float, QPointF, float, float, float]] = []
        for point in self._points:
            # Gentle independent drift prevents a rigid geometric sphere.
            drift = math.sin(elapsed * 1.35 + point.phase) * (0.006 + audio * 0.028)
            x = point.x * (1.0 + global_pulse) + drift
            y = point.y * (1.0 + global_pulse) + math.cos(elapsed * 1.15 + point.phase) * (0.004 + audio * 0.018)
            z = point.z
            xr = x * cos_a - z * sin_a
            zr = x * sin_a + z * cos_a
            yr = y
            # A small audio-reactive outward ripple travels through the cloud.
            ripple = 1.0 + audio * 0.045 * math.sin(point.phase * 2.2 - elapsed * 5.2)
            xr *= ripple
            yr *= ripple
            perspective = 3.5 / max(2.2, 3.5 - zr * 0.58)
            px = cx + xr * scale * perspective
            py = cy - yr * scale * perspective
            depth = _clamp((zr + 1.25) / 2.5, 0.0, 1.0)
            flicker = 0.82 + 0.18 * math.sin(elapsed * 2.2 + point.phase)
            brightness = point.brightness * flicker * (0.20 + 0.40 * depth + 0.58 * energy)
            if self._state == "idle":
                brightness *= 0.48 + idle_breath * 0.13
            elif self._state == "thinking":
                brightness *= 0.68
            if self._state == "error":
                brightness *= 0.40
            dot_size = point.size * (0.70 + depth * 0.55) * (1.0 + audio * 0.32)
            projected.append((zr, QPointF(px, py), dot_size, brightness, point.phase))

        # Draw far particles first; every point is independent, with no face or silhouette.
        projected.sort(key=lambda item: item[0])
        for depth, point_pos, dot_size, brightness, phase in projected:
            brightness = _clamp(brightness, 0.035, 1.0)
            if self._state == "error":
                color = QColor(246, 104, 132)
            else:
                color = QColor(
                    int(68 + 70 * brightness),
                    int(155 + 85 * brightness),
                    255,
                )
            color.setAlpha(int(26 + 220 * brightness))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(color))
            painter.drawEllipse(point_pos, max(0.42, dot_size * 0.5), max(0.42, dot_size * 0.5))
            if brightness > 0.62 and dot_size > 1.25:
                halo = QColor(65, 174, 255, int(10 + 40 * brightness))
                painter.setBrush(QBrush(halo))
                painter.drawEllipse(point_pos, dot_size * (1.3 + audio * 0.3), dot_size * (1.3 + audio * 0.3))

        # A faint outer orbit makes audio energy visually legible without drawing a face.
        orbit_alpha = int(8 + 34 * audio + 4 * idle_breath)
        painter.setPen(QPen(QColor(89, 190, 255, orbit_alpha), 0.8))
        orbit_w = base_scale * (1.52 + audio * 0.15)
        orbit_h = base_scale * (0.55 + audio * 0.08)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), orbit_w, orbit_h)
        painter.end()
