(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const state = {
    bridge: null,
    page: 'chat',
    developer: { workspace: '', status: 'Выбери папку проекта для начала работы.', result: '', inventory: '', busy: false, pending_approval: false, pending_tool: '', console_output: '', console_events: [], console_busy: false },
    video: { status: 'idle', message: 'Проверь готовность локального видеоконтура.', busy: false, project_id: '' },
    conversationId: '',
    messages: [],
    conversations: [],
    tasks: [],
    agentTasks: [],
    reminders: [],
    financeTransactions: [],
    financeSummary: { income_minor: 0, expense_minor: 0, balance_minor: 0 },
    notes: [],
    memories: [],
    knowledgeNodes: [],
    knowledgeEdges: [],
    knowledgeSuggestions: [],
    selectedKnowledgeNodeId: '',
    events: [],
    security: [],
    customTools: [],
    customExtensions: [],
    moduleCapabilities: {},
    models: [],
    model: '',
    voiceModel: 'gigaam',
    speechOutputEnabled: false,
    voiceVisualizationEnabled: true,
    busy: false,
    voiceState: 'idle',
    audioLevel: 0,
    showTranscript: false,
    pendingVoiceTranscript: '',
  };

  const PAGE_TITLES = {
    chat: 'Агент-сессии', tasks: 'Задачи', reminders: 'Напоминания', finance: 'Финансы', library: 'Библиотека',
    notes: 'Заметки', memory: 'Память Олега', knowledge_graph: 'Карта знаний', activity: 'История действий',
    security: 'Безопасность', tools: 'Инструменты', skills: 'Скиллы и плагины', developer: 'Среда разработки', figma: 'Дизайн карточек', video: 'Видеостудия'
  };

  // UI capability registry: presentation/navigation metadata only. Core contracts remain untouched.
  const UI_CAPABILITIES = {
    chat: { title: 'Агент-сессии', status: 'ready', page: 'chat' },
    tasks: { title: 'Задачи и планировщик', status: 'ready', page: 'tasks' },
    reminders: { title: 'Напоминания', status: 'ready', page: 'reminders' },
    finance: { title: 'Финансы', status: 'ready', page: 'finance' },
    library: { title: 'Библиотека', status: 'ready', page: 'library' },
    notes: { title: 'Заметки', status: 'ready', page: 'notes' },
    memory: { title: 'Память Олега', status: 'ready', page: 'memory' },
    knowledge: { title: 'Карта знаний', status: 'ready', page: 'knowledge_graph' },
    activity: { title: 'История действий', status: 'ready', page: 'activity' },
    security: { title: 'Безопасность', status: 'ready', page: 'security' },
    tools: { title: 'Инструменты', status: 'ready', page: 'tools' },
    skills: { title: 'Скиллы и плагины', status: 'ready', page: 'skills' },
    developer: { title: 'Среда разработки', status: 'ready', page: 'developer' },
    figma: { title: 'Figma Agent', status: 'ready', page: 'figma' },
    video: { title: 'Video Agent', status: 'ready', page: 'video' },
    'desktop-agent': { title: 'Desktop Agent', status: 'ready', page: 'developer' },
    'video-agent-worker': { title: 'Video Agent Worker', status: 'ready', page: 'video' },
    'deskdive-runtime': { title: 'DeskDive Runtime', status: 'ready', page: 'developer' },
    'uiax-runtime': { title: 'UIA-X Runtime', status: 'ready', page: 'developer' },
    'photoshop-agent': { title: 'Photoshop Agent', status: 'development', description: 'Полноценный Photoshop Agent с управлением документами, слоями, масками, эффектами и экспортом.' },
    'adult-creative-studio': { title: 'Adult Creative Studio', status: 'development', description: 'Отдельная студия создания контента с управлением персонажами, сценами, генерацией и историей проектов.' },
    'google-workspace': { title: 'Google Workspace', status: 'development', description: 'Единый рабочий модуль Gmail, Calendar, Drive и Docs с безопасным управлением доступом.' },
    'android-companion': { title: 'Android Companion', status: 'development', description: 'Мобильный клиент Олега, синхронизация задач и защищённое сопряжение устройств.' }
  };
  const PAGE_CAPABILITIES = {
    chat: 'chat', tasks: 'tasks', reminders: 'reminders', finance: 'finance', library: 'library',
    notes: 'notes', memory: 'memory', knowledge_graph: 'knowledge', activity: 'activity',
    security: 'security', tools: 'tools', skills: 'skills', developer: 'developer', figma: 'figma', video: 'video'
  };

  function safeDate(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
  }

  function toLocalDateTimeInput(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '';
    const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
    return local.toISOString().slice(0, 16);
  }

  function localDateTimeToIso(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) throw new Error('Проверь дату и время напоминания.');
    return date.toISOString();
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function showToast(title, message = '') {
    if (/ошибк|не удалось|failed|failure|exception/i.test(String(title || ''))) {
      const details = String(message || title || 'Операция завершилась ошибкой.');
      const traceMatch = details.match(/File ["']([^"']+)["'], line (\d+)/);
      openErrorDialog({
        code: 'APP-OPERATION-ERROR',
        message: details,
        stack: details,
        file: traceMatch?.[1],
        line: traceMatch?.[2]
      }, String(title || 'Ошибка приложения'));
      return;
    }
    const toast = el('div', 'toast');
    toast.appendChild(el('strong', '', title));
    if (message) toast.appendChild(el('small', '', message));
    $('toastStack').appendChild(toast);
    window.setTimeout(() => toast.remove(), 3800);
  }

  let activeFormSubmit = null;
  let lastUiError = null;

  function openErrorDialog(error, source = 'Интерфейс') {
    const dialog = $('errorDialog');
    if (!dialog) { showToast('Ошибка Олега', String(error?.message || error)); return; }
    const message = String(error?.message || error || 'Неизвестная ошибка');
    const stack = String(error?.stack || message);
    const match = stack.match(/(?:qrc:\/\/\/|file:\/\/\/)?([^()\n]+):(\d+):(\d+)/);
    $('errorCode').textContent = String(error?.code || 'UI-UNHANDLED');
    $('errorMessage').textContent = message;
    $('errorFile').textContent = error?.file || (match ? match[1] : 'Не определён');
    $('errorLine').textContent = error?.line || (match ? match[2] + ':' + match[3] : 'Не определена');
    $('errorSource').textContent = source;
    $('errorStack').value = stack;
    lastUiError = { code: $('errorCode').textContent, message, file: $('errorFile').textContent, line: $('errorLine').textContent, source, stack, timestamp: new Date().toISOString() };
    if (typeof dialog.showModal === 'function' && !dialog.open) dialog.showModal();
  }

  function openFormDialog(config) {
    const dialog = $('appFormDialog');
    const form = $('appForm');
    const host = $('appFormFields');
    if (!dialog || typeof dialog.showModal !== 'function') {
      openErrorDialog(new Error('Текущий WebView не поддерживает диалоговые формы.'), 'UI-FORM');
      return;
    }
    $('appFormTitle').textContent = config.title || 'Форма';
    $('appFormSubmit').hidden = false;
    $('appFormSubmit').textContent = config.submitLabel || 'Сохранить';
    host.replaceChildren();
    activeFormSubmit = config.onSubmit;
    (config.fields || []).forEach(field => {
      const row = el('div', 'app-form-field');
      const label = el('label', '', field.label || field.name);
      label.htmlFor = 'appField-' + field.name;
      row.appendChild(label);
      let input;
      if (field.type === 'textarea') {
        input = el('textarea', ''); input.rows = field.rows || 3;
      } else if (field.type === 'select') {
        input = el('select', '');
        (field.options || []).forEach(option => {
          const item = el('option', '', option.label ?? option);
          item.value = option.value ?? option;
          input.appendChild(item);
        });
      } else if (field.type === 'folder' || field.type === 'application') {
        const picker = el('div', 'app-path-picker');
        input = el('input', ''); input.type = 'text'; input.readOnly = true;
        const choose = el('button', 'secondary-action', field.type === 'folder' ? 'Выбрать папку' : 'Выбрать приложение');
        choose.type = 'button';
        choose.addEventListener('click', () => {
          const method = field.type === 'folder' ? 'chooseFolder' : 'chooseApplication';
          const bridgeMethod = state.bridge?.[method];
          if (typeof bridgeMethod !== 'function') {
            openErrorDialog(new Error('В текущей сборке отсутствует системный обозреватель для этого типа пути.'), 'UI-PATH-PICKER');
            return;
          }
          bridgeMethod.call(state.bridge, selected => { if (selected) input.value = String(selected); });
        });
        picker.append(input, choose);
        row.appendChild(picker);
      } else {
        input = el('input', ''); input.type = field.type || 'text';
      }
      input.id = 'appField-' + field.name;
      input.name = field.name;
      input.value = field.value ?? '';
      if (field.placeholder) input.placeholder = field.placeholder;
      if (field.required) input.required = true;
      if (field.min !== undefined) input.min = field.min;
      if (field.max !== undefined) input.max = field.max;
      if (field.step !== undefined) input.step = field.step;
      if (field.maxLength !== undefined) input.maxLength = field.maxLength;
      if (!(field.type === 'folder' || field.type === 'application')) row.appendChild(input);
      if (field.hint) row.appendChild(el('small', 'app-form-hint', field.hint));
      host.appendChild(row);
    });
    if (config.description) host.prepend(el('p', 'app-form-description', config.description));
    if (dialog.open) dialog.close();
    dialog.showModal();
    const first = host.querySelector('input:not([readonly]),textarea,select');
    if (first) first.focus();
  }

  function closeFormDialog() {
    $('appFormDialog')?.close();
    activeFormSubmit = null;
  }

  function showModuleDevelopment(moduleId) {
    const item = state.moduleCapabilities[moduleId] || UI_CAPABILITIES[moduleId] || { title: moduleId, status: 'development' };
    const dialog = $('appFormDialog');
    if (dialog.open) dialog.close();
    $('appFormTitle').textContent = 'В разработке';
    $('appFormSubmit').hidden = true;
    const host = $('appFormFields'); host.replaceChildren();
    host.appendChild(el('div', 'module-status-icon', '◷'));
    host.appendChild(el('strong', 'module-status-title', item.title || moduleId));
    host.appendChild(el('p', 'app-form-description', item.description || 'Этот модуль ещё не включён в текущую сборку Олега.'));
    host.appendChild(el('p', 'app-form-hint', 'Кнопка уже подключена. После реализации модуль откроется здесь автоматически — менять интерфейс не потребуется.'));
    activeFormSubmit = null;
    dialog.showModal();
  }

  function openModule(moduleId) {
    const item = state.moduleCapabilities[moduleId] || UI_CAPABILITIES[moduleId];
    if (!item) { showModuleDevelopment(moduleId); return; }
    const status = item.status || 'development';
    if (status !== 'ready') {
      if (status === 'disabled' || status === 'not_installed') {
        openFormDialog({ title: item.title, description: item.description || 'Модуль пока недоступен.', fields: [], submitLabel: 'Закрыть' });
        $('appFormSubmit').hidden = true;
      } else showModuleDevelopment(moduleId);
      return;
    }
    if (item.page) {
      if (state.bridge?.navigateTo) state.bridge.navigateTo(item.page);
      else setPage(item.page);
      return;
    }
    openFormDialog({ title: item.title, description: item.description || 'Модуль доступен. Для запуска опиши нужное действие Олегу.', fields: [], submitLabel: 'Закрыть' });
    $('appFormSubmit').hidden = true;
  }

  function setPage(page) {
    if (!PAGE_TITLES[page] && page !== 'voice') return;
    state.page = page;
    document.querySelectorAll('.page-view').forEach(node => node.classList.toggle('active', node.id === `page-${page}`));
    document.querySelectorAll('.nav-item, .voice-nav-item').forEach(node => node.classList.toggle('active', node.dataset.page === (page === 'voice' ? 'chat' : page)));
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

  let activeProgress = null;

  function beginProgress(message = 'Анализирую запрос и подбираю способ выполнения.') {
    const messages = $('messages');
    if (activeProgress && activeProgress.isConnected) return activeProgress;
    const row = el('article', 'message assistant task-progress');
    row.appendChild(el('div', 'avatar', 'О'));
    const details = document.createElement('details');
    details.className = 'task-progress-details';
    details.open = true;
    const summary = document.createElement('summary');
    summary.appendChild(el('span', 'task-progress-title', 'Ход выполнения'));
    summary.appendChild(el('span', 'task-progress-state', 'В процессе'));
    const current = el('div', 'task-progress-current', message);
    const list = el('ol', 'task-progress-events');
    details.append(summary, current, list);
    row.appendChild(details);
    messages.appendChild(row);
    activeProgress = row;
    appendProgressEvent(message);
    return row;
  }

  function appendProgressEvent(message) {
    if (!activeProgress || !activeProgress.isConnected) beginProgress(message);
    const details = activeProgress.querySelector('details');
    const current = activeProgress.querySelector('.task-progress-current');
    const list = activeProgress.querySelector('.task-progress-events');
    const text = String(message || '').trim();
    if (!text) return;
    current.textContent = text;
    const previous = list.lastElementChild;
    if (previous && previous.textContent === text) return;
    list.appendChild(el('li', '', text));
    while (list.children.length > 24) list.removeChild(list.firstElementChild);
    details.open = true;
    updateRunProgress(text);
  }

  function finishProgress() {
    if (!activeProgress || !activeProgress.isConnected) return;
    const details = activeProgress.querySelector('details');
    const count = activeProgress.querySelectorAll('.task-progress-events li').length;
    activeProgress.querySelector('.task-progress-state').textContent = 'Завершено · ' + count + ' этапов';
    activeProgress.classList.add('completed');
    details.open = false;
    activeProgress = null;
  }

  function scrollToAnswerStart(row) {
    const scroller = $('chatScroll');
    if (!row || !scroller) return;
    requestAnimationFrame(() => {
      const top = row.getBoundingClientRect().top - scroller.getBoundingClientRect().top + scroller.scrollTop - 14;
      scroller.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
    });
  }

  function renderMessage(role, content, append = true) {
    const messages = $('messages');
    const wasAtBottom = $('chatScroll').scrollHeight - $('chatScroll').scrollTop - $('chatScroll').clientHeight < 130;
    if (!append) {
      messages.replaceChildren();
      activeProgress = null;
    }
    if (role === 'system' && state.busy) {
      appendProgressEvent(content);
      return;
    }
    if (role === 'assistant') finishProgress();
    const kind = role === 'assistant' ? 'assistant' : role === 'user' ? 'user' : 'system';
    const row = el('article', 'message ' + kind);
    if (role === 'assistant') row.appendChild(el('div', 'avatar', 'О'));
    const body = el('div', 'message-body', content);
    row.appendChild(body);
    messages.appendChild(row);
    if (role === 'system') updateRunProgress(content);
    if (role === 'assistant') {
      $('runStatusTitle').textContent = 'Результат готов';
      $('runStatusText').textContent = 'Олег завершил текущий ответ. Проверь результат и уточни детали при необходимости.';
      setStepState(3);
      scrollToAnswerStart(row);
    }
    if (role === 'user') {
      $('runStatusTitle').textContent = 'Запрос получен';
      $('runStatusText').textContent = 'Олег анализирует задачу и выбирает доступные инструменты.';
      setStepState(1);
    }
    if (role === 'user' || (wasAtBottom && role !== 'assistant')) $('chatScroll').scrollTo({ top: $('chatScroll').scrollHeight, behavior: 'smooth' });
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
        card.appendChild(el('small', 'kanban-card-meta', 'Приоритет: ' + (task.priority || 'normal') + ' · ' + badgeText(task.status)));
        if (task.is_agent_plan) {
          const labels = {not_queued:'Не запущен',queued:'В очереди',running:'Исполняется',paused:'Приостановлен',waiting_approval:'Ждёт подтверждения',waiting_resource:'Ждёт ресурс',completed:'Готово',failed:'Ошибка',cancelled:'Отменён',interrupted:'Нужна проверка'};
          card.appendChild(el('div', 'kanban-card-meta', 'Шаги: ' + (task.completed_steps || 0) + '/' + (task.step_count || 0) + ' · ' + (labels[task.dispatcher_state] || task.dispatcher_state)));
          if (task.current_step) card.appendChild(el('small', 'kanban-card-meta', 'Текущий шаг: ' + task.current_step));
        }
        const actions = el('div', 'card-actions');
        if (task.is_agent_plan && ['not_queued','paused','waiting_resource','waiting_approval'].includes(task.dispatcher_state)) {
          const queue = el('button','mini-action','В очередь');
          queue.addEventListener('click', () => state.bridge.queueAgentPlan(task.id));
          actions.appendChild(queue);
        }
        if (task.is_agent_plan && ['queued','running'].includes(task.dispatcher_state)) {
          const stop = el('button','mini-action danger','Отменить выполнение');
          stop.addEventListener('click', () => {
            if (confirm('Отменить выполнение плана? Активный шаг завершится до безопасной точки.')) state.bridge.cancelAgentPlan(task.id);
          });
          actions.appendChild(stop);
        }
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
    openFormDialog({
      title: 'Новая задача',
      fields: [
        { name: 'title', label: 'Название задачи', type: 'text', required: true, maxLength: 200, placeholder: 'Например, подготовить отчёт' },
        { name: 'description', label: 'Описание и критерии результата', type: 'textarea', rows: 4, placeholder: 'Что нужно сделать и как проверить результат?' },
        { name: 'priority', label: 'Приоритет', type: 'select', value: 'normal', options: [{value:'low',label:'Низкий'},{value:'normal',label:'Обычный'},{value:'high',label:'Высокий'}] }
      ],
      onSubmit: values => { state.bridge?.createAgentTask(values.title.trim(), values.description || '', values.priority || 'normal'); closeFormDialog(); }
    });
  }
  function editAgentTask(task) {
    openFormDialog({
      title: 'Изменить задачу',
      fields: [
        { name: 'title', label: 'Название задачи', type: 'text', required: true, maxLength: 200, value: task.title },
        { name: 'description', label: 'Описание и критерии результата', type: 'textarea', rows: 4, value: task.description || '' },
        { name: 'priority', label: 'Приоритет', type: 'select', value: task.priority || 'normal', options: [{value:'low',label:'Низкий'},{value:'normal',label:'Обычный'},{value:'high',label:'Высокий'}] }
      ],
      onSubmit: values => { state.bridge?.editAgentTask(task.id, values.title.trim(), values.description || '', values.priority || 'normal'); closeFormDialog(); }
    });
  }

  function emptyCard(title, description) {
    const card = el('div', 'empty-state-card');
    card.appendChild(el('div', 'empty-icon', '✧'));
    card.appendChild(el('strong', '', title));
    card.appendChild(el('p', '', description));
    return card;
  }

  function openReminderDialog(reminder = null) {
    const dialog = $('reminderDialog');
    if (!dialog || typeof dialog.showModal !== 'function') {
      showToast('Не удалось открыть форму', 'Обнови WebView2 и повтори попытку.');
      return;
    }
    $('reminderDialogTitle').textContent = reminder ? 'Изменить напоминание' : 'Новое напоминание';
    $('reminderId').value = reminder?.id || '';
    $('reminderTitle').value = reminder?.title || '';
    $('reminderDueAt').value = toLocalDateTimeInput(reminder?.due_at || '');
    dialog.showModal();
    $('reminderTitle').focus();
  }

  function renderReminders() {
    const list = $('remindersList'); list.replaceChildren();
    (state.reminders || []).forEach(task => {
      const card = makeDataCard(task.title, '', safeDate(task.due_at) || 'Без срока', badgeText(task.status), task.status === 'completed' ? 'success' : '');
      const actions = el('div','card-actions');
      const edit = el('button','mini-action','Изменить'); edit.addEventListener('click', () => openReminderDialog(task));
      const del = el('button','mini-action danger','Удалить'); del.addEventListener('click', () => { if (confirm(`Удалить напоминание «${task.title}»?`)) state.bridge.deleteReminder(task.id); });
      actions.append(edit, del); card.appendChild(actions); list.appendChild(card);
    });
    if (!list.childElementCount) list.appendChild(emptyCard('Напоминаний пока нет','Создай напоминание кнопкой выше.'));
  }
  function createReminder() {
    openReminderDialog();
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

  function createKnowledgeNode() {
    const type = (prompt('Тип узла: project / decision / idea / document / milestone / integration / skill', 'project') || '').trim().toLowerCase();
    if (!type) return;
    const title = prompt('Название узла:');
    if (!title || !title.trim()) return;
    const description = prompt('Описание (необязательно):', '') || '';
    state.bridge?.createKnowledgeNode(type, title.trim(), description.trim());
  }

  function connectKnowledgeNodes() {
    const source = $('knowledgeSourceSelect')?.value || '';
    const target = $('knowledgeTargetSelect')?.value || '';
    if (!source || !target || source === target) {
      showToast('Выбери два разных узла', 'Укажи источник и цель связи.');
      return;
    }
    const relation = (prompt('Тип связи (например: contains, depends_on, supports, related_to):', 'related_to') || '').trim();
    if (!relation) return;
    const description = prompt('Пояснение к связи (необязательно):', '') || '';
    state.bridge?.createKnowledgeEdge(source, target, relation, description.trim());
  }

  function renderKnowledgeGraph() {
    const svg = $('knowledgeGraphSvg');
    if (!svg) return;
    const allNodes = Array.isArray(state.knowledgeNodes) ? state.knowledgeNodes : [];
    const allEdges = Array.isArray(state.knowledgeEdges) ? state.knowledgeEdges : [];
    const query = ($('knowledgeSearch')?.value || '').trim().toLocaleLowerCase('ru-RU');
    const type = $('knowledgeTypeFilter')?.value || 'all';
    const nodes = allNodes.filter(node => {
      const isStale = node.metadata?.projection_status === 'stale';
      const matchesType = type === 'all' || (type === 'stale' ? isStale : node.node_type === type);
      return matchesType && (!query || [node.title, node.description, node.node_type, isStale ? 'устарел stale' : '']
        .join(' ').toLocaleLowerCase('ru-RU').includes(query));
    });
    const visibleIds = new Set(nodes.map(node => node.id));
    const edges = allEdges.filter(edge => visibleIds.has(edge.source_id) && visibleIds.has(edge.target_id));
    const positions = new Map();
    const columns = Math.max(1, Math.ceil(Math.sqrt(nodes.length * 1.5)));
    const rows = Math.max(1, Math.ceil(nodes.length / columns));
    nodes.forEach((node, index) => {
      const col = index % columns, row = Math.floor(index / columns);
      const x = columns === 1 ? 550 : 110 + col * (880 / (columns - 1));
      const y = rows === 1 ? 325 : 95 + row * (460 / (rows - 1));
      positions.set(node.id, { x, y });
    });

    const ns = 'http://www.w3.org/2000/svg';
    const makeSvg = (tag, attrs = {}) => {
      const item = document.createElementNS(ns, tag);
      Object.entries(attrs).forEach(([key, value]) => item.setAttribute(key, String(value)));
      return item;
    };
    svg.replaceChildren();
    const defs = makeSvg('defs');
    const marker = makeSvg('marker', { id: 'kgArrow', markerWidth: 8, markerHeight: 8, refX: 6, refY: 3, orient: 'auto', markerUnits: 'strokeWidth' });
    marker.appendChild(makeSvg('path', { d: 'M0,0 L0,6 L6,3 z', fill: '#6886a8' }));
    defs.appendChild(marker); svg.appendChild(defs);

    edges.forEach(edge => {
      const a = positions.get(edge.source_id), b = positions.get(edge.target_id);
      if (!a || !b) return;
      svg.appendChild(makeSvg('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: 'kg-edge', 'marker-end': 'url(#kgArrow)' }));
      const label = makeSvg('text', { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 - 7, class: 'kg-edge-label', 'text-anchor': 'middle' });
      label.textContent = edge.relation_type.replaceAll('_', ' ');
      svg.appendChild(label);
    });

    nodes.forEach(node => {
      const point = positions.get(node.id);
      const isStale = node.metadata?.projection_status === 'stale';
      const group = makeSvg('g', {
        transform: `translate(${point.x} ${point.y})`,
        class: `kg-node kg-${node.node_type}` + (isStale ? ' stale' : '') + (node.id === state.selectedKnowledgeNodeId ? ' selected' : '')
      });
      group.appendChild(makeSvg('rect', { x: -82, y: -27, width: 164, height: 54, rx: 12 }));
      group.appendChild(makeSvg('circle', { cx: -63, cy: 0, r: 5 }));
      if (isStale) {
        group.appendChild(makeSvg('rect', { x: 61, y: -21, width: 14, height: 14, rx: 4, class: 'kg-stale-marker' }));
        const warning = makeSvg('text', { x: 68, y: -10, class: 'kg-stale-marker-text', 'text-anchor': 'middle' });
        warning.textContent = '!';
        group.appendChild(warning);
      }
      const title = makeSvg('text', { x: -51, y: 4 });
      const label = String(node.title || 'Без названия');
      title.textContent = label.length > 19 ? label.slice(0, 18) + '…' : label;
      group.appendChild(title);
      const subtitle = makeSvg('text', { x: -51, y: 17, class: 'kg-node-subtitle' });
      subtitle.textContent = node.node_type.replaceAll('_', ' ') + (isStale ? ' · устарел' : '');
      group.appendChild(subtitle);
      const tip = makeSvg('title');
      const staleSince = node.metadata?.stale_since;
      tip.textContent = isStale
        ? `${node.title} — источник удалён или больше не найден. Узел сохранён для истории.${staleSince ? ' Обнаружено: ' + staleSince : ''}`
        : node.title;
      group.appendChild(tip);
      group.addEventListener('click', () => { state.selectedKnowledgeNodeId = node.id; renderKnowledgeGraph(); });
      svg.appendChild(group);
    });

    const staleCount = nodes.filter(node => node.metadata?.projection_status === 'stale').length;
    $('knowledgeGraphCount').textContent = `${nodes.length} узлов · ${edges.length} связей` + (staleCount ? ` · ${staleCount} устаревших` : '');
    $('knowledgeGraphEmpty').hidden = nodes.length > 0;
    const sourceSelect = $('knowledgeSourceSelect'), targetSelect = $('knowledgeTargetSelect');
    if (sourceSelect && targetSelect) {
      const sourceValue = sourceSelect.value, targetValue = targetSelect.value;
      sourceSelect.replaceChildren(new Option('Откуда', ''));
      targetSelect.replaceChildren(new Option('К чему', ''));
      allNodes.forEach(node => {
        const label = `${node.title} · ${node.node_type}`;
        sourceSelect.add(new Option(label, node.id));
        targetSelect.add(new Option(label, node.id));
      });
      if (allNodes.some(node => node.id === sourceValue)) sourceSelect.value = sourceValue;
      if (allNodes.some(node => node.id === targetValue)) targetSelect.value = targetValue;
    }

    const selected = allNodes.find(node => node.id === state.selectedKnowledgeNodeId);
    $('knowledgeNodeTitle').textContent = selected?.title || 'Выбери узел на карте';
    $('knowledgeNodeDescription').textContent = selected?.description || 'Здесь появятся описание, источник и связанные элементы.';
    const selectedStale = selected?.metadata?.projection_status === 'stale';
    const staleSince = selected?.metadata?.stale_since;
    const staleDate = staleSince ? new Date(staleSince).toLocaleString('ru-RU') : '';
    $('knowledgeNodeMeta').textContent = selected
      ? `Тип: ${selected.node_type} · Источник: ${selected.source_type}`
        + (selectedStale ? ` · СТАТУС: УСТАРЕЛ${staleDate ? ' · обнаружено: ' + staleDate : ''}` : '')
      : '';
    $('deleteKnowledgeNodeBtn').hidden = !selected || selected.source_type !== 'manual';
    const relationList = $('knowledgeNodeRelations');
    relationList.replaceChildren();
    if (selected) {
      allEdges.filter(edge => edge.source_id === selected.id || edge.target_id === selected.id).forEach(edge => {
        const otherId = edge.source_id === selected.id ? edge.target_id : edge.source_id;
        const other = allNodes.find(node => node.id === otherId);
        const row = el('div', 'knowledge-relation-row');
        row.appendChild(el('span', '', `${edge.relation_type}: ${other?.title || 'узел'}`));
        const remove = el('button', 'mini-action danger', '×');
        remove.title = 'Удалить связь';
        remove.addEventListener('click', () => state.bridge?.deleteKnowledgeEdge(edge.id));
        row.appendChild(remove); relationList.appendChild(row);
      });
    }
    renderKnowledgeSuggestions();
  }

  function renderKnowledgeSuggestions() {
    const list = $('knowledgeSuggestionsList');
    if (!list) return;
    const suggestions = state.knowledgeSuggestions || [];
    $('knowledgeSuggestionCount').textContent = `${suggestions.length} предложений`;
    list.replaceChildren();
    if (!suggestions.length) {
      list.appendChild(el('div', 'knowledge-suggestions-empty', 'Нет ожидающих подтверждения связей. Запусти поиск точных упоминаний или AI-анализ индексированных документов.'));
      return;
    }
    suggestions.forEach(item => {
      const card = el('article', 'knowledge-suggestion-card');
      const title = el('div', 'knowledge-suggestion-title', `${item.source_title} → ${item.target_title}`);
      const origin = item.evidence_source_type === 'rag_chunk_ai' ? 'локальный AI-анализ · требует проверки' : 'точное упоминание';
      const meta = el('div', 'knowledge-suggestion-meta', origin + ' · ' + item.relation_type + ' · фрагмент ' + item.evidence_source_id);
      const evidence = el('blockquote', 'knowledge-suggestion-evidence', `«${item.evidence_text}»`);
      const actions = el('div', 'knowledge-suggestion-actions');
      const accept = el('button', 'mini-action', 'Подтвердить');
      accept.addEventListener('click', () => state.bridge?.reviewKnowledgeSuggestion(item.id, true));
      const reject = el('button', 'mini-action danger', 'Отклонить');
      reject.addEventListener('click', () => state.bridge?.reviewKnowledgeSuggestion(item.id, false));
      actions.append(accept, reject); card.append(title, meta, evidence, actions); list.appendChild(card);
    });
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
    pending.forEach(item => {
      const preview = JSON.stringify(item.arguments_preview || {}, null, 2);
      const card = makeDataCard(item.tool_name, `${item.reason}\n${preview}`, `\u0421\u043e\u0437\u0434\u0430\u043d\u043e: ${safeDate(item.created_at)} \u00b7 \u0438\u0441\u0442\u0435\u043a\u0430\u0435\u0442: ${safeDate(item.expires_at)}`, '\u041e\u0436\u0438\u0434\u0430\u0435\u0442 \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u044f', 'warning');
      const actions = el('div', 'card-actions');
      const approve = el('button', 'mini-action', '\u041E\u0434\u043E\u0431\u0440\u0438\u0442\u044C \u043D\u0430 \u043E\u0434\u0438\u043D \u0432\u044B\u0437\u043E\u0432');
      approve.addEventListener('click', () => state.bridge.resolveToolApproval(item.id, true));
      const reject = el('button', 'mini-action danger', '\u041E\u0442\u043A\u043B\u043E\u043D\u0438\u0442\u044C');
      reject.addEventListener('click', () => state.bridge.resolveToolApproval(item.id, false));
      actions.append(approve, reject);
      card.appendChild(actions);
      list.appendChild(card);
    });
    state.security.forEach(item => list.appendChild(makeDataCard(item.action, item.reason, `${item.actor} · ${safeDate(item.occurred_at)}`, `${item.risk_level} · ${item.decision}`, item.decision === 'allowed' ? 'success' : 'warning')));
  }

  function renderTools() {
    const builtins = [
      ['open-applications', 'Открытие приложений', 'Запуск программ из разрешённого списка Windows.', 'desktop-agent'],
      ['files-folders', 'Файлы и папки', 'Открытие разрешённых пользовательских каталогов и документов.', 'desktop-agent'],
      ['ui-automation', 'UI Automation', 'Поиск элементов окон по именам и ролям, заполнение обычных полей.', 'uiax-runtime'],
      ['controlled-browser', 'Управляемый браузер', 'Навигация, чтение страниц и работа с элементами через отдельный Chromium.', 'desktop-agent'],
      ['notes-memory', 'Заметки и память', 'Сохранение и поиск локальной информации.', 'knowledge'],
      ['tasks-reminders', 'Задачи и напоминания', 'Создание задач, планирование и проверка статусов.', 'tasks'],
      ['calculator', 'Калькулятор', 'Безопасные арифметические выражения без исполнения кода.', 'tools'],
    ];
    const grid = $('toolGrid'); grid.replaceChildren();
    builtins.forEach(([id, title, desc, moduleId]) => {
      const card = el('button', 'tool-card tool-card-button');
      card.type = 'button';
      card.appendChild(el('strong', '', title));
      card.appendChild(el('p', '', desc));
      card.appendChild(el('small','catalog-note','Встроенный · системный'));
      card.addEventListener('click', () => openModule(moduleId));
      grid.appendChild(card);
    });
    const futureModules = ['photoshop-agent','adult-creative-studio','google-workspace','android-companion'];
    futureModules.forEach(id => {
      const item = state.moduleCapabilities[id] || UI_CAPABILITIES[id];
      if (!item) return;
      const card = el('button', 'tool-card tool-card-button module-coming-soon');
      card.type = 'button';
      card.appendChild(el('strong', '', item.title));
      card.appendChild(el('p', '', item.description || 'Модуль появится в одной из следующих сборок.'));
      card.appendChild(el('small','catalog-note','В разработке · нажми, чтобы узнать подробности'));
      card.addEventListener('click', () => openModule(id));
      grid.appendChild(card);
    });
    (state.customTools || []).forEach(item => grid.appendChild(catalogCard(item,'tools')));
    const ext = $('extensionsList'); ext.replaceChildren();
    const extensions = state.extensions || [];
    extensions.forEach(item => {
      const kind = item.kind === 'plugin' ? 'Плагин' : 'Навык';
      const provider = item.provider ? ' · ' + item.provider : '';
      const card = makeDataCard(item.name, item.description,
        kind + ' · v' + item.version + provider + (item.origin === 'builtin' ? ' · встроенный' : ' · установленный'),
        item.enabled ? 'Включено' : 'Отключено', item.enabled ? 'success' : 'warning');
      const permissions = (item.permissions || []).join(', ') || 'Нет дополнительных декларативных разрешений';
      card.appendChild(el('div', 'data-meta', 'Инструменты: ' + ((item.tools || []).join(', ') || 'не привязаны')));
      card.appendChild(el('div', 'data-meta', 'Запрошенные capabilities: ' + permissions));
      if (item.kind === 'skill') card.appendChild(el('div', 'data-meta', 'Шагов в цепочке: ' + ((item.steps || []).length)));
      const actions = el('div', 'card-actions');
      const toggle = el('button', 'mini-action', item.enabled ? 'Отключить' : 'Включить');
      toggle.addEventListener('click', () => state.bridge?.setExtensionEnabled(item.name, !item.enabled));
      actions.appendChild(toggle);
      if (item.kind === 'skill' && (item.steps || []).length) {
        const run = el('button', 'mini-action', item.enabled ? 'Запустить цепочку' : 'Включи для запуска');
        run.disabled = !item.enabled;
        run.addEventListener('click', () => state.bridge?.runSkill(item.name));
        actions.appendChild(run);
      }
      if (item.origin !== 'builtin') {
        const update = el('button', 'mini-action', 'Обновить');
        update.addEventListener('click', () => installExtensionFromPrompt(item.kind, item));
        const remove = el('button', 'mini-action danger', 'Удалить');
        remove.addEventListener('click', () => {
          if (!confirm('Удалить пользовательское расширение «' + item.name + '»?')) return;
          if (item.kind === 'plugin') state.bridge?.uninstallPlugin(item.name);
          else state.bridge?.uninstallSkill(item.name);
        });
        actions.append(update, remove);
      }
      card.appendChild(actions);
      ext.appendChild(card);
    });
    const discoveryErrors = state.extension_discovery_errors || [];
    if (discoveryErrors.length) {
      ext.appendChild(makeDataCard('Ошибки каталога', discoveryErrors.join('\\n'),
        'Проверка manifest и каталогов', discoveryErrors.length + ' предупреждений', 'warning'));
    }
    if (!ext.childElementCount) ext.appendChild(emptyCard('Расширения пока не установлены','Встроенные навыки появятся после загрузки состояния Олега. Установи декларативный skill или plugin, чтобы привязать существующие инструменты.'));
  }


  function installExtensionFromPrompt(kind, existing = null) {
    const label = kind === 'plugin' ? 'plugin' : 'skill';
    const name = (prompt('Уникальный ID ' + label + ' (латиница):', existing?.name || '') || '').trim().toLowerCase();
    if (!name) return;
    let provider = '';
    if (kind === 'plugin') {
      provider = (prompt('Провайдер или система:', existing?.provider || '') || '').trim();
      if (!provider) return;
    }
    const description = (prompt('Что делает ' + label + ':', existing?.description || '') || '').trim();
    if (!description) return;
    const version = (prompt('Версия:', existing?.version || '1.0.0') || '').trim();
    if (!version) return;
    const choices = [...new Set([...(existing?.tools || []), ...(state.available_plugin_tools || [])])];
    const available = choices.join(', ');
    const toolsRaw = (prompt('Выбери инструменты из Core allow-list. Доступно: ' + (available || 'нет свободных инструментов'), (existing?.tools || []).join(', ')) || '').trim();
    let tools = toolsRaw ? toolsRaw.split(',').map(value => value.trim()).filter(Boolean) : [];
    let steps = [];
    if (kind === 'skill') {
      const stepsRaw = prompt('Цепочка шагов в JSON-массиве. Каждый шаг: {"tool":"...","arguments":{},"label":"..."}. Для навыка без цепочки оставь [].', JSON.stringify(existing?.steps || [], null, 2));
      if (stepsRaw === null) return;
      try {
        steps = JSON.parse(stepsRaw);
        if (!Array.isArray(steps)) throw new Error('Ожидается JSON-массив.');
      } catch (error) {
        alert('Некорректная цепочка: ' + error.message);
        return;
      }
      tools = [...new Set([...tools, ...steps.map(step => step?.tool).filter(value => typeof value === 'string')])];
    }
    const permissionsRaw = (prompt('Запрашиваемые capabilities через запятую (read_local, write_workspace, network, desktop_control, external_side_effect):', (existing?.permissions || ['network']).join(', ')) || '').trim();
    const permissions = permissionsRaw ? permissionsRaw.split(',').map(value => value.trim()).filter(Boolean) : [];
    const manifest = { kind, name, version, description, entrypoint: 'declarative', tools, permissions, enabled: false };
    if (kind === 'skill') manifest.steps = steps;
    if (kind === 'plugin') manifest.provider = provider;
    if (existing) {
      if (kind === 'plugin') state.bridge?.updatePlugin(existing.name, JSON.stringify(manifest));
      else state.bridge?.updateSkill(existing.name, JSON.stringify(manifest));
    } else {
      if (kind === 'plugin') state.bridge?.installPlugin(JSON.stringify(manifest));
      else state.bridge?.installSkill(JSON.stringify(manifest));
    }
  }
  function catalogCard(item, kind) {
    const card = makeDataCard(item.title, item.description, kind === 'tools' ? 'Пользовательский инструмент' : 'Запись каталога расширений', 'Настраиваемый');
    const actions = el('div','card-actions');
    const edit = el('button','mini-action','Изменить'); edit.addEventListener('click', () => saveCatalog(kind,item));
    const del = el('button','mini-action danger','Удалить'); del.addEventListener('click', () => { if (confirm(`Удалить «${item.title}» из каталога?`)) state.bridge.deleteCatalogItem(kind,item.id); });
    actions.append(edit,del); card.appendChild(actions); return card;
  }
  function saveCatalog(kind, item = null) {
    openFormDialog({
      title: item ? 'Изменить инструмент' : 'Добавить инструмент',
      description: 'Сейчас каталог хранит описание инструмента. Исполняемые обработчики и их параметры подключаются отдельно через реестр возможностей — запись каталога сама по себе не запускает код.',
      fields: [
        { name: 'title', label: 'Название', type: 'text', required: true, maxLength: 120, value: item?.title || '', placeholder: 'Например, открыть рабочую папку' },
        { name: 'description', label: 'Описание и назначение', type: 'textarea', rows: 4, maxLength: 1000, value: item?.description || '' }
      ],
      onSubmit: values => { state.bridge?.saveCatalogItem(kind, item?.id || '', values.title.trim(), values.description || ''); closeFormDialog(); }
    });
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

  function renderDeveloperState(next) {
    if (!next) return;
    state.developer = { ...state.developer, ...next };
    $('developerWorkspacePath').value = state.developer.workspace || '';
    $('developerStatus').textContent = state.developer.status || '';
    $('developerRunState').textContent = state.developer.busy ? 'Выполняется' : 'Ожидание';
    $('developerApproval').hidden = !state.developer.pending_approval || !!state.developer.busy;
    $('developerApprovalText').textContent = 'Инструмент: ' + (state.developer.pending_tool || 'неизвестно') + '. Разрешение требуется перед выполнением изменения или команды.';
    $('developerRunBtn').disabled = !!state.developer.busy || !state.developer.workspace;
    $('developerRunBtn').textContent = state.developer.busy ? 'Олег работает…' : 'Запустить Coding Agent';
    $('developerResult').textContent = state.developer.result || 'Здесь появится план и результат выполнения задачи.';
    $('developerFileList').textContent = state.developer.workspace
      ? (state.developer.inventory || 'Нажми «Обновить», чтобы прочитать структуру проекта.')
      : 'Сначала выбери папку проекта.';
    $('developerProjectMeta').textContent = state.developer.workspace ? 'Рабочая область подключена · файлы ограничены выбранной папкой' : 'Проект не выбран';
    const git = state.developer.git || {};
    $('developerGitBranch').textContent = git.available ? ('Ветка: ' + (git.branch || 'detached / без имени')) : 'Git не обнаружен или недоступен';
    $('developerGitStatus').textContent = git.available ? (git.status || 'Рабочее дерево чистое.') : (git.error || 'Нажми «Обновить Git».');
    $('developerGitDiff').textContent = git.diff || 'Нет незакоммиченных изменений или diff ещё не загружен.';
    $('developerTestsOutput').textContent = state.developer.tests_output || 'Тесты ещё не запускались.';
    $('developerGitRefreshBtn').disabled = !!state.developer.tools_busy || !state.developer.workspace;
    $('developerTestsRunBtn').disabled = !!state.developer.tools_busy || !state.developer.workspace;
    $('developerGitRefreshBtn').textContent = state.developer.tools_busy ? 'Подожди…' : 'Обновить Git';
    $('developerTestsRunBtn').textContent = state.developer.tools_busy ? 'Выполняется…' : 'Запустить тесты';
    const consoleBusy = !!state.developer.console_busy;
    $('developerConsoleState').textContent = consoleBusy ? 'Выполняется…' : 'Готов';
    $('developerCommandRunBtn').disabled = consoleBusy || !!state.developer.tools_busy || !state.developer.workspace;
    $('developerCommandRunBtn').textContent = consoleBusy ? 'Выполняется…' : 'Выполнить';
    $('developerCommandSelect').disabled = consoleBusy || !state.developer.workspace;
    $('developerConsoleOutput').textContent = state.developer.console_output || 'Выбери команду и нажми «Выполнить».';
    const events = Array.isArray(state.developer.console_events) ? state.developer.console_events : [];
    $('developerEventCount').textContent = String(events.length);
    const eventLog = $('developerEventLog');
    eventLog.replaceChildren();
    if (!events.length) {
      eventLog.appendChild(el('div', 'developer-event-empty', 'События появятся после первого запуска.'));
    } else {
      events.forEach(item => {
        const row = el('div', 'developer-event ' + (item.status || 'normal'));
        const top = el('div', 'developer-event-top');
        top.appendChild(el('strong', '', item.title || 'Событие'));
        top.appendChild(el('time', '', item.time || ''));
        row.appendChild(top);
        row.appendChild(el('small', '', item.detail || ''));
        eventLog.appendChild(row);
      });
    }
  }

  function financePeriodBounds(period) {
    const now=new Date(), start=new Date(now.getFullYear(),now.getMonth(),now.getDate());
    if(period==='week'){const day=(start.getDay()+6)%7;start.setDate(start.getDate()-day);}
    else if(period==='month')start.setDate(1); else if(period==='year')start.setMonth(0,1);
    else if(period!=='day')return null;
    return {start,end:new Date(now.getTime()+86400000)};
  }
  function renderFinance() {
    const bounds=financePeriodBounds($('financePeriod')?.value||'month'), kind=$('financeType')?.value||'all';
    const filtered=(state.financeTransactions||[]).filter(row=>{const d=new Date(row.occurred_at);return (!bounds||(d>=bounds.start&&d<bounds.end))&&(kind==='all'||row.kind===kind);});
    const income=filtered.filter(x=>x.kind==='income').reduce((n,x)=>n+Number(x.amount_minor),0);
    const expense=filtered.filter(x=>x.kind==='expense').reduce((n,x)=>n+Number(x.amount_minor),0);
    const money=n=>new Intl.NumberFormat('ru-RU',{style:'currency',currency:'RUB'}).format(n/100);
    $('financeIncome').textContent=money(income);$('financeExpense').textContent=money(expense);$('financeBalance').textContent=money(income-expense);
    const chart=$('financeChart');chart.replaceChildren();const max=Math.max(income,expense,1);
    [['??????',income],['???????',expense]].forEach(([label,value])=>{const line=el('div','finance-bar-row');line.appendChild(el('span','',label));const track=el('div','finance-bar-track');const fill=el('i','finance-bar-fill');fill.style.width=(value/max*100)+'%';track.appendChild(fill);line.appendChild(track);line.appendChild(el('strong','',money(value)));chart.appendChild(line);});
    const list=$('financeList');list.replaceChildren();if(!filtered.length)list.appendChild(emptyCard('???????? ???? ???','?????? ?????? ????????.'));
    filtered.forEach(row=>{const card=makeDataCard(row.category,row.description||'',safeDate(row.occurred_at),(row.kind==='income'?'+ ':'? ')+money(row.amount_minor),row.kind==='income'?'success':'');const actions=el('div','card-actions');const del=el('button','mini-action danger','???????');del.addEventListener('click',()=>{if(confirm('??????? ?????????? ?????????'))state.bridge.deleteFinanceTransaction(row.id);});actions.appendChild(del);card.appendChild(actions);list.appendChild(card);});
  }
  function exportFinanceCsv() {
    const rows=[['????','???','?????','??????','?????????','????????']];
    (state.financeTransactions||[]).forEach(x=>rows.push([x.occurred_at,x.kind==='income'?'?????':'??????',(Number(x.amount_minor)/100).toFixed(2),x.currency,x.category,x.description||'']));
    const csv='\ufeff'+rows.map(row=>row.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(';')).join('\r\n');
    const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=el('a');a.href=url;a.download='oleg-finances.csv';a.click();URL.revokeObjectURL(url);
  }

  function renderPageData() {
    renderTaskList(); renderReminders(); renderFinance(); renderNotes(); renderMemory(); renderKnowledgeGraph(); renderActivity(); renderSecurity(); renderTools(); renderRightPanel();
  }

  function applyState(next) {
    if (!next) return;
    state.conversationId = next.conversation_id || state.conversationId;
    state.conversations = next.conversations || state.conversations;
    state.messages = next.messages || state.messages;
    state.agentTasks = next.agent_tasks || [];
    state.moduleCapabilities = next.module_capabilities || state.moduleCapabilities || {};
    state.reminders = next.reminders || [];
    state.financeTransactions = next.finance_transactions || [];
    state.financeSummary = next.finance_summary || state.financeSummary;
    state.notes = next.notes || [];
    state.memories = next.memories || [];
    state.knowledgeNodes = next.knowledge_nodes || [];
    state.knowledgeEdges = next.knowledge_edges || [];
    state.knowledgeSuggestions = next.knowledge_suggestions || [];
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
      beginProgress('Анализирую запрос и выбираю инструменты.');
      $('runStatusTitle').textContent = 'Олег работает';
      $('runStatusText').textContent = 'Выполняется анализ запроса и выбор инструментов.';
      setStepState(2);
    } else if (activeProgress) {
      finishProgress();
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
    if ($('voiceOrbWrap')) { $('voiceOrbWrap').classList.toggle('transcript-open', state.showTranscript); $('voiceOrbWrap').setAttribute('aria-pressed', String(state.showTranscript)); $('voiceOrbWrap').title = state.showTranscript ? 'Нажми, чтобы скрыть расшифровку' : 'Нажми, чтобы показать расшифровку'; }
    if ($('transcriptToggle')) $('transcriptToggle').textContent = state.showTranscript ? 'Скрыть расшифровку' : 'Показать расшифровку';
    if (state.showTranscript) renderVoiceTranscriptFromState();
  }

  function setVoiceState(name, status) {
    state.voiceState = name || 'idle';
    const listening = state.voiceState === 'listening';
    const thinking = state.voiceState === 'thinking';
    const speaking = state.voiceState === 'speaking';
    $('voiceOverlay').dataset.state = state.voiceState;
    if ($('voiceTitle')) $('voiceTitle').textContent = listening ? 'Я слушаю' : thinking ? 'Обрабатываю речь' : speaking ? 'Олег отвечает' : state.voiceState === 'error' ? 'Не удалось выполнить распознавание' : 'Голосовой режим';
    $('voiceSubtitle').textContent = listening ? 'Говорите с Олегом. Он вас слушает...' : thinking ? 'Олег обрабатывает вашу речь...' : speaking ? 'Олег отвечает голосом...' : (status || 'Говорите с Олегом. Он вас слушает...');
    if ($('voiceStageStatus')) $('voiceStageStatus').textContent = listening ? 'СЛУШАЮ ВАШ ГОЛОС' : thinking ? 'ОБРАБАТЫВАЮ ЗАПРОС' : speaking ? 'ОЛЕГ ОТВЕЧАЕТ' : 'ОЛЕГ НА СВЯЗИ';
    if ($('voiceGreetingText')) $('voiceGreetingText').textContent = listening ? 'Я внимательно слушаю.' : thinking ? 'Секунду, обрабатываю запрос.' : speaking ? 'Сейчас отвечу.' : 'Я на связи. Чем могу помочь?';
    if ($('voiceOrbCaption')) $('voiceOrbCaption').textContent = listening ? 'Голограмма Олега реагирует на голос' : thinking ? 'Обрабатываю запись' : speaking ? 'Голосовой канал активен' : 'Готов к разговору';
    $('voiceRecordBtn').classList.toggle('recording', listening);
    if ($('voiceRecordLabel')) $('voiceRecordLabel').textContent = listening ? 'Завершить запись' : thinking ? 'Обрабатываю…' : speaking ? 'Олег отвечает' : 'Начать говорить';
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

    // Hair cap: dense, irregular particles follow the crown and upper temples.
    // The silhouette stays close to the reference design instead of a smooth bald dome.
    for (let i = 0; i < 1450; i += 1) {
      const y = 0.34 + Math.random() * 0.64;
      const radius = Math.sqrt(Math.max(0.01, 1 - y * y));
      const angle = Math.random() * Math.PI * 2;
      const x = Math.cos(angle) * radius * 0.735;
      const z = Math.sin(angle) * radius * 0.565;
      const front = z > 0.12;
      if (front && y < 0.67) continue;
      hologram.points.push({
        x, y: y * 1.035, z,
        group: 'hair',
        size: [0.38, 0.52, 0.68, 0.9, 1.18, 1.5][(i * 7) % 6],
        phase: i * 0.31,
      });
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

    // High-density facial particles: soft anatomical relief, beard and skin grain.
    // Particle radii vary deliberately to create depth rather than a uniform wireframe.
    for (let i = 0; i < 3400; i += 1) {
      const v = Math.random() * 1.84 - 0.92;
      const jaw = 0.80 + 0.20 * Math.max(0, Math.min(1, (v + 0.52) / 1.12));
      const half = 0.67 * Math.sqrt(Math.max(0.012, 1 - v * v)) * jaw;
      const u = (Math.random() * 2 - 1) * half;
      const nx = u / Math.max(0.01, half);
      const x = u;
      const y = v * 1.02;
      const cheek = Math.exp(-Math.pow((Math.abs(nx) - 0.58) / 0.25, 2) - Math.pow((v + 0.12) / 0.25, 2));
      const brow = Math.exp(-Math.pow((Math.abs(nx) - 0.34) / 0.24, 2) - Math.pow((v - 0.30) / 0.12, 2));
      const bridge = Math.exp(-Math.pow(nx / 0.15, 2) - Math.pow((v - 0.02) / 0.30, 2));
      const noseTip = Math.exp(-Math.pow(nx / 0.22, 2) - Math.pow((v + 0.18) / 0.10, 2));
      const z = 0.105 + 0.30 * Math.sqrt(Math.max(0, 1 - nx * nx)) +
        cheek * 0.075 + brow * 0.045 + bridge * 0.11 + noseTip * 0.10;
      let group = 'face-grain';
      if (v < -0.34 + Math.abs(nx) * 0.18) group = 'beard';
      if (Math.abs(nx) < 0.17 && v > -0.20 && v < 0.19) group = 'nose-grain';
      if (Math.abs(nx) < 0.36 && v > -0.53 && v < -0.39) group = 'moustache';
      if (Math.abs(nx) < 0.22 && v > -0.50 && v < -0.43) group = 'lip-grain';
      const sizes = [0.34, 0.48, 0.62, 0.82, 1.08, 1.42, 1.85];
      const weights = [8, 17, 24, 23, 16, 9, 3];
      let pick = Math.random() * weights.reduce((a, b) => a + b, 0);
      let size = sizes[0];
      for (let k = 0; k < sizes.length; k += 1) {
        pick -= weights[k];
        if (pick <= 0) { size = sizes[k]; break; }
      }
      hologram.points.push({ x, y, z, group, size, phase: i * 0.73 });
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

    // Additional ear cartilage and temple volume improve the 3D silhouette at oblique angles.
    for (const side of [-1, 1]) {
      for (let i = 0; i < 180; i += 1) {
        const t = i / 179;
        const a = -Math.PI * 0.78 + t * Math.PI * 1.56;
        const y = -0.01 + Math.sin(a) * 0.205;
        const x = side * (0.69 + Math.cos(a) * 0.085);
        const z = 0.105 + Math.cos(a) * 0.045;
        hologram.points.push({ x, y, z, group: 'ear', size: 0.42 + (i % 7) * 0.13, phase: i * 0.17 });
      }
      for (let i = 0; i < 48; i += 1) {
        const t = i / 47;
        hologram.points.push({ x: side * (0.71 + Math.sin(t * Math.PI) * 0.025), y: -0.04 + t * 0.19, z: 0.145 + Math.sin(t * Math.PI) * 0.035, group: 'ear', size: 0.55 + (i % 4) * 0.12, phase: i * 0.23 });
      }
    }

    // The scalp flows into the forehead; the hair cap remains a separate point layer.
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
    const yaw = Math.sin(time * 0.000105) * 0.36 + (listening ? audio * 0.045 : 0);
    const pitch = Math.sin(time * 0.00015) * 0.065;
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
      if (point.group === 'face-grain') alpha += 0.18;
      if (point.group === 'nose-grain') alpha += 0.24;
      if (point.group === 'beard' || point.group === 'moustache') alpha += 0.11;
      if (point.group === 'lip-grain') alpha += 0.20;
      if (point.group === 'scalp') alpha += 0.07;
      if (point.group === 'hair') alpha += 0.16;
      if (point.group === 'ear') alpha += 0.13;
      if (point.group === 'eye-dot') alpha = 0.94;
      if (point.group === 'shell-back') alpha *= 0.38;
      alpha = Math.min(0.96, Math.max(0.055, alpha * shimmer + audio * 0.08));
      const color = point.group === 'eye-dot' ? '190,246,255' :
        point.group === 'face' || point.group === 'iris' || point.group === 'nose-grain' ? '91,218,255' :
        point.group === 'beard' || point.group === 'moustache' ? '42,126,192' :
        point.group === 'lip-grain' ? '124,224,255' :
        point.group === 'face-grain' ? '112,207,250' :
        point.group === 'scalp' || point.group === 'hair' ? '83,177,238' :
        point.group === 'ear' ? '89,190,239' :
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
    const voiceToggle = $('voiceSpeechToggle');
    if (voiceToggle) { voiceToggle.classList.toggle('on', state.speechOutputEnabled); voiceToggle.setAttribute('aria-checked', String(state.speechOutputEnabled)); }
  }

  function renderVideoAgentState(next) {
    if (!next) return;
    state.video = { ...state.video, ...next };
    const statusLabels = {
      idle: 'Ожидание', status: 'Проверка…', ready: 'Готов', blocked: 'Есть блокировки',
      plan: 'Создание сценариев…', scenarios_ready: 'Сценарии готовы',
      select_first_render: 'Подготовка раскадровки…', first_render_queued: 'Ожидает рендера', first_render: 'Рендер First Render…', run_first_render: 'Рендер First Render…',
      create: 'Создание…', create_scenario: 'Сборка проекта…',
      project_created: 'Проект создан', render: 'Рендер…',
      rendering: 'Рендер…', completed: 'Завершено', failed: 'Ошибка', project: 'Проект готов'
    };
    $('videoStatusPill').textContent = statusLabels[state.video.status] || state.video.status || 'Неизвестно';
    $('videoStatusText').textContent = state.video.message || '';
    const firstRenderQueued = !!state.video.first_render_job_id;
    $('videoCreateBtn').disabled = !!state.video.busy || firstRenderQueued ||
      ((state.video.scenario_options || []).length > 0 && !state.video.selected_scenario);
    $('videoPlanBtn').disabled = !!state.video.busy;
    $('videoPlanBtn').textContent = state.video.busy && state.video.status === 'plan' ? 'Готовлю варианты…' : 'Создать 3 сценария';
    $('videoCreateBtn').textContent = firstRenderQueued ? 'Задача First Render поставлена в очередь'
      : (state.video.busy && ['create', 'create_scenario', 'select_first_render'].includes(state.video.status)
        ? 'Подготавливаю…' : (state.video.selected_scenario ? 'Подготовить раскадровку и очередь' : 'Создать пустой проект'));
    const hasFirstRenderJob = !!state.video.first_render_job_id;
    const renderReady = hasFirstRenderJob
      ? !!(state.video.first_render_runtime || {}).ready_for_narrated_video
      : !!(state.video.runtime || {}).ready_for_silent_video;
    $('videoRenderBtn').disabled = !!state.video.busy || (!state.video.project_id && !hasFirstRenderJob) || !renderReady;
    $('videoRenderBtn').textContent = state.video.busy && ['render', 'rendering', 'run_first_render'].includes(state.video.status)
      ? 'Рендер выполняется…' : (hasFirstRenderJob
        ? (state.video.first_render_job_status === 'failed' ? 'Повторить First Render' : 'Запустить First Render')
        : 'Запустить рендер');

    const analysis = state.video.analysis || {};
    const analysisHost = $('videoTopicAnalysis');
    analysisHost.replaceChildren();
    if (analysis.key_message) {
      analysisHost.hidden = false;
      analysisHost.append(
        el('strong', '', 'Анализ темы · ' + (analysis.objective || '')),
        el('div', '', 'Аудитория: ' + (analysis.audience || '—') + ' · Тон: ' + (analysis.tone || '—')),
        el('div', '', 'Ключевая мысль: ' + analysis.key_message),
        el('div', '', 'Рекомендуемая длительность: ' + (analysis.suggested_duration_seconds || '—') + ' сек. · Визуальный язык: ' + (analysis.visual_style || '—'))
      );
    } else analysisHost.hidden = true;

    const historyHost = $('videoRenderHistory');
    if (historyHost) {
      historyHost.replaceChildren();
      const history = Array.isArray(state.video.first_render_jobs) ? state.video.first_render_jobs : [];
      if (!history.length) {
        historyHost.appendChild(el(
          'div',
          'empty-state-card',
          state.video.first_render_history_error
            ? 'Не удалось загрузить историю очереди: ' + state.video.first_render_history_error
            : 'Сохранённых задач First Render пока нет.'
        ));
      } else {
        historyHost.appendChild(el('strong', '', 'История First Render · ' + history.length + ' последних задач'));
        history.forEach(job => {
          const row = el('article', 'video-project-item');
          const heading = el('div', 'video-project-heading');
          heading.append(el('strong', '', job.job_id || 'Задача без ID'), el('span', 'video-state-pill', job.status || 'unknown'));
          row.appendChild(heading);
          row.appendChild(el('small', '', 'Попытки: ' + Number(job.attempts || 0) + ' · Обновлено: ' + (job.updated_at || '—')));
          if (job.error) row.appendChild(el('small', '', 'Ошибка: ' + job.error));
          if (job.output_path) row.appendChild(el('small', '', 'Выходной файл: ' + job.output_path));
          const verification = job.verification;
          if (job.status === 'completed' && verification) {
            const sizeMb = (Number(verification.artifact_size_bytes || 0) / (1024 * 1024)).toFixed(2);
            row.appendChild(el(
              'small',
              'video-render-verification',
              'Проверка MP4: ' + verification.width + '×' + verification.height
                + ' · ' + Number(verification.frame_rate || 0).toFixed(2) + ' FPS'
                + ' · ' + String(verification.video_codec || '').toUpperCase()
                + ' · аудио: ' + Number(verification.audio_streams || 0)
                + ' · субтитры: ' + Number(verification.subtitle_streams || 0)
                + ' · ' + sizeMb + ' МБ'
            ));
            if (verification.sha256) {
              row.appendChild(el('small', '', 'SHA-256: ' + verification.sha256));
            }
          }
          historyHost.appendChild(row);
        });
      }
    }

    const scenarioHost = $('videoScenarioOptions');
    scenarioHost.replaceChildren();
    const options = Array.isArray(state.video.scenario_options) ? state.video.scenario_options : [];
    if (!options.length) {
      scenarioHost.appendChild(el('div', 'empty-state-card', 'После анализа темы здесь появятся три сценария и их раскадровки.'));
    } else {
      options.forEach((option, index) => {
        const selected = state.video.selected_scenario_index === index;
        const card = el('article', 'video-scenario-card' + (selected ? ' selected' : ''));
        card.appendChild(el('h3', '', (index + 1) + '. ' + option.title));
        card.appendChild(el('p', '', option.premise));
        card.appendChild(el('p', '', option.creative_direction));
        const meta = el('div', 'video-scenario-meta');
        meta.append(
          el('span', '', (option.scenes || []).length + ' сцен'),
          el('span', '', Math.round((option.scenes || []).reduce((sum, scene) => sum + Number(scene.duration_seconds || 0), 0)) + ' сек.'),
          el('span', '', option.audience || 'Общая аудитория')
        );
        card.appendChild(meta);
        const details = document.createElement('details');
        details.className = 'video-scenario-scenes';
        details.appendChild(el('summary', '', 'Показать раскадровку · ' + (option.scenes || []).length + ' сцен'));
        (option.scenes || []).forEach((scene, sceneIndex) => {
          const row = el('div', 'video-scenario-scene');
          row.appendChild(el('strong', '', (sceneIndex + 1) + '. ' + scene.title + ' · ' + scene.duration_seconds + ' с'));
          row.appendChild(el('small', '', scene.visual_description));
          row.appendChild(el('small', '', 'Диктор: ' + scene.narration));
          if (scene.camera) row.appendChild(el('small', '', 'Камера: ' + scene.camera));
          details.appendChild(row);
        });
        card.appendChild(details);
        const choose = el('button', 'secondary-action', selected ? 'Выбран этот сценарий' : 'Выбрать сценарий');
        choose.type = 'button';
        choose.setAttribute('aria-pressed', selected ? 'true' : 'false');
        choose.addEventListener('click', () => {
          state.video.selected_scenario = {
            ...option,
            theme: (state.video.analysis || {}).theme || $('videoTopic').value.trim()
          };
          state.video.selected_scenario_index = index;
          renderVideoAgentState({ ...state.video });
        });
        card.appendChild(choose);
        scenarioHost.appendChild(card);
      });
    }

    const projectHost = $('videoProjectsList');
    projectHost.replaceChildren();
    const savedProjects = Array.isArray(state.video.projects) ? state.video.projects : [];
    if (!savedProjects.length) {
      projectHost.appendChild(el('div', 'empty-state-card', 'Сохранённых проектов пока нет или список ещё не обновлялся.'));
    } else {
      savedProjects.forEach(project => {
        const row = el('div', 'video-project-item' + (project.rendered ? ' is-rendered' : ''));
        const info = el('div');
        info.appendChild(el('strong', '', project.project_id));
        info.appendChild(el('small', '', (project.rendered ? 'MP4 готов' : 'Рендер не завершён') + ' · ' + (project.updated_at || 'дата неизвестна')));
        const open = el('button', 'secondary-action', 'Открыть');
        open.type = 'button';
        open.addEventListener('click', () => state.bridge?.openVideoProject(project.project_id));
        row.append(info, open);
        projectHost.appendChild(row);
      });
    }

    const runtime = state.video.runtime || {};
    const checks = runtime.checks || {};
    const labels = {
      source_repo: 'Renderer source', node26: 'Node.js 26', node_runtime: 'Node.js runtime',
      ffmpeg: 'FFmpeg', ffmpeg_runtime: 'FFmpeg runtime', ffprobe: 'ffprobe',
      ffprobe_runtime: 'ffprobe runtime', canvas: 'Canvas module', canvas_runtime: 'Canvas smoke check',
      ffmpeg_encoder_patch: 'Encoder patch', caption_disable_patch: 'Caption controls', video_encoder_available: 'H.264 encoder',
      voice_pipeline: 'Voice pipeline', voice_python: 'Voice Python', piper_voice: 'Piper voice', whisper_small: 'Whisper model'
    };
    const host = $('videoRuntimeChecks');
    host.replaceChildren();
    const entries = Object.entries(labels);
    if (!entries.some(([key]) => Object.prototype.hasOwnProperty.call(checks, key))) {
      host.appendChild(el('div', 'empty-state-card', 'Диагностика ещё не запускалась.'));
    } else {
      entries.forEach(([key, label]) => {
        const card = el('div', 'video-check-card');
        const name = el('strong', '', label);
        const value = el('span', checks[key] ? 'video-check-ok' : 'video-check-fail', checks[key] ? 'Доступно' : 'Не готово');
        card.append(name, value);
        host.appendChild(card);
      });
    }
    const firstRuntime = state.video.first_render_runtime || {};
    const firstChecks = firstRuntime.checks || {};
    const firstLabels = {
      node: 'First Render · Node.js 26', npm_cli: 'First Render · npm CLI',
      npx_cli: 'First Render · npx CLI', ffmpeg: 'First Render · FFmpeg',
      ffprobe: 'First Render · ffprobe', piper_model: 'First Render · Piper model',
      piper_config: 'First Render · Piper config'
    };
    host.appendChild(el('strong', 'video-runtime-subheading', 'First Render · независимый runtime'));
    Object.entries(firstLabels).forEach(([key, label]) => {
      const card = el('div', 'video-check-card');
      const name = el('strong', '', label);
      const value = el('span', firstChecks[key] ? 'video-check-ok' : 'video-check-fail', firstChecks[key] ? 'Доступно' : 'Не готово');
      card.append(name, value);
      host.appendChild(card);
    });
    const project = state.video.project || (state.video.result && state.video.result.project_path ? state.video.result : null);
    if (project) {
      $('videoProjectMeta').textContent = 'Проект: ' + (project.project_id || state.video.project_id || 'создан');
      const renderState = project.render_state || {};
      const plan = project.render_plan || {};
      const progress = renderState.progress;
      const execution = (plan.executions || {}).final || (plan.executions || {}).draft || {};
      const segmentStates = Object.values(execution.segments || {});
      const completedSegments = segmentStates.filter(item => item && item.status === 'completed').length;
      const segmentTotal = Array.isArray(plan.segments) ? plan.segments.length : 0;
      const derivedProgress = segmentTotal ? (completedSegments / segmentTotal) * 100 : 0;
      const percent = Number.isFinite(Number(progress)) ? Math.max(0, Math.min(100, Number(progress))) : (project.rendered ? 100 : derivedProgress);
      $('videoProgressBar').style.width = percent + '%';
      $('videoProjectDetails').textContent =
        'Папка: ' + (project.project_path || '—') + '\n' +
        'Состояние: ' + (renderState.status || state.video.status || '—') + '\n' +
        'Раскадровка: ' + (project.storyboard && project.storyboard.title ? project.storyboard.title + ' · ' + project.storyboard.scene_count + ' сцен' : 'не выбрана') + '\n' +
        'Этапы: ' + JSON.stringify(renderState.stages || {}, null, 2) + '\n' +
        'Сегменты: ' + JSON.stringify(plan.executions || {}, null, 2) +
        (project.render_progress_error ? '\nОшибка журнала: ' + project.render_progress_error : '');
      $('videoOutputPath').textContent = project.video_path || '';
    } else if (state.video.result) {
      $('videoProjectDetails').textContent = JSON.stringify(state.video.result, null, 2);
    }
    if (state.video.status === 'failed') $('videoProjectDetails').textContent = state.video.message || 'Ошибка Video Agent.';
  }

  function connectBridge() {
    if (!window.qt || !qt.webChannelTransport || typeof QWebChannel === 'undefined') {
      showToast('Связь с ядром Олега не установлена', 'Перезапусти приложение.');
      return;
    }
    new QWebChannel(qt.webChannelTransport, channel => {
      state.bridge = channel.objects.bridge;
      const bridge = state.bridge;
      bridge.developerStateChanged.connect(payload => { try { renderDeveloperState(JSON.parse(payload)); } catch (_) {} });
      bridge.videoAgentStateChanged.connect(payload => { try { renderVideoAgentState(JSON.parse(payload)); } catch (_) {} });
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
      bridge.financeDraftChanged.connect(raw => {
        try {
          const draft = JSON.parse(raw);
          $('financeKind').value = draft.kind || 'expense';
          $('financeAmount').value = draft.amount || '';
          $('financeCategory').value = draft.category || '';
          $('financeDescription').value = draft.description || '';
          if (draft.occurred_at) $('financeDate').value = draft.occurred_at.slice(0, 16);
          setPage('finance');
          $('financeAmount').focus();
        } catch (_) {}
      });
      bridge.draftTextChanged.connect(text => {
        $('messageInput').value = String(text || '');
        $('messageInput').dispatchEvent(new Event('input'));
        $('messageInput').focus();
      });
      bridge.audioLevelChanged.connect(level => { state.audioLevel = Math.max(0, Math.min(1, Number(level) || 0)); $('voiceOverlay').style.setProperty('--audio-level', String(state.audioLevel)); });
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
    window.addEventListener('error', event => {
      openErrorDialog({ message: event.message || 'Необработанная ошибка JavaScript', stack: event.error?.stack || event.message, file: event.filename, line: event.lineno, code: 'UI-JS-ERROR' }, 'JavaScript');
    });
    window.addEventListener('unhandledrejection', event => {
      const reason = event.reason;
      openErrorDialog({ message: reason?.message || String(reason || 'Необработанное отклонение Promise'), stack: reason?.stack || String(reason), code: 'UI-PROMISE-REJECTION' }, 'Promise');
    });
    const financeDate = $('financeDate');
    if (financeDate && !financeDate.value) {
      const now = new Date();
      const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
      financeDate.value = local.toISOString().slice(0, 16);
    }
    $('newChatBtn').addEventListener('click', () => state.bridge?.newChat());
    $('figmaStartBtn')?.addEventListener('click', () => state.bridge?.startFigmaExport());
    $('videoRefreshBtn')?.addEventListener('click', () => state.bridge?.refreshVideoAgent());
    $('videoProjectRefreshBtn')?.addEventListener('click', () => state.bridge?.refreshVideoProjects());
    $('videoPlanBtn')?.addEventListener('click', () => {
      const topic = $('videoTopic').value.trim();
      if (!topic) { showToast('Укажи тему ролика', 'Сценарному агенту нужна хотя бы одна тема.'); return; }
      state.video.selected_scenario = null;
      state.video.selected_scenario_index = -1;
      state.video.scenario_options = [];
      state.video.analysis = {};
      state.video.plan_id = '';
      state.video.first_render_job_id = '';
      state.bridge?.generateVideoScenarios(topic);
    });
    $('videoCreateBtn')?.addEventListener('click', () => {
      if (state.video.plan_id && Number.isInteger(state.video.selected_scenario_index) && state.video.selected_scenario_index >= 0) {
        state.bridge?.selectVideoScenarioForFirstRender(state.video.plan_id, state.video.selected_scenario_index);
      } else if (state.video.selected_scenario) {
        state.bridge?.createVideoProjectFromScenario(
          $('videoTitle').value, $('videoAspect').value, $('videoResolution').value,
          $('videoFps').value, $('videoQuality').value, JSON.stringify(state.video.selected_scenario)
        );
      } else {
        state.bridge?.createVideoProject(
          $('videoTitle').value, $('videoNarration').value, $('videoAspect').value,
          $('videoDuration').value, $('videoResolution').value, $('videoFps').value, $('videoQuality').value, $('videoStyle').value
        );
      }
    });
    $('videoRenderBtn')?.addEventListener('click', () => state.bridge?.renderVideoProject($('videoRenderQuality').value));
    $('createAgentTaskBtn')?.addEventListener('click', createAgentTask);
    $('createReminderBtn')?.addEventListener('click', createReminder);
    $('reminderCancelBtn')?.addEventListener('click', () => $('reminderDialog')?.close());
    $('reminderCancelBtnSecondary')?.addEventListener('click', () => $('reminderDialog')?.close());
    $('reminderForm')?.addEventListener('submit', event => {
      event.preventDefault();
      const title = $('reminderTitle').value.trim();
      if (!title) return;
      try {
        const due = localDateTimeToIso($('reminderDueAt').value);
        const reminderId = $('reminderId').value;
        if (reminderId) state.bridge?.editReminder(reminderId, title, due);
        else state.bridge?.createReminder(title, due);
        $('reminderDialog').close();
      } catch (error) {
        showToast('Некорректная дата', error.message || 'Проверь дату и время.');
      }
    });
    $('financeVoiceBtn')?.addEventListener('click', () => state.bridge?.startFinanceVoiceEntry());
    $('financeForm')?.addEventListener('submit', event => {
      event.preventDefault();
      const amount=$('financeAmount').value.trim(), category=$('financeCategory').value.trim();
      if(!amount||!category)return;
      const date=$('financeDate').value, occurred=date?new Date(date).toISOString():'';
      state.bridge?.createFinanceTransaction($('financeKind').value,amount,category,$('financeDescription').value.trim(),occurred);
      $('financeAmount').value='';$('financeDescription').value='';
    });
    $('financePeriod')?.addEventListener('change',renderFinance);
    $('financeType')?.addEventListener('change',renderFinance);
    $('financeExportBtn')?.addEventListener('click',exportFinanceCsv);
    $('financeExportXlsxBtn')?.addEventListener('click',() => state.bridge?.exportFinanceXlsx());
    $('financeGoogleSyncBtn')?.addEventListener('click',() => state.bridge?.syncFinanceGoogleSheets());
    $('createMemoryBtn')?.addEventListener('click', createMemory);
    $('createKnowledgeBtn')?.addEventListener('click', createKnowledgeNode);
    $('refreshKnowledgeBtn')?.addEventListener('click', () => state.bridge?.refreshKnowledgeGraph());
    $('findKnowledgeLinksBtn')?.addEventListener('click', () => state.bridge?.findKnowledgeLinks());
    $('findSemanticKnowledgeLinksBtn')?.addEventListener('click', () => state.bridge?.findSemanticKnowledgeLinks());
    $('connectKnowledgeBtn')?.addEventListener('click', connectKnowledgeNodes);
    $('knowledgeSearch')?.addEventListener('input', renderKnowledgeGraph);
    $('knowledgeTypeFilter')?.addEventListener('change', renderKnowledgeGraph);
    $('deleteKnowledgeNodeBtn')?.addEventListener('click', () => {
      const node = state.knowledgeNodes.find(item => item.id === state.selectedKnowledgeNodeId);
      if (node?.source_type === 'manual' && confirm(`Удалить узел «${node.title}» и его связи?`)) state.bridge?.deleteKnowledgeNode(node.id);
    });
    $('createToolBtn')?.addEventListener('click', () => saveCatalog('tools'));
    $('appFormClose')?.addEventListener('click', closeFormDialog);
    $('appFormCancel')?.addEventListener('click', closeFormDialog);
    $('appForm')?.addEventListener('submit', event => {
      event.preventDefault();
      if (typeof activeFormSubmit !== 'function') { closeFormDialog(); return; }
      const values = {};
      new FormData(event.currentTarget).forEach((value, key) => { values[key] = value; });
      try { activeFormSubmit(values); }
      catch (error) { openErrorDialog(error, 'UI-FORM-SUBMIT'); }
    });
    $('errorDialogClose')?.addEventListener('click', () => $('errorDialog').close());
    $('errorDialogOk')?.addEventListener('click', () => $('errorDialog').close());
    $('errorCopyBtn')?.addEventListener('click', async () => {
      const payload = JSON.stringify(lastUiError || { stack: $('errorStack').value }, null, 2);
      try {
        if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(payload);
        else {
          const area = $('errorStack'); area.value = payload; area.focus(); area.select();
          if (!document.execCommand('copy')) throw new Error('Буфер обмена недоступен.');
        }
        showToast('Диагностика скопирована', 'Передай этот блок для устранения ошибки.');
      } catch (error) {
        $('errorStack').value = payload;
        $('errorStack').focus(); $('errorStack').select();
        showToast('Не удалось скопировать', 'Текст диагностики выделен — скопируй его вручную.');
      }
    });
    $('installSkillBtn')?.addEventListener('click', () => installExtensionFromPrompt('skill'));
    $('installPluginBtn')?.addEventListener('click', () => installExtensionFromPrompt('plugin'));
    $('refreshExtensionsBtn')?.addEventListener('click', () => state.bridge?.refreshExtensions());
    $('developerChooseBtn')?.addEventListener('click', () => state.bridge?.chooseDeveloperWorkspace());
    $('developerRefreshBtn')?.addEventListener('click', () => state.bridge?.refreshDeveloperWorkspace());
    $('developerApproveBtn')?.addEventListener('click', () => state.bridge?.approveDeveloperAction(true));
    $('developerDenyBtn')?.addEventListener('click', () => state.bridge?.approveDeveloperAction(false));
    $('developerGitRefreshBtn')?.addEventListener('click', () => state.bridge?.refreshDeveloperGit());
    $('developerTestsRunBtn')?.addEventListener('click', () => state.bridge?.runDeveloperTests());
    $('developerCommandRunBtn')?.addEventListener('click', () => {
      const commandId = $('developerCommandSelect')?.value || '';
      if (commandId) state.bridge?.runDeveloperCommand(commandId);
    });
    $('developerRunBtn')?.addEventListener('click', () => {
      const task = $('developerTaskInput').value.trim();
      if (task) state.bridge?.runDeveloperTask(task);
      else showToast('Нужна задача', 'Опиши, что Олег должен сделать в проекте.');
    });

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
    document.querySelectorAll('[data-page]').forEach(button => button.addEventListener('click', () => {
      const page = button.dataset.page;
      const moduleId = PAGE_CAPABILITIES[page] || page;
      openModule(moduleId);
    }));
    document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => { $('messageInput').value = button.dataset.prompt; $('messageInput').dispatchEvent(new Event('input')); $('messageInput').focus(); }));
    $('voiceBtn').addEventListener('click', () => state.bridge?.openVoiceMode());
    $('voiceBack').addEventListener('click', () => state.bridge?.closeVoiceMode());
    $('voiceEndBtn').addEventListener('click', () => state.bridge?.closeVoiceMode());
    $('voiceRecordBtn').addEventListener('click', () => state.bridge?.toggleVoiceRecording());
    $('transcriptToggle').addEventListener('click', toggleVoiceTranscript);
    $('voiceModelSelect').addEventListener('change', () => state.bridge?.setVoiceModel($('voiceModelSelect').value));
    $('modelSelect').addEventListener('change', () => { state.model = $('modelSelect').value; state.bridge?.setModel(state.model); });
    $('topRefresh').addEventListener('click', () => state.bridge?.refreshState());
    $('speechToggleBtn').addEventListener('click', () => state.bridge?.toggleSpeechOutput());
    $('voiceSpeechToggle').addEventListener('click', () => state.bridge?.toggleSpeechOutput());
    $('voiceVisualToggle').addEventListener('click', () => {
      state.voiceVisualizationEnabled = !state.voiceVisualizationEnabled;
      $('voiceVisualToggle').classList.toggle('on', state.voiceVisualizationEnabled);
      $('voiceVisualToggle').setAttribute('aria-checked', String(state.voiceVisualizationEnabled));
      $('voiceOverlay').classList.toggle('visualization-off', !state.voiceVisualizationEnabled);
    });
    $('speechStopBtn').addEventListener('click', () => state.bridge?.stopSpeech());
    $('inspectorRefresh').addEventListener('click', () => state.bridge?.refreshState());
    const refreshMobileDevices = () => {
      const raw = state.bridge?.getMobileDevices();
      if (!raw) return;
      let payload = {};
      try { payload = JSON.parse(raw); } catch (_) {}
      const host = $('mobileGatewayDevices');
      if (!host) return;
      host.replaceChildren();
      const devices = payload.devices || [];
      if (!devices.length) {
        const empty = document.createElement('p');
        empty.textContent = 'Пока нет сопряжённых устройств.';
        host.appendChild(empty);
        return;
      }
      devices.forEach(device => {
        const row = document.createElement('div');
        row.className = 'mobile-device-row';
        const details = document.createElement('div');
        const name = document.createElement('strong');
        name.textContent = device.name || 'Android';
        const meta = document.createElement('small');
        meta.textContent = device.id + ' · последний доступ: ' + (device.last_seen_at || 'неизвестно');
        details.append(name, meta);
        row.appendChild(details);
        if (!device.revoked_at) {
          const revoke = document.createElement('button');
          revoke.className = 'secondary-action';
          revoke.textContent = 'Отозвать';
          revoke.addEventListener('click', () => {
            const result = JSON.parse(state.bridge?.revokeMobileDevice(device.id) || '{}');
            if (result.revoked) refreshMobileDevices();
          });
          row.appendChild(revoke);
        } else {
          const revoked = document.createElement('small');
          revoked.textContent = 'Доступ отозван';
          row.appendChild(revoked);
        }
        host.appendChild(row);
      });
    };
    $('settingsBtn').addEventListener('click', () => {
      setPage('security');
      refreshMobileDevices();
    });
    $('mobileDevicesRefresh')?.addEventListener('click', refreshMobileDevices);
    $('mobileGatewayStart')?.addEventListener('click', () => {
      const raw = state.bridge?.startMobileGateway();
      if (!raw) return;
      let payload = {};
      try { payload = JSON.parse(raw); } catch (_) {}
      if (payload.error) {
        $('mobileGatewayStatus').textContent = payload.error;
        return;
      }
      $('mobileGatewayStatus').textContent = 'Шлюз запущен · ' + (payload.lan_addresses || payload.base_url);
      $('mobileGatewayPairing').hidden = false;
      $('mobileGatewayPairing').textContent =
        'Адрес: ' + payload.base_url + '\n' +
        'SHA-256 сертификата: ' + payload.certificate_sha256 + '\n' +
        'Одноразовый код: ' + payload.pairing_code + '\n' +
        'Истекает: ' + payload.expires_at + '\n\n' +
        (payload.security_note || '');
      $('mobileGatewayStart').disabled = false;
      $('mobileGatewayStart').textContent = 'Выдать новый код';
      $('mobileGatewayStop').disabled = false;
      refreshMobileDevices();
    });
    $('mobileGatewayStop')?.addEventListener('click', () => {
      state.bridge?.stopMobileGateway();
      $('mobileGatewayStatus').textContent = 'Шлюз остановлен.';
      $('mobileGatewayPairing').hidden = true;
      $('mobileGatewayStart').disabled = false;
      $('mobileGatewayStart').textContent = 'Запустить шлюз и получить код';
      $('mobileGatewayStop').disabled = true;
    });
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
