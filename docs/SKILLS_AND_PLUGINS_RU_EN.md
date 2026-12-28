# Skills and Plugins / Навыки и плагины

## RU

В ветке feat/dev29-release-completion добавлен декларативный каталог встроенных навыков.

### Встроенные manifests
- desktop_agent
- video_agent
- figma
- photoshop
- google_workspace

Каждый manifest содержит имя, версию, описание, entrypoint, список связанных tool names и декларативные permissions. Manifest не исполняется и не импортирует код. SkillRegistry проверяет slug, дубли инструментов, разрешённые permission labels и containment файлов в каталоге skills.

### Инструменты Agent Core
- list_skills — список навыков, версия, описание, инструменты, permissions и enabled state.
- set_skill_enabled — включить/отключить навык.
- Отключённый навык блокирует все tool calls, привязанные к его manifest.
- Фактическое разрешение действий по-прежнему определяется SecurityManager; manifest не может сам выдать себе доступ.

### Что ещё не реализовано
- Marketplace и установка сторонних пакетов.
- Проверка подписей/происхождения внешних skill bundles.
- Автоматическое разрешение зависимостей и обновление версий.
- UI управления каталогом.

## EN

The feat/dev29-release-completion branch adds a declarative built-in skill catalog.

Manifests are provided for desktop_agent, video_agent, figma, photoshop and google_workspace. Each manifest declares its name, version, description, entrypoint, tool names and permission labels. Manifests are data only: they are never executed or imported. SkillRegistry validates names, duplicate tool ownership, permission labels and path containment.

Agent Core exposes list_skills and set_skill_enabled. Disabling a skill blocks all tool calls mapped to its manifest. SecurityManager remains the authority for actual access; a manifest cannot grant itself permissions.

Not implemented yet: third-party marketplace/install, bundle provenance/signature verification, dependency resolution, version updates and a dedicated management UI.
