# Photoshop integration / Интеграция Photoshop

## RU

В ветке feat/dev29-release-completion добавлен Windows Photoshop COM adapter, зарегистрированный в Agent Core.

### Поддерживаемые инструменты
- photoshop_engine_status — версия Photoshop и активный документ.
- photoshop_create_document — новый пустой RGB-документ; ширина/высота 1–12000 px, resolution 72–600.
- photoshop_add_text_layer — новый текстовый слой; размер шрифта 1–512 px.
- photoshop_save_document — сохранение активного документа только в PSD внутри workspace Олега. Существующий файл не перезаписывается.

Все операции изменения требуют одноразового подтверждения через SecurityManager. Произвольный ExtendScript от модели не принимается: движок формирует только фиксированные операции и экранирует пользовательские значения как JSON-строки.

### Условия проверки
- Windows с установленным Adobe Photoshop и зарегистрированным COM automation server.
- Photoshop запускается в интерактивной пользовательской сессии.
- Для сохранения заранее создать папку назначения внутри workspace Олега.
- Тесты guardrails добавлены, но не запускались. COM, версии Photoshop и реальные PSD-файлы требуют проверки на целевом ПК.

## EN

The feat/dev29-release-completion branch adds a Windows Photoshop COM adapter wired into Agent Core.

Supported tools:
- photoshop_engine_status — Photoshop version and active document.
- photoshop_create_document — new blank RGB document; width/height 1–12000 px, resolution 72–600.
- photoshop_add_text_layer — new text layer; font size 1–512 px.
- photoshop_save_document — save the active document as PSD only inside Oleg's workspace. Existing files are never overwritten.

All mutations require one-time SecurityManager approval. Arbitrary model-provided ExtendScript is not accepted; the engine emits fixed operations and JSON-escapes user values.

Acceptance requires Windows, installed Adobe Photoshop with COM automation registered, an interactive user session, and an existing destination folder inside Oleg's workspace. Guardrail tests are added but not executed; COM compatibility and real PSD output remain to be tested on the target PC.
