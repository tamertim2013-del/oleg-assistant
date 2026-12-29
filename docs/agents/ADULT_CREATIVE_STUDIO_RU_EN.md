# Adult Creative Studio — архитектура / Architecture

**Статус / Status:** foundation specification and first local Blender scaffold added to source. No Blender render or Windows acceptance has been run.

## RU — Назначение

Adult Creative Studio — отдельная производственная зона Олега для художественного взрослого контента с однозначно совершеннолетними персонажами. Первый поддерживаемый scope — чувственная/editorial эстетика и другие **неэксплицитные** сцены. Этот модуль не реализует генерацию откровенных сексуальных сцен.

Студия не зависит от облачного генератора по архитектуре: локальный backend строит сцену и запускает установленный пользователем Blender. Внешние image/video providers могут подключаться как необязательные адаптеры, если их правила и лицензии допускают задачу.

## Основной workflow

1. Создать вымышленного персонажа либо добавить референс при подтверждённом согласии.
2. Зафиксировать возраст и явное подтверждение совершеннолетия (18+).
3. Описать сцену: локация, настроение, гардероб, свет и камера.
4. Выбрать формат 16:9, 9:16 или 1:1, разрешение и FPS.
5. Построить сцену локально или выбрать допустимый внешний provider.
6. Просмотреть тестовый кадр, внести правки и подтвердить финальный рендер.
7. Сохранить исходники сцены, manifest, изображения и параметры проекта.

## Локальный движок

### Blender / Python

В app/agents/adult_studio/blender.py добавлены:
- BlenderRenderRequest — параметры локального still-render;
- build_blender_scene_script() — детерминированный генератор стартовой студийной сцены;
- BlenderBackend — обнаружение уже установленного Blender и guarded background render.

Backend не скачивает Blender, не устанавливает зависимости и не запускает неизвестные скрипты. Выходной файл обязан оставаться внутри каталога проекта. Текущий scaffold создаёт студийную сцену с процедурным полностью одетым персонажем-блокингом, постаментом, камерой и источниками света. Геометрия собрана из базовых примитивов и предназначена для проверки пропорций и кадрирования; это не реалистичная человеческая модель.

### Следующие локальные движки

- Character pipeline: лицензированные базовые mesh/rig assets, параметры внешности, гардероб и сохранение identity.
- Geometry/material pipeline: Blender Python, процедурные материалы, волосы/ткань и управляемое освещение.
- Animation pipeline: риг, позы, keyframes; motion capture — только при наличии прав на исходник.
- Video pipeline: Blender animation render + FFmpeg mux/encode; Remotion/Three.js для графических и web-based сцен.
- Asset library: локальный каталог моделей, материалов, текстур, лицензий и контрольных сумм.

## Безопасность и согласие

- Персонажи должны быть однозначно совершеннолетними; возраст нельзя выводить только из внешности.
- Референсы реальных людей допустимы только при подтверждённом согласии и правах на использование.
- Не создавать интимные изображения реального человека без его согласия.
- Не использовать несовершеннолетних или персонажей с неопределённым возрастом.
- Неэксплицитная область — единственная область генерации, реализуемая этим модулем.
- Метаданные safety gate не являются полноценным семантическим анализатором изображения; каждый подключаемый provider обязан отдельно соблюдать собственные ограничения.
- Локальные файлы и референсы по умолчанию остаются в рабочем каталоге пользователя; автоматическая публикация выключена.

## Текущее состояние

- Typed models for projects, adult personas, reference source, scenes and output format: added.
- Metadata validation for adult age, age verification, reference consent and non-explicit scene scope: added.
- Local Blender executable discovery and guarded still-render runner: added.
- Deterministic Blender studio-scene scaffold: added.\n- Procedural, fully clothed character blockout with configurable height, shoulder/hip proportions and material palette: added and integrated into the scene scaffold.
- Tests: authored, not executed.
- Blender runtime, realistic human character creation, rigging, animation, video render, FFmpeg pipeline, UI and provider adapters: not implemented.

## EN — Purpose

Adult Creative Studio is a separate Oleg workspace for artistic adult-oriented content featuring clearly adult characters. The initial supported scope is sensual/editorial aesthetics and other **non-explicit** scenes. This module does not implement explicit sexual-scene generation.

The studio is designed not to depend on cloud generators. Its local backend builds a scene and invokes a Blender installation already provided by the user. External image/video providers remain optional adapters and may only be used where their policies and licenses allow the requested task.

## Workflow

1. Create a fictional persona or add a reference with confirmed consent.
2. Record age and explicit adult verification (18+).
3. Define scene setting, mood, wardrobe, lighting and camera.
4. Select 16:9, 9:16 or 1:1, then resolution and FPS.
5. Build locally or select an eligible external provider.
6. Review a preview, revise and approve final rendering.
7. Save scene sources, manifest, images and project settings.

## Local engine

The first Blender/Python layer provides a render request model, deterministic scene-script generation, local executable discovery and a guarded background still-render runner. It does not download Blender, install dependencies or execute arbitrary downloaded scripts. Output paths must remain inside the project directory.

The current scaffold creates a studio stage with a procedural, fully clothed character blockout, plinth, camera and lights. The character is assembled from primitive geometry for proportion and framing tests; it is not a realistic human model or photorealistic output.

## Safety and consent

- Characters must be clearly adults; age is never inferred from appearance alone.
- Real-person references require confirmed consent and usage rights.
- No intimate imagery of real people without consent.
- No minors or age-ambiguous characters.
- Non-explicit content is the only generation scope implemented by this module.
- Metadata checks are not a semantic image classifier; each provider must enforce its own policies.
- Local assets remain in the user's project workspace by default; automatic publishing is disabled.

## Current implementation status

Typed project/persona/scene models, age and consent validation, a deterministic Blender studio-scene scaffold, a configurable clothed character blockout, local Blender discovery and a guarded still-render runner are added. Tests are authored but not executed. Blender runtime validation, realistic character creation, rigging, animation, video render, FFmpeg pipeline, UI and provider adapters remain outstanding.
