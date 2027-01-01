from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath
from typing import Any
from uuid import uuid4

from app.core.database import Database
from app.core.event_bus import AppEvent, EventBus
from app.core.paths import get_data_dir


RISK_LABELS = {
    "safe": "Безопасное",
    "sensitive": "Чувствительное",
    "dangerous": "Опасное",
}


@dataclass(frozen=True)
class AuthorizationDecision:
    status: str  # allowed | approval_required | denied
    risk_level: str
    reason: str
    approval_id: str | None = None

    @property
    def allowed(self) -> bool:
        return self.status == "allowed"


class SecurityManager:
    """Central policy gate, workspace boundary, approval queue and security audit."""

    APPROVAL_TTL_MINUTES = 5
    TOOL_POLICIES: dict[str, dict[str, str]] = {
        "desktop_agent_status": {"risk": "safe", "decision": "Чтение состояния подключённых desktop/video engines"},
        "uiax_engine_status": {"risk": "safe", "decision": "Чтение состояния локального UIA-X accessibility backend"},
        "uiax_process_list": {"risk": "sensitive", "decision": "Чтение списка окон и процессов через локальный UIA-X"},
        "uiax_select_window": {"risk": "sensitive", "decision": "Выбор окна для последующих операций UIA-X"},
        "uiax_inspect": {"risk": "sensitive", "decision": "Чтение дерева доступных элементов окна через UIA-X"},
        "uiax_get_text": {"risk": "sensitive", "decision": "Чтение текста выбранного UIA-элемента"},
        "uiax_invoke": {"risk": "dangerous", "decision": "Активация UI-элемента через UIA-X требует одноразового подтверждения"},
        "uiax_set_value": {"risk": "dangerous", "decision": "Изменение значения UI-поля через UIA-X требует одноразового подтверждения"},
        "uiax_send_keys": {"risk": "dangerous", "decision": "Ввод клавиш в окно через UIA-X требует одноразового подтверждения"},
        "uiax_mouse_click": {"risk": "dangerous", "decision": "Щелчок мышью через UIA-X требует одноразового подтверждения"},
        "desktop_observe": {"risk": "sensitive", "decision": "Локальное наблюдение рабочего стола с записью в аудит"},
        "desktop_act": {"risk": "dangerous", "decision": "Управление рабочим столом через DeskDive; требуется одноразовое подтверждение Олега и локальные барьеры DeskDive"},
        "video_engine_status": {"risk": "safe", "decision": "Проверка готовности локального Video Agent runtime"},
        "openclaw_gateway_status": {"risk": "safe", "decision": "Read-only health check локального OpenClaw Gateway; запрашивается только operator.read"},
        "get_current_datetime": {"risk": "safe", "decision": "Разрешено без подтверждения"},
        "tool_execution_reconciliation": {"risk": "dangerous", "decision": "Разрешение неоднозначного результата внешней операции требует отдельного подтверждения пользователя."},
        "search_notes": {"risk": "safe", "decision": "Разрешено, действие журналируется"},
        "knowledge_search": {"risk": "safe", "decision": "Read-only поиск по фактам и документам first-party Knowledge Core; результат ограничен и журналируется"},
        "knowledge_graph_search": {"risk": "safe", "decision": "Read-only поиск сущностей и уже сохранённых связей Knowledge Core; новые связи не создаются"},
        "knowledge_conflicts_list": {"risk": "safe", "decision": "Read-only просмотр открытых конфликтов фактов Knowledge Core; разрешение конфликтов не выполняется"},
        "list_agent_tasks": {"risk": "safe", "decision": "Разрешено, действие журналируется"},
        "calculate": {"risk": "safe", "decision": "Разрешена только арифметика"},
        "create_note": {"risk": "sensitive", "decision": "Разрешено, запись в аудит"},
        "create_agent_task": {"risk": "sensitive", "decision": "Разрешено, запись в аудит"},
        "create_agent_plan": {"risk": "sensitive", "decision": "Сохранение проверенного многошагового плана в SQLite; без выполнения шагов"},
        "inspect_agent_plan": {"risk": "safe", "decision": "Чтение статуса плана и checkpoint-ов"},
        "resolve_agent_plan_step": {"risk": "dangerous", "decision": "Разрешение неоднозначного шага после сбоя; повтор или отметка о выполнении требуют одноразового подтверждения"},
        "execute_agent_plan": {"risk": "sensitive", "decision": "Выполнение сохранённого плана; опасные дочерние действия отдельно требуют подтверждения"},
        "cancel_agent_plan": {"risk": "sensitive", "decision": "Остановка явно запущенного плана по запросу пользователя на безопасной границе шага"},
        "start_continuous_session": {"risk": "sensitive", "decision": "Запуск непрерывной сессии только по явно поставленной пользователем цели; все дочерние инструменты повторно проверяются политикой"},
        "inspect_continuous_session": {"risk": "safe", "decision": "Чтение сохранённого состояния непрерывной сессии"},
        "pause_continuous_session": {"risk": "sensitive", "decision": "Пауза сессии на безопасной границе дочернего плана"},
        "resume_continuous_session": {"risk": "sensitive", "decision": "Возобновление сессии без обхода восстановления и подтверждений"},
        "cancel_continuous_session": {"risk": "sensitive", "decision": "Отмена сессии и запрос безопасной остановки активного дочернего плана"},
        "list_workspace_files": {"risk": "safe", "decision": "Чтение списка файлов только внутри рабочей папки Олега; служебные и секретные каталоги исключены"},
        "read_workspace_file": {"risk": "safe", "decision": "Чтение разрешённых текстовых файлов только внутри рабочей папки; секреты редактируются или блокируются"},
        "search_workspace_text": {"risk": "safe", "decision": "Поиск текста только в разрешённых текстовых файлах рабочей папки"},
        "check_python_syntax": {"risk": "safe", "decision": "Компиляционная проверка Python без выполнения кода и без записи .pyc"},
        "workspace_git_status": {"risk": "safe", "decision": "Read-only git status внутри рабочей папки; внешние diff/hooks отключены"},
        "workspace_git_diff": {"risk": "safe", "decision": "Read-only git diff внутри рабочей папки; внешний diff/textconv отключены"},
        "run_workspace_tests": {"risk": "dangerous", "decision": "Запуск тестового кода проекта; требуется одноразовое подтверждение пользователя"},
        "get_workspace_directory": {"risk": "safe", "decision": "Чтение текущей настроенной рабочей папки"},
        "set_workspace_directory": {"risk": "dangerous", "decision": "Изменение границы доступа к файлам; требуется одноразовое подтверждение пользователя"},
        "create_reminder": {"risk": "sensitive", "decision": "Разрешено, запись в аудит"},
        "open_application": {"risk": "sensitive", "decision": "Разрешён только запуск программ из allow-list"},
        "open_known_folder": {"risk": "sensitive", "decision": "Разрешены только стандартные папки пользователя и workspace"},
        "open_path": {"risk": "sensitive", "decision": "Только существующие документы/папки в разрешённых каталогах"},
        "create_directory": {"risk": "sensitive", "decision": "Создание папок только в рабочей папке Олега и стандартных папках пользователя; запись в аудит"},
        "write_file": {"risk": "sensitive", "decision": "Запись UTF-8 текстовых файлов только в рабочей папке Олега и стандартных папках пользователя; существующие файлы не перезаписываются без явного флага"},
        "open_url": {"risk": "sensitive", "decision": "Только HTTP(S), открытие в браузере по умолчанию"},
        "list_windows": {"risk": "safe", "decision": "Разрешено читать заголовки видимых окон"},
        "focus_window": {"risk": "sensitive", "decision": "Разрешено переключение на однозначно найденное окно"},
        "minimize_window": {"risk": "sensitive", "decision": "Разрешено сворачивание окна"},
        "maximize_window": {"risk": "sensitive", "decision": "Разрешено разворачивание окна"},
        "restore_window": {"risk": "sensitive", "decision": "Разрешено восстановление окна"},
        "inspect_window_controls": {"risk": "safe", "decision": "Разрешено читать имена видимых UIA-элементов; значения полей не читаются"},
        "set_desktop_text": {"risk": "sensitive", "decision": "Разрешено изменять только явно выбранное Edit-поле; парольные поля запрещены"},
        "activate_desktop_control": {"risk": "dangerous", "decision": "Активация элементов интерфейса всегда требует подтверждения"},
        "click_desktop_control": {"risk": "dangerous", "decision": "Физический щелчок мышью по элементу интерфейса требует одноразового подтверждения"},
        "press_desktop_key": {"risk": "dangerous", "decision": "Ввод клавиши или сочетания клавиш в окно требует одноразового подтверждения"},
        "open_controlled_browser": {"risk": "sensitive", "decision": "Разрешён запуск изолированного профиля Playwright Chromium"},
        "navigate_controlled_browser": {"risk": "sensitive", "decision": "Разрешена навигация только HTTP(S)"},
        "inspect_controlled_browser_page": {"risk": "safe", "decision": "Разрешено читать видимый текст текущей страницы по запросу"},
        "list_controlled_browser_elements": {"risk": "safe", "decision": "Разрешено перечислять доступные имена элементов; значения полей и пароли не читаются"},
        "fill_controlled_browser_field": {"risk": "sensitive", "decision": "Разрешено заполнение явно выбранного непарольного поля без отправки формы"},
        "click_controlled_browser_link": {"risk": "sensitive", "decision": "Разрешено открытие однозначной HTTP(S)-ссылки"},
        "click_controlled_browser_button": {"risk": "dangerous", "decision": "Нажатие кнопки страницы всегда требует явного подтверждения"},
        "figma_engine_status": {"risk": "safe", "decision": "Чтение состояния локального Figma bridge"},
        "figma_rest_get_file": {"risk": "safe", "decision": "Read-only запрос метаданных Figma REST API"},
        "figma_get_document_summary": {"risk": "safe", "decision": "Чтение структуры текущего документа Figma"},
        "figma_create_frame": {"risk": "dangerous", "decision": "Создание фрейма в открытом документе Figma с записью в аудит"},
        "figma_create_text": {"risk": "dangerous", "decision": "Создание текстового слоя в открытом документе Figma с записью в аудит"},
        "figma_create_rectangle": {"risk": "dangerous", "decision": "Создание фигуры в открытом документе Figma с записью в аудит"},
        "get_explainer_video_guide": {"risk": "safe", "decision": "Чтение локального руководства Video Agent"},
        "create_explainer_video_project": {"risk": "sensitive", "decision": "Создание папки проекта видео внутри настроенной рабочей папки с записью в аудит"},
        "save_explainer_video_scenarios": {"risk": "sensitive", "decision": "Сохранение 2–5 альтернатив сценария внутри видеопроекта с записью в аудит"},
        "inspect_explainer_video_scenarios": {"risk": "safe", "decision": "Чтение сохранённых сценарных альтернатив и статуса выбора"},
        "select_explainer_video_scenario": {"risk": "sensitive", "decision": "Фиксация конкретного варианта, явно выбранного пользователем, и обновление локальной раскадровки"},
        "validate_explainer_video_storyboard": {"risk": "safe", "decision": "Read-only проверка целостности выбранной раскадровки и передачи озвучки перед генерацией кода"},
        "generate_explainer_video_animation_code": {"risk": "sensitive", "decision": "Создание сценарно-привязанного film.mjs и sound.mjs внутри видеопроекта; не выполняет код и не запускает рендер"},
        "read_explainer_video_project_file": {"risk": "sensitive", "decision": "Чтение конкретного allowlisted UTF-8 файла видеопроекта для анализа; путь и symlink ограничены рабочей папкой"},
        "write_explainer_video_project_file": {"risk": "sensitive", "decision": "Запись только разрешённых файлов внутри существующего видеопроекта с записью в аудит"},
        "render_explainer_video": {"risk": "dangerous", "decision": "Выполнение кода анимации в Node.js 26 permission sandbox; требуется одноразовое подтверждение"},
        "inspect_explainer_video_project": {"risk": "safe", "decision": "Чтение файлов и результатов видеопроекта без выполнения кода"},
        "list_explainer_video_projects": {"risk": "safe", "decision": "Чтение списка локальных видеопроектов"},
        "read_file": {"risk": "sensitive", "decision": "Пока отключено; при подключении — только рабочая папка"},
        "delete_file": {"risk": "dangerous", "decision": "Не подключено; при добавлении — подтверждение"},
        "run_shell": {"risk": "dangerous", "decision": "Не подключено; при добавлении — подтверждение"},

        "list_skills": {"risk": "safe", "decision": "Чтение декларативного каталога встроенных навыков"},
        "set_skill_enabled": {"risk": "sensitive", "decision": "Изменение локального состояния включения навыка; выключенный skill блокирует связанные инструменты"},
        "google_workspace_status": {"risk": "safe", "decision": "Проверка статуса OAuth Gmail/Calendar без чтения содержимого"},
        "google_workspace_connect": {"risk": "dangerous", "decision": "Запуск OAuth-подключения только по явному запросу пользователя"},
        "google_calendar_list_events": {"risk": "sensitive", "decision": "Чтение личных событий календаря с записью в аудит"},
        "google_calendar_create_event": {"risk": "dangerous", "decision": "Создание внешнего события календаря требует одноразового подтверждения"},
        "gmail_search_messages": {"risk": "sensitive", "decision": "Чтение заголовков и сниппетов писем с записью в аудит"},
        "gmail_create_draft": {"risk": "dangerous", "decision": "Создание черновика письма требует одноразового подтверждения; отправка не выполняется"},

        "photoshop_engine_status": {"risk": "safe", "decision": "Чтение состояния Photoshop и активного документа"},
        "photoshop_create_document": {"risk": "dangerous", "decision": "Создание нового документа Photoshop требует одноразового подтверждения"},
        "photoshop_add_text_layer": {"risk": "dangerous", "decision": "Изменение активного документа Photoshop требует одноразового подтверждения"},
        "photoshop_save_document": {"risk": "dangerous", "decision": "Сохранение нового PSD внутри workspace требует одноразового подтверждения; перезапись запрещена"},
        "send_email": {"risk": "dangerous", "decision": "Не подключено; при добавлении — подтверждение"},
        "publish_post": {"risk": "dangerous", "decision": "Не подключено; при добавлении — подтверждение"},
    }
    SECRET_KEY_MARKERS = ("token", "password", "passwd", "secret", "api_key", "apikey", "authorization", "cookie")

    def __init__(
        self, db: Database, event_bus: EventBus | None = None,
        workspace_dir: str | Path | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus or EventBus()
        default_dir = Path(workspace_dir) if workspace_dir else get_data_dir() / "workspace"
        stored = self.db.get_setting("security_workspace", str(default_dir))
        self._workspace_dir = Path(stored).expanduser().resolve()
        if not self.db.get_setting("security_workspace"):
            self.db.set_setting("security_workspace", str(self._workspace_dir))

    @property
    def workspace_dir(self) -> Path:
        return self._workspace_dir

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    @classmethod
    def _arguments_hash(cls, arguments: dict[str, Any]) -> str:
        canonical = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _redact(cls, value: Any, key: str = "") -> Any:
        key_lower = key.casefold()
        if any(marker in key_lower for marker in cls.SECRET_KEY_MARKERS):
            return "[скрыто]"
        if isinstance(value, dict):
            return {str(k): cls._redact(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [cls._redact(item) for item in value[:30]]
        if isinstance(value, str):
            return value[:240] + ("…" if len(value) > 240 else "")
        if isinstance(value, (int, float, bool)) or value is None:
            return value
        return str(value)[:240]

    def record_audit(
        self, action: str, resource: str = "", risk_level: str = "safe", decision: str = "allowed",
        reason: str = "", correlation_id: str = "", details: dict[str, Any] | None = None,
        actor: str = "agent",
    ) -> str:
        safe_details = self._redact(details or {})
        audit_id = self.db.add_security_audit(
            actor=actor, action=action, resource=resource, risk_level=risk_level,
            decision=decision, reason=reason, correlation_id=correlation_id,
            details=safe_details if isinstance(safe_details, dict) else {"value": safe_details},
        )
        self.event_bus.publish(AppEvent(
            "security.audit_recorded", "security_manager",
            {"audit_id": audit_id, "action": action, "resource": resource,
             "risk_level": risk_level, "decision": decision},
            "high" if risk_level == "dangerous" else "normal", correlation_id=correlation_id or str(uuid4()),
        ))
        return audit_id

    def authorize_tool(
        self, tool_name: str, arguments: dict[str, Any], correlation_id: str = "",
    ) -> AuthorizationDecision:
        policy = self.TOOL_POLICIES.get(tool_name)
        if policy is None:
            reason = "Для инструмента нет явной политики безопасности; по умолчанию доступ запрещён."
            self.record_audit("tool_authorization", tool_name, "dangerous", "denied", reason,
                              correlation_id, {"argument_keys": sorted(arguments)})
            return AuthorizationDecision("denied", "dangerous", reason)

        risk = policy["risk"]
        argument_keys = sorted(str(key) for key in arguments.keys())
        if risk != "dangerous":
            decision = "allowed"
            reason = "Инструмент разрешён политикой безопасности."
            self.record_audit("tool_authorization", tool_name, risk, decision, reason,
                              correlation_id, {"argument_keys": argument_keys})
            return AuthorizationDecision("allowed", risk, reason)

        args_hash = self._arguments_hash(arguments)
        now = self._utc_now()
        approved = self.db.find_approval_by_hash(args_hash, ("approved",), tool_name)
        if approved:
            try:
                still_valid = datetime.fromisoformat(approved["expires_at"]) > now
            except (TypeError, ValueError):
                still_valid = False
            if still_valid and approved["tool_name"] == tool_name:
                consumed = self.db.resolve_approval_request(
                    approved["id"], "consumed", expected_status="approved",
                )
                if consumed:
                    reason = "Одноразовое подтверждение пользователя применено к совпадающему вызову."
                    self.record_audit("tool_authorization", tool_name, risk, "allowed", reason,
                                      correlation_id, {"approval_id": approved["id"], "argument_keys": argument_keys})
                    return AuthorizationDecision("allowed", risk, reason, approved["id"])
            if not still_valid:
                self.db.resolve_approval_request(approved["id"], "expired", expected_status="approved")

        pending = self.db.find_approval_by_hash(args_hash, ("pending",), tool_name)
        if pending and pending["tool_name"] == tool_name:
            approval_id = pending["id"]
        else:
            approval_id = str(uuid4())
            self.db.create_approval_request(
                request_id=approval_id, created_at=now.isoformat(),
                expires_at=(now + timedelta(minutes=self.APPROVAL_TTL_MINUTES)).isoformat(),
                tool_name=tool_name, arguments_hash=args_hash,
                arguments_preview=self._redact(arguments), risk_level=risk,
                reason="Опасное действие требует явного подтверждения в разделе «Безопасность».",
                correlation_id=correlation_id,
            )
        reason = "Ожидается подтверждение пользователя; действие не выполнялось."
        self.record_audit("tool_authorization", tool_name, risk, "approval_required", reason,
                          correlation_id, {"approval_id": approval_id, "argument_keys": argument_keys})
        return AuthorizationDecision("approval_required", risk, reason, approval_id)

    def resolve_approval(self, approval_id: str, approve: bool) -> bool:
        request = self.db.get_approval_request(approval_id)
        if not request or request["status"] != "pending":
            return False
        try:
            expired = datetime.fromisoformat(request["expires_at"]) <= self._utc_now()
        except (TypeError, ValueError):
            expired = True
        if expired:
            self.db.resolve_approval_request(approval_id, "expired")
            self.record_audit("approval_expired", request["tool_name"], "dangerous", "expired",
                              "Срок подтверждения истёк.", request["correlation_id"], {"approval_id": approval_id}, "user")
            return False
        status = "approved" if approve else "rejected"
        changed = self.db.resolve_approval_request(approval_id, status)
        if changed:
            self.record_audit(
                "approval_decision", request["tool_name"], "dangerous", status,
                "Пользователь подтвердил действие." if approve else "Пользователь отклонил действие.",
                request["correlation_id"], {"approval_id": approval_id}, "user",
            )
        return changed

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        pending = self.db.list_approval_requests("pending", 100)
        now = self._utc_now()
        for item in pending:
            try:
                if datetime.fromisoformat(item["expires_at"]) <= now:
                    self.db.resolve_approval_request(item["id"], "expired")
                    self.record_audit("approval_expired", item["tool_name"], "dangerous", "expired",
                                      "Срок подтверждения истёк.", item["correlation_id"],
                                      {"approval_id": item["id"]})
            except (TypeError, ValueError):
                self.db.resolve_approval_request(item["id"], "expired")
        return self.db.list_approval_requests("pending", 100)

    def set_workspace_dir(self, value: str | Path) -> Path:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            raise ValueError("Рабочая папка должна быть указана абсолютным путём.")
        resolved = candidate.resolve()
        if resolved == Path(resolved.anchor):
            raise ValueError("Нельзя использовать корень диска как рабочую папку.")
        resolved.mkdir(parents=True, exist_ok=True)
        if not resolved.is_dir():
            raise ValueError("Не удалось создать рабочую папку.")
        self._workspace_dir = resolved
        self.db.set_setting("security_workspace", str(resolved))
        self.record_audit("workspace_changed", str(resolved), "sensitive", "allowed",
                          "Пользователь изменил рабочую папку.", details={"workspace": str(resolved)}, actor="user")
        return resolved

    def resolve_workspace_path(self, relative_path: str | Path, *, must_exist: bool = False) -> Path:
        raw = str(relative_path).strip()
        if not raw:
            raise ValueError("Путь внутри рабочей папки не может быть пустым.")
        windows_path = PureWindowsPath(raw)
        local_path = Path(raw)
        if local_path.is_absolute() or windows_path.is_absolute() or windows_path.drive:
            raise ValueError("Разрешены только относительные пути внутри рабочей папки.")
        if ".." in local_path.parts or ".." in windows_path.parts:
            raise ValueError("Переход к родительским папкам запрещён.")
        base = self._workspace_dir.resolve()
        candidate = (base / local_path).resolve(strict=must_exist)
        try:
            candidate.relative_to(base)
        except ValueError as exc:
            raise ValueError("Путь выходит за пределы рабочей папки.") from exc
        if must_exist and not candidate.exists():
            raise ValueError("Файл или папка не найдены.")
        return candidate

    @classmethod
    def policy_rows(cls) -> list[dict[str, str]]:
        return [
            {"tool": tool, "risk": policy["risk"], "risk_label": RISK_LABELS[policy["risk"]],
             "decision": policy["decision"]}
            for tool, policy in cls.TOOL_POLICIES.items()
        ]
