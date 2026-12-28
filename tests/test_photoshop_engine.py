from __future__ import annotations

import json
import pytest

from app.skills.photoshop.engine import PhotoshopEngine, PhotoshopEngineError


def test_photoshop_document_dimensions_are_bounded_and_finite():
    engine = PhotoshopEngine(".")
    assert engine._number(1920, "width", 1, 12000) == 1920.0
    for value in [0, 12001, float("inf"), float("nan"), True, 10**10000]:
        with pytest.raises(PhotoshopEngineError):
            engine._number(value, "width", 1, 12000)


def test_photoshop_create_document_uses_fixed_script_and_escaped_name(tmp_path, monkeypatch):
    engine = PhotoshopEngine(tmp_path)
    calls = []
    monkeypatch.setattr(engine, "_run_js", lambda script: calls.append(script) or
                        json.dumps({"name": "Oleg", "width": 1920, "height": 1080}))
    result = engine.create_document('Oleg "Design"', 1920, 1080)
    assert result["width"] == 1920
    assert "documents.add" in calls[0]
    assert 'Oleg \\"Design\\"' in calls[0]


def test_photoshop_text_layer_validates_size_and_escapes_text(tmp_path, monkeypatch):
    engine = PhotoshopEngine(tmp_path)
    calls = []
    monkeypatch.setattr(engine, "_run_js", lambda script: calls.append(script) or
                        json.dumps({"name": "Title", "kind": "text"}))
    result = engine.add_text_layer("Title", 'Hello "world"', 36)
    assert result["kind"] == "text"
    assert "Hello" in calls[0]
    with pytest.raises(PhotoshopEngineError):
        engine.add_text_layer("Title", "Hello", 513)


def test_photoshop_save_is_contained_and_never_overwrites(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    engine = PhotoshopEngine(workspace)
    target = workspace / "design.psd"
    monkeypatch.setattr(engine, "_run_js", lambda script: json.dumps({"saved": True, "name": "design.psd"}))
    result = engine.save_document(target)
    assert result["saved"] is True
    assert result["path"] == str(target)
    target.touch()
    with pytest.raises(PhotoshopEngineError, match="уже существует"):
        engine.save_document(target)


def test_photoshop_save_rejects_paths_outside_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    engine = PhotoshopEngine(workspace)
    with pytest.raises(PhotoshopEngineError, match="только внутри"):
        engine.save_document(outside / "design.psd")
