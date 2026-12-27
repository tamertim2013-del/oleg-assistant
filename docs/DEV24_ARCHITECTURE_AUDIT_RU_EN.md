# Аудит архитектуры dev24 / dev24 Architecture Audit

Дата / Date: 27.12.2026

> **Статус / Status:** предварительный архитектурный аудит по опубликованной ветке dev23 и журналу работ dev24. Исходники dev24 ещё не опубликованы в GitHub, поэтому выводы о новых модулях не являются независимым code review. / Preliminary architecture audit based on the published dev23 branch and the dev24 work log. The dev24 source changes are not yet published to GitHub, so findings about new modules are not an independent code review.

## 1. Область проверки / Scope

- Репозиторий / Repository: `tamertim2013-del/oleg-assistant`
- Проверенная база / Inspected baseline: `dev/4.2.0-dev23-dispatcher-ui`
- Commit: `53f5151827b3e3c3163b915bcb2678ec9f796648`
- Подготовительная ветка / Preparation branch: `dev/4.2.0-dev25-architecture-hardening`
- Последний известный локальный результат dev24: `pytest 215 passed, 2 skipped`; `compileall`, `node --check`, `git diff --check` — PASS. Эти результаты сообщены в ходе разработки, но не были повторно запущены в этой сессии. / Last reported local dev24 result: 215 passed, 2 skipped; compileall, node --check and git diff --check passed. These were reported during development but were not rerun in this session.

## 2. Подтверждено в опубликованной dev23 / Confirmed in published dev23

### Сильные стороны / Strengths

1. **Разделение плана и исполнения.** `AgentOrchestrator` валидирует шаги против каталога `ToolRegistry`; вложенное управление планами запрещено. Разрешения проверяются при исполнении, а не только при создании плана. / Plans are validated against ToolRegistry; nested plan-management calls are blocked; permissions are rechecked at execution time.
2. **Явное согласие на запуск.** Диспетчер подбирает только планы с `dispatcher_state=queued`; план, созданный в режиме «только план», сам по себе не запускается. / Only explicitly queued plans are dispatched.
3. **Персистентность.** Состояние очереди и checkpoints хранятся в SQLite. / Queue state and checkpoints are persisted in SQLite.
4. **Ограниченная параллельность.** Диспетчер создаёт ThreadPoolExecutor с ограничением числа одновременно исполняемых планов; конфигурация по умолчанию — один. / Concurrency is bounded; default is one active plan.
5. **Безопасная отмена и восстановление.** Есть отмена на границе шагов, блокировка неоднозначных interrupted/running шагов и тесты восстановления. / Cancellation occurs at step boundaries; ambiguous interrupted/running steps are blocked and tested.
6. **Проверяемость.** В dev23 опубликованы отдельные тесты очереди, отмены, восстановления и безопасной паузы. / Dispatcher behavior has dedicated tests.

### Замечания / Findings

- README на проверенной ветке всё ещё описывает dev5/dev6 и голографическую голову, хотя более поздняя продуктовая настройка отказалась от голограммы в пользу облака частиц. Документацию корня нужно привести к фактическому состоянию. / The branch README still describes dev5/dev6 and a holographic head; it must be aligned with the later particle-cloud direction.
- Документ `docs/CONCEPT_STATUS_RU.md` помечен как сверка сборки 2.1.0 и не является актуальным статусом 4.2.0. / The concept-status document is explicitly for 2.1.0 and is not a current 4.2.0 status report.
- Для dev23 отсутствует отдельная кнопка паузы в UI; это ранее зафиксировано как незавершённое. / A dedicated UI pause control is still not implemented.
- Сквозной GUI-сценарий browser research → document → artifact verification → user-approved open remains unverified. / The end-to-end GUI workflow remains unverified.
- Диспетчер должен иметь отдельные тесты повторного запуска после stop/start, закрытия во время активного инструмента, зависшего инструмента и согласованности состояния БД с UI. Это усиление матрицы тестов, а не утверждение о найденной ошибке. / Add tests for stop/start reuse, shutdown during active tools, hung tools and DB/UI state consistency. This is a test-coverage recommendation, not a confirmed defect.

