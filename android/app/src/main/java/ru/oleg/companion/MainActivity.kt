package ru.oleg.companion

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.Modifier
import androidx.compose.foundation.layout.imePadding
import androidx.compose.ui.unit.dp
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager
import java.util.Locale
import java.util.UUID
import java.util.concurrent.TimeUnit

private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()

private data class Conversation(val id: String, val title: String)
private data class ChatMessage(val role: String, val content: String)
private class ApiException(val statusCode: Int, message: String) : IllegalStateException(message)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme { OlegCompanionApp() } }
    }
}

@Composable
private fun OlegCompanionApp() {
    val context = LocalContext.current
    val prefs = remember {
        val key = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
        EncryptedSharedPreferences.create(
            context, "oleg_companion_secure",
            key, EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }
    var baseUrl by remember { mutableStateOf(prefs.getString("base_url", "") ?: "") }
    var fingerprint by remember { mutableStateOf(prefs.getString("fingerprint", "") ?: "") }
    var token by remember { mutableStateOf(prefs.getString("access_token", "") ?: "") }
    var pairingCode by remember { mutableStateOf("") }
    var deviceName by remember { mutableStateOf(android.os.Build.MODEL ?: "Android") }
    var status by remember { mutableStateOf("Подключи телефон к Олегу в локальной сети.") }
    var conversations by remember { mutableStateOf(listOf<Conversation>()) }
    var selectedConversation by remember { mutableStateOf("") }
    var messages by remember { mutableStateOf(listOf<ChatMessage>()) }
    // Persist an uncertain send identity so a process restart cannot turn a
    // retry into a duplicate chat message.
    var pendingRequestId by remember { mutableStateOf(prefs.getString("pending_request_id", null)) }
    var pendingRequestText by remember { mutableStateOf(prefs.getString("pending_request_text", null)) }
    var pendingConversationId by remember { mutableStateOf(prefs.getString("pending_conversation_id", null)) }
    var requiresNewRequestAfterInterruption by remember { mutableStateOf(prefs.getBoolean("requires_new_request_after_interruption", false)) }
    var draft by remember { mutableStateOf(pendingRequestText ?: (prefs.getString("interrupted_draft", "") ?: "")) }
    var busy by remember { mutableStateOf(false) }
    var speakReplies by remember { mutableStateOf(false) }
    var ttsReady by remember { mutableStateOf(false) }
    val tts = remember(context) {
        TextToSpeech(context) { result -> ttsReady = result == TextToSpeech.SUCCESS }
    }
    DisposableEffect(tts) {
        onDispose {
            tts.stop()
            tts.shutdown()
        }
    }
    val speechInput = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val recognized = result.data
                ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                ?.firstOrNull()
            if (!recognized.isNullOrBlank()) {
                val nextDraft = (draft + " " + recognized).trim().take(12_000)
                draft = nextDraft
                // Keep speech-recognized edits durable under the same interrupted-
                // request recovery rule as keyboard edits. A process death must
                // not discard dictated text while a fresh request ID is required.
                if (requiresNewRequestAfterInterruption) {
                    val saved = if (nextDraft.isBlank()) {
                        prefs.edit().remove("interrupted_draft").commit()
                    } else {
                        prefs.edit().putString("interrupted_draft", nextDraft).commit()
                    }
                    if (!saved) {
                        status = "Не удалось надёжно сохранить распознанный текст. Скопируй его перед закрытием приложения."
                    }
                }
            }
        }
    }
    val scope = rememberCoroutineScope()

    fun persistPendingRequest(id: String, text: String, conversationId: String): Boolean {
        // commit() is intentional: the request must not leave the device until
        // its retry identity is durably stored in encrypted preferences.
        return prefs.edit()
            .putString("pending_request_id", id)
            .putString("pending_request_text", text)
            .putString("pending_conversation_id", conversationId)
            .remove("interrupted_draft")
            .putBoolean("requires_new_request_after_interruption", false)
            .commit()
    }

    fun clearPendingRequest() {
        pendingRequestId = null
        pendingRequestText = null
        pendingConversationId = null
        prefs.edit()
            .remove("pending_request_id")
            .remove("pending_request_text")
            .remove("pending_conversation_id")
            .apply()
    }

    fun client(): OkHttpClient {
        val expected = fingerprint.replace(":", "").trim().lowercase()
        require(expected.matches(Regex("[0-9a-f]{64}"))) { "Неверный SHA-256 сертификата." }
        val trustManager = object : X509TrustManager {
            override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) = Unit
            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                require(!chain.isNullOrEmpty()) { "Сервер не предоставил TLS-сертификат." }
                val actual = MessageDigest.getInstance("SHA-256")
                    .digest(chain[0].encoded).joinToString("") { "%02x".format(it) }
                require(MessageDigest.isEqual(
                    actual.toByteArray(Charsets.US_ASCII),
                    expected.toByteArray(Charsets.US_ASCII),
                )) { "Отпечаток TLS-сертификата не совпадает. Подключение отклонено." }
            }
        }
        val ssl = SSLContext.getInstance("TLS")
        ssl.init(null, arrayOf<TrustManager>(trustManager), java.security.SecureRandom())
        return OkHttpClient.Builder()
            .sslSocketFactory(ssl.socketFactory, trustManager)
            .connectTimeout(10, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .readTimeout(210, TimeUnit.SECONDS)
            .callTimeout(220, TimeUnit.SECONDS)
            .build()
    }

    val pinnedHttpClient = remember(fingerprint) { runCatching { client() }.getOrNull() }

    fun api(path: String, method: String = "GET", body: JSONObject? = null, auth: Boolean = true): JSONObject {
        val secureClient = pinnedHttpClient ?: error("Укажи корректный SHA-256 отпечаток сертификата.")
        val normalized = baseUrl.trim().trimEnd('/')
        require(normalized.startsWith("https://")) { "Шлюз Олега должен использовать HTTPS." }
        val requestBuilder = Request.Builder().url(normalized + path)
            .header("Accept", "application/json")
        if (auth && token.isNotBlank()) requestBuilder.header("Authorization", "Bearer $token")
        val requestBody = body?.toString()?.toRequestBody(JSON_MEDIA)
        when (method) {
            "POST" -> requestBuilder.post(requestBody ?: "{}".toRequestBody(JSON_MEDIA))
            "DELETE" -> requestBuilder.delete()
            else -> requestBuilder.get()
        }
        secureClient.newCall(requestBuilder.build()).execute().use { response ->
            val raw = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                val detail = runCatching { JSONObject(raw).optString("detail") }.getOrDefault(raw)
                throw ApiException(response.code, detail.ifBlank { "HTTP ${response.code}" })
            }
            return if (raw.isBlank()) JSONObject() else JSONObject(raw)
        }
    }

    fun speakReply(text: String) {
        var remaining = text.trim()
        val chunks = mutableListOf<String>()
        while (remaining.length > 3_500) {
            val splitAt = remaining.lastIndexOf(' ', 3_500).takeIf { it > 0 } ?: 3_500
            chunks += remaining.substring(0, splitAt)
            remaining = remaining.substring(splitAt).trimStart()
        }
        if (remaining.isNotEmpty()) chunks += remaining
        chunks.forEachIndexed { index, chunk ->
            tts.speak(
                chunk,
                if (index == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD,
                null,
                "oleg-response-$index",
            )
        }
    }

    suspend fun refreshConversations() {
        val result = withContext(Dispatchers.IO) { api("/v1/conversations") }
        val list = result.optJSONArray("conversations") ?: JSONArray()
        conversations = (0 until list.length()).mapNotNull { i ->
            val item = list.optJSONObject(i) ?: return@mapNotNull null
            Conversation(item.optString("id"), item.optString("title", "Диалог"))
        }
        if (selectedConversation.isBlank() && conversations.isNotEmpty()) {
            selectedConversation = conversations.first().id
        }
    }

    suspend fun refreshMessages(id: String) {
        if (id.isBlank()) return
        val result = withContext(Dispatchers.IO) { api("/v1/conversations/$id/messages") }
        val list = result.optJSONArray("messages") ?: JSONArray()
        messages = (0 until list.length()).mapNotNull { i ->
            val item = list.optJSONObject(i) ?: return@mapNotNull null
            ChatMessage(item.optString("role"), item.optString("content"))
        }
    }

    LaunchedEffect(token) {
        if (token.isNotBlank()) {
            runCatching {
                refreshConversations()
                // The conversations endpoint returns only the latest 50 items.
                // Keep the durable retry identity even when its conversation is
                // outside that list; the direct history/send endpoint can resolve it.
                pendingConversationId?.let { retryConversation ->
                    selectedConversation = retryConversation
                }
            }.onFailure { status = "Нет соединения: ${it.message}" }
        }
    }
    LaunchedEffect(selectedConversation) {
        if (token.isNotBlank() && selectedConversation.isNotBlank()) {
            runCatching { refreshMessages(selectedConversation) }
                .onFailure { status = "Не удалось загрузить диалог: ${it.message}" }
        }
    }

    Surface(Modifier.fillMaxSize(), color = Color(0xFFF6F7F9)) {
        Column(Modifier.fillMaxSize().imePadding().padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Олег", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text(status, style = MaterialTheme.typography.bodySmall, color = Color.DarkGray)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Озвучивать ответы", style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.width(8.dp))
                Switch(checked = speakReplies, onCheckedChange = { enabled ->
                    speakReplies = enabled
                    if (!enabled) tts.stop()
                })
                if (speakReplies && !ttsReady) {
                    Text("TTS недоступен", style = MaterialTheme.typography.bodySmall, color = Color.DarkGray)
                }
            }
            if (token.isBlank()) {
                OutlinedTextField(baseUrl, { baseUrl = it }, label = { Text("HTTPS-адрес компьютера") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(fingerprint, { fingerprint = it }, label = { Text("SHA-256 сертификата") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(pairingCode, { pairingCode = it.filter(Char::isDigit).take(8) }, label = { Text("Одноразовый код") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(deviceName, { deviceName = it.take(48) }, label = { Text("Название телефона") }, modifier = Modifier.fillMaxWidth())
                Button(
                    enabled = !busy && pairingCode.length == 8,
                    onClick = {
                        scope.launch {
                            busy = true
                            try {
                                val result = withContext(Dispatchers.IO) {
                                    api("/v1/pair", "POST", JSONObject()
                                        .put("code", pairingCode).put("device_name", deviceName), auth = false)
                                }
                                token = result.getString("access_token")
                                prefs.edit().putString("base_url", baseUrl.trim().trimEnd('/'))
                                    .putString("fingerprint", fingerprint.replace(":", "").lowercase())
                                    .putString("access_token", token).apply()
                                status = "Телефон сопряжён с Олегом."
                                pairingCode = ""
                            } catch (e: Exception) { status = e.message ?: "Ошибка сопряжения" }
                            finally { busy = false }
                        }
                    }, modifier = Modifier.fillMaxWidth()
                ) { Text(if (busy) "Подключение…" else "Сопрячь телефон") }
            } else {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("Диалоги", fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.weight(1f))
                    TextButton(onClick = {
                        scope.launch {
                            busy = true
                            runCatching {
                                val created = withContext(Dispatchers.IO) {
                                    api("/v1/conversations", "POST", JSONObject().put("title", "Мобильный диалог"))
                                }
                                refreshConversations()
                                selectedConversation = created.getString("id")
                            }.onFailure { status = it.message ?: "Ошибка" }
                            busy = false
                        }
                    }) { Text("Новый +") }
                    TextButton(onClick = {
                        scope.launch {
                            runCatching { refreshConversations() }
                                .onFailure { status = it.message ?: "Ошибка обновления" }
                        }
                    }) { Text("Обновить") }
                    TextButton(onClick = {
                        scope.launch {
                            val remoteRevoke = runCatching {
                                withContext(Dispatchers.IO) { api("/v1/devices/me", "DELETE") }
                            }
                            prefs.edit().remove("access_token").remove("interrupted_draft")
                                .remove("requires_new_request_after_interruption").apply()
                            clearPendingRequest()
                            draft = ""
                            requiresNewRequestAfterInterruption = false
                            token = ""
                            conversations = emptyList()
                            messages = emptyList()
                            status = if (remoteRevoke.isSuccess) {
                                "Доступ этого телефона отозван."
                            } else {
                                "Локальный токен удалён. Если сервер доступен, отзови устройство в панели Олега."
                            }
                        }
                    }) { Text("Отключить") }
                }
                LazyRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    items(conversations) { conversation ->
                        FilterChip(
                            selected = selectedConversation == conversation.id,
                            onClick = { selectedConversation = conversation.id },
                            label = { Text(conversation.title) },
                        )
                    }
                }
                HorizontalDivider()
                LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(messages) { message ->
                        Surface(
                            color = if (message.role == "user") Color(0xFFE5EDFF) else Color.White,
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(message.content, Modifier.padding(12.dp))
                        }
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = draft, onValueChange = { value ->
                            val next = value.take(12_000)
                            draft = next
                            if (requiresNewRequestAfterInterruption) {
                                if (next.isBlank()) prefs.edit().remove("interrupted_draft").apply()
                                else prefs.edit().putString("interrupted_draft", next).apply()
                            }
                        },
                        // An uncertain request keeps its original ID and exact payload.
                        // Editing it silently would discard deduplication and could
                        // repeat external side effects under a new request ID.
                        enabled = !busy && pendingRequestId == null,
                        modifier = Modifier.weight(1f), placeholder = { Text("Сообщение Олегу…") },
                    )
                    TextButton(enabled = !busy, onClick = {
                        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ru-RU")
                            putExtra(RecognizerIntent.EXTRA_PROMPT, "Скажите сообщение для Олега")
                        }
                        runCatching { speechInput.launch(intent) }
                            .onFailure { status = "Распознавание речи недоступно: ${it.message}" }
                    }) { Text("🎙") }
                    Button(enabled = !busy && (draft.isNotBlank() || pendingRequestId != null) &&
                        (selectedConversation.isNotBlank() || pendingConversationId != null), onClick = {
                        val outgoing = pendingRequestText ?: draft.trim()
                        val requestId = pendingRequestId ?: UUID.randomUUID().toString()
                        val requestConversationId = pendingConversationId ?: selectedConversation
                        pendingRequestText = outgoing
                        pendingRequestId = requestId
                        pendingConversationId = requestConversationId
                        selectedConversation = requestConversationId
                        draft = ""
                        scope.launch {
                            busy = true
                            try {
                                val persisted = withContext(Dispatchers.IO) {
                                    persistPendingRequest(requestId, outgoing, requestConversationId)
                                }
                                check(persisted) {
                                    "Не удалось надёжно сохранить запрос для безопасного повтора. Отправка отменена."
                                }
                                val payload = JSONObject()
                                    .put("conversation_id", requestConversationId)
                                    .put("request_id", requestId)
                                    .put("text", outgoing)
                                val messageResult = withContext(Dispatchers.IO) {
                                    api("/v1/messages", "POST", payload)
                                }
                                val answer = messageResult.optString("response")
                                var speechWarning: String? = null
                                if (speakReplies && answer.isNotBlank()) {
                                    if (!ttsReady) {
                                        speechWarning = "Озвучка включена, но Android TTS ещё не готов."
                                    } else {
                                        val language = tts.setLanguage(Locale("ru", "RU"))
                                        if (language != TextToSpeech.LANG_MISSING_DATA &&
                                            language != TextToSpeech.LANG_NOT_SUPPORTED) {
                                            speakReply(answer)
                                        } else {
                                            speechWarning = "На устройстве нет русского голоса TTS."
                                        }
                                    }
                                }
                                if (selectedConversation == requestConversationId) {
                                    refreshMessages(requestConversationId)
                                }
                                clearPendingRequest()
                                requiresNewRequestAfterInterruption = false
                                status = speechWarning ?: "Ответ получен."
                            } catch (e: Exception) {
                                if (e is ApiException && e.statusCode == 409 && e.message.orEmpty().contains("Предыдущий запуск")) {
                                    // The server quarantined an uncertain execution.
                                    // A deliberate retry must use a fresh request identity.
                                    clearPendingRequest()
                                    val draftSaved = withContext(Dispatchers.IO) {
                                        prefs.edit()
                                            .putString("interrupted_draft", outgoing)
                                            .putBoolean("requires_new_request_after_interruption", true)
                                            .commit()
                                    }
                                    requiresNewRequestAfterInterruption = true
                                    draft = outgoing
                                    status = if (draftSaved) {
                                        "Предыдущий запуск прервался; некоторые действия могли уже выполниться. Проверь историю диалога. Текст сохранён на телефоне. Если повтор действительно нужен, нажми «Новая попытка» — Олег получит новый ID запроса."
                                    } else {
                                        "Предыдущий запуск прервался; некоторые действия могли уже выполниться. Проверь историю диалога и сохрани текст вручную перед повторной отправкой."
                                    }
                                } else {
                                    status = e.message ?: "Ошибка отправки"
                                    draft = outgoing
                                }
                            }
                            finally { busy = false }
                        }
                    }) {
                        Text(
                            when {
                                pendingRequestId != null -> "Повторить"
                                requiresNewRequestAfterInterruption -> "Новая попытка"
                                else -> "➤"
                            }
                        )
                    }
                }
            }
        }
    }
}
