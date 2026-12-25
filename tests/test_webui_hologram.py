from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "app" / "webui"


def test_home_and_voice_surfaces_have_separate_hologram_canvases():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="welcomeAvatarCanvas"' in html
    assert 'id="voiceCanvas"' in html
    assert 'class="welcome-hologram"' in html


def test_hologram_renderer_has_face_landmarks_and_voice_animation():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "function seedHologram()" in js
    assert "function drawHologramOnCanvas" in js
    assert "lip-upper" in js and "lip-lower" in js
    assert "eyeCenter" in js
    assert "state.voiceState === 'speaking'" in js
    assert "startVoiceAnimation()" in js


def test_hologram_theme_is_dark_hud_and_keeps_mobile_sidebar_breakpoint():
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "--bg: #07101d" in css
    assert ".welcome-hologram" in css
    assert "grid-template-columns: 72px minmax(0, 1fr)" in css
    assert "prefers-reduced-motion" in css
