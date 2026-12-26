import json
import pytest

from app.core.database import Database
from app.core.task_spec import TaskSpec


def test_task_spec_round_trip_preserves_contract():
    spec = TaskSpec.from_plan(
        "Подготовить статью",
        "Подготовить статью о климате\nВыбранный жанр/стиль: аналитический",
        [{"tool": "write_file", "arguments": {"path": "article.md"}}],
    )

    restored = TaskSpec.from_dict(json.loads(json.dumps(spec.to_dict(), ensure_ascii=False)))

    assert restored == spec
    assert restored.parameters == {"style": "аналитический"}
    assert restored.expected_artifact["type"] == "document"
    assert restored.risk_level == "unassessed"
    assert restored.acceptance_criteria


def test_task_spec_uses_execution_result_for_non_document_goals():
    spec = TaskSpec.from_plan(
        "Посчитать",
        "Вычислить значение 6*7",
        [{"tool": "calculate", "arguments": {"expression": "6*7"}}],
    )
    assert spec.expected_artifact["type"] == "execution_result"


@pytest.mark.parametrize("risk", ["unknown", "dangerous", "", None])
def test_task_spec_rejects_invalid_risk_level(risk):
    with pytest.raises(ValueError, match="risk_level"):
        TaskSpec(goal="Проверка", risk_level=risk)


def test_task_spec_rejects_non_json_parameters():
    with pytest.raises(ValueError, match="JSON-совместимыми"):
        TaskSpec(goal="Проверка", parameters={"bad": object()})


def test_database_task_payload_merges_and_survives_reopen(tmp_path):
    path = tmp_path / "oleg.sqlite3"
    db = Database(path)
    task_id = db.create_agent_task(
        "Проверка payload",
        "Проверить сериализацию",
        payload={"existing": {"keep": True}},
    )
    spec = TaskSpec.from_plan("Проверка payload", "Подготовить отчёт", [])

    db.save_agent_task_payload(task_id, "task_spec", spec.to_dict())

    reopened = Database(path)
    payload = reopened.get_agent_task_payload(task_id)
    assert payload["existing"] == {"keep": True}
    assert TaskSpec.from_dict(payload["task_spec"]) == spec


def test_database_rejects_payload_for_missing_task(tmp_path):
    db = Database(tmp_path / "oleg.sqlite3")
    with pytest.raises(ValueError, match="Задача не найдена"):
        db.save_agent_task_payload("missing", "task_spec", {"goal": "x"})
