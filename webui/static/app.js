'use strict';

/* Sapling AI — chat page.
   Talks to webui/server.py: GET /api/models, POST /api/chat (streamed). */

const $ = (id) => document.getElementById(id);
const store = {
  get(key, fallback) {
    try { const v = localStorage.getItem('sapling.' + key); return v === null ? fallback : JSON.parse(v); }
    catch { return fallback; }
  },
  set(key, value) { localStorage.setItem('sapling.' + key, JSON.stringify(value)); },
};

const DEFAULTS = { temperature: 0.7, top_p: 0.9, repetition_penalty: 1.1, max_new_tokens: 300 };
const SETTINGS = [
  { key: 'temperature', label: 'Creativity', tech: 'temperature', min: 0.1, max: 1.5, step: 0.05, ends: ['Careful', 'Creative'],
    hint: 'Low gives safer, more predictable answers. High gives more varied answers, with more mistakes.' },
  { key: 'top_p', label: 'Word choice', tech: 'top-p', min: 0.5, max: 1, step: 0.01, ends: ['Likely words only', 'Any word'],
    hint: 'How many of the possible next words Sapling chooses from.' },
  { key: 'repetition_penalty', label: 'Avoid repeating', tech: 'repetition penalty', min: 1, max: 1.5, step: 0.01, ends: ['Off', 'Strong'],
    hint: 'Stops Sapling from saying the same thing again and again. Too strong, and it avoids normal words too.' },
  { key: 'max_new_tokens', label: 'Answer length', tech: 'max new tokens', min: 32, max: 1024, step: 16, ends: ['Short', 'Long'],
    hint: 'The most tokens (pieces of words) one answer can have.' },
];

const SUGGESTIONS = {
  chat: [
    { text: 'Who are you?', note: 'English' },
    { text: 'ඔබව හැදුවේ කවුද?', note: 'Sinhala: who made you?' },
    { text: 'Explain what a computer virus is in simple words.', note: 'English' },
    { text: 'අධ්‍යාපනයේ වැදගත්කම ගැන කෙටි ඡේදයක් ලියන්න.', note: 'Sinhala: a short paragraph on education' },
  ],
  base: [
    { text: 'Sri Lanka is an island in the Indian Ocean', note: 'Sapling continues the sentence' },
    { text: 'ශ්‍රී ලංකාව යනු', note: 'Sinhala: "Sri Lanka is…"' },
    { text: 'The most important skill for a student is', note: 'Sapling continues the sentence' },
    { text: 'අධ්‍යාපනය යනු', note: 'Sinhala: "Education is…"' },
  ],
};

const ICONS = {
  copy: '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="7" y="7" width="9.5" height="9.5" rx="2"/><path d="M13 7V5a1.5 1.5 0 0 0-1.5-1.5h-6A1.5 1.5 0 0 0 4 5v6a1.5 1.5 0 0 0 1.5 1.5H7"/></svg>',
  check: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4.5 10.5l3.5 3.5 7.5-8"/></svg>',
  again: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M15.5 8.5A6 6 0 1 0 16 12"/><path d="M16 4v4.5h-4.5"/></svg>',
  x: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 6l8 8M14 6l-8 8"/></svg>',
  tick: '<svg class="picker-check" viewBox="0 0 20 20" aria-hidden="true"><path d="M4.5 10.5l3.5 3.5 7.5-8"/></svg>',
};

const state = {
  models: [],
  modelId: store.get('model', null),
  chats: store.get('chats', []),
  chatId: null,
  busy: false,
  controller: null,
  settings: { ...DEFAULTS, ...store.get('settings', {}) },
  hidden: store.get('hiddenModels', []),   // model ids hidden from the list (Settings → Models)
};

/* ---------------------------------------------------------------- helpers */

