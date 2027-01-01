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


def test_dependency_worker_only_runs_read_only_discovery():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")
    worker = source.split("class DependencyCheckWorker(QThread):", 1)[1].split(
        "class FigmaAnalysisWorker(QThread):", 1
    )[0]

    assert "DependencyManager().inspect(self.selected_model)" in worker
    assert "subprocess" not in worker.lower()
    assert "Popen(" not in worker



def test_dependency_worker_lifetime_is_safe_on_shutdown_and_model_change():
    source = (ROOT / "app" / "ui" / "main_window.py").read_text(encoding="utf-8")

    assert "QTimer.singleShot(100, self._start_dependency_check)" in source
    assert "self._dependency_check_pending = True" in source
    assert "self.dependency_check_worker.wait(6000)" in source



def test_ui_distinguishes_unavailable_dependency_from_unverified_dependency():
    ui = (ROOT / "app" / "webui" / "app.js").read_text(encoding="utf-8")

    assert "item.available === true ? '✓' : item.available === false ? '○' : '?'" in ui
