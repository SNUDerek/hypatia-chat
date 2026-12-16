const $ = selector => document.querySelector(selector);
const input = $('textarea'), historyBox = $('#history'), statusBox = $('#status');
let current = null, threads = [], busy = false;

const defaults = {system_prompt: 'You are Hypatia, a chat assistant', temperature: 0.6, top_p: 0.9,
  reasoning: 'off', context: 6144, max_tokens: 1024};
let settings = {...defaults};
const editor = $('#editor');
let editMode, target;

async function api(path, body, method = body ? 'POST' : 'GET') {
  const response = await fetch('/api/threads' + path, {
    method,
    headers: {'Content-Type': 'application/json', 'X-Chat-UI': '1'},
    body: JSON.stringify(body)
  });
  if (response.status === 401) location.replace("/login.html");
  if (!response.ok) throw Error('Request failed (' + response.status + '). Please retry.');
  return response;
}

function resize() {
  input.style.height = 'auto';
  input.style.height = input.scrollHeight + 2 + 'px';
  $('#send').disabled = busy || !input.value.trim();
}

function lock(value, text = '') {
  busy = value;
  statusBox.textContent = text;
  $('#new').disabled = busy;
  $('#settings').disabled = busy;
  $('nav').inert = busy;
  resize();
}

function label(thread) {
  return thread.metadata?.thread_name ||
    thread.values?.messages?.find(m => m.type === 'human')?.content?.slice(0, 70) ||
    'Chat · ' + new Date(thread.created_at).toLocaleDateString();
}

function sidebar() {
  const nav = $('nav');
  nav.replaceChildren();
  for (const thread of threads) {
    const name = label(thread);
    if (!name.toLowerCase().includes($('#search').value.toLowerCase())) continue;
    const button = document.createElement('button');
    button.textContent = button.title = name;
    const row = document.createElement('div');
    row.className = 'thread';
    row.classList.toggle('active', thread.thread_id === current);
    const more = document.createElement('button');
    more.className = 'more';
    more.setAttribute('aria-label', 'Manage ' + name);
    more.setAttribute('aria-expanded', 'false');
    more.textContent = '•••';
    more.onclick = () => {
      const old = $('.thread-menu');
      if (old) {
        const previous = old.previousElementSibling.querySelector('.more');
        previous.setAttribute('aria-expanded', 'false');
        old.remove();
        if (previous === more) return;
      }
      more.setAttribute('aria-expanded', 'true');
      const menu = document.createElement('div');
      menu.className = 'thread-menu';
      for (const action of ['Rename', 'Delete']) {
        const item = document.createElement('button');
        item.textContent = action;
        if (action === 'Delete') item.className = 'danger';
        item.onclick = () => {
          menu.remove();
          more.setAttribute('aria-expanded', 'false');
          edit(action, thread);
        };
        menu.append(item);
      }
      row.after(menu);
      menu.scrollIntoView({block: 'nearest'});
    };
    button.onclick = () => openChat(thread.thread_id, name);
    row.append(button, more);
    nav.append(row);
  }
  if (!nav.children.length) {
    const hint = document.createElement('p');
    hint.textContent = threads.length ? 'No matching chats' : 'No conversations yet';
    nav.append(hint);
  }
}

async function refresh() {
  const results = [];
  for (;;) {
    const page = await (await api('/search', {limit: 50, offset: results.length,
      sort_by: 'updated_at', sort_order: 'desc'})).json();
    results.push(...page);
    if (page.length < 50) break;
  }
  threads = results;
  sidebar();
}

// Render model text only. Never load images or interpret embedded HTML.
const markdown = window.markdownit({html: false, breaks: true}).disable('image');
markdown.validateLink = url => /^https?:\/\//i.test(url);
markdown.renderer.rules.table_open = () => '<div class="table-wrap"><table>';
markdown.renderer.rules.table_close = () => '</table></div>';

function copyButton(text, label) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = label;
  button.setAttribute('aria-live', 'polite');
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Copy unavailable';
    }
    setTimeout(() => { button.textContent = label; }, 1800);
  };
  return button;
}

