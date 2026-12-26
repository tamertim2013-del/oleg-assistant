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
    const speaking = state.voiceState === 'speaking';
    $('voiceOverlay').dataset.state = state.voiceState;
    $('voiceTitle').textContent = listening ? 'Я слушаю' : thinking ? 'Обрабатываю речь' : speaking ? 'Олег отвечает' : state.voiceState === 'error' ? 'Не удалось выполнить распознавание' : 'Голосовой режим';
    $('voiceSubtitle').textContent = listening ? 'Микрофон включён. Говори свободно, запись завершится после короткой паузы.' : thinking ? 'Преобразую запись в текст и подготавливаю ответ.' : speaking ? 'Голографический аватар сопровождает голосовой ответ.' : (status || 'Готов к разговору. Нажми кнопку, чтобы начать.');
    $('voiceOrbCaption').textContent = listening ? 'Голограмма Олега реагирует на голос' : thinking ? 'Обрабатываю запись' : speaking ? 'Голосовой канал активен' : 'Готов к разговору · нажми на голограмму, чтобы открыть текст';
    $('voiceRecordBtn').classList.toggle('recording', listening);
    $('voiceRecordLabel').textContent = listening ? 'Завершить запись' : thinking ? 'Обрабатываю…' : speaking ? 'Олег отвечает' : 'Начать говорить';
    $('voiceRecordBtn').disabled = thinking || speaking;
    $('voiceBack').disabled = false;
    $('voiceEndBtn').disabled = false;
    if (state.bridge && state.voiceModel) $('voiceModelSelect').value = state.voiceModel;
    startVoiceAnimation();
  }
  function setVoiceTranscript(text) {
    state.pendingVoiceTranscript = String(text || '').trim();
    if (state.showTranscript) {
      $('voiceTranscript').classList.add('visible');
      renderVoiceTranscriptFromState();
    }
  }

  // Bald masculine holographic head: dense scalp point cloud, facial landmarks,
  // subtle idle motion, blinking and speech-synchronised mouth animation.
  let animationFrame = 0;
  let voiceCanvasStarted = false;
  const hologram = { points: [], lines: [] };

  function addHoloLine(group, points) {
    hologram.lines.push({ group, points });
  }

  function seedHologram() {
    hologram.points = [];
    hologram.lines = [];
    const golden = Math.PI * (3 - Math.sqrt(5));

    // Skull volume: a dense, deterministic Fibonacci point cloud.
    for (let i = 0; i < 980; i += 1) {
      const y = 1 - (i / 979) * 2;
      const radius = Math.sqrt(Math.max(0, 1 - y * y));
      const angle = golden * i;
      const x = Math.cos(angle) * radius;
      const z = Math.sin(angle) * radius;
      hologram.points.push({
        x: x * 0.73, y: y * 1.03, z: z * 0.56,
        group: z > 0.05 ? 'shell-front' : 'shell-back',
        size: 0.45 + ((i * 17) % 13) / 18,
        phase: i * 0.17,
      });
    }

    // Smooth bald crown: concentric point-cloud bands follow the skull dome.
    // No hairline, hairstyle or hair points are generated.
    const scalpRings = 13, scalpSegments = 64;
    for (let ring = 1; ring <= scalpRings; ring += 1) {
      const latitude = (ring / scalpRings) * 0.82;
      const ringRadius = Math.sin(latitude);
      const y = Math.cos(latitude) * 1.03;
      for (let segment = 0; segment < scalpSegments; segment += 1) {
        const angle = (segment / scalpSegments) * Math.PI * 2;
        const x = Math.cos(angle) * ringRadius * 0.73;
        const z = Math.sin(angle) * ringRadius * 0.56;
        hologram.points.push({
          x, y, z,
          group: 'scalp',
          size: 0.46 + ((ring * 11 + segment * 7) % 10) * 0.065,
          phase: ring * 0.61 + segment * 0.23,
        });
      }
    }

    // Front facial surface, with a narrower jaw and a softly shaped chin.
    const rows = 29, cols = 27;
    const faceGrid = [];
    for (let row = 0; row < rows; row += 1) {
      const v = -0.96 + row * (1.88 / (rows - 1));
      const rowPoints = [];
      for (let col = 0; col < cols; col += 1) {
        const u = -0.98 + col * (1.96 / (cols - 1));
        const oval = u * u + v * v;
        if (oval > 0.985) { rowPoints.push(null); continue; }
        const taper = 1 - Math.max(0, -v) * 0.16;
        const x = u * 0.69 * Math.sqrt(Math.max(0.015, 1 - v * v)) * taper;
        const y = v * 1.02;
        const cheek = Math.exp(-Math.pow((Math.abs(u) - 0.48) / 0.22, 2) - Math.pow((v + 0.12) / 0.28, 2));
        const brow = Math.exp(-Math.pow((Math.abs(u) - 0.28) / 0.24, 2) - Math.pow((v - 0.28) / 0.13, 2));
        const z = 0.12 + 0.29 * Math.sqrt(Math.max(0, 1 - oval)) + cheek * 0.055 + brow * 0.025;
        const point = { x, y, z, group: 'face', size: 0.48 + ((row * 7 + col * 11) % 9) * 0.075, phase: row * 0.7 + col };
        rowPoints.push(point);
        hologram.points.push(point);
      }
      faceGrid.push(rowPoints);
    }

    // Fine facial mesh lines, sparse enough to preserve the point-cloud look.
    for (let row = 1; row < rows; row += 3) {
      const line = faceGrid[row].filter(Boolean);
      if (line.length > 4) addHoloLine('mesh', line);
    }
    for (let col = 2; col < cols; col += 4) {
      const line = faceGrid.map(row => row[col]).filter(Boolean);
      if (line.length > 4) addHoloLine('mesh', line);
    }

    // Facial details: eyebrows, eyes, eyelids, nose, cheeks, jaw and lips.
    const curve = (count, fn) => Array.from({ length: count }, (_, i) => fn(i / (count - 1)));
    for (const side of [-1, 1]) {
      addHoloLine('brow', curve(25, t => {
        const x = side * (0.27 + (t - 0.5) * 0.34);
        return { x, y: 0.31 + Math.sin(t * Math.PI) * 0.055, z: 0.49 - Math.abs(t - 0.5) * 0.035 };
      }));
      addHoloLine('eye', curve(32, t => {
        const x = side * (0.275 + (t - 0.5) * 0.29);
        return { x, y: 0.145 + Math.sin(t * Math.PI) * 0.058, z: 0.515 + Math.sin(t * Math.PI) * 0.018, eyeCenter: 0.145 };
      }));
      addHoloLine('eye', curve(28, t => {
        const x = side * (0.275 + (t - 0.5) * 0.29);
        return { x, y: 0.145 - Math.sin(t * Math.PI) * 0.035, z: 0.512, eyeCenter: 0.145 };
      }));
      addHoloLine('iris', curve(22, t => {
        const a = t * Math.PI * 2;
        return { x: side * 0.275 + Math.cos(a) * 0.035, y: 0.145 + Math.sin(a) * 0.035, z: 0.535, group: 'iris' };
      }));
      for (let i = 0; i < 9; i += 1) {
        const t = i / 8;
        hologram.points.push({ x: side * 0.275 + (t - 0.5) * 0.29, y: 0.145 + Math.sin(t * Math.PI) * 0.058, z: 0.54, group: 'eye-dot', eyeCenter: 0.145, size: 0.9, phase: i });
      }
      addHoloLine('cheek', curve(24, t => ({
        x: side * (0.44 + t * 0.17),
        y: -0.03 - t * 0.43,
        z: 0.38 + Math.sin(t * Math.PI) * 0.07,
      })));
      addHoloLine('jaw', curve(35, t => {
        const a = Math.PI * (0.08 + t * 0.84);
        return { x: side * (0.69 * Math.cos(a)), y: -0.18 - Math.sin(a) * 0.78, z: 0.18 + Math.sin(a) * 0.19 };
      }));
      addHoloLine('ear', curve(28, t => {
        const a = -Math.PI * 0.72 + t * Math.PI * 1.44;
        return { x: side * (0.69 + Math.cos(a) * 0.085), y: -0.02 + Math.sin(a) * 0.22, z: 0.10 + Math.cos(a) * 0.035 };
      }));
    }

    addHoloLine('nose', curve(34, t => ({
      x: Math.sin(t * Math.PI * 2) * 0.018,
      y: 0.22 - t * 0.56,
      z: 0.49 + Math.sin(t * Math.PI) * 0.16,
    })));
    addHoloLine('nose', curve(25, t => ({
      x: (t - 0.5) * 0.23,
      y: -0.31 - Math.sin(t * Math.PI) * 0.055,
      z: 0.54 + Math.sin(t * Math.PI) * 0.07,
    })));
    addHoloLine('lip-upper', curve(33, t => ({
      x: (t - 0.5) * 0.43,
      y: -0.49 + Math.sin(t * Math.PI) * 0.042,
      z: 0.515,
    })));
    addHoloLine('lip-lower', curve(33, t => ({
      x: (t - 0.5) * 0.39,
      y: -0.505 - Math.sin(t * Math.PI) * 0.035,
      z: 0.514,
    })));

    // The bald scalp flows directly into the forehead; no hairline is drawn.
    for (let i = 0; i < 170; i += 1) {
      const t = i / 169;
      const a = t * Math.PI * 2;
      const y = -1.02 - (i % 17) / 17 * 0.48;
      const neckWidth = 0.24 + Math.max(0, -y - 1.02) * 0.12;
      hologram.points.push({
        x: Math.cos(a) * neckWidth,
        y,
        z: Math.sin(a) * 0.23,
        group: 'neck',
        size: 0.42 + (i % 5) * 0.11,
        phase: i * 0.19,
      });
    }
  }

  function drawHologramOnCanvas(canvas, time, compact) {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return;
    const dpr = Math.min(window.devicePixelRatio || 1, compact ? 1.25 : 1.5);
    const width = Math.max(1, Math.floor(rect.width * dpr));
    const height = Math.max(1, Math.floor(rect.height * dpr));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, width, height);
    const cx = width * 0.5;
    const cy = height * (compact ? 0.47 : 0.49);
    const scale = Math.min(width * (compact ? 0.34 : 0.31), height * (compact ? 0.39 : 0.405));
    const listening = state.voiceState === 'listening';
    const speaking = state.voiceState === 'speaking';
    const audio = listening ? state.audioLevel : 0;
    const talk = speaking ? 0.035 + 0.14 * (0.5 + 0.5 * Math.sin(time * 0.019)) : audio * 0.13;
    const yaw = Math.sin(time * 0.00022) * 0.12 + (listening ? audio * 0.035 : 0);
    const pitch = Math.sin(time * 0.00017) * 0.035;
    const blinkPhase = (time % 5100) / 5100;
    const blink = Math.max(
      Math.pow(Math.max(0, 1 - Math.abs(blinkPhase - 0.22) / 0.022), 2),
      Math.pow(Math.max(0, 1 - Math.abs(blinkPhase - 0.77) / 0.018), 2),
    );
    const eyeOpen = 1 - blink * 0.88;

    const glow = ctx.createRadialGradient(cx, cy, scale * 0.08, cx, cy, scale * 1.65);
    glow.addColorStop(0, 'rgba(27,139,201,' + (compact ? 0.13 : 0.18) + ')');
    glow.addColorStop(0.55, 'rgba(24,96,156,0.055)');
    glow.addColorStop(1, 'rgba(7,22,42,0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, width, height);

    ctx.save();
    ctx.translate(cx, cy + scale * 0.57);
    ctx.scale(1, 0.22);
    ctx.beginPath();
    ctx.ellipse(0, 0, scale * 1.02, scale * 0.30, 0, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(66,197,245,0.25)';
    ctx.lineWidth = 1.1 * dpr;
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(0, 0, scale * 0.82, scale * 0.22, 0, Math.PI * 0.08, Math.PI * 1.12);
    ctx.strokeStyle = 'rgba(92,151,255,0.22)';
    ctx.stroke();
    ctx.restore();

    const project = point => {
      let x = point.x;
      let y = point.y;
      const z = point.z;
      if (point.group === 'eye' || point.group === 'iris' || point.group === 'eye-dot') {
        const center = point.eyeCenter ?? 0.145;
        y = center + (y - center) * eyeOpen;
      }
      if (point.group === 'lip-upper') y += talk * 0.36;
      if (point.group === 'lip-lower') y -= talk * 0.72;
      const xr = x * Math.cos(yaw) - z * Math.sin(yaw);
      const zr = x * Math.sin(yaw) + z * Math.cos(yaw);
      const yr = y * Math.cos(pitch) - zr * Math.sin(pitch);
      const depth = y * Math.sin(pitch) + zr * Math.cos(pitch);
      const perspective = 1 / (1.28 - depth * 0.19);
      return {
        x: cx + xr * scale * perspective,
        y: cy - yr * scale * perspective,
        z: depth,
        size: (point.size || 0.7) * perspective,
        group: point.group,
        phase: point.phase || 0,
      };
    };

    for (const line of hologram.lines) {
      const pts = line.points.map(point => project({ ...point, group: point.group || line.group }));
      if (pts.length < 2) continue;
      ctx.beginPath();
      ctx.moveTo(pts[0].x, pts[0].y);
      for (let i = 1; i < pts.length; i += 1) ctx.lineTo(pts[i].x, pts[i].y);
      const alpha = line.group === 'mesh' ? 0.12 : line.group === 'eye' ? 0.72 : 0.42;
      const color = line.group === 'iris' ? '115,230,255' :
        line.group.startsWith('lip') ? '99,211,255' :
        line.group === 'eye' || line.group === 'brow' ? '124,221,255' : '72,174,226';
      ctx.strokeStyle = 'rgba(' + color + ',' + alpha + ')';
      ctx.lineWidth = (line.group === 'mesh' ? 0.55 : 1.0) * dpr;
      ctx.shadowColor = 'rgba(43,177,241,0.55)';
      ctx.shadowBlur = line.group === 'mesh' ? 1 : 4;
      ctx.stroke();
    }

    const projected = hologram.points.map(project).sort((a, b) => a.z - b.z);
    for (const point of projected) {
      const shimmer = 0.78 + 0.22 * Math.sin(time * 0.0014 + point.phase);
      const front = point.z > 0.03;
      let alpha = front ? 0.42 + (point.z + 0.5) * 0.27 : 0.10;
      if (point.group === 'face') alpha += 0.13;
      if (point.group === 'scalp') alpha += 0.07;
      if (point.group === 'eye-dot') alpha = 0.94;
      if (point.group === 'shell-back') alpha *= 0.38;
      alpha = Math.min(0.96, Math.max(0.055, alpha * shimmer + audio * 0.08));
      const color = point.group === 'eye-dot' ? '163,244,255' :
        point.group === 'face' || point.group === 'iris' ? '82,211,255' :
        point.group === 'scalp' ? '111,224,255' :
        point.group === 'shell-back' ? '61,116,181' : '106,183,255';
      ctx.beginPath();
      ctx.arc(point.x, point.y, Math.max(0.55, point.size * dpr * (0.68 + (point.z + 0.5) * 0.22)), 0, Math.PI * 2);
      ctx.fillStyle = 'rgba(' + color + ',' + alpha + ')';
      ctx.shadowColor = 'rgba(54,184,255,0.72)';
      ctx.shadowBlur = compact ? 3 : 5;
      ctx.fill();
    }
    ctx.shadowBlur = 0;

    const scanY = cy + Math.sin(time * 0.00042) * scale * 0.68;
    const beam = ctx.createLinearGradient(cx - scale * 0.75, scanY, cx + scale * 0.75, scanY);
    beam.addColorStop(0, 'rgba(54,194,255,0)');
    beam.addColorStop(0.5, 'rgba(76,220,255,' + (0.11 + audio * 0.13) + ')');
    beam.addColorStop(1, 'rgba(54,194,255,0)');
    ctx.strokeStyle = beam;
    ctx.lineWidth = 1.1 * dpr;
    ctx.beginPath();
    ctx.moveTo(cx - scale * 0.78, scanY);
    ctx.lineTo(cx + scale * 0.78, scanY);
    ctx.stroke();

    if (!compact) {
      ctx.fillStyle = 'rgba(123,216,255,0.68)';
      ctx.font = (8 * dpr) + 'px "Segoe UI", sans-serif';
      ctx.fillText('HOLOGRAPHIC LINK', 14 * dpr, height - 18 * dpr);
      ctx.fillStyle = 'rgba(123,216,255,0.42)';
      ctx.fillText(speaking ? 'VOICE OUTPUT' : listening ? 'VOICE INPUT' : 'STANDBY', width - 94 * dpr, height - 18 * dpr);
    }
  }

  function drawVoiceCloud(time = 0) {
    const overlayVisible = $('voiceOverlay')?.classList.contains('visible');
    const welcome = $('welcomeBlock');
    const welcomeVisible = state.page === 'chat' && welcome && !welcome.hidden;
    if (!overlayVisible && !welcomeVisible) {
      animationFrame = 0;
      return;
    }
    if (!voiceCanvasStarted) {
      seedHologram();
      voiceCanvasStarted = true;
    }
    if (overlayVisible) drawHologramOnCanvas($('voiceCanvas'), time, false);
    if (welcomeVisible) drawHologramOnCanvas($('welcomeAvatarCanvas'), time, true);
    animationFrame = requestAnimationFrame(drawVoiceCloud);
  }

  function startVoiceAnimation() {
    if (!voiceCanvasStarted) {
      seedHologram();
      voiceCanvasStarted = true;
    }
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
      // Qt WebChannel slot results are delivered asynchronously via callback.
      bridge.getInitialState(raw => {
        try { applyState(JSON.parse(raw)); }
        catch (error) { showToast('Не удалось загрузить рабочее пространство', error.message); }
      });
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
    startVoiceAnimation();
    connectBridge();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
