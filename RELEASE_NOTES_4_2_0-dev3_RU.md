# Олег Desktop 4.2.0-dev3 — изменения

Дата: 25.12.2026

## Agent Core в чате

- Интегрированы create_agent_plan, inspect_agent_plan и execute_agent_plan.
- Многошаговые запросы разработки/автоматизации направляются через сохранённый план; после его создания AgentRuntime автоматически запускает выполнение, если пользователь не просил только план.
- Продолжение после approval также автоматизировано: inspect_agent_plan на запрос продолжения вызывает повторный запуск сохранённого плана.
- План ограничен 20 шагами; allow-list и схемы аргументов проверяются до сохранения.
- Состояние каждого шага сохраняется в SQLite checkpoint.
- Выполненные шаги не повторяются при продолжении.
- Опасные дочерние действия ставят план на паузу до подтверждения.
- Вложенное управление планами запрещено.
- list_agent_tasks возвращает task_id для продолжения из чата.

## Workspace Developer Tools

- list_workspace_files, read_workspace_file, search_workspace_text.
- check_python_syntax выполняет compile() в памяти без запуска проекта и записи .pyc.
- workspace_git_status и workspace_git_diff — read-only; внешние diff/textconv отключены.
- run_workspace_tests запускает фиксированный pytest command только после подтверждения, с временными USERPROFILE/LOCALAPPDATA/APPDATA/TEMP и отдельным Python cache directory.
- get_workspace_directory и set_workspace_directory; изменение корня требует опасного одноразового подтверждения.
- Пути ограничены workspace, symlink escape запрещён; секретные и служебные каталоги пропускаются, значения секретов в текстовых файлах редактируются.

## Безопасность

- Обычные workspace-операции не принимают произвольные shell-команды.
- Запуск тестов не является OS-level sandbox: тестовый код всё ещё может обращаться к файлам, доступным текущему пользователю. Подтверждение обязательно.
- После approval-required AgentRuntime возвращает статус ожидания, а не утверждение об успешном завершении.

## Проверки

- Python compileall: успешно.
- pytest: 155 passed, 2 skipped.
- Дополнительно проверены создание/просмотр/выполнение плана, блокировка рекурсивных планов, пауза и продолжение после approval, чтение/редактирование секретов, path traversal, read-only Git и изолированный запуск тестов.

## Что не входит в dev3

Полноценные GitHub/Cloudflare/deploy-адаптеры, Android, Photoshop Agent, sandbox внешних skills и полная end-to-end приёмка голоса/Chromium/UI Automation/Figma остаются следующими этапами. Это развитие Agent Core, но не завершение всей целевой концепции автономного агента.
