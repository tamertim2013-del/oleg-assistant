# Android Companion architecture and API / Архитектура и API Android Companion

**Status / Статус:** Draft implementation in PR #22. Source code exists; backend tests, Android build, Windows LAN/TLS and physical-device acceptance have not been run.

## RU — архитектура

Android Companion is a native Kotlin + Jetpack Compose client. It does not connect to Ollama directly and does not receive a general-purpose tool API. All requests go through an opt-in HTTPS gateway hosted by the Windows Oleg process and then through the existing AgentRuntime/ToolRegistry/SecurityManager path.

### Network and pairing

- Gateway listens only on the discovered private IPv4 interface, TCP port 8765. It does not bind to 0.0.0.0.
- TLS uses a locally generated P-256 self-signed certificate. SAN includes localhost and the selected LAN IP. The app pins SHA-256 of the full DER leaf certificate and also retains normal hostname verification.
- The private key stays in %LOCALAPPDATA%\OlegAssistant\mobile_gateway\server-key.pem. The app never receives it.
- Pairing code is 8 digits, single-use, expires after 5 minutes, and allows at most 5 failed attempts per source IP. The desktop panel can issue a fresh code without restarting the server.
- Pairing returns a random per-device bearer token. SQLite stores only SHA-256(token), never the raw token. Tokens can be revoked from the phone or from the desktop paired-device list.
- The Android app stores the token, URL and certificate fingerprint using AndroidX EncryptedSharedPreferences backed by Android Keystore.
- Windows Firewall rules are not modified automatically. If required, allow TCP/8765 only on the Private network profile. Never port-forward this service to the public internet.

### API contract

All routes except status and pair require Authorization: Bearer <device-token>. Production server transport is HTTPS only.

| Method | Route | Purpose |
|---|---|---|
| GET | /v1/status | Minimal service status |
| POST | /v1/pair | Consume one-time code and register this device |
| GET | /v1/devices | List active paired devices |
| DELETE | /v1/devices/me | Revoke the current device token |
| GET | /v1/conversations | List recent conversations |
| POST | /v1/conversations | Create a conversation |
| GET | /v1/conversations/{id}/messages | Read conversation history |
| POST | /v1/messages | Send a message through AgentRuntime |

POST /v1/messages accepts a conversation ID, a unique request ID and text up to 12,000 characters. The request ID is bound to a hash of the exact conversation/text payload. A matching completed retry returns the prior answer; reuse with a different payload returns HTTP 409. Before model execution, the gateway atomically stores a `processing` idempotency record with the user message. If model/runtime execution raises an exception, the request is marked `interrupted`. On Gateway startup, leftover `processing` rows are also moved to `interrupted`. Because the runtime may already have executed external tool side effects, retrying the same request ID returns HTTP 409 and never replays the run. The user must inspect conversation history and deliberately submit a new message with a new request ID if another attempt is desired. This prevents automatic duplicate side effects; it does not provide exactly-once execution or roll back effects already performed. The regression test reconstructs Database and Gateway over the same SQLite file and verifies that a stale `processing` row is quarantined. The assistant message and transition to `completed` are committed in one SQLite transaction. The Android client persists the request ID, original conversation ID and exact text in Android's encrypted preferences before sending. After an uncertain network result or app process restart, the same request identity is restored and reused. If the server responds HTTP 409 with the specific interrupted-execution detail, the client clears the quarantined pending identity, preserves the text as an encrypted local draft and persists a fresh-submission marker across app restarts, explains that prior tool side effects may have occurred, and changes the action to an explicit “Новая попытка” (new request ID); it never labels that action as a retry of the old request. The draft and marker are cleared atomically when a new request identity is durably stored or when the device is unlinked. Other HTTP 409 responses (for example, an in-flight device/conversation conflict or request-ID payload mismatch) retain the pending identity and display the server detail; they are not misclassified as interrupted executions. While an uncertain request identity is pending, the message field is locked: the client never silently discards or mutates the original payload, because sending edited text under a new ID could duplicate external side effects. Editing becomes available again only after the request is completed or the server explicitly quarantines it as interrupted. While the fresh-submission marker is active, both keyboard edits and newly recognized speech are persisted back to the encrypted interrupted draft; a failed durable save is surfaced to the user. Concurrent requests from one paired device are serialized with HTTP 409 while a request is in flight, so the `(device_id, request_id)` idempotency key cannot race across two different conversations. A process-wide per-conversation lock is also shared by the desktop UI and mobile gateway, preventing simultaneous chat runs against the same history.

### Security boundaries / Границы безопасности