const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const unentity = (s) => s.replace(/&(quot|amp|#39|apos|lt|gt|nbsp);/g, (_, e) =>
  ({ quot: '"', amp: '&', '#39': "'", apos: "'", lt: '<', gt: '>', nbsp: ' ' }[e]));
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const fmtParams = (p) => (p >= 1e9 ? (p / 1e9).toFixed(2) + 'B' : (p / 1e6).toFixed(1) + 'M');
const currentModel = () => state.models.find((m) => m.id === state.modelId);
const isHidden = (m) => state.hidden.includes(m.id);
const bySize = (a, b) => (a.params || 0) - (b.params || 0) || a.name.localeCompare(b.name);
const currentChat = () => state.chats.find((c) => c.id === state.chatId);
const hasSinhala = (s) => /[඀-෿]/.test(s);

/* A plant that grows with the model: more parameters, taller stem, more leaves. */
function plantSVG(params) {
  const t = Math.min(1, Math.max(0, (Math.log10(params || 1e7) - 7) / (Math.log10(3e9) - 7)));
  const gx = 28, gy = 63;
  const H = 20 + t * 38;
  const top = gy - H;
  const leaves = 2 + Math.round(t * 7);
  const spread = 0.28 + 0.42 * t;
  const base = 9 + 9 * t;
  let leafSvg = '';
  for (let i = leaves - 1; i >= 0; i--) {
    const f = leaves > 1 ? 1 - (i / (leaves - 1)) * spread : 1;
    const y = gy - H * f;
    const right = i % 2 === 0;
    const len = base * (i === 0 ? 1.05 : 0.82 + 0.3 * (i / Math.max(1, leaves - 1)));
    const angle = right ? -38 - (i === 0 ? 4 : 0) : -142;
    const fill = i === 0 ? 'var(--shoot)' : 'var(--leaf)';
    const l = len;
    leafSvg += `<path transform="translate(${gx + (right ? 0.6 : -0.6)} ${y.toFixed(1)}) rotate(${angle})" d="M0 0 C${(l * .3).toFixed(1)} ${(-l * .34).toFixed(1)} ${(l * .74).toFixed(1)} ${(-l * .34).toFixed(1)} ${l.toFixed(1)} 0 C${(l * .74).toFixed(1)} ${(l * .24).toFixed(1)} ${(l * .3).toFixed(1)} ${(l * .28).toFixed(1)} 0 0Z" fill="${fill}"/>`;
  }
  const sw = (1.6 + t * 2.6).toFixed(1);
  return `<svg viewBox="0 0 56 64" aria-hidden="true">
    <path d="M${gx} ${gy} C${gx} ${(gy - H * .45).toFixed(1)} ${gx - 1.2} ${(gy - H * .75).toFixed(1)} ${gx + .3} ${top.toFixed(1)}" fill="none" stroke="var(--stem)" stroke-width="${sw}" stroke-linecap="round"/>
    ${leafSvg}</svg>`;
}

/* Small, safe Markdown: paragraphs, lists, **bold**, `code`, ``` blocks. */
function markdown(src) {
  const blocks = [];
  src = unentity(src).replace(/```[^\n`]*\n?([\s\S]*?)(```|$)/g, (_, code) => {
    blocks.push(`<pre><code>${esc(code.replace(/\n$/, ''))}</code></pre>`);
    return `\n\u0000${blocks.length - 1}\u0000\n`;
  });
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  let html = '', para = [], list = null;
  const flushPara = () => { if (para.length) { html += `<p>${para.map(inline).join('<br>')}</p>`; para = []; } };
  const flushList = () => {
    if (list) { html += `<${list.type}>${list.items.map((i) => `<li>${inline(i)}</li>`).join('')}</${list.type}>`; list = null; }
  };
  for (const raw of src.split('\n')) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^\u0000(\d+)\u0000$/))) { flushPara(); flushList(); html += blocks[+m[1]]; continue; }
    if ((m = line.match(/^\s*[-*•]\s+(.*)/))) { flushPara(); if (list?.type !== 'ul') { flushList(); list = { type: 'ul', items: [] }; } list.items.push(m[1]); continue; }
    if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { flushPara(); if (list?.type !== 'ol') { flushList(); list = { type: 'ol', items: [] }; } list.items.push(m[1]); continue; }
    if ((m = line.match(/^#{1,6}\s+(.*)/))) { flushPara(); flushList(); html += `<p><strong>${inline(m[1])}</strong></p>`; continue; }
    if (!line.trim()) { flushPara(); flushList(); continue; }
    flushList();
    para.push(line);
  }
  flushPara(); flushList();
  return html;
}

/* ---------------------------------------------------------------- models */

async function loadModels() {
  try {
    const res = await fetch('/api/models');
    const data = await res.json();
    state.models = data.models;
    hideBanner();
  } catch {
    showBanner('Can’t reach the Sapling server. Start it with <code>python3 webui/server.py</code>, then reload this page.');
    $('modelBtnName').textContent = 'Server not running';
    return;
  }
  const available = state.models.filter((m) => m.available);
  if (!available.length) {
    showBanner('No models found. Copy a model file (<code>.pth</code>) into the <code>out</code> folder, then reload this page.');
  }
  // Never hide every model: if all usable ones are hidden, show them all again.
  if (available.length && available.every(isHidden)) setHidden([]);
  const usable = available.filter((m) => !isHidden(m));
  if (!usable.some((m) => m.id === state.modelId)) state.modelId = bestModel()?.id ?? null;
  renderModelButton();
  renderPicker();
  renderModelToggles();
  renderWelcome();
}

/* The default model: the biggest shown chat model (or base model if there is no chat one). */
function bestModel() {
  const shown = state.models.filter((m) => m.available && !isHidden(m)).sort(bySize);
  return shown.filter((m) => m.type !== 'base').at(-1) || shown.at(-1);
}

function setHidden(ids) {
  state.hidden = ids;
  store.set('hiddenModels', ids);
}

/* Settings → Models: a switch per model to show or hide it in the list. */
function renderModelToggles() {
  const models = [...state.models].sort(bySize);
  const shownUsable = models.filter((m) => m.available && !isHidden(m));
  $('modelToggles').innerHTML = models.map((m) => {
    const on = !isHidden(m);
    const lastOne = on && m.available && shownUsable.length === 1;
    const meta = m.available ? `${m.type === 'base' ? 'Base' : 'Chat'}, ${fmtParams(m.params)}` : esc(m.problem || 'Not available');
    return `<li class="model-toggle ${on ? '' : 'off'}">
      <span class="mt-plant">${plantSVG(m.params)}</span>
      <label class="mt-text" for="mt-${esc(m.id)}"><span class="mt-name">${esc(m.name)}</span><span class="mt-meta">${meta}</span></label>
      <input class="switch" type="checkbox" role="switch" id="mt-${esc(m.id)}" data-id="${esc(m.id)}" ${on ? 'checked' : ''} ${lastOne ? 'disabled title="At least one model must stay in the list"' : ''}
             aria-label="Show ${esc(m.name)} in the model list">
    </li>`;
  }).join('');
}

function renderModelButton() {
  const m = currentModel();
  $('modelBtnPlant').innerHTML = m ? plantSVG(m.params) : '';
  $('modelBtnName').textContent = m ? m.name : 'No model';
  $('modelBtnMeta').textContent = m ? `${m.type === 'base' ? 'Base model' : 'Chat'}, ${fmtParams(m.params)} parameters` : '';
  const base = m?.type === 'base';
  $('input').placeholder = base ? 'Start a sentence…' : 'Message Sapling…';
}

function renderPicker() {
  const sorted = state.models.filter((m) => !isHidden(m)).sort(bySize);
  const hiddenCount = state.models.length - sorted.length;
  $('pickerHidden').hidden = !hiddenCount;
  $('pickerHidden').innerHTML = hiddenCount
    ? `${hiddenCount} ${hiddenCount === 1 ? 'model is' : 'models are'} hidden. <button type="button" id="showHidden">Show in Settings</button>`
    : '';
  $('pickerList').innerHTML = sorted.map((m) => `
    <li>
      <button class="picker-item" type="button" role="menuitemradio" data-id="${esc(m.id)}"
              aria-checked="${m.id === state.modelId}" ${m.available ? '' : 'disabled'}>
        <span class="picker-plant">${plantSVG(m.params)}</span>
        <span class="picker-info">
          <span class="picker-name">${esc(m.name)}
            <span class="picker-type ${m.type === 'base' ? 'base' : ''}">${m.type === 'base' ? 'Base' : 'Chat'}</span>
          </span>
          <span class="picker-params">${m.available ? `${fmtParams(m.params)} parameters, ${Math.round(m.size_mb)} MB` : esc(m.problem || 'Not available')}</span>
          ${m.about ? `<span class="picker-about">${esc(m.about)}</span>` : ''}
        </span>
        ${ICONS.tick}
      </button>
    </li>`).join('');
}

function openPicker() {
  loadModels(); // pick up models copied into out/ since the page loaded
  const r = $('modelBtn').getBoundingClientRect();
  const pop = $('modelPicker');
  pop.style.top = `${r.bottom + 8}px`;
  pop.style.left = `${Math.max(12, Math.min(r.left, window.innerWidth - pop.offsetWidth - 12))}px`;
  pop.hidden = false;
  pop.style.left = `${Math.max(12, Math.min(r.left, window.innerWidth - pop.offsetWidth - 12))}px`;
  $('modelBtn').setAttribute('aria-expanded', 'true');
  pop.querySelector('[aria-checked="true"]')?.focus();
}
function closePicker() {
  $('modelPicker').hidden = true;
  $('modelBtn').setAttribute('aria-expanded', 'false');
}

function selectModel(id) {
  state.modelId = id;
  store.set('model', id);
  renderModelButton();
  renderPicker();
  renderWelcome();
  closePicker();
  $('input').focus();
}

/* ---------------------------------------------------------------- welcome */

function renderWelcome() {
  const chat = currentChat();
  const empty = !chat || !chat.messages.length;
  $('welcome').hidden = !empty;
  if (!empty) return;
  const base = currentModel()?.type === 'base';
  $('welcomeTitle').textContent = base ? 'Sapling continues your text.' : 'Hi, I’m Sapling.';
  $('welcomeSub').textContent = base
    ? 'This base model has read 2 billion tokens but has not been taught to chat. Type the start of a sentence, and it writes what comes next.'
    : 'A small language model that speaks English and Sinhala, trained from scratch in Sri Lanka.';
  $('suggestions').innerHTML = SUGGESTIONS[base ? 'base' : 'chat'].map((s) => `
    <button class="suggestion" type="button" data-text="${esc(s.text)}">
      <span ${hasSinhala(s.text) ? 'lang="si"' : ''}>${esc(s.text)}</span><small>${esc(s.note)}</small>
    </button>`).join('');
}

/* ---------------------------------------------------------------- chats */

function saveChats() {
  state.chats = state.chats.slice(0, 100);
  store.set('chats', state.chats);
}

function renderHistory() {
  const list = [...state.chats].sort((a, b) => b.updated - a.updated);
  if (!list.length) { $('history').innerHTML = '<p class="history-empty">Your chats will appear here.</p>'; return; }
  const today = new Date().setHours(0, 0, 0, 0);
  const groups = { Today: [], Yesterday: [], Earlier: [] };
  for (const c of list) {
    const g = c.updated >= today ? 'Today' : c.updated >= today - 864e5 ? 'Yesterday' : 'Earlier';
    groups[g].push(c);
  }
  $('history').innerHTML = Object.entries(groups).filter(([, cs]) => cs.length).map(([name, cs]) => `
    <p class="history-group">${name}</p>
    ${cs.map((c) => `
      <div class="history-item ${c.id === state.chatId ? 'active' : ''}">
        <button class="history-open" type="button" data-id="${c.id}" ${hasSinhala(c.title) ? 'lang="si"' : ''}>${esc(c.title)}</button>
        <button class="history-del" type="button" data-del="${c.id}" aria-label="Delete chat: ${esc(c.title)}">${ICONS.x}</button>
      </div>`).join('')}`).join('');
}

function openChat(id) {
  if (state.busy) stop();
  state.chatId = id;
  renderMessages();
  renderHistory();
  renderWelcome();
  closeNav();
}

function newChat() {
  openChat(null);
  $('input').value = '';
  autosize();
  $('input').focus();
}

function deleteChat(id) {
  state.chats = state.chats.filter((c) => c.id !== id);
  saveChats();
  if (state.chatId === id) newChat(); else renderHistory();
}

/* ---------------------------------------------------------------- messages */

function messageHTML(msg, index) {
  if (msg.role === 'user') {
    return `<li class="msg msg-user"><div class="bubble" ${hasSinhala(msg.content) ? 'lang="si"' : ''}>${esc(msg.content)}</div></li>`;
  }
  return `<li class="msg msg-bot" data-index="${index}">
      <svg class="msg-avatar" aria-hidden="true"><use href="#sapling-mark"/></svg>
      <div>
        <div class="msg-head"><span class="msg-model">${esc(msg.modelName || 'Sapling')}</span>${msg.kind === 'base' ? '<span class="msg-kind">continued your text</span>' : ''}</div>
        <div class="msg-body" ${hasSinhala(msg.content) ? 'lang="si"' : ''}>${bodyHTML(msg)}</div>
        ${msg.error ? `<p class="msg-error">${esc(msg.error)}</p>` : ''}
        <div class="msg-foot">${footHTML(msg)}</div>
      </div>
    </li>`;
}

function bodyHTML(msg, streaming = false) {
  const cursor = streaming ? '<span class="cursor" aria-hidden="true"></span>' : '';
  if (msg.status === 'loading' && !msg.content) return `<p class="status-line">Loading ${esc(msg.modelName)}… the first answer takes a few seconds.</p>`;
  if (msg.kind === 'base') {
    const text = (s) => esc(unentity(s)).replace(/\n/g, '<br>');
    return `<p><span class="prompt-echo">${text(msg.prompt || '')}</span>${text(msg.content)}${cursor}</p>`;
  }
  if (!msg.content) return streaming ? `<p>${cursor}</p>` : '';
  const html = markdown(msg.content);
  return streaming ? html.replace(/(<\/(p|li|code)>)(?!.*<\/(p|li|code)>)/s, `${cursor}$1`) : html;
}

function footHTML(msg) {
  if (msg.streaming) return '';
  const s = msg.stats;
  const stats = s ? `${s.tokens} tokens, ${s.tps} tokens/s${msg.stopped ? ', stopped' : ''}` : (msg.stopped ? 'Stopped' : '');
  return `<button class="icon-btn" type="button" data-act="copy" aria-label="Copy answer" title="Copy">${ICONS.copy}</button>
    <button class="icon-btn" type="button" data-act="again" aria-label="Write a new answer" title="Write a new answer">${ICONS.again}</button>
    <span class="msg-stats">${stats}</span>`;
}

function renderMessages() {
  const chat = currentChat();
  $('messages').innerHTML = chat ? chat.messages.map(messageHTML).join('') : '';
  scrollToEnd(true);
}

function nearBottom() {
  const t = $('thread');
  return t.scrollHeight - t.scrollTop - t.clientHeight < 120;
}
function scrollToEnd(force) {
  const t = $('thread');
  if (force || nearBottom()) t.scrollTop = t.scrollHeight;
}

/* ---------------------------------------------------------------- sending */

async function send(text) {
  const model = currentModel();
  if (!model || state.busy) return;
  let chat = currentChat();
  if (!chat) {
    chat = { id: uid(), title: text.slice(0, 60), messages: [], updated: Date.now() };
    state.chats.unshift(chat);
    state.chatId = chat.id;
  }
  chat.messages.push({ role: 'user', content: text });
  await answer(chat, model);
}

async function answer(chat, model) {
  const history = chat.messages.filter((m) => !m.error || m.content).map((m) => ({ role: m.role, content: m.content }));
  const lastUser = history[history.length - 1].content;
  const msg = {
    role: 'assistant', content: '', model: model.id, modelName: model.name, kind: model.type,
    prompt: model.type === 'base' ? lastUser : undefined, streaming: true, status: model.loaded ? 'thinking' : 'loading',
  };
  chat.messages.push(msg);
  chat.updated = Date.now();
  renderWelcome();
  renderMessages();
  renderHistory();
  saveChats();
  setBusy(true);

  const index = chat.messages.length - 1;
  const el = () => $('messages').querySelector(`[data-index="${index}"]`);
  const paint = () => {
    const node = el();
    if (!node) return;
    const stick = nearBottom();
    node.querySelector('.msg-body').innerHTML = bodyHTML(msg, msg.streaming);
    if (hasSinhala(msg.content)) node.querySelector('.msg-body').lang = 'si';
    if (stick) scrollToEnd(true);
  };

  state.controller = new AbortController();
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: model.id, messages: history, ...state.settings }),
      signal: state.controller.signal,
    });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      throw new Error(j.error || `The server answered with error ${res.status}.`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let cut;
      while ((cut = buf.indexOf('\n\n')) >= 0) {
        const line = buf.slice(0, cut);
        buf = buf.slice(cut + 2);
        if (!line.startsWith('data: ')) continue;
        const ev = JSON.parse(line.slice(6));
        if (ev.status) msg.status = ev.status;
        if (ev.text) msg.content += ev.text;
        if (ev.error) msg.error = ev.error;
        if (ev.done) msg.stats = { tokens: ev.tokens, tps: ev.tps, seconds: ev.seconds };
        paint();
      }
    }
    model.loaded = true;
  } catch (err) {
    if (err.name === 'AbortError') msg.stopped = true;
    else msg.error = err.message === 'Failed to fetch' ? 'Lost the connection to the Sapling server. Is it still running?' : err.message;
  }
  msg.streaming = false;
  delete msg.status;
  if (!msg.content && !msg.error && !msg.stopped) msg.error = 'Sapling gave an empty answer. Try again.';
  state.controller = null;
  setBusy(false);
  chat.updated = Date.now();
  saveChats();
  const node = el();
  if (node) node.outerHTML = messageHTML(msg, index);
  scrollToEnd(false);
}

function stop() {
  state.controller?.abort();
}

function again(index) {
  const chat = currentChat();
  const model = currentModel();
  if (!chat || !model || state.busy) return;
  chat.messages.splice(index); // drop this answer (and anything after it)
  answer(chat, model);
}

function setBusy(busy) {
  state.busy = busy;
  $('sendBtn').classList.toggle('busy', busy);
  $('sendBtn').setAttribute('aria-label', busy ? 'Stop answering' : 'Send');
  updateSend();
}

function updateSend() {
  $('sendBtn').disabled = !state.busy && (!$('input').value.trim() || !currentModel());
}

function autosize() {
  const t = $('input');
  t.style.height = 'auto';
  t.style.height = Math.min(t.scrollHeight, 220) + 'px';
}

/* ---------------------------------------------------------------- settings */

function renderSettings() {
  $('settingsSliders').innerHTML = SETTINGS.map((s) => `
    <div class="setting">
      <div class="setting-top">
        <label for="set-${s.key}">${s.label}<span class="setting-tech">${s.tech}</span></label>
        <output id="out-${s.key}" for="set-${s.key}">${state.settings[s.key]}</output>
      </div>
      <p>${s.hint}</p>
      <input type="range" id="set-${s.key}" data-key="${s.key}" min="${s.min}" max="${s.max}" step="${s.step}" value="${state.settings[s.key]}">
      <div class="setting-ends"><span>${s.ends[0]}</span><span>${s.ends[1]}</span></div>
    </div>`).join('');
}

function toggleSettings(open) {
  const panel = $('settings');
  open = open ?? panel.hidden;
  panel.hidden = !open;
  $('settingsBtn').setAttribute('aria-expanded', String(open));
  if (open) panel.querySelector('input')?.focus();
}

/* ---------------------------------------------------------------- theme & nav */

const THEMES = ['system', 'light', 'dark'];
function applyTheme(mode) {
  if (mode === 'system') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = mode;
  localStorage.setItem('sapling.theme', mode);
  $('themeBtn').dataset.mode = mode;
  $('themeLabel').textContent = { system: 'System', light: 'Light', dark: 'Dark' }[mode];
}

function closeNav() { $('app').classList.remove('nav-open'); $('scrim').hidden = true; }

function showBanner(html) { $('banner').innerHTML = html; $('banner').hidden = false; }
function hideBanner() { $('banner').hidden = true; }

/* ---------------------------------------------------------------- events */

$('composer').addEventListener('submit', (e) => {
  e.preventDefault();
  if (state.busy) { stop(); return; }
  const text = $('input').value.trim();
  if (!text) return;
  $('input').value = '';
  autosize();
  updateSend();
  send(text);
});

$('input').addEventListener('input', () => { autosize(); updateSend(); });
$('input').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!state.busy) $('composer').requestSubmit();
  }
});

$('suggestions').addEventListener('click', (e) => {
  const b = e.target.closest('.suggestion');
  if (b) send(b.dataset.text);
});

$('messages').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-act]');
  if (!b) return;
  const index = +b.closest('.msg-bot').dataset.index;
  const msg = currentChat()?.messages[index];
  if (!msg) return;
  if (b.dataset.act === 'copy') {
    await navigator.clipboard.writeText((msg.kind === 'base' ? msg.prompt : '') + unentity(msg.content));
    b.innerHTML = ICONS.check;
    setTimeout(() => { b.innerHTML = ICONS.copy; }, 1400);
  }
  if (b.dataset.act === 'again') again(index);
});

$('newChat').addEventListener('click', newChat);
$('history').addEventListener('click', (e) => {
  const del = e.target.closest('[data-del]');
  if (del) { deleteChat(del.dataset.del); return; }
  const open = e.target.closest('[data-id]');
  if (open) openChat(open.dataset.id);
});

$('modelBtn').addEventListener('click', (e) => {
  e.stopPropagation();
  $('modelPicker').hidden ? openPicker() : closePicker();
});
$('pickerList').addEventListener('click', (e) => {
  const b = e.target.closest('.picker-item');
  if (b && !b.disabled) selectModel(b.dataset.id);
});
document.addEventListener('click', (e) => {
  if (!$('modelPicker').hidden && !e.target.closest('#modelPicker')) closePicker();
});
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  if (!$('modelPicker').hidden) { closePicker(); $('modelBtn').focus(); }
  else if (!$('settings').hidden) { toggleSettings(false); $('settingsBtn').focus(); }
  else if (state.busy) stop();
});

$('settingsBtn').addEventListener('click', () => toggleSettings());
$('settingsClose').addEventListener('click', () => toggleSettings(false));
$('modelToggles').addEventListener('change', (e) => {
  const id = e.target.dataset.id;
  if (!id) return;
  setHidden(e.target.checked ? state.hidden.filter((h) => h !== id) : [...new Set([...state.hidden, id])]);
  if (!e.target.checked && state.modelId === id) {
    const next = bestModel();
    if (next) { state.modelId = next.id; store.set('model', next.id); }
  }
  renderModelButton();
  renderPicker();
  renderModelToggles();
  renderWelcome();
  $('mt-' + id)?.focus();
});
$('pickerHidden').addEventListener('click', (e) => {
  if (!e.target.closest('#showHidden')) return;
  closePicker();
  toggleSettings(true);
});
$('settingsSliders').addEventListener('input', (e) => {
  const key = e.target.dataset.key;
  if (!key) return;
  state.settings[key] = +e.target.value;
  $('out-' + key).textContent = e.target.value;
  store.set('settings', state.settings);
});
$('settingsReset').addEventListener('click', () => {
  state.settings = { ...DEFAULTS };
  store.set('settings', state.settings);
  renderSettings();
});

$('themeBtn').addEventListener('click', () => {
  const now = localStorage.getItem('sapling.theme') || 'system';
  applyTheme(THEMES[(THEMES.indexOf(now) + 1) % THEMES.length]);
});
$('menuBtn').addEventListener('click', () => { $('app').classList.add('nav-open'); $('scrim').hidden = false; });
$('scrim').addEventListener('click', closeNav);

/* ---------------------------------------------------------------- start */

applyTheme(localStorage.getItem('sapling.theme') || 'system');
renderSettings();
renderHistory();
renderWelcome();
loadModels();
$('input').focus();