function addResponseCopy(row, source) {
  const button = copyButton(source, 'Copy');
  button.className = 'copy-reply';
  button.title = 'Copy response as Markdown';
  button.setAttribute('aria-label', button.title);
  row.append(button);
}

function renderReply(row, text) {
  row.innerHTML = markdown.render(text);
  for (const link of row.querySelectorAll('a')) {
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  }
  for (const code of row.querySelectorAll('pre > code')) {
    const bar = document.createElement('div');
    bar.className = 'code-bar';
    bar.textContent = code.className.replace(/^language-/, '') || 'Code';
    bar.append(copyButton(code.textContent, 'Copy'));
    code.parentNode.before(bar);
  }
}

function message(type, text) {
  $('#empty').hidden = true;
  const row = document.createElement('article');
  row.className = type;
  if (type === 'ai') {
    renderReply(row, text);
    if (text) addResponseCopy(row, text);
  } else row.textContent = text;
  historyBox.append(row);
  return row;
}

function bottom() {
  $('section').scrollTop = $('section').scrollHeight;
}

async function openChat(id = null, title = 'New chat') {
  if (busy) return;
  document.body.classList.remove('open');
  lock(true, id ? 'Loading conversation…' : '');
  try {
    const state = id ? await (await api('/' + id + '/state')).json() : {};
    current = id;
    const thread = threads.find(t => t.thread_id === id);
    settings = {...defaults, ...thread?.metadata?.chat_settings};
    historyBox.replaceChildren();
    $('#empty').hidden = false;
    $('#title').textContent = title;
    for (const m of state.values?.messages || []) {
      if (['human','ai'].includes(m.type)) message(m.type, m.content);
    }
    input.value = '';
    sidebar();
    lock(false);
    bottom();
    input.focus();
  } catch (error) { lock(false, error.message); }
}

async function stream(response, row) {
  let pending = '', source = '';
  for await (const text of response.body.pipeThrough(new TextDecoderStream())) {
    pending += text;
    const blocks = pending.split(/\r?\n\r?\n/);
    pending = blocks.pop();
    for (const block of blocks) {
      const event = block.match(/^event: *(.+)$/m)?.[1];
      if (!event) continue;
      const data = JSON.parse(block.match(/^data: *(.+)$/m)[1]);
      if (event === 'end' && data.status === 'success' && source) {
        const pane = $('section');
        const follow = pane.scrollHeight - pane.scrollTop - pane.clientHeight < 100;
        addResponseCopy(row, source);
        if (follow) bottom();
        return;
      }
      if (event === 'error') throw Error('Generation failed. Reopen the thread to check its state.');
      if (event === 'messages/partial' || event === 'messages/complete') {
        const reply = data.find(m => m.type === 'ai');
        if (!reply?.content) continue;
        const pane = $('section');
        const follow = pane.scrollHeight - pane.scrollTop - pane.clientHeight < 100;
        source = reply.content;
        renderReply(row, source);
        statusBox.textContent = '';
        if (follow) bottom();
      }
    }
  }
  throw Error('Reply interrupted. Reopen the conversation to check its state.');
}

$('form').onsubmit = async e => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text || busy) return;
  lock(true, 'Thinking…');
  try {
    if (!current) {
      const name = text.replace(/\s+/g, ' ').slice(0, 70);
      const thread = await (await api('', {metadata: {thread_name: name, chat_settings: settings}})).json();
      current = thread.thread_id;
      $('#title').textContent = name;
      threads.unshift(thread);
      $('#search').value = '';
      sidebar();
    }
    input.value = '';
    resize();
    message('human', text);
    const row = message('ai', '');
    bottom();
    await stream(await api('/' + current + '/runs/stream', {
      assistant_id: 'chat', input: {messages: [{type: 'human', content: text}], chat_settings: settings},
      stream_mode: ['messages']
    }), row);
    await refresh();
    lock(false);
    input.focus();
  } catch (error) { lock(false, error.message); }
};