## 3. Известные изменения dev24 / Known dev24 changes

По журналу работ в локальной ветке dev24 добавлены:
- DeskDive MCP client: `app/core/deskdive_client.py`.
- Video Agent engine: `app/skills/video_agent/engine.py`.
- Local voice pipeline: Piper Dmitri TTS + Whisper Small word alignment.
- Skill guide: `app/skills/video_agent/SKILL.md`.
- Новые ToolRegistry-инструменты для desktop observe/act/status и video project/render/inspect/list.
- Security policies для read-only, sensitive и dangerous операций; попытка принудительно исключить бинарные изображения из LLM tool output.
- Тесты Video Agent и ToolRegistry; сообщённый полный прогон — 215 passed, 2 skipped.

**Ограничение проверки / Audit limitation:** эти файлы не присутствуют в опубликованной dev23 ветке. Их актуальное содержимое, интеграционные вызовы и последние path/sandbox patches нельзя независимо проверить без публикации dev24 или восстановления доступа к рабочему каталогу. Не считать локальные smoke tests доказательством корректности финальной сборки. / These files are not present in the published dev23 branch. Their current contents, integration calls and final path/sandbox patches cannot be independently reviewed until dev24 is published or the workstation becomes available. Local smoke tests do not prove the packaged release works.

## 4. Критический риск упаковки / Critical packaging risk

В опубликованном `oleg.spec` включены web UI и Figma plugin, но нет явного включения следующих ресурсов, которые нужны новым интеграциям dev24:
- Node.js 26 runtime;
- FFmpeg/ffprobe и сопутствующие DLL;
- DeskDive executable;
- upstream renderer scripts `third_party/explainer-video/skills/make`;
- Canvas cache/resources;
- Python voice runtime и его зависимости.

Кроме того, локальная папка `tools/video-python` по журналу диагностики использует абсолютный путь к базовой установке Python 3.12 на машине разработчика. Простое копирование такой venv не доказывает переносимость. / The local voice venv reportedly points to the developer workstation's absolute Python 3.12 path; copying it does not establish portability.

**Вывод:** сборка без явного runtime manifest и package smoke tests может успешно завершиться, но новые функции окажутся недоступны на целевой машине. / A successful PyInstaller build without a runtime manifest and package smoke tests may still ship unusable new features.

## 5. Рекомендуемая архитектурная граница / Recommended architecture boundary

Python/PySide6 остаётся главным управляющим ядром. DeskDive и Video Agent подключаются как optional engines через единый lifecycle/API contract:
- manifest: id, version, API version, runtime, capabilities, required assets, optional flag;
- start/stop/health;
- structured request/response with request_id and correlation_id;
- explicit timeout, cancellation and output-size limits;
- no implicit permission escalation;
- graceful degraded mode if an optional engine is missing.

Для DeskDive: все физические действия проходят через локальные confirmation gates и сохраняют приоритет ручного ввода пользователя. Для Video Agent: пользовательский сценарий исполняется только в ограниченном runtime; никаких произвольных shell-команд, неограниченного доступа к сети/файлам или передачи приватных данных сторонним сервисам. / DeskDive must preserve local confirmation and user-input priority. Video project code must run only in a constrained runtime, without arbitrary shell, unrestricted network/filesystem access or private-data uploads.

## 6. Итог аудита / Audit conclusion

- **Подтверждено / Confirmed:** published dev23 dispatcher/orchestrator baseline and its documented safety model.
- **Известно, но не перепроверено / Known but not independently verified:** dev24 DeskDive and Video Agent implementation; reported test results and local smoke tests.
- **Блокирует релиз / Release blockers:** dev24 source not on GitHub; PyInstaller runtime packaging incomplete in published spec; Python voice environment portability unresolved; end-to-end packaged smoke tests not run.
- **Следующее действие / Next action:** restore/publish dev24 source as the integration base, then apply the dev25 hardening plan. Do not merge this docs-only preparation branch into main as a release.
