from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_dependency_diagnostics_run_outside_the_gui_thread():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")

    assert "class DependencyCheckWorker(QThread):" in source
    assert "report = DependencyManager().inspect(self.selected_model)" in source
    assert "self.dependency_check_worker.start()" in source
    assert "QTimer.singleShot(900, self._start_dependency_check)" in source


def test_dependency_report_is_exposed_to_the_web_ui():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    ui = (ROOT / "app" / "webui" / "app.js").read_text(encoding="utf-8")

    assert '"dependency_report": self.dependency_report' in source
    assert "state.dependencyReport = next.dependency_report" in ui
    assert "Требуется настройка:" in ui
    assert "dependencyStatus.title" in ui


def test_dependency_diagnostics_do_not_provision_or_contact_cloud_services():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")

    assert "DependencyManager().inspect(self.selected_model)" in source
    assert "download" not in source.lower()
    assert "install" not in source.lower()