// Context choices follow the running server. /account/limits reads llama.cpp's per-slot size.
let limits = {context: 8192, max_reply: 4096};
function contextOptions() {
  const sizes = [2048, 4096, 6144, 8192, 16384, 32768, 65536, 131072, 262144, 524288, 1048576]
    .filter(size => size < limits.context).concat(limits.context);
  $('#context').replaceChildren(...sizes.map(size =>
    new Option(size.toLocaleString('en-US') + ' tokens' + (size === limits.context ? ' (server limit)' : ''), size)));
  $('#limit').textContent = limits.context.toLocaleString('en-US');
  $('#max_tokens').max = limits.max_reply;
  defaults.context = Math.min(6144, limits.context);
  defaults.max_tokens = Math.min(1024, limits.max_reply);
}
async function loadLimits() {
  const response = await fetch('/account/limits', {headers: {'X-Chat-UI': '1'}});
  if (response.ok) limits = await response.json();
  contextOptions();
}

function fill(values) {
  for (const key of Object.keys(defaults)) $('#' + key).value = values[key];
  // Saved budgets above the current limit are clamped by the server, so show the limit.
  if (Number(values.context) > limits.context) $('#context').value = limits.context;
  else if (!$('#context').value) $('#context').value = defaults.context;
}

function edit(mode, thread) {
  if (busy) return;
  editMode = mode;
  target = thread;
  const deleting = mode === 'Delete';
  $('#dialog-title').textContent = mode === 'Settings' ? 'Chat settings' : mode + ' chat';
  $('#name-field').hidden = mode !== 'Rename';
  $('#name').disabled = mode !== 'Rename';
  $('#name').value = mode === 'Rename' ? label(thread) : '';
  $('#warning').hidden = !deleting;
  $('#warning').textContent = deleting ? 'Permanently delete “' + label(thread) + '” and all its messages? This cannot be undone.' : '';
  $('#restore').hidden = $('fieldset').hidden = $('fieldset').disabled = mode !== 'Settings';
  $('#save').textContent = deleting ? 'Delete' : 'Save';
  $('#save').classList.toggle('danger', deleting);
  $('#error').textContent = '';
  fill(settings);
  editor.showModal();
  if (deleting) $('#cancel').focus();
  if (mode === 'Rename') $('#name').select();
}

$('#settings').onclick = () => edit('Settings', threads.find(t => t.thread_id === current));
$('#cancel').onclick = () => editor.close();
$('#restore').onclick = () => fill(defaults);
editor.oncancel = e => { if ($('#save').disabled) e.preventDefault(); };
$('#edit-form').onsubmit = async e => {
  e.preventDefault();
  const id = target?.thread_id;
  const deleting = editMode === 'Delete';
  $('#save').disabled = $('#cancel').disabled = true;
  try {
    if (deleting) {
      await api('/' + id, undefined, 'DELETE');
      threads = threads.filter(t => t.thread_id !== id);
      if (id === current) await openChat();
    } else {
      let patch;
      if (editMode === 'Rename') {
        const name = $('#name').value.trim();
        if (!name) throw Error('Enter a chat title.');
        patch = {thread_name: name};
      } else {
        const values = {};
        for (const [key, value] of Object.entries(defaults)) {
          const field = $('#' + key);
          if (typeof value === 'number' && !field.value) throw Error('Complete every numeric field.');
          values[key] = typeof value === 'number' ? Number(field.value) : field.value;
        }
        if (values.context - values.max_tokens < 544 + Math.ceil(values.system_prompt.length / 4))
          throw Error('Increase the context budget or shorten the prompt or reply limit.');
        patch = {chat_settings: values};
      }
      if (id) {
        const updated = await (await api('/' + id, {metadata: patch}, 'PATCH')).json();
        target.metadata = updated.metadata;
        if (id === current) $('#title').textContent = label(target);
      }
      if (patch.chat_settings) settings = patch.chat_settings;
    }
    sidebar();
    editor.close();
  } catch (error) { $('#error').textContent = error.message; }
  finally { $('#save').disabled = $('#cancel').disabled = false; }
};

input.oninput = resize;
input.onkeydown = e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $('form').requestSubmit();
  }
};
$('#new').onclick = () => openChat();
$('#search').oninput = sidebar;
$('#menu').onclick = () => document.body.classList.add('open');
$('#close').onclick = $('#shade').onclick = () => document.body.classList.remove('open');
loadLimits().catch(contextOptions);
refresh().catch(error => { statusBox.textContent = error.message; });
input.focus();
