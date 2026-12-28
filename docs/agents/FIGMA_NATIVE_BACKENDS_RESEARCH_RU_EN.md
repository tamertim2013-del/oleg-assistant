# Native Figma and PSD backend research / Исследование нативных экспортёров Figma и PSD

**Status / Статус:** evidence-based implementation decision; no exporter is declared complete.

## RU

### Figma: выбранный путь — Plugin API

Официальная документация Figma разделяет Plugin API и REST API:
- Plugin API может в реальном времени создавать и изменять почти все аспекты текущего открытого файла.
- REST API подходит для автоматизированного чтения содержимого одного или многих файлов, но в основном read-only; запись ограничена отдельными ресурсами (например, comments, variables, dev resources).
- Плагин работает с открытым пользователем файлом. Для работы с другими файлами ему может понадобиться REST API.

Следовательно, корректная архитектура экспорта — не попытка сгенерировать закрытый бинарный .fig самостоятельно. Олег формирует переносимый document graph и пакет команд/данных, а пользователь запускает доверенный Oleg Figma Plugin в нужном документе. Плагин создаёт нативные Figma nodes: frames, groups, text, images, vector shapes, fills, strokes, masks и поддерживаемые effects. Затем он возвращает отчёт о созданных узлах и преобразованиях.

Ограничения должны быть отражены в capability matrix: доступность шрифтов, типы узлов, image bytes, маски, blend modes, эффекты, компоненты и свойства, которые API не позволяет записать или точно воспроизвести. Не обещать 100% fidelity до round-trip QA в Figma.

### PSD: не принимать Aspose.PSD FOSS как writer новых документов

Проверен новый MIT-проект Aspose.PSD FOSS for Python. Он умеет читать/сохранять PSD/PSB и менять ограниченный набор метаданных слоёв, но сам производитель прямо описывает его как metadata-focused reader/writer. Он не создаёт полноценную новую композицию с пиксельными данными, слоями и эффектами; mask/channel metadata в этой версии в основном read-only. Это полезный инспектор/валидатор, но не PSD backend для нашего требования.

psd-tools имеет ограниченную поддержку записи низкоуровневой структуры и базовых pixel layers/groups, однако его документация прямо перечисляет неподдерживаемые type/shape/smart-object edits, text editing, многие layer effects и font rendering. Поэтому он тоже не может быть единственным backend, гарантирующим наше требование.

### Решение по PSD

Не подключать ни одну из этих библиотек как готовый полноценный writer. Продолжить исследование PSD specification и writer-реализаций, затем создать proof-of-concept на небольшом документе:
- canvas + 3 pixel layers + group;
- прозрачность, opacity, visibility, blend mode;
- rasterized appearance overlay как отдельный слой, если эффект невозможно представить нативно;
- round-trip reopen in Photoshop/Photopea и сравнение composite;
- проверка структуры слоёв, масок и предупреждений.

Текст можно сохранять отдельным слоем-изображением только если пользователь принимает ограниченную редактируемость; это не равнозначно нативному Photoshop text layer и должно быть явно обозначено.

### Следующие этапы

1. Создать Oleg Figma Plugin: импорт document graph, создание нативных узлов в текущем файле, capability report.
2. Разработать PSD writer spike отдельно от основного приложения, с round-trip fixtures.
3. Только после тестов подключать backend к UI формата экспорта.
4. До этого момента Figma/PSD остаются недоступными для финального экспорта; JPEG/PNG — единственные подтверждённые реализации в текущем коде, без заявлений о Windows acceptance.

## EN

### Figma: use the official Plugin API

Figma's official documentation distinguishes Plugin API from REST API:
- Plugin API can create and modify almost every aspect of the currently open file in real time.
- REST API is suited to automated reading across files, but is largely read-only; write access is limited to selected resources such as comments, variables and dev resources.
- A plugin operates on the user's currently open file. Access to other files may require REST API.

Therefore, do not attempt to synthesize Figma's private binary .fig format. Oleg should build a portable document graph and a payload/command package. The user runs a trusted Oleg Figma Plugin in the target document; the plugin creates native Figma nodes (frames, groups, text, images, vector shapes, fills, strokes, masks and supported effects), then returns a report of created nodes and conversions.

A capability matrix must cover fonts, node types, image bytes, masks, blend modes, effects, components and properties that the API cannot write or faithfully reproduce. Do not promise full fidelity before round-trip QA in Figma.

### PSD: do not treat Aspose.PSD FOSS as a new-document writer

The newly released MIT-licensed Aspose.PSD FOSS for Python can read/save PSD/PSB and edit a limited set of layer metadata. Its publisher explicitly describes it as a metadata-focused reader/writer. It does not author a complete new composition with pixel data, layers and effects; mask/channel metadata is largely read-only in this build. It may be useful for inspection/validation, not as the required PSD creation backend.

psd-tools has limited low-level writing and basic pixel-layer/group operations, but its own documentation lists unsupported type/shape/smart-object edits, text editing, many layer effects and font rendering. It cannot alone guarantee our full-fidelity requirement.

### PSD decision

Do not adopt either library as a complete PSD writer. Continue PSD specification/writer research and build an isolated proof of concept:
- canvas + three pixel layers + group;
- transparency, opacity, visibility and blend mode;
- a rasterized appearance overlay as a separate layer when an effect cannot be represented natively;
- reopen in Photoshop/Photopea and compare the composite;
- validate layer structure, masks and warnings.

Text may be preserved as a separate image layer only if the user accepts limited editability; it is not equivalent to a native Photoshop text layer and must be disclosed.

### Next steps

1. Build the Oleg Figma Plugin to import the document graph and create native nodes in the current file, with a capability report.
2. Develop a PSD writer spike outside the main app with round-trip fixtures.
3. Connect backends to the export-format UI only after tests.
4. Until then, Figma/PSD are not available as final exports. JPEG/PNG remain the only implemented export formats in the current code; Windows acceptance is not claimed.
