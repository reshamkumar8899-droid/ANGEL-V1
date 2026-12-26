/* =============================================
   A.N.G.E.L — Variant I  |  Frontend Logic
   WebSocket-based communication
   ============================================= */

'use strict';

const WS_URL = 'ws://127.0.0.1:7772';
let socket = null;
let micActive = false;
let currentBackend = 'local';   // updated on config message
let callMe = '';                // what Angel calls the user, '' for no name
function setName(name) {
  callMe = window.callMe = name || '';
  document.querySelector('.user-badge').textContent = callMe.toUpperCase();
}

// ── WebSocket ─────────────────────────────────────────────
function connect() {
  socket = new WebSocket(WS_URL);

  socket.onopen = () => {
    console.log('[Angel] Connected');
    resetMic();
    setState('LISTENING');
  };

  socket.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      handleEvent(msg);
    } catch (e) {
      console.error('[Angel] Bad message:', e);
    }
  };

  socket.onclose = () => {
    resetMic();
    setState('OFFLINE');
    setTimeout(connect, 2500);   // auto-reconnect
  };

  socket.onerror = () => {
    setState('OFFLINE');
  };
}

function send(obj) {
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify(obj));
  }
}

// ── Event handler ─────────────────────────────────────────
function handleEvent(msg) {
  switch (msg.type) {
    case 'status':
      setState(msg.state);
      break;
    case 'message':
      addMessage(msg.role, formatText(msg.content));
      if (msg.role === 'assistant') {
        setResponseText(formatText(msg.content));
        window.mateSay?.(msg.content);
      }
      break;
    case 'heard':           // what she understood from the microphone
      resetMic();
      addMessage('user', formatText(msg.text));
      setTranscript(msg.text);
      toHer(msg);
      break;
    case 'transcript':
      setTranscript(msg.content || '');
      break;
    case 'mic_stopped':
      resetMic();
      clearTranscript();
      break;
    case 'config':
      currentBackend = msg.backend || 'local';
      setName(msg.settings.CALL_ME);
      body = msg.settings.AVATAR;
      if (!isOverlayMode) window.wearAvatar?.(body);
      signs = {}; showSign();
      (msg.signs || []).forEach(showSign);
      toHer(msg);
      showWake(msg.wake_on !== false);
      // Show model picker for OpenAI-compatible backends
      if (currentBackend === 'openai') {
        const picker = document.getElementById('modelPicker');
        if (picker) picker.style.display = '';
        if (msg.current_model) setCurrentModelDisplay(msg.current_model);
        // Auto-fetch models on connect
        send({ type: 'fetch_models' });
      }
      break;
    case 'models':
      populateModelDropdown(msg.models || [], msg.current || '');
      break;
    case 'setting':
      if (msg.name === 'CALL_ME') setName(msg.value);
      if (msg.name === 'AVATAR' && !isOverlayMode) window.wearAvatar?.(msg.value);
      if (msg.name === 'LISTEN') showWake(msg.value === 'on');
      toHer(msg);
      break;
    case 'model_changed':
      setCurrentModelDisplay(msg.model);
      break;
    case 'reminder':
      handleReminder(msg.content);
      break;
    case 'wake_state':
      showWake(msg.on);
      break;
    case 'history':         // her window was closed for a while: what was said before
      if (document.querySelectorAll('#chatLog .message').length < 2) msg.messages.forEach(([role, text]) => addMessage(role === 'user' ? 'user' : 'assistant', formatText(text)));
      break;
    case 'lips':
      isOverlayMode ? toHer(msg) : window.angelLips?.(msg);
      break;
    case 'sign':            // she writes down what is said, or reads something out
      showSign(msg);
      break;
    case 'pong':
      break;
    default:
      toHer(msg);     // hand, windows, confirm, ear: handled on the desktop
    case 'gestures':
      if (msg.actions && window.playGestures) {
        window.playGestures(msg.actions);
      }
      break;
  }
}

// The sign that stays for as long as she writes down everything, or reads to the user
let signs = {};
function showSign(msg) {
  if (msg) signs[msg.kind] = msg.on ? msg : null;
  const now = signs.dictation || signs.reading, box = document.getElementById('mateSign');
  box.classList.toggle('open', !!now);
  if (!now) return;
  box.dataset.kind = now.kind;
  box.classList.toggle('waits', !!now.waits);
  for (const part of ['title', 'words', 'hint']) document.getElementById('sign' + part[0].toUpperCase() + part.slice(1)).textContent = now[part] || '';
}
document.getElementById('signStop').onclick = () => send({ type: 'writing', do: 'stop' });

// Reset the mic button/state (backend finished listening, or the connection dropped)
function resetMic() {
  micActive = false;
  const btn = document.getElementById('micBtn');
  if (btn) btn.classList.remove('active');
}

