# Олег 4.2.0-dev20

Дата: 26.12.2026

## TaskSpec — типизированный контракт задачи

- Добавлен `app/core/task_spec.py` с неизменяемой dataclass-моделью TaskSpec.
- Поля: goal, title, parameters, expected_artifact, constraints, risk_level, acceptance_criteria, schema_version, created_at.
- Добавлена валидация обязательной цели, длины полей, допустимого уровня риска и JSON-совместимости.
- Для существующих планов TaskSpec строится после валидации шагов.
- Выбранный стиль из Clarification Engine переносится в `parameters.style`.
- Ожидаемый артефакт классифицируется консервативно: document или execution_result.
- TaskSpec сохраняется в `agent_tasks.payload_json.task_spec`; новая таблица и миграция SQLite не требуются.
- `inspect_plan` возвращает TaskSpec; старые планы без сохранённого контракта поддерживаются через восстановление из plan checkpoint.
- Обновлён заголовок приложения до 4.2.0-dev20.

## Проверки

- Целевые тесты TaskSpec и AgentOrchestrator: 24 passed.
- Проверены JSON round-trip, валидация, объединение payload, сохранение после повторного открытия Database и обратная совместимость.
- Полный pytest: 198 passed, 2 skipped.
- Python compileall: PASS.
- JavaScript node --check: PASS.
- PyInstaller: сборка завершилась успешно в `dist_dev20/Олег/Олег.exe`.
- Smoke-тест: EXE оставался активным 12 секунд, создал окно с заголовком «Олег 4.2.0-dev20»; тестовый экземпляр закрыт.
- Размер EXE: 67 131 106 байт.
- SHA-256: `68BF30CB6A155C3D9D50F2AE48003CD80F4D76D9E1797B47CA3D1F38F62400DC`.

## Ограничения

- risk_level по умолчанию остаётся `unassessed`: универсальный классификатор риска действий ещё не внедрён.
- Ожидаемый артефакт выводится эвристически из цели; требуется расширение схемы TaskSpec и семантического анализа.
- Отдельное персистентное состояние уточнения и универсальный фоновый dispatcher пока не реализованы.
- Полный сценарий browser research → документ → проверка → предложение открыть в Блокноте ещё не выполнен.
