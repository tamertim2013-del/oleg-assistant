from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


RISK_LEVELS = frozenset({"unassessed", "low", "medium", "high", "critical"})


@dataclass(frozen=True, slots=True)
class TaskSpec:
    """Validated, serializable contract describing an agent task."""

    goal: str
    title: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    expected_artifact: dict[str, Any] = field(default_factory=dict)
    constraints: tuple[str, ...] = ()
    risk_level: str = "unassessed"
    acceptance_criteria: tuple[str, ...] = ()
    schema_version: int = 1
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self) -> None:
        if not isinstance(self.goal, str) or not self.goal.strip() or len(self.goal) > 4000:
            raise ValueError("TaskSpec.goal должен содержать от 1 до 4000 символов.")
        if not isinstance(self.title, str) or len(self.title) > 200:
            raise ValueError("TaskSpec.title не должен превышать 200 символов.")
        if self.risk_level not in RISK_LEVELS:
            raise ValueError(f"Недопустимый risk_level: {self.risk_level}.")
        if self.schema_version != 1:
            raise ValueError("Неподдерживаемая версия TaskSpec.")
        if not isinstance(self.parameters, dict) or not isinstance(self.expected_artifact, dict):
            raise ValueError("parameters и expected_artifact должны быть объектами.")
        for name, values in (
            ("constraints", self.constraints),
            ("acceptance_criteria", self.acceptance_criteria),
        ):
            if not isinstance(values, (tuple, list)):
                raise ValueError(f"{name} должен быть списком строк.")
            if len(values) > 30 or any(not isinstance(item, str) or not item.strip() or len(item) > 500 for item in values):
                raise ValueError(f"{name} должен содержать не более 30 непустых строк длиной до 500 символов.")
        try:
            json.dumps(self.parameters, ensure_ascii=False)
            json.dumps(self.expected_artifact, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Поля TaskSpec должны быть JSON-совместимыми.") from exc

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["constraints"] = list(self.constraints)
        data["acceptance_criteria"] = list(self.acceptance_criteria)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskSpec":
        if not isinstance(data, dict):
            raise ValueError("TaskSpec должен быть объектом.")
        allowed = {
            "goal", "title", "parameters", "expected_artifact", "constraints",
            "risk_level", "acceptance_criteria", "schema_version", "created_at",
        }
        unknown = set(data) - allowed
        if unknown:
            raise ValueError(f"Неизвестные поля TaskSpec: {', '.join(sorted(unknown))}.")
        return cls(
            goal=data.get("goal", ""),
            title=data.get("title", ""),
            parameters=data.get("parameters") or {},
            expected_artifact=data.get("expected_artifact") or {},
            constraints=tuple(data.get("constraints") or ()),
            risk_level=data.get("risk_level", "unassessed"),
            acceptance_criteria=tuple(data.get("acceptance_criteria") or ()),
            schema_version=data.get("schema_version", 1),
            created_at=data.get("created_at") or datetime.now(timezone.utc).isoformat(),
        )

    @classmethod
    def from_plan(cls, title: str, goal: str, steps: list[dict[str, Any]]) -> "TaskSpec":
        """Build a conservative TaskSpec from an already validated plan."""
        normalized_goal = str(goal).strip()
        parameters: dict[str, Any] = {}
        style = re.search(
            r"Выбранный жанр/стиль:\s*([^\r\n]+)",
            normalized_goal,
            flags=re.IGNORECASE,
        )
        if style:
            parameters["style"] = style.group(1).strip()

        artifact_match = re.search(
            r"стать[яию]|доклад|отч[её]т|эссе|презентаци|публикаци|\bпост\b|"
            r"документ|файл|инструкци|описани|сценари|рецензи",
            normalized_goal,
            flags=re.IGNORECASE,
        )
        artifact_type = "document" if artifact_match else "execution_result"
        expected_artifact = {
            "type": artifact_type,
            "description": str(title).strip() or "Результат выполнения задачи",
        }
        if artifact_type == "document":
            expected_artifact["verification"] = [
                "Файл существует и доступен для чтения",
                "Содержимое не пустое и не обрезано",
            ]

        return cls(
            title=str(title).strip(),
            goal=normalized_goal,
            parameters=parameters,
            expected_artifact=expected_artifact,
            constraints=(
                "Использовать только зарегистрированные инструменты и их разрешённые аргументы.",
                "Не выполнять необратимые или внешние действия без отдельного подтверждения.",
            ),
            risk_level="unassessed",
            acceptance_criteria=(
                "Все шаги плана завершены или явно отмечены как требующие участия пользователя.",
                "Результат проверен по фактическому постусловию, а не только по сообщению инструмента.",
            ),
        )
