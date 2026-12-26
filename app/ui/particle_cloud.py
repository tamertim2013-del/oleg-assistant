from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QBrush, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True)
class FacePoint:
    x: float
    y: float
    z: float
    size: float
    phase: float
    brightness: float
    feature: str = "skin"


class ParticleCloudWidget(QWidget):
    """Animated bald male holographic head made from a volumetric point cloud.

    CPU-only QPainter rendering. Facial landmarks, eyelids and mouth are separate
    particle groups so expressions can animate without a raster face texture.
    """

    def __init__(self, parent: QWidget | None = None, point_count: int = 4200) -> None:
        super().__init__(parent)
        self.setMinimumSize(360, 320)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)
        self._rng = random.Random(20261226)
        self._points = self._make_points(max(700, min(5200, point_count)))
        self._state = "idle"
        self._audio_target = 0.0
        self._audio_level = 0.0
        self._started = time.monotonic()
        self._last_tick = self._started
        self._rotation = 0.0
        self._blink = 0.0
        self._blink_target = 0.0
        self._next_blink = self._started + 2.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _add(self, out: list[FacePoint], x: float, y: float, z: float,
             feature: str = "skin", size: float | None = None) -> None:
        out.append(FacePoint(
            x=x, y=y, z=z,
            size=size if size is not None else self._rng.uniform(0.7, 1.9),
            phase=self._rng.uniform(0.0, math.tau),
            brightness=self._rng.uniform(0.38, 1.0),
            feature=feature,
        ))

    def _make_points(self, count: int) -> list[FacePoint]:
        pts: list[FacePoint] = []
        # Dense front-facing facial volume. Point density and depth follow anatomical planes.
        # The face is intentionally sampled with varied particle radii, not a wireframe.
        face_count = max(2600, int(count * 1.5))
        made = 0
        while made < face_count:
            y = self._rng.uniform(-0.91, 0.91)
            yn = y / 0.91
            jaw = 0.78 + 0.22 * _clamp((yn + 0.55) / 1.1, 0.0, 1.0)
            half_width = 0.62 * math.sqrt(max(0.0, 1.0 - yn * yn)) * jaw
            x = self._rng.uniform(-half_width, half_width)
            # Front surface with projecting nose, cheekbones and brow ridge.
            z = -0.43 - 0.16 * math.sqrt(max(0.0, 1.0 - (x / max(0.01, half_width))**2))
            z -= 0.045 * math.exp(-((abs(x)-0.29)/0.16)**2) * math.exp(-((y+0.02)/0.22)**2)
            z -= 0.075 * math.exp(-(x/0.085)**2) * math.exp(-((y-0.02)/0.30)**2)
            z -= 0.035 * math.exp(-(x/0.20)**2) * math.exp(-((y-0.29)/0.10)**2)
            feature = "skin"
            # Distinct beard field along cheeks, jaw and chin.
            if y < -0.31 + 0.10 * abs(x):
                feature = "beard"
            elif abs(x) < 0.12 and -0.14 < y < 0.08:
                feature = "nose"
            elif abs(x) < 0.22 and -0.27 < y < -0.16:
                feature = "mouth"
            elif 0.06 < abs(x) < 0.47 and 0.06 < y < 0.24:
                feature = "skin"
            size = self._rng.choices([0.45, 0.7, 1.0, 1.45, 2.0], [12, 27, 34, 21, 6])[0]
            self._add(pts, x, y, z, feature, size)
            made += 1

        # Bald cranium and tapered jaw: layered latitude rings form a recognisable head.
        rings = 58
        around = max(30, count // rings)
        for row in range(rings):
            v = -0.98 + 1.96 * row / (rings - 1)
            ring = math.sqrt(max(0.0, 1.0 - v * v))
            jaw = 0.73 + 0.27 * _clamp((v + 0.72) / 0.85, 0.0, 1.0)
            width = 0.70 * ring * jaw
            depth = 0.59 * ring * (0.94 + 0.06 * jaw)
            for col in range(around):
                a = math.tau * col / around
                x = width * math.cos(a)
                z = depth * math.sin(a)
                y = v * 0.98
                # Front-facing particles are denser around cheeks, brow and chin.
                if z < 0:
                    for _ in range(1 if self._rng.random() < 0.34 else 0):
                        self._add(pts, x, y, z - 0.006, "skin")
                self._add(pts, x, y, z, "skin")

        # Facial landmarks lie on the front surface (camera faces negative Z).
        def line(points, feature: str, count_per_segment: int = 7, size: float = 1.15):
            for (x1, y1, z1), (x2, y2, z2) in zip(points, points[1:]):
                for j in range(count_per_segment):
                    t = j / max(1, count_per_segment - 1)
                    self._add(pts, x1 + (x2-x1)*t, y1 + (y2-y1)*t,
                              z1 + (z2-z1)*t, feature, size)

        # Brows and expressive orbital contours.
        for sign in (-1, 1):
            cx = sign * 0.285
            line([(cx-sign*0.17, 0.245, -0.505),
                  (cx-sign*0.09, 0.285, -0.535),
                  (cx, 0.292, -0.545),
                  (cx+sign*0.10, 0.275, -0.53),
                  (cx+sign*0.16, 0.245, -0.50)], "brow", 8, 1.25)
            # Eye upper/lower arcs; animated blink compresses their vertical axis.
            for arc in range(2):
                coords = []
                for j in range(25):
                    t = math.pi * j / 24
                    x = cx + 0.145 * math.cos(t)
                    y = 0.145 + (0.052 if arc == 0 else -0.043) * math.sin(t)
                    z = -0.545 + 0.018 * abs(math.cos(t))
                    coords.append((x, y, z))
                line(coords, "eye", 3, 1.0)
            # Iris and pupil are tiny concentric point rings.
            for radius, feature in ((0.026, "iris"), (0.011, "pupil")):
                for j in range(18):
                    a = math.tau * j / 18
                    self._add(pts, cx + radius*math.cos(a), 0.145 + radius*0.72*math.sin(a),
                              -0.558, feature, 1.35 if feature == "pupil" else 1.0)

        # Nose bridge, tip and nostril wings.
        line([(0.0, 0.245, -0.54), (-0.018, 0.12, -0.585),
              (0.0, 0.025, -0.625), (0.035, -0.015, -0.60)], "nose", 9, 1.15)
        for sign in (-1, 1):
            line([(0.025, -0.012, -0.602), (sign*0.065, -0.045, -0.57),
                  (sign*0.095, -0.035, -0.545)], "nose", 5, 1.0)

        # Mouth contour: relaxed closed mouth, opened dynamically while speaking.
        line([(-0.18, -0.205, -0.535), (-0.105, -0.188, -0.56),
              (0.0, -0.198, -0.575), (0.105, -0.188, -0.56),
              (0.18, -0.205, -0.535)], "mouth", 8, 1.2)
        line([(-0.12, -0.235, -0.55), (0.0, -0.248, -0.57),
              (0.12, -0.235, -0.55)], "mouth", 7, 0.9)

        # Ears and cheekbone accents.
        for sign in (-1, 1):
            ear = []
            for j in range(31):
                a = math.tau * j / 30
                ear.append((sign*(0.67 + 0.045*math.cos(a)),
                            0.015 + 0.14*math.sin(a), -0.02 - 0.025*math.sin(a)))
            line(ear, "ear", 3, 0.95)
            line([(sign*0.18, -0.04, -0.56), (sign*0.30, -0.105, -0.54),
                  (sign*0.43, -0.13, -0.47)], "contour", 8, 0.8)

        # Sparse floating motes around the skull, not hair.
        for _ in range(max(130, count // 5)):
            a = self._rng.uniform(0, math.tau)
            y = self._rng.uniform(-1.08, 1.08)
            ring = math.sqrt(max(0.0, 1.0 - min(0.99, y*y)))
            radius = self._rng.uniform(0.73, 0.94)
            self._add(pts, math.cos(a)*ring*radius, y,
                      math.sin(a)*ring*radius, "mote",
                      self._rng.uniform(0.35, 1.0))
        return pts

    @property
    def audio_level(self) -> float:
        return self._audio_level

    @property
    def state(self) -> str:
        return self._state

    def set_state(self, state: str) -> None:
        if state not in {"idle", "listening", "thinking", "speaking", "error"}:
            state = "idle"
        self._state = state
        if state not in {"listening", "speaking"}:
            self._audio_target = 0.0
        self.update()

    def set_audio_level(self, level: float) -> None:
        try:
            value = float(level)
        except (TypeError, ValueError):
            value = 0.0
        self._audio_target = _clamp(value, 0.0, 1.0) if self._state in {"listening", "speaking"} else 0.0

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.08, now - self._last_tick)
        self._last_tick = now
        elapsed = now - self._started
        if self._state == "speaking":
            # SpeechOutput exposes completion, not PCM frames; synthesize a speech-like envelope.
            pulse = abs(math.sin(elapsed * 8.7) * math.sin(elapsed * 2.15))
            self._audio_target = 0.10 + pulse * 0.38
        self._audio_level += (self._audio_target - self._audio_level) * min(1.0, dt * 10.0)
        if self._state in {"listening", "speaking"}:
            self._rotation += dt * (0.10 + self._audio_level * 0.24)
        elif self._state == "thinking":
            self._rotation += dt * 0.075
        else:
            self._rotation += dt * 0.025
        if now >= self._next_blink and self._blink_target == 0.0:
            self._blink_target = 1.0
            self._next_blink = now + self._rng.uniform(2.2, 4.8)
        if self._blink_target:
            self._blink = min(1.0, self._blink + dt * 11.0)
            if self._blink >= 1.0:
                self._blink_target = 0.0
        else:
            self._blink = max(0.0, self._blink - dt * 8.0)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        w, h = self.width(), self.height()
        cx, cy = w * 0.5, h * 0.50
        scale = min(w, h) * 0.385
        elapsed = time.monotonic() - self._started
        audio = self._audio_level if self._state in {"listening", "speaking"} else 0.0
        breathe = 0.5 + 0.5 * math.sin(elapsed * 1.1)
        energy = audio if self._state in {"listening", "speaking"} else (0.12 if self._state == "thinking" else 0.04)
        aura_radius = scale * (1.48 + audio * 0.22)
        aura = QRadialGradient(QPointF(cx, cy), aura_radius)
        aura.setColorAt(0.0, QColor(45, 158, 255, int(13 + 35*energy)))
        aura.setColorAt(0.55, QColor(26, 103, 205, 10))
        aura.setColorAt(1.0, QColor(5, 20, 46, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(aura))
        painter.drawEllipse(QPointF(cx, cy), aura_radius, aura_radius)

        yaw = math.sin(elapsed * 0.31) * 0.105 + math.sin(elapsed * 0.13) * 0.045
        yaw += math.sin(self._rotation) * (0.025 + audio * 0.08)
        pitch = math.sin(elapsed * 0.47) * 0.018
        ca, sa = math.cos(yaw + self._rotation * 0.12), math.sin(yaw + self._rotation * 0.12)
        projected = []
        mouth_open = (0.018 + audio * 0.105) if self._state in {"listening", "speaking"} else 0.012
        for p in self._points:
            x, y, z = p.x, p.y, p.z
            if p.feature == "eye":
                y = 0.145 + (y - 0.145) * (1.0 - 0.94*self._blink)
            elif p.feature == "mouth":
                y = -0.215 + (y + 0.215) * (1.0 + mouth_open*5.0)
            xr = x * ca - z * sa
            zr = x * sa + z * ca
            yr = y * math.cos(pitch) - zr * math.sin(pitch)
            zr2 = y * math.sin(pitch) + zr * math.cos(pitch)
            drift = math.sin(elapsed*1.3 + p.phase) * (0.002 + audio*0.012)
            perspective = 3.5 / max(2.2, 3.5 - zr2*0.50)
            px = cx + (xr + drift) * scale * perspective
            py = cy - yr * scale * perspective
            depth = _clamp((zr2 + 0.9) / 1.8, 0.0, 1.0)
            flicker = 0.82 + 0.18*math.sin(elapsed*2.0 + p.phase)
            bright = p.brightness * flicker * (0.34 + 0.44*depth + 0.48*energy)
            if p.feature == "mote":
                bright *= 0.42
            if self._state == "idle":
                bright *= 0.70 + breathe*0.12
            elif self._state == "thinking":
                bright *= 0.82
            if self._state == "error":
                bright *= 0.42
            size = p.size * (0.72 + depth*0.5) * (1.0 + audio*0.18)
            projected.append((zr2, QPointF(px, py), size, bright, p.feature))
        projected.sort(key=lambda item: item[0])
        colors = {
            "skin": QColor(93, 190, 255),
            "beard": QColor(35, 105, 172),
            "brow": QColor(128, 213, 255),
            "eye": QColor(174, 230, 255),
            "iris": QColor(91, 220, 255),
            "pupil": QColor(225, 249, 255),
            "nose": QColor(119, 207, 255),
            "mouth": QColor(117, 212, 255),
            "ear": QColor(90, 179, 255),
            "contour": QColor(79, 164, 242),
            "mote": QColor(70, 159, 255),
        }
        for depth, pos, dot, bright, feature in projected:
            bright = _clamp(bright, 0.04, 1.0)
            color = QColor(246, 105, 133) if self._state == "error" else QColor(colors[feature])
            color.setAlpha(int(25 + 220*bright))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(color))
            painter.drawEllipse(pos, max(0.4, dot*0.5), max(0.4, dot*0.5))
            if bright > 0.67 and dot > 1.1:
                halo = QColor(73, 174, 255, int(13 + 42*bright))
                painter.setBrush(QBrush(halo))
                painter.drawEllipse(pos, dot*1.35, dot*1.35)

        # Fine orbital halo around the head reinforces the holographic projection.
        painter.setPen(QPen(QColor(86, 190, 255, int(10 + 24*energy)), 0.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), scale*0.94, scale*1.38)
        painter.end()
