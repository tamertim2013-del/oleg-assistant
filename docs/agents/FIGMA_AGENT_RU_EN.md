# Figma Agent — спецификация / Specification

**Приоритет:** обязательный пользовательский минимум Олега.  
**Статус:** требования зафиксированы; реализация и Windows acceptance не подтверждены.

## RU — Пользовательский сценарий: фото товара → карточка товара

Пользователь отправляет **фотографию товара**. Это основной обязательный вход. Олег не требует от пользователя готовый макет, дизайн-концепцию или промпт.

### 1. Анализ товара и фотографии
Олег:
- определяет видимый тип товара, форму, цвет, материал и заметные особенности;
- отделяет визуально подтверждаемые свойства от неизвестных характеристик;
- оценивает качество исходного фото, ракурс, фон, освещение, разрешение и пригодность для композиции;
- сохраняет товар узнаваемым: не меняет модель, геометрию, количество предметов, маркировку и существенные детали;
- определяет, какие сведения нельзя достоверно вывести из изображения.

Если название, бренд, размер, состав, комплектация, гарантия или преимущества не читаются/не подтверждены, Олег не выдумывает их. Он может запросить краткие данные, но сначала должен подготовить визуальный черновик на основе имеющейся фотографии.

### 2. Создание карточки по принципу «Айдентика»
Олег самостоятельно разрабатывает коммерческую композицию карточки товара в духе автоматизированных сервисов создания инфографики для маркетплейсов: анализ исходника, визуальная концепция, фон, акценты, инфографика и готовый экспорт. Это функциональный ориентир, а не копирование чужого интерфейса или шаблонов.

Карточка может включать:
- крупное реалистичное изображение товара;
- подходящий тематический фон и композицию;
- заголовок и короткое позиционирование;
- 2–4 визуальных преимущества, только если они подтверждены пользователем или источником;
- пиктограммы, выноски, декоративные элементы и типографическую иерархию;
- брендовые цвета/логотип, если они предоставлены;
- безопасные поля и читаемость на мобильном экране.

Олег выбирает визуальную концепцию автоматически. Для товара, где уместны несколько подходов, может предложить варианты оформления, но не перекладывает на пользователя всю дизайнерскую работу.

### 3. Результат
Минимальный deliverable:
- готовая карточка товара в PNG и/или JPG высокого разрешения;
- исходный редактируемый макет в Figma (страница/frame/layers), если доступен Figma provider;
- краткий отчёт: использованные утверждения, что подтверждено, какие поля оставлены без выдуманных характеристик;
- при необходимости дополнительные слайды/варианты размеров для выбранной площадки.

По умолчанию создаётся универсальный вертикальный макет 4:5 с безопасными полями; при известной площадке Олег выбирает её актуальные размеры и ограничения. Размеры и требования маркетплейса должны проверяться по текущей документации, а не угадываться.

### 4. Работа через Figma
- Figma provider проверяет подключение и доступные возможности.
- Олег создаёт документ/страницу/frame и отдельные слои: фон, фото товара, заголовок, тексты, пиктограммы, декоративные элементы.
- Сохраняет редактируемую структуру, а не только загружает плоскую картинку, если API позволяет.
- Экспортирует frame и проверяет результат по скриншоту.
- Если Figma не подключена, Олег всё равно должен уметь собрать PNG/JPG через локальный renderer; он честно сообщает, что редактируемый Figma-файл пока недоступен.

## Архитектура
- `ProductImageIntake`: проверка типа/размера файла, безопасное локальное хранение и checksum.
- `ProductVisualAnalysis`: описание видимых признаков и уверенности, без домысливания спецификаций.
- `ProductCardBrief`: категория, аудитория/площадка (если известна), формат, тексты и проверенные факты.
- `CardCompositionEngine`: сетка, фон, типографика, палитра, композиция и safe zones.
- `AssetGenerationProvider`: фон/декоративные ассеты; не изменяет товар без явного задания.
- `FigmaProvider`: создание файла/страницы/frame/layers, screenshot и export по фактическим возможностям API.
- `LocalCardRenderer`: резервная сборка PNG/JPG без Figma.
- `CardQualityGate`: разрешение, обрезка, читаемость, контраст, наложения, отсутствие неподтверждённых claims и соответствие safe zones.

## Безопасность и корректность
- Фото товара является пользовательским входным материалом; не отправлять его внешнему провайдеру без требуемого разрешения/настройки.
- Не добавлять ложные сертификаты, гарантии, скидки, характеристики, комплектацию, отзывы или рейтинги.
- Не подменять товар похожим объектом и не искажать его критичные особенности.
- Проверять права доступа к Figma-файлу; destructive operations требуют подтверждения.
- Токены и OAuth остаются в защищённом локальном хранилище.
- Сохранять исходное фото отдельно от обработанных версий.

## Логические инструменты
`product_image_inspect`, `product_facts_extract`, `product_card_brief_create`, `product_card_concept_generate`, `product_card_compose`, `figma_create_product_card`, `figma_export_product_card`, `product_card_validate`. Это целевые контракты, не утверждение, что инструменты уже реализованы.

