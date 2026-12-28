# Oleg Android Companion / Мобильный клиент Олега

Architecture and API details: [ANDROID_COMPANION_RU_EN.md](../docs/ANDROID_COMPANION_RU_EN.md).

## RU

Это исходный проект Android Companion (Kotlin + Jetpack Compose), не готовый APK. Минимальная версия включает сопряжение по одноразовому коду, TLS certificate pinning, защищённое хранение токена Android Keystore через EncryptedSharedPreferences, список диалогов, историю и отправку сообщений. Desktop и mobile используют общую блокировку на уровне процесса для каждого диалога.

### Сборка
1. Открой каталог `android/` в Android Studio (JDK 17, Android SDK 35).
2. Дождись синхронизации Gradle.
3. Подключи Android-телефон с включённой USB debugging или используй эмулятор.
4. Выполни Build → Build Bundle(s) / APK(s) → Build APK(s).

### Сопряжение
1. На Windows Олег должен запустить Mobile Gateway с TLS-сертификатом.
2. Компьютер и телефон должны быть в одной доверенной локальной сети.
3. В мобильном приложении введи HTTPS-адрес компьютера, SHA-256 отпечаток сертификата и одноразовый восьмизначный код, показанный Олегом.
4. После сопряжения токен хранится в зашифрованном Android-хранилище. Кнопка «Отключить» отзывает токен на сервере. В Windows-панели сопряжённые устройства отображаются отдельно; там можно отозвать потерянный телефон.

Не отключай TLS pinning и не используй HTTP. Не открывай порт шлюза в интернет. Android companion не получает прямого доступа к произвольным инструментам или файловой системе; вызовы действий проходят через обычный Agent Core и существующие approval rules.

### Текущие ограничения
- Ввод pairing-данных вручную; QR scanner ещё не добавлен.
- Базовый голосовой ввод через системное распознавание Android и переключатель опциональной озвучки ответов через Android TTS добавлены в исходники, но ещё не проверены на устройстве. Голосовой ввод запускает выбранный на телефоне сервис распознавания; его обработка и политика конфиденциальности определяются Android/поставщиком сервиса. Олег не принимает и не сохраняет аудиофайлы. Потоковая передача аудио, push-уведомления, синхронизация файлов и offline queue не реализованы.
- В интерфейсе MainWindow добавлена панель Безопасность → Android Companion: она запускает HTTPS-шлюз и показывает адрес, SHA-256 отпечаток и одноразовый код. Сертификат автоматически создаётся в LocalAppData и обновляется при изменении LAN IP.
- Шлюз привязывается только к обнаруженному приватному IPv4 LAN-интерфейсу, не к 0.0.0.0. Если Windows Firewall блокирует входящие подключения, разреши порт 8765 только для частной сети вручную. Приложение не меняет правила Firewall автоматически.
- Сертификат генерируется локально и pin-ится; нужно проверить hostname SAN для выбранного LAN IP.
- Сборка Gradle и запуск на физическом устройстве ещё не выполнялись.

## EN

Kotlin/Jetpack Compose Android source project. It includes one-time pairing, pinned TLS certificate trust, encrypted token storage, conversation listing/history and message sending. Open `android/` in Android Studio with JDK 17 and Android SDK 35, sync Gradle, then build an APK.

Pair only on a trusted LAN. Enter the desktop HTTPS URL, certificate SHA-256 fingerprint and one-time eight-digit code. The Android client reuses the same request ID when retrying an uncertain send; changing the message creates a new request. Never disable certificate pinning or expose the gateway to the public internet.

The desktop MainWindow exposes the Security → Android Companion controls for starting/stopping the HTTPS gateway, renewing the pairing code and revoking paired devices. The Android client currently uses manual entry of the HTTPS URL, certificate fingerprint and one-time code. Basic voice input delegates to the speech-recognition service configured on Android, and optional reply playback uses Android TextToSpeech; both are unverified on a physical device. Recognition processing and privacy are governed by the phone's selected service. Oleg's gateway does not receive or store raw audio. QR scanning, streamed audio, push notifications, offline queue and file sync are not implemented. Gradle/device acceptance is pending.