// ── Reminder notification ─────────────────────────────
function handleReminder(content) {
  // Add to chat log as a special reminder card
  window.mateSay?.(content);
  const log = document.getElementById('chatLog');
  const div = document.createElement('div');
  div.className = 'message assistant reminder-card';
  div.style.cssText = 'border: 1px solid #00ffcc; box-shadow: 0 0 12px #00ffcc55; animation: pulse-border 1s ease 3;';
  div.innerHTML = `<span class="msg-label" style="color:#00ffcc;">REMINDER</span><span class="msg-text">${escapeHtml(content)}</span>`;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
  setResponseText(escapeHtml(content));
  // Flash state
  setState('REMINDER');
  // Auto-reset state after 5s
  setTimeout(() => setState('LISTENING'), 5000);
  // Remove the glow after 8s (keep message in log)
  setTimeout(() => { div.style.border = ''; div.style.boxShadow = ''; }, 8000);
}


// ── State machine ─────────────────────────────────────────
const STATE_COLORS = {
  LISTENING:  '#00d4ff',
  THINKING:   '#f59e0b',
  SPEAKING:   '#10b981',
  SEARCHING:  '#a855f7',
  WAKING:     '#00ffcc',
  REMINDER:   '#00ffcc',
  MUTED:      '#6b7280',
  CONNECTING: '#8b5cf6',
  OFFLINE:    '#4b5563',
};

function setState(state) {
  const dot   = document.getElementById('stateDot');
  const label = document.getElementById('stateLabel');
  label.textContent = state;
  const color = STATE_COLORS[state] || '#00d4ff';
  dot.style.background = color;
  dot.style.boxShadow  = `0 0 8px ${color}`;
  // Tell 3D avatar engine the new state
  if (window.setAvatarState) window.setAvatarState(state);
}

// ── Send message ──────────────────────────────────────────
function sendMessage() {
  const input = document.getElementById('cmdInput');
  if (socket?.readyState !== WebSocket.OPEN) { flash(input); return; }   // not connected: keep the text in the box
  const text  = input.value.trim();
  if (!text) return;
  input.value = '';
  input.focus();
  clearTranscript();
  addMessage('user', escapeHtml(text));
  window.mateSent?.();
  send({ type: 'message', content: text });
}

// ── Microphone ────────────────────────────────────────────
function toggleMic() {
  const btn = document.getElementById('micBtn');
  if (!micActive) {
    micActive = true;
    btn.classList.add('active');
    setTranscript('Listening...');
    send({ type: 'mic_start' });
  } else {
    micActive = false;
    btn.classList.remove('active');
    clearTranscript();
    send({ type: 'mic_stop' });
  }
}

// ── Chat overlay toggle ───────────────────────────────
function toggleChat() {
  const overlay = document.getElementById('chatOverlay');
  const btn     = document.getElementById('chatToggleBtn');
  const isOpen  = overlay.classList.toggle('open');
  btn.classList.toggle('active', isOpen);
}

// ── "Hey Angel" listening on/off ──────────────────────────
function toggleWake() { send({ type: 'toggle_wake' }); }
function showWake(on) {
  const btn = document.getElementById('wakeBtn');
  btn.textContent = `LISTENING: ${on ? 'ON' : 'OFF'}`;
  btn.classList.toggle('off', !on);
}

// ── Chat log helpers ──────────────────────────────────────
function addMessage(role, html) {
  const log = document.getElementById('chatLog');
  const div = document.createElement('div');
  div.className = `message ${role}`;
  div.innerHTML = `<span class="msg-label">${role === 'assistant' ? 'ANGEL' : 'YOU'}</span><span class="msg-text" dir="auto">${html}</span>`;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
}
function setResponseText(html) {
  const rp = document.getElementById('responsePanel');
  const el = document.getElementById('responseText');
  // Double-check: strip any raw HTML tags that aren't our safe formatting
  const safe = html.replace(/<(?!\/?(?:strong|br|em|b|i)\s*\/?>)[^>]+>/gi, '');
  el.innerHTML = safe;
  if (rp) rp.classList.add('visible');
}
function setTranscript(text) {
  document.getElementById('transcript').textContent = text;
}
function clearTranscript() {
  document.getElementById('transcript').textContent = '';
}

