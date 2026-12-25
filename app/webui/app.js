(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const state = {
    bridge: null,
    page: 'chat',
    conversationId: '',
    messages: [],
    conversations: [],
    tasks: [],
    agentTasks: [],
    reminders: [],
    notes: [],
    memories: [],
    events: [],
    security: [],
    customTools: [],
    customExtensions: [],
    models: [],
    model: '',
    voiceModel: 'gigaam',
    speechOutputEnabled: false,
    busy: false,
    voiceState: 'idle',
    audioLevel: 0,
    showTranscript: false,
    pendingVoiceTranscript: '',
  };

  const PAGE_TITLES = {
    chat: 'Агент-сессии', tasks: 'Задачи', reminders: 'Напоминания', library: 'Библиотека',
    notes: 'Заметки', memory: 'Память Олега', activity: 'История действий',
    security: 'Безопасность', tools: 'Инструменты', skills: 'Скиллы и плагины',
  };

  function safeDate(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function showToast(title, message = '') {
    const toast = el('div', 'toast');
    toast.appendChild(el('strong', '', title));
    if (message) toast.appendChild(el('small', '', message));
    $('toastStack').appendChild(toast);
    window.setTimeout(() => toast.remove(), 3800);
  }

  function setPage(page) {
    if (!PAGE_TITLES[page] && page !== 'voice') return;
    state.page = page;
    document.querySelectorAll('.page-view').forEach(node => node.classList.toggle('active', node.id === `page-${page}`));
    document.querySelectorAll('.nav-item').forEach(node => node.classList.toggle('active', node.dataset.page === page));
    $('pageHeading').textContent = PAGE_TITLES[page] || (page === 'voice' ? 'Голосовой режим' : 'Рабочее пространство');
    if (page === 'voice') {
      $('voiceOverlay').classList.add('visible');
      $('voiceOverlay').setAttribute('aria-hidden', 'false');
      renderVoiceTranscriptFromState();
      startVoiceAnimation();
    } else {
      $('voiceOverlay').classList.remove('visible');
      $('voiceOverlay').setAttribute('aria-hidden', 'true');
      state.pendingVoiceTranscript = '';
    }
    renderPageData();
  }

  function renderMessage(role, content, append = true) {
    const messages = $('messages');
    const wasAtBottom = $('chatScroll').scrollHeight - $('chatScroll').scrollTop - $('chatScroll').clientHeight < 130;
    if (!append) messages.replaceChildren();
    const row = el('article', `message ${role === 'assistant' ? 'assistant' : role === 'user' ? 'user' : 'system'}`);
    if (role === 'assistant') row.appendChild(el('div', 'avatar', 'О'));
    const body = el('div', 'message-body', content);
    row.appendChild(body);
    messages.appendChild(row);
    if (role === 'system') updateRunProgress(content);
    if (role === 'assistant') {
      $('runStatusTitle').textContent = 'Результат готов';
      $('runStatusText').textContent = 'Олег завершил текущий ответ. Проверь результат и уточни детали при необходимости.';
      setStepState(3);
    }
    if (role === 'user') {
      $('runStatusTitle').textContent = 'Запрос получен';
      $('runStatusText').textContent = 'Олег анализирует задачу и выбирает доступные инструменты.';
      setStepState(1);
    }
    if (wasAtBottom || role === 'user') $('chatScroll').scrollTo({ top: $('chatScroll').scrollHeight, behavior: 'smooth' });
  }

  function setStepState(step) {
    const nodes = [...$('runSteps').querySelectorAll('.run-step')];
    nodes.forEach((node, index) => {
      node.classList.toggle('done', index + 1 < step);
      node.classList.toggle('muted', index + 1 > step);
      if (index + 1 === step) node.classList.remove('muted');
    });
  }

  function updateRunProgress(message) {
    const normalized = String(message).toLowerCase();
    $('runStatusTitle').textContent = 'Олег выполняет задачу';
    $('runStatusText').textContent = message;
    if (/инструмент|осматриваю|открываю|переключаю|получаю|запускаю/.test(normalized)) setStepState(2);
    else setStepState(1);
  }

  function hydrateMessages(messages) {
    state.messages = Array.isArray(messages) ? messages : [];
    $('messages').replaceChildren();
    $('welcomeBlock').hidden = state.messages.length > 0;
    state.messages.forEach(item => renderMessage(item.role, item.content));
    $('welcomeBlock').hidden = state.messages.length > 0;
    $('chatScroll').scrollTop = $('chatScroll').scrollHeight;
  }

  function renderConversations() {
    const list = $('conversationList');
    const query = $('sidebarSearch').value.trim().toLocaleLowerCase('ru-RU');
    list.replaceChildren();
    state.conversations.forEach(item => {
      const title = item.title || 'Новая задача';
      if (query && !title.toLocaleLowerCase('ru-RU').includes(query)) return;
      const button = el('button', `conversation-item${item.id === state.conversationId ? ' active' : ''}`, title);
      button.title = title;
      button.addEventListener('click', () => state.bridge.switchConversation(item.id));
      list.appendChild(button);
    });
  }

  function badgeText(status) {
    const map = {
      created: 'Создана', scheduled: 'Запланирована', running: 'Выполняется',
      waiting_dependency: 'Ожидает зависимость', waiting_approval: 'Ожидает подтверждение',
      waiting_resource: 'Ожидает ресурс', completed: 'Завершена', failed: 'Ошибка', cancelled: 'Отменена',
    };
    return map[status] || status || '—';
  }

  function makeDataCard(title, description, meta, badge, badgeClass = '') {
    const card = el('article', 'data-card');
    const main = el('div', 'data-card-main');
    main.appendChild(el('strong', '', title || 'Без названия'));
    if (description) main.appendChild(el('p', '', description));
    if (meta) main.appendChild(el('div', 'data-meta', meta));
    card.appendChild(main);
    if (badge) card.appendChild(el('span', `data-badge ${badgeClass}`, badge));
    return card;
  }

  function renderTaskList() {
    const board = $('tasksList'); board.replaceChildren();
    const groups = [
      ['planned', 'К выполнению', ['created','scheduled','waiting_dependency','waiting_resource','waiting_approval','failed']],
      ['running', 'В работе', ['running']],
      ['done', 'Завершено', ['completed','cancelled']],
    ];
    groups.forEach(([key, title, statuses]) => {
      const column = el('section', 'kanban-column');
      const head = el('div', 'kanban-column-head'); head.appendChild(el('strong', '', title));
      const count = (state.agentTasks || []).filter(t => statuses.includes(t.status)).length;
      head.appendChild(el('span', 'kanban-count', count)); column.appendChild(head);
      const stack = el('div', 'kanban-cards');
      (state.agentTasks || []).filter(t => statuses.includes(t.status)).forEach(task => {
        const card = el('article', 'kanban-card');
        card.appendChild(el('strong', 'kanban-card-title', task.title));
        if (task.description) card.appendChild(el('p', 'kanban-card-description', task.description));
        card.appendChild(el('small', 'kanban-card-meta', `Приоритет: ${task.priority || 'normal'} · ${badgeText(task.status)}`));
        const actions = el('div', 'card-actions');
        if (['created','scheduled','failed','waiting_resource','waiting_approval','waiting_dependency'].includes(task.status)) {
          const run = el('button','mini-action','Начать'); run.addEventListener('click', () => state.bridge.startAgentTask(task.id)); actions.appendChild(run);
        } else if (task.status === 'running') {
          const done = el('button','mini-action','Завершить'); done.addEventListener('click', () => state.bridge.completeAgentTask(task.id)); actions.appendChild(done);
        }
        if (!['running','completed'].includes(task.status)) {
          const edit = el('button','mini-action','Изменить'); edit.addEventListener('click', () => editAgentTask(task)); actions.appendChild(edit);
          const del = el('button','mini-action danger','Удалить'); del.addEventListener('click', () => { if (confirm(`Удалить задачу «${task.title}»?`)) state.bridge.deleteAgentTask(task.id); }); actions.appendChild(del);
        }
        card.appendChild(actions); stack.appendChild(card);
      });
      if (!stack.childElementCount) stack.appendChild(el('div','kanban-empty','Нет задач'));
      column.appendChild(stack); board.appendChild(column);
    });
  }

  function createAgentTask() {
    const title = prompt('Название задачи:'); if (!title || !title.trim()) return;
    const description = prompt('Описание (необязательно):') || '';
    const priority = prompt('Приоритет: high / normal / low', 'normal') || 'normal';
    state.bridge.createAgentTask(title.trim(), description, ['high','normal','low'].includes(priority) ? priority : 'normal');
  }
  function editAgentTask(task) {
    const title = prompt('Название задачи:', task.title); if (!title || !title.trim()) return;
    const description = (prompt('Описание:', task.description || '') ?? (task.description || ''));
    const priority = prompt('Приоритет: high / normal / low', task.priority || 'normal') || 'normal';
    state.bridge.editAgentTask(task.id, title.trim(), description, ['high','normal','low'].includes(priority) ? priority : 'normal');
  }

  function emptyCard(title, description) {
    const card = el('div', 'empty-state-card');
    card.appendChild(el('div', 'empty-icon', '✧'));
    card.appendChild(el('strong', '', title));
    card.appendChild(el('p', '', description));
    return card;
  }

  function renderReminders() {
    const list = $('remindersList'); list.replaceChildren();
    (state.reminders || []).forEach(task => {
      const card = makeDataCard(task.title, '', safeDate(task.due_at) || 'Без срока', badgeText(task.status), task.status === 'completed' ? 'success' : '');
      const actions = el('div','card-actions');
      const edit = el('button','mini-action','Изменить'); edit.addEventListener('click', () => {
        const title = prompt('Текст напоминания:', task.title); if (!title || !title.trim()) return;
        const due = (prompt('Дата/время ISO или оставь пустым:', task.due_at || '') ?? (task.due_at || ''));
        state.bridge.editReminder(task.id, title.trim(), due);
      });
      const del = el('button','mini-action danger','Удалить'); del.addEventListener('click', () => { if (confirm(`Удалить напоминание «${task.title}»?`)) state.bridge.deleteReminder(task.id); });
      actions.append(edit, del); card.appendChild(actions); list.appendChild(card);
    });
    if (!list.childElementCount) list.appendChild(emptyCard('Напоминаний пока нет','Создай напоминание кнопкой выше.'));
  }
  function createReminder() {
    const title = prompt('Что напомнить?'); if (!title || !title.trim()) return;
    const due = prompt('Дата и время в формате ISO (например 2026-12-20T09:00:00+05:00). Можно оставить пустым:','') || '';
    state.bridge.createReminder(title.trim(), due);
  }

  function renderNotes() {
    const list = $('notesList');
    list.replaceChildren();
    if (!state.notes.length) { list.appendChild(emptyCard('Заметок пока нет', 'Попроси Олега сохранить важную информацию.')); return; }
    state.notes.forEach(note => list.appendChild(makeDataCard(note.title, note.content, `Обновлено: ${safeDate(note.updated_at)}`, 'Заметка')));
  }

  function renderMemory() {
    const list = $('memoryList'); list.replaceChildren();
    (state.memories || []).forEach(memory => {
      const card = makeDataCard(memory.title, memory.content, `Категория: ${memory.category} · Обновлено: ${safeDate(memory.updated_at)}`, memory.pinned ? 'Закреплено' : 'В памяти', memory.pinned ? 'success' : '');
      const actions = el('div','card-actions');
      const edit = el('button','mini-action','Изменить'); edit.addEventListener('click', () => {
        const title = prompt('Заголовок:', memory.title); if (!title || !title.trim()) return;
        const content = prompt('Содержание:', memory.content); if (content === null || !content.trim()) return;
        const category = prompt('Категория:', memory.category || 'general') || 'general';
        const tags = prompt('Теги:', memory.tags || '') || '';
        state.bridge.editMemory(memory.id,title.trim(),content,category,tags);
      });
      const del = el('button','mini-action danger','Удалить'); del.addEventListener('click', () => { if (confirm(`Удалить запись «${memory.title}»?`)) state.bridge.deleteMemory(memory.id); });
      actions.append(edit,del); card.appendChild(actions); list.appendChild(card);
    });
    if (!list.childElementCount) list.appendChild(emptyCard('Память пока пуста','Добавь запись кнопкой выше.'));
  }
  function createMemory() {
    const title = prompt('Заголовок записи:'); if (!title || !title.trim()) return;
    const content = prompt('Содержание:'); if (content === null || !content.trim()) return;
    const category = prompt('Категория:','general') || 'general'; const tags = prompt('Теги:','') || '';
    state.bridge.createMemory(title.trim(),content,category,tags,'manual_ui');
  }

  function renderActivity() {
    const list = $('activityList');
    list.replaceChildren();
    if (!state.events.length) { list.appendChild(emptyCard('Событий пока нет', 'Здесь появятся записи о действиях, задачах и результатах.')); return; }
    state.events.forEach(event => {
      let payload = '';
      try { payload = typeof event.payload === 'string' ? event.payload : JSON.stringify(event.payload || {}); } catch (_) { payload = ''; }
      list.appendChild(makeDataCard(event.event_type, payload, `${event.source || 'system'} · ${safeDate(event.occurred_at)}`, event.priority || 'Событие'));
    });
  }

  function renderSecurity() {
    const list = $('securityList');
    list.replaceChildren();
    const pending = state.pendingApprovals || [];
    $('securitySummary').replaceChildren();
    [['Ожидают подтверждения', pending.length], ['Записей аудита', state.security.length]].forEach(([label, value]) => {
      const chip = el('div', 'summary-chip'); chip.appendChild(el('strong', '', value)); chip.appendChild(el('small', '', label)); $('securitySummary').appendChild(chip);
    });
    if (!state.security.length && !pending.length) { list.appendChild(emptyCard('Журнал пока пуст', 'Решения и запросы разрешений будут отображаться здесь.')); return; }
    pending.forEach(item => list.appendChild(makeDataCard(item.tool_name, item.reason, `Создано: ${safeDate(item.created_at)} · истекает: ${safeDate(item.expires_at)}`, 'Ожидает подтверждения', 'warning')));
    state.security.forEach(item => list.appendChild(makeDataCard(item.action, item.reason, `${item.actor} · ${safeDate(item.occurred_at)}`, `${item.risk_level} · ${item.decision}`, item.decision === 'allowed' ? 'success' : 'warning')));
  }

  function renderTools() {
    const builtins = [
      ['Открытие приложений', 'Запуск программ из разрешённого списка Windows.'],
      ['Файлы и папки', 'Открытие разрешённых пользовательских каталогов и документов.'],
      ['UI Automation', 'Поиск элементов окон по именам и ролям, заполнение обычных полей.'],
      ['Управляемый браузер', 'Навигация, чтение страниц и работа с элементами через отдельный Chromium.'],
      ['Заметки и память', 'Сохранение и поиск локальной информации.'],
      ['Задачи и напоминания', 'Создание задач, планирование и проверка статусов.'],
      ['Калькулятор', 'Безопасные арифметические выражения без исполнения кода.'],
    ];
    const grid = $('toolGrid'); grid.replaceChildren();
    builtins.forEach(([title, desc]) => { const card = el('div', 'tool-card'); card.appendChild(el('strong', '', title)); card.appendChild(el('p', '', desc)); card.appendChild(el('small','catalog-note','Встроенный · системный')); grid.appendChild(card); });
    (state.customTools || []).forEach(item => grid.appendChild(catalogCard(item,'tools')));
    const ext = $('extensionsList'); ext.replaceChildren();
    (state.customExtensions || []).forEach(item => ext.appendChild(catalogCard(item,'extensions')));
    if (!ext.childElementCount) ext.appendChild(emptyCard('Пользовательских расширений пока нет','Добавь описание скилла или плагина. Установка и запуск кода пока не выполняются из этого каталога.'));
  }
  function catalogCard(item, kind) {
    const card = makeDataCard(item.title, item.description, kind === 'tools' ? 'Пользовательский инструмент' : 'Запись каталога расширений', 'Настраиваемый');
    const actions = el('div','card-actions');
    const edit = el('button','mini-action','Изменить'); edit.addEventListener('click', () => saveCatalog(kind,item));
    const del = el('button','mini-action danger','Удалить'); del.addEventListener('click', () => { if (confirm(`Удалить «${item.title}» из каталога?`)) state.bridge.deleteCatalogItem(kind,item.id); });
    actions.append(edit,del); card.appendChild(actions); return card;
  }
  function saveCatalog(kind, item = null) {
    const title = prompt('Название:', item?.title || ''); if (!title || !title.trim()) return;
    const description = prompt('Описание:', item?.description || '') || '';
    state.bridge.saveCatalogItem(kind,item?.id || '',title.trim(),description);
  }

  function renderRightPanel() {
    $('taskCount').textContent = String((state.agentTasks || []).filter(t => !['completed', 'cancelled'].includes(t.status)).length);
    $('runtimeModel').textContent = state.model || 'Ollama';
    const recent = $('recentTasks'); recent.replaceChildren();
    (state.agentTasks || []).slice(0, 4).forEach(task => {
      const row = el('div', 'mini-task'); row.appendChild(el('span', 'mini-task-dot'));
      const text = el('div'); text.appendChild(el('strong', '', task.title)); text.appendChild(el('small', '', badgeText(task.status)));
      row.appendChild(text); recent.appendChild(row);
    });
    if (!recent.childElementCount) recent.appendChild(el('div', 'data-meta', 'Нет активных задач'));
  }

  function renderPageData() {
    renderTaskList(); renderReminders(); renderNotes(); renderMemory(); renderActivity(); renderSecurity(); renderTools(); renderRightPanel();
  }

  function applyState(next) {
    if (!next) return;
    state.conversationId = next.conversation_id || state.conversationId;
    state.conversations = next.conversations || state.conversations;
    state.messages = next.messages || state.messages;
    state.agentTasks = next.agent_tasks || [];
    state.reminders = next.reminders || [];
    state.notes = next.notes || [];
    state.memories = next.memories || [];
    state.events = next.events || [];
    state.security = next.security || [];
    state.customTools = next.custom_tools || [];
    state.customExtensions = next.custom_extensions || [];
    state.pendingApprovals = next.pending_approvals || [];
    state.model = next.model || state.model;
    state.voiceModel = next.voice_model || state.voiceModel;
    state.speechOutputEnabled = Boolean(next.voice_output_enabled);
    updateSpeechControls();
    state.connection = next.connection || state.connection || 'Локально';
    renderConversations();
    hydrateMessages(state.messages);
    renderPageData();
    if (next.models) updateModels(next.models);
    if (next.page && next.page !== state.page) setPage(next.page);
    if ($('voiceOverlay').classList.contains('visible') && state.showTranscript) renderVoiceTranscriptFromState();
    $('connectionPill').lastElementChild.textContent = state.connection;
  }

  function updateModels(models) {
    state.models = Array.isArray(models) ? models : [];
    const select = $('modelSelect');
    const previous = state.model;
    select.replaceChildren();
    state.models.forEach(name => {
      const option = el('option', '', name); option.value = name; select.appendChild(option);
    });
    if (previous && state.models.includes(previous)) select.value = previous;
    else if (state.models.length) { select.value = state.models[0]; state.model = select.value; }
  }

  function setBusy(busy) {
    state.busy = Boolean(busy);
    $('workingIndicator').hidden = !state.busy;
    $('sendBtn').disabled = state.busy || !$('messageInput').value.trim();
    if (state.busy) {
      $('runStatusTitle').textContent = 'Олег работает';
      $('runStatusText').textContent = 'Выполняется анализ запроса и выбор инструментов.';
      setStepState(2);
    }
  }

  function sendCurrentMessage() {
    const input = $('messageInput');
    const text = input.value.trim();
    if (!text || state.busy || !state.bridge) return;
    input.value = ''; input.style.height = 'auto';
    $('sendBtn').disabled = true;
    state.bridge.sendMessage(text);
  }

  function appendVoiceTranscriptEntry(role, content, pending = false) {
    const container = $('voiceTranscriptMessages');
    if (!container || !content || !['user', 'assistant'].includes(role)) return;
    const empty = container.querySelector('.transcript-empty');
    if (empty) empty.remove();
    const entry = el('article', `transcript-entry ${role === 'assistant' ? 'assistant' : 'user'}${pending ? ' pending' : ''}`);
    entry.appendChild(el('div', 'transcript-role', role === 'assistant' ? 'Олег' : (pending ? 'Ты · распознано' : 'Ты')));
    entry.appendChild(el('p', 'transcript-content', content));
    container.appendChild(entry);
    container.scrollTop = container.scrollHeight;
  }

  function renderVoiceTranscriptFromState() {
    const container = $('voiceTranscriptMessages');
    if (!container) return;
    container.replaceChildren();
    const messages = (state.messages || []).filter(item => ['user', 'assistant'].includes(item.role)).slice(-16);
    if (!messages.length && !state.pendingVoiceTranscript) {
      container.appendChild(el('p', 'transcript-empty', 'Здесь появится расшифровка диалога.'));
    } else {
      messages.forEach(item => appendVoiceTranscriptEntry(item.role, item.content));
      if (state.pendingVoiceTranscript && !messages.some(item => item.role === 'user' && item.content === state.pendingVoiceTranscript)) {
        appendVoiceTranscriptEntry('user', state.pendingVoiceTranscript, true);
      }
    }
  }

  function toggleVoiceTranscript() {
    state.showTranscript = !state.showTranscript;
    $('voiceTranscript').classList.toggle('visible', state.showTranscript);
    $('transcriptToggle').classList.toggle('selected', state.showTranscript);
    $('transcriptToggle').setAttribute('aria-pressed', String(state.showTranscript));
    $('voiceOrbWrap').classList.toggle('transcript-open', state.showTranscript);
    $('voiceOrbWrap').setAttribute('aria-pressed', String(state.showTranscript));
    $('voiceOrbWrap').title = state.showTranscript ? 'Нажми, чтобы скрыть расшифровку' : 'Нажми, чтобы показать расшифровку';
    if (state.showTranscript) renderVoiceTranscriptFromState();
  }

  function setVoiceState(name, status) {
    state.voiceState = name || 'idle';
    const listening = state.voiceState === 'listening';
    const thinking = state.voiceState === 'thinking';
    $('voiceTitle').textContent = listening ? 'Я слушаю' : thinking ? 'Обрабатываю речь' : state.voiceState === 'error' ? 'Не удалось распознать речь' : 'Голосовой режим';
    $('voiceSubtitle').textContent = listening ? 'Говори естественно — запись завершится после короткой паузы. Можно остановить её вручную.' : thinking ? 'Распознаю фразу и отправляю запрос в рабочую сессию. Ответ появится здесь текстом.' : (status || 'Голосовой канал готов. Микрофон включится автоматически.');
    $('voiceOrbCaption').textContent = listening ? 'Слушаю · облако реагирует на голос' : thinking ? 'Обрабатываю запрос' : 'Готов к разговору · нажми на облако, чтобы открыть текст';
    $('voiceRecordBtn').classList.toggle('recording', listening);
    $('voiceRecordLabel').textContent = listening ? 'Завершить запись' : thinking ? 'Распознаю…' : 'Начать говорить';
    $('voiceRecordBtn').disabled = thinking;
    $('voiceBack').disabled = false;
    $('voiceEndBtn').disabled = false;
    if (state.bridge && state.voiceModel) $('voiceModelSelect').value = state.voiceModel;
  }

  function setVoiceTranscript(text) {
    state.pendingVoiceTranscript = String(text || '').trim();
    if (state.showTranscript) {
      $('voiceTranscript').classList.add('visible');
      renderVoiceTranscriptFromState();
    }
  }

  // Lightweight volumetric point cloud. Mic RMS is delivered by PortAudio over QWebChannel.
  let animationFrame = 0;
  let particles = [];
  let voiceCanvasStarted = false;
  function seedParticles() {
    const canvas = $('voiceCanvas');
    const count = 520;
    particles = Array.from({ length: count }, (_, index) => {
      const phi = Math.acos(1 - 2 * (index + .5) / count);
      const theta = Math.PI * (1 + Math.sqrt(5)) * index;
      const radius = Math.sqrt(Math.random() * .55 + .45);
      return { phi, theta, radius, size: Math.random() * 1.8 + .45, phase: Math.random() * Math.PI * 2 };
    });
  }
  function drawVoiceCloud(time = 0) {
    const canvas = $('voiceCanvas');
    if (!canvas || !$('voiceOverlay').classList.contains('visible')) { animationFrame = 0; return; }
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const width = Math.max(1, Math.floor(rect.width * dpr));
    const height = Math.max(1, Math.floor(rect.height * dpr));
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; seedParticles(); }
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, width, height);
    const cx = width / 2, cy = height / 2 - 3;
    const idlePulse = 0.035 * Math.sin(time * 0.0015);
    const active = state.voiceState === 'listening';
    const audio = active ? state.audioLevel : 0;
    const pulse = 1 + idlePulse + audio * .22;
    const baseRadius = Math.min(width * .30, height * .43) * pulse;
    const yaw = Math.sin(time * .00022) * .22;
    const pitch = Math.sin(time * .00016) * .08;
    const points = [];
    for (const p of particles) {
      const sinPhi = Math.sin(p.phi);
      let x = p.radius * sinPhi * Math.cos(p.theta);
      let y = p.radius * Math.cos(p.phi);
      let z = p.radius * sinPhi * Math.sin(p.theta);
      const x1 = x * Math.cos(yaw) - z * Math.sin(yaw);
      const z1 = x * Math.sin(yaw) + z * Math.cos(yaw);
      const y1 = y * Math.cos(pitch) - z1 * Math.sin(pitch);
      const z2 = y * Math.sin(pitch) + z1 * Math.cos(pitch);
      const shimmer = .82 + .18 * Math.sin(time * .001 + p.phase);
      const scale = 1 / (1.18 - z2 * .24);
      const px = cx + x1 * baseRadius * scale;
      const py = cy + y1 * baseRadius * 1.08 * scale;
      points.push({ x: px, y: py, z: z2, size: p.size * (.55 + (z2 + 1) * .38) * shimmer, alpha: .24 + (z2 + 1) * .31 + audio * .18 });
    }
    points.sort((a, b) => a.z - b.z);
    for (const point of points) {
      ctx.beginPath(); ctx.arc(point.x, point.y, point.size * dpr, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${active ? 78 : 92},${active ? 139 : 151},${active ? 207 : 185},${Math.min(.92, point.alpha)})`;
      ctx.fill();
    }
    const glowRadius = baseRadius * (.58 + audio * .07);
    const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, glowRadius);
    glow.addColorStop(0, `rgba(96,145,207,${.045 + audio * .08})`);
    glow.addColorStop(1, 'rgba(96,145,207,0)');
    ctx.fillStyle = glow; ctx.beginPath(); ctx.arc(cx, cy, glowRadius, 0, Math.PI * 2); ctx.fill();
    animationFrame = requestAnimationFrame(drawVoiceCloud);
  }
  function startVoiceAnimation() {
    if (!voiceCanvasStarted) { seedParticles(); voiceCanvasStarted = true; }
    if (!animationFrame) animationFrame = requestAnimationFrame(drawVoiceCloud);
  }

  function updateSpeechControls() {
    const toggle = $('speechToggleBtn');
    if (!toggle) return;
    toggle.classList.toggle('speech-enabled', state.speechOutputEnabled);
    toggle.setAttribute('aria-pressed', state.speechOutputEnabled ? 'true' : 'false');
    toggle.title = state.speechOutputEnabled ? 'Озвучивание ответов включено' : 'Озвучивание ответов выключено';
    toggle.setAttribute('aria-label', state.speechOutputEnabled ? 'Выключить озвучивание ответов' : 'Включить озвучивание ответов');
  }

  function connectBridge() {
    if (!window.qt || !qt.webChannelTransport || typeof QWebChannel === 'undefined') {
      showToast('Связь с ядром Олега не установлена', 'Перезапусти приложение.');
      return;
    }
    new QWebChannel(qt.webChannelTransport, channel => {
      state.bridge = channel.objects.bridge;
      const bridge = state.bridge;
      bridge.messageAdded.connect((role, content) => {
        if (role === 'user') $('welcomeBlock').hidden = true;
        renderMessage(role, content);
        if (['user', 'assistant'].includes(role)) {
          state.messages.push({ role, content });
          state.messages = state.messages.slice(-100);
          if (role === 'user' && state.pendingVoiceTranscript === content) state.pendingVoiceTranscript = '';
          if ($('voiceOverlay').classList.contains('visible')) {
            if (role === 'user') $('voiceTranscriptMessages').querySelector('.transcript-entry.pending')?.remove();
            if (state.showTranscript) appendVoiceTranscriptEntry(role, content);
            else if (role === 'user') state.pendingVoiceTranscript = '';
          }
        }
        if (role === 'assistant') setBusy(false);
      });
      bridge.historyUpdated.connect(raw => { try { state.conversations = JSON.parse(raw); renderConversations(); } catch (_) {} });
      bridge.stateUpdated.connect(raw => { try { applyState(JSON.parse(raw)); } catch (error) { showToast('Не удалось обновить данные', error.message); } });
      bridge.modelsUpdated.connect(raw => { try { updateModels(JSON.parse(raw)); } catch (_) {} });
      bridge.pageChanged.connect(page => setPage(page));
      bridge.voiceStateChanged.connect(setVoiceState);
      bridge.voiceTranscriptChanged.connect(setVoiceTranscript);
      bridge.draftTextChanged.connect(text => {
        $('messageInput').value = String(text || '');
        $('messageInput').dispatchEvent(new Event('input'));
        $('messageInput').focus();
      });
      bridge.audioLevelChanged.connect(level => { state.audioLevel = Math.max(0, Math.min(1, Number(level) || 0)); });
      bridge.busyChanged.connect(setBusy);
      bridge.speechPlaybackChanged.connect(playing => { $('speechStopBtn').hidden = !playing; });
      bridge.connectionChanged.connect(label => { $('connectionPill').lastElementChild.textContent = label; });
      bridge.toastRequested.connect(showToast);
      bridge.sidebarToggleRequested.connect(toggleSidebar);
      bridge.searchRequested.connect(focusSearch);
      try { applyState(JSON.parse(bridge.getInitialState())); } catch (error) { showToast('Не удалось загрузить рабочее пространство', error.message); }
    });
  }

  function toggleSidebar() { document.body.classList.toggle('sidebar-collapsed'); }
  function focusSearch() { $('sidebarSearch').hidden = false; $('sidebarSearch').focus(); }

  function init() {
    $('newChatBtn').addEventListener('click', () => state.bridge?.newChat());
    $('createAgentTaskBtn')?.addEventListener('click', createAgentTask);
    $('createReminderBtn')?.addEventListener('click', createReminder);
    $('createMemoryBtn')?.addEventListener('click', createMemory);
    $('createToolBtn')?.addEventListener('click', () => saveCatalog('tools'));
    $('createExtensionBtn')?.addEventListener('click', () => saveCatalog('extensions'));
    $('sidebarCollapse').addEventListener('click', toggleSidebar);
    $('searchBtn').addEventListener('click', focusSearch);
    $('sidebarSearch').addEventListener('input', renderConversations);
    $('sendBtn').addEventListener('click', sendCurrentMessage);
    $('messageInput').addEventListener('input', () => {
      const input = $('messageInput'); input.style.height = 'auto'; input.style.height = `${Math.min(170, input.scrollHeight)}px`;
      $('sendBtn').disabled = state.busy || !input.value.trim();
    });
    $('messageInput').addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendCurrentMessage(); }
    });
    document.querySelectorAll('[data-page]').forEach(button => button.addEventListener('click', () => state.bridge?.navigateTo(button.dataset.page)));
    document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => { $('messageInput').value = button.dataset.prompt; $('messageInput').dispatchEvent(new Event('input')); $('messageInput').focus(); }));
    $('voiceBtn').addEventListener('click', () => state.bridge?.openVoiceMode());
    $('voiceBack').addEventListener('click', () => state.bridge?.closeVoiceMode());
    $('voiceEndBtn').addEventListener('click', () => state.bridge?.closeVoiceMode());
    $('voiceRecordBtn').addEventListener('click', () => state.bridge?.toggleVoiceRecording());
    $('transcriptToggle').addEventListener('click', toggleVoiceTranscript);
    $('voiceOrbWrap').addEventListener('click', toggleVoiceTranscript);
    $('voiceOrbWrap').addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); toggleVoiceTranscript(); }
    });
    $('voiceModelSelect').addEventListener('change', () => state.bridge?.setVoiceModel($('voiceModelSelect').value));
    $('modelSelect').addEventListener('change', () => { state.model = $('modelSelect').value; state.bridge?.setModel(state.model); });
    $('topRefresh').addEventListener('click', () => state.bridge?.refreshState());
    $('speechToggleBtn').addEventListener('click', () => state.bridge?.toggleSpeechOutput());
    $('speechStopBtn').addEventListener('click', () => state.bridge?.stopSpeech());
    $('inspectorRefresh').addEventListener('click', () => state.bridge?.refreshState());
    $('settingsBtn').addEventListener('click', () => setPage('security'));
    $('quickToolsBtn').addEventListener('click', () => showToast('Быстрые действия', 'Напиши Олегу, какое действие нужно выполнить.'));
    document.addEventListener('keydown', event => {
      if (event.ctrlKey && event.key.toLowerCase() === 'n') { event.preventDefault(); state.bridge?.newChat(); }
      if (event.ctrlKey && event.key.toLowerCase() === 'b') { event.preventDefault(); toggleSidebar(); }
      if (event.ctrlKey && event.key.toLowerCase() === 'k') { event.preventDefault(); focusSearch(); }
      if (event.key === 'Escape' && $('voiceOverlay').classList.contains('visible')) state.bridge?.closeVoiceMode();
    });
    connectBridge();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