- **RU:** Все сопряжённые устройства считаются доверенными клиентами одного локального владельца Олега. Они используют общий список диалогов и могут читать историю любого существующего диалога. Разграничения доступа по устройствам или отдельным диалогам пока нет. Потерянное или больше не доверенное устройство необходимо отозвать. Все защищённые API-операции повторно проверяют токен под короткой блокировкой жизненного цикла устройства; операции чтения/создания завершают работу под этой блокировкой. Отправка сообщения считается принятой только после повторной проверки токена и фиксации `processing`-записи вместе с пользовательским сообщением. Поэтому если отзыв выигрывает гонку, новая операция не проходит к данным или обработке. После фиксации допуска уже принятое сообщение может завершиться после отзыва; AgentRuntime принудительно не прерывается, а побочные эффекты уже запущенных инструментов не откатываются. Блокировка не удерживается во время генерации модели.
- **EN:** All paired devices are trusted clients of the same local Oleg owner. They share the conversation list and can read any existing conversation history. Per-device or per-conversation access controls are not implemented yet. Revoke any lost or no-longer-trusted device. All authenticated API operations revalidate the token under a short per-device lifecycle gate; read/create operations complete while holding that gate. A chat message is admitted only after token revalidation and the durable `processing` record plus user message are committed. If revocation wins the race, the operation is denied before accessing data or starting processing. A message that has crossed this durable admission boundary may finish after revocation; AgentRuntime is not forcibly interrupted and side effects from tools already in progress are not rolled back. The gate is not held during model generation.

- No arbitrary tool invocation endpoint.
- No filesystem, shell, browser-control or desktop-control endpoint.
- No mobile endpoint to approve dangerous actions.
- Dangerous actions remain behind the existing desktop SecurityManager approval flow.
- No message bodies or tokens are written to gateway logs by application code.
- Pairing and token checks are performed server-side; token hashes are compared with constant-time comparison.
- Device revocation is immediate for subsequent authenticated requests. A request whose AgentRuntime execution had already started before revocation is not forcibly cancelled and may finish; revocation prevents new requests but is not a rollback mechanism for already-started tool side effects.

### Implemented vs remaining

**Implemented in source:** backend gateway, TLS identity generation, LAN binding, one-time pairing, device token lifecycle, conversation/chat endpoints, request idempotency, desktop start/stop/pairing panel, paired-device inventory/revocation, Android Compose chat UI, TLS pinning and encrypted token storage.

**Implemented in source but not verified on-device:** basic speech input via Android's system recognition activity and optional reply playback via Android TextToSpeech. This is not a streamed audio channel and depends on speech/TTS services available on the phone. Speech input is delegated to the Android-configured recognition service; its processing and privacy policy are determined by that provider. The Oleg gateway does not receive or store raw audio. **Not implemented or not verified:** QR scanner, streamed audio, push notifications, offline queue, file synchronization, multi-network interface selection, backend pytest, Android Gradle build, Windows firewall/TLS acceptance and real device pairing.

## EN — architecture

The native Kotlin/Jetpack Compose client communicates only with an opt-in HTTPS gateway hosted by the Windows desktop app. The gateway binds to a discovered private IPv4 interface and routes chat through the existing AgentRuntime, ToolRegistry and SecurityManager. It exposes no arbitrary tool, shell, filesystem or approval API.

Pairing uses a single-use 8-digit code (5-minute TTL, five failed attempts per source IP), a P-256 self-signed TLS certificate pinned by SHA-256 DER fingerprint, and a random per-device bearer token whose SHA-256 hash alone is stored in SQLite. Android stores credentials with Android Keystore-backed encrypted preferences. Desktop UI supports device inventory and revocation.

The API supports pairing, device listing/revocation, conversations, history and chat. Message request IDs are bound to payload hashes. Before model execution, the gateway atomically stores a `processing` idempotency record with the user message. Runtime exceptions mark the record `interrupted`; Gateway startup also quarantines leftover `processing` records. A retry with an interrupted request ID returns HTTP 409 because external tool side effects may already have occurred; the gateway never automatically replays an uncertain execution. The user must inspect history and deliberately submit a new message with a new request ID to try again. This avoids automatic duplicate side effects but does not guarantee exactly-once execution or rollback prior effects. The assistant message and transition to `completed` are committed in one SQLite transaction. The Android client persists the request ID, original conversation ID and exact text in Android Keystore-backed encrypted preferences before sending. It restores the same identity after an uncertain network result or app process restart; an interrupted request requires explicit resubmission rather than blind replay. While that fresh-submission state is active, both keyboard edits and speech-recognized additions are saved to the encrypted draft, with save failures surfaced to the user. Requests from one paired device are serialized while in flight, preventing concurrent reuse of one idempotency key across different conversations. Sensitive actions remain subject to desktop approval.

QR, streamed audio, push, offline queue, file sync, backend tests, Android build and real-device acceptance remain outstanding. Basic system speech input and optional Android TTS are present in source but still need device acceptance. Speech recognition is handled by the phone's configured service; raw audio is not sent to or stored by the Oleg gateway.