## Критерии приёмки
1. Пользователь загружает одну фотографию товара без дополнительных дизайн-инструкций.
2. Олег создаёт визуальный анализ и самостоятельно выбирает композицию.
3. Карточка сохраняет узнаваемость и корректные детали исходного товара.
4. Неподтверждённые характеристики и маркетинговые claims не добавляются.
5. Экспортируется готовая PNG/JPG карточка высокого разрешения.
6. При подключённой Figma создаётся редактируемый файл с отдельными слоями и frame.
7. При недоступной Figma локальный renderer всё равно выдаёт готовое изображение.
8. Автоматические проверки контролируют размеры, safe zones, читаемость, обрезку и перекрытия.

## План реализации
1. Intake фотографии и ProductVisualAnalysis.
2. ProductCardBrief и шаблонные правила композиции.
3. Локальный renderer для многослойной карточки PNG/JPG.
4. Генерация/подбор фона и декоративных ассетов.
5. Figma adapter: создание документа и слоёв.
6. Экспорт, screenshot review и quality gate.
7. Дополнительные форматы маркетплейсов и пакетные карточки.

## EN — Product requirement

The user sends a **product photo** as the minimum input. Oleg analyzes only visible, supportable product attributes, preserves the actual product appearance, and autonomously designs a marketplace-style product card inspired by the workflow category of “Айдентика” (without copying its UI or templates). The card includes a polished composition, background, hierarchy, product image and only verified benefit callouts. Deliver a high-resolution PNG/JPG and, when Figma is connected, an editable Figma document with separate layers. If Figma is unavailable, a local renderer must still produce the image.

### Acceptance
- One product photo is sufficient to start.
- Oleg creates the design without requiring a user-written prompt.
- Product identity and critical details remain faithful to the source.
- No unsupported specs, discounts, ratings, certifications or claims are invented.
- PNG/JPG export passes size, safe-zone, legibility and clipping checks.
- Connected Figma receives an editable layered frame; local rendering is the fallback.


## Implementation log — 2026-12-28

**Implemented in source (not yet executed):**
- Added ProductCardSpec and a layered SVG composition template that can be imported into Figma.
- Added local PNG rasterization through the application's PySide6/QtSvg runtime.
- Added input validation for title, palette, dimensions and benefit count; user-provided text is XML-escaped. The source photo must be present beside the generated SVG under its original basename.

**Not implemented/verified yet:** automated vision analysis from a photo-only request, product-fact confidence/provenance, automatic copy/layout selection, Figma API document/frame/layer creation, PNG export verification and marketplace-specific quality gates. The current renderer needs a prepared ProductCardSpec; it does not yet infer product details from the photo. Tests are authored but not executed; no Windows acceptance or CI success is claimed.


## Implementation log — 2026-12-28 (local workflow increment)

**Added in source (not executed yet):**
- Added an end-to-end local workflow: validate/analyze one supplied photo, copy the original into the output package, and create an editable SVG product card.
- The SVG and source image are placed together so the relative image reference remains portable when the package is moved.
- Optional PNG export is available through the existing Qt SVG renderer; it is not required for SVG creation.
- Added tests for source-photo portability and for avoiding invented product benefits.

**Still pending:** a real vision-model adapter, automatic layout/copy refinement, direct Figma document/frame/layer creation, marketplace-specific templates and visual acceptance tests. The local SVG workflow does not claim that a Figma cloud file has been created.


## Implementation log — 2026-12-28 (local Ollama vision adapter)

**RU — Добавлено в исходный код (не запускалось):**
- Добавлен `OllamaProductPhotoAnalyzer`: он кодирует локальную фотографию в Base64 и передаёт её установленной vision-модели через существующий Ollama client.
- Endpoint ограничен loopback-адресами; фотография не отправляется во внешний облачный сервис этим адаптером.
- Ответ разбирается в `ProductPhotoAnalysis`; предусмотрены проверки пустого/некорректного JSON и confidence через существующую модель.
- Промпт запрещает выдумывать бренд, цену, сертификаты и характеристики, не подтверждаемые изображением.
- Добавлены тесты передачи изображения, разбора ответа, пустого результата и запрета удалённого endpoint.

**EN — Added in source (not executed):**
- Added `OllamaProductPhotoAnalyzer`: it Base64-encodes a local product photo and sends it to an installed vision-capable model through the existing Ollama client.
- The endpoint is restricted to loopback addresses; this adapter does not send the photo to an external cloud service.
- The response is parsed into `ProductPhotoAnalysis`, with empty/invalid JSON handling and confidence validation supplied by the existing model.
- The prompt prohibits inventing brands, prices, certifications or product specifications that are not supported by the image.
- Added tests for image transmission, response parsing, empty output and remote-endpoint rejection.


- Добавлена точка входа `create_product_card_with_local_ollama(photo, model, output_dir)`: фотография становится единственным обязательным входом для локального анализа и создания SVG-карточки.
- Added `create_product_card_with_local_ollama(photo, model, output_dir)`: the photo is the only required user input for local analysis and SVG card creation.

**Ограничения / Limitations:** a vision-capable Ollama model must be installed and selected; no model is downloaded or assumed to exist. The adapter does not yet verify whether the selected model supports images before inference. Direct Figma cloud document/layer creation and automated design quality checks remain pending. Tests are authored, not run.