// ── Text formatting ───────────────────────────────────────
function formatText(text) {
  return escapeHtml(text)
    .split(callMe && escapeHtml(callMe)).join(callMe && `<strong>${escapeHtml(callMe)}</strong>`)
    .replace(/\n/g, '<br/>');
}
function escapeHtml(str) {
  return String(str)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
function flash(el) {
  el.style.borderColor='#ef4444'; el.style.boxShadow='0 0 0 2px rgba(239,68,68,.25)';
  setTimeout(()=>{ el.style.borderColor=''; el.style.boxShadow=''; }, 900);
}

// ── Model picker ──────────────────────────────────────────
function setCurrentModelDisplay(modelId) {
  const el = document.getElementById('currentModelName');
  if (el) {
    // Show a shorter display name (strip provider prefix like "openai/")
    const short = modelId.includes('/') ? modelId.split('/').pop() : modelId;
    el.textContent = short;
    el.title = modelId;
  }
}

function toggleModelPicker() {
  const dropdown = document.getElementById('modelDropdown');
  if (dropdown) dropdown.classList.toggle('open');
}

function refreshModels() {
  const list = document.getElementById('modelList');
  if (list) list.innerHTML = '<div class="model-loading">Loading models...</div>';
  send({ type: 'fetch_models' });
}

function populateModelDropdown(models, currentModel) {
  const list = document.getElementById('modelList');
  if (!list) return;
  if (models.length === 0) {
    list.innerHTML = '<div class="model-loading">No models available</div>';
    return;
  }
  list.innerHTML = '';
  // Group by owned_by (provider)
  const groups = {};
  models.forEach(m => {
    const provider = m.owned_by || 'other';
    if (!groups[provider]) groups[provider] = [];
    groups[provider].push(m);
  });
  Object.keys(groups).sort().forEach(provider => {
    const header = document.createElement('div');
    header.className = 'model-group-header';
    header.textContent = provider.toUpperCase();
    list.appendChild(header);
    groups[provider].forEach(m => {
      const item = document.createElement('div');
      item.className = 'model-item' + (m.id === currentModel ? ' active' : '');
      item.textContent = m.id;
      item.title = m.id;
      item.onclick = () => selectModel(m.id);
      list.appendChild(item);
    });
  });
  setCurrentModelDisplay(currentModel);
}

function selectModel(modelId) {
  send({ type: 'switch_model', model: modelId });
  // Close dropdown
  const dropdown = document.getElementById('modelDropdown');
  if (dropdown) dropdown.classList.remove('open');
  // Immediately update display
  setCurrentModelDisplay(modelId);
  // Mark the selected item
  document.querySelectorAll('.model-item').forEach(el => {
    el.classList.toggle('active', el.textContent === modelId);
  });
}

// Close model dropdown when clicking outside
document.addEventListener('click', (e) => {
  const picker = document.getElementById('modelPicker');
  const dropdown = document.getElementById('modelDropdown');
  if (picker && dropdown && !picker.contains(e.target)) {
    dropdown.classList.remove('open');
  }
});

// ── Keyboard ──────────────────────────────────────────────
document.addEventListener('keydown', (e) => {
  const input = document.getElementById('cmdInput');
  if (e.key === 'Enter' && document.activeElement === input && !e.shiftKey) {
    e.preventDefault(); sendMessage();
  }
  if (e.key === '/' && document.activeElement !== input) {
    e.preventDefault(); input.focus();
  }
});

// ── Init ──────────────────────────────────────────────────
const isOverlayMode = new URLSearchParams(window.location.search).has('overlay');
// The engine is often faster than her body: what arrives before she is there (her size, colors and looks) waits here
let early = [], body = '';
function toHer(msg) {
  if (window.mateEvent) return window.mateEvent(msg);
  if (msg.type === 'config') early = [];
  if (isOverlayMode && early.length < 99) early.push(msg);
}

window.addEventListener('load', () => {
  setState('CONNECTING');
  connect();

  if (isOverlayMode) document.body.classList.add('overlay-mode');
});

// ── Buttons ───────────────────────────────────────────────
for (const [id, fn] of Object.entries({ modelPickerBtn: toggleModelPicker, modelRefreshBtn: refreshModels, wakeBtn: toggleWake,
  chatToggleBtn: toggleChat, micBtn: toggleMic, sendBtn: sendMessage })) document.getElementById(id).addEventListener('click', () => fn());

// Her body comes last. When a file didn't arrive, try again
import(isOverlayMode ? './mate.js?v=27' : './avatar.js?v=27').then(() => { for (const msg of early.splice(0)) toHer(msg); if (!isOverlayMode && body) window.wearAvatar?.(body); })
  .catch(e => { console.error(e); if (e instanceof TypeError) setTimeout(() => location.reload(), 10000); else if (window.angelOverlay) window.angelOverlay.cantDraw(String(e?.message || e).slice(0, 300)); else document.getElementById('avatarStateTag').textContent = "This computer can't draw me. Talking and typing work."; });

// ── Used by mate.js ───────────────────────────────────────
window.sendMessage      = sendMessage;
window.toggleMic        = toggleMic;
window.toggleChat       = toggleChat;
window.toggleWake       = toggleWake;
window.angelSend        = send;
window.toggleModelPicker = toggleModelPicker;
window.refreshModels     = refreshModels;
window.selectModel       = selectModel;
