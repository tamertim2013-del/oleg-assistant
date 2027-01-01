from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_first_run_setup_worker_runs_coordinator_off_gui_thread():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")

    assert "class FirstRunSetupWorker(QThread):" in source
    assert "snapshot = coordinator.run(" in source
    assert "self.progress.emit(json.dumps(" in source
    assert "worker.start()" in source


def test_setup_actions_are_exposed_through_narrow_web_bridge_slots():
    source = (ROOT / "app" / "ui" / "web_bridge.py").read_text(encoding="utf-8")

    assert "def installOllama(self)" in source
    assert "def downloadSelectedModel(self)" in source
    assert "def recheckDependencies(self)" in source
    assert 'start_first_run_setup("install_ollama")' in source
    assert 'start_first_run_setup("download_model")' in source


def test_user_confirmation_precedes_ollama_and_model_provisioning():
    source = (ROOT / "app" / "webui" / "app.js").read_text(encoding="utf-8")

    install_handler = source.split("$('installOllamaBtn')?.addEventListener", 1)[1].split("});", 1)[0]
    model_handler = source.split("$('downloadModelBtn')?.addEventListener", 1)[1].split("});", 1)[0]
    assert "confirm(" in install_handler
    assert "state.bridge?.installOllama()" in install_handler
    assert "confirm(" in model_handler
    assert "state.bridge?.downloadSelectedModel()" in model_handler


def test_setup_progress_and_recheck_controls_are_rendered():
    html = (ROOT / "app" / "webui" / "index.html").read_text(encoding="utf-8")
    ui = (ROOT / "app" / "webui" / "app.js").read_text(encoding="utf-8")

    for control in ("installOllamaBtn", "downloadModelBtn", "recheckDependenciesBtn", "dependencyProgress"):
        assert control in html
        assert control in ui
    assert "setup.progress" in ui
    assert "setup.stage !== 'installer_launched'" in ui


def test_setup_state_is_exported_and_worker_is_guarded_on_shutdown():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")

    assert '"setup_status": self.setup_status' in source
    assert "self.first_run_setup_worker.isRunning()" in source
    assert "first_run_setup.json" in source


def test_first_run_setup_never_persists_approval_flags():
    source = (ROOT / "app" / "core" / "first_run_setup.py").read_text(encoding="utf-8")

    assert '"stage": snapshot.stage.value' in source
    assert "install_ollama_approved" not in source.split("def _save", 1)[1].split("def load_checkpoint", 1)[0]
    assert "model_download_approved" not in source.split("def _save", 1)[1].split("def load_checkpoint", 1)[0]


def test_recheck_clears_transient_checking_state_after_diagnostics():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")

    assert 'if self.setup_status.get("stage") == "checking":' in source
    assert 'self.setup_status = {"stage": "idle", "message": ""}' in source


def test_dependency_failure_does_not_hide_restored_setup_recovery_warning():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    handler = source.split("def _dependency_check_failed", 1)[1].split("def _dependency_check_finished", 1)[0]

    assert 'if self.setup_status.get("stage") == "checking":' in handler
    assert '"Повторная проверка не удалась."' in handler


def test_first_run_checkpoint_is_restored_without_replaying_actions():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    setup_source = (ROOT / "app" / "core" / "first_run_setup.py").read_text(encoding="utf-8")

    assert "def _restore_first_run_checkpoint" in source
    assert "status = setup_recovery_status(checkpoint)" in source
    assert "повторная загрузка не запускается автоматически" in setup_source
    assert "self._restore_first_run_checkpoint(data_dir / " in source

    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    setup_source = (ROOT / "app" / "core" / "first_run_setup.py").read_text(encoding="utf-8")

    assert "def _restore_first_run_checkpoint" in source
    assert "status = setup_recovery_status(checkpoint)" in source
    assert "повторная загрузка не запускается автоматически" in setup_source
    assert "self._restore_first_run_checkpoint(data_dir / " in source
