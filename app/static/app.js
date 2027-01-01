const state = { token: localStorage.getItem('memora_token'), role: null, customerId: null, conversationId: null, busy: false };
const $ = (selector) => document.querySelector(selector);
const loginView = $('#login-view'), appView = $('#app-view'), toastEl = $('#toast');

function escapeText(value) { return String(value ?? ''); }
function showToast(message, bad = false) {
  toastEl.textContent = message; toastEl.classList.toggle('bad', bad); toastEl.classList.remove('hidden');
  setTimeout(() => toastEl.classList.add('hidden'), 2800);
}
async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, { ...options, headers });
  if (response.status === 401) { signOut(); throw new Error('Session expired. Please sign in again.'); }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try { message = (await response.json()).detail || message; } catch {}
    throw new Error(message);
  }
  if (response.status === 204) return null;
  return response.json();
}
function signOut() {
  state.token = null; state.role = null; state.customerId = null; state.conversationId = null;
  localStorage.removeItem('memora_token');
  appView.classList.add('hidden'); loginView.classList.remove('hidden'); $('#logout').classList.add('hidden'); $('#session-label').textContent = '';
}
function renderMessage(role, content, sourceIds = []) {
  const row = document.createElement('div'); row.className = `message-row ${role === 'customer' ? 'customer' : 'assistant'}`;
  const avatar = document.createElement('div'); avatar.className = 'avatar'; avatar.textContent = role === 'customer' ? 'You' : 'm';
  const wrap = document.createElement('div');
  const bubble = document.createElement('div'); bubble.className = 'bubble'; bubble.textContent = escapeText(content); wrap.appendChild(bubble);
  if (sourceIds.length) { const sources = document.createElement('div'); sources.className = 'message-sources'; sources.textContent = `Sources: ${sourceIds.join(', ')}`; wrap.appendChild(sources); }
  row.append(avatar, wrap); $('#messages').appendChild(row); $('#messages').scrollTop = $('#messages').scrollHeight;
}
function showWelcome() {
  $('#messages').replaceChildren();
  const box = document.createElement('div'); box.className = 'welcome-card';
  const mark = document.createElement('div'); mark.className = 'welcome-symbol'; mark.textContent = 'm';
  const heading = document.createElement('h3'); heading.textContent = 'A good place to start.';
  const description = document.createElement('p'); description.textContent = 'Ask about an order, a policy, or anything you need a hand with. If we’ve talked before, Memora can pick up the thread.';
  box.append(mark, heading, description); $('#messages').appendChild(box);
}
async function loadConversations() {
  const rows = await api('/conversations'); const list = $('#conversation-list'); list.replaceChildren();
  for (const item of rows) {
    const button = document.createElement('button'); button.className = 'conversation-item' + (item.id === state.conversationId ? ' active' : '');
    button.textContent = item.title || 'Support conversation'; button.title = button.textContent;
    button.addEventListener('click', () => openConversation(item.id)); list.appendChild(button);
  }
}
async function openConversation(id) {
  state.conversationId = id; $('#chat-form').classList.remove('hidden'); $('#chat-header h2').textContent = 'Your conversation';
  $('#escalation-banner').classList.add('hidden');
  try {
    const rows = await api(`/conversations/${encodeURIComponent(id)}/messages`); $('#messages').replaceChildren();
    if (!rows.length) showWelcome();
    for (const message of rows) renderMessage(message.role, message.content);
    await loadConversations(); $('#chat-input').focus();
  } catch (error) { showToast(error.message, true); }
}
async function startConversation() {
  try {
    const conversation = await api('/conversations', { method: 'POST', body: JSON.stringify({ title: 'Support conversation' }) });
    await openConversation(conversation.id);
  } catch (error) { showToast(error.message, true); }
}
async function loadMemories() {
  const items = await api('/memories'); const list = $('#memory-list'); list.replaceChildren();
  if (!items.length) { list.innerHTML = '<p class="empty-small">Your useful details will show up here.</p>'; return; }
  for (const memory of items) {
    const card = document.createElement('div'); card.className = 'memory-card'; const text = document.createElement('p'); text.textContent = memory.fact;
    const meta = document.createElement('div'); meta.className = 'memory-meta'; const category = document.createElement('span'); category.textContent = memory.category;
    const remove = document.createElement('button'); remove.className = 'delete-memory'; remove.type = 'button'; remove.textContent = 'Forget';
    remove.addEventListener('click', async () => { try { await api(`/memories/${encodeURIComponent(memory.id)}`, { method: 'DELETE' }); await loadMemories(); showToast('Memory removed'); } catch (error) { showToast(error.message, true); } });
    meta.append(category, remove); card.append(text, meta); list.appendChild(card);
  }
}
async function loadTickets() {
  const items = await api('/customers/me/tickets'); const list = $('#ticket-list'); list.replaceChildren();
  const open = items.filter(item => item.status !== 'closed'); $('#ticket-count').textContent = open.length;
  if (!open.length) { list.innerHTML = '<p class="empty-small">No open requests.</p>'; return; }
  for (const ticket of open) {
    let detail = ticket;
    try { detail = await api(`/customers/me/tickets/${encodeURIComponent(ticket.id)}`); } catch {}
    const card = document.createElement('div'); card.className = 'ticket-card'; const subject = document.createElement('p'); subject.className = 'ticket-subject'; subject.textContent = ticket.subject;
    const summary = document.createElement('p'); summary.textContent = ticket.summary; const status = document.createElement('span'); status.className = 'ticket-status'; status.textContent = ticket.status.replace('_', ' ');
    card.append(subject, summary, status);
    for (const reply of (detail.replies || [])) { const note = document.createElement('div'); note.className = 'ticket-reply'; note.textContent = `Support: ${reply.body}`; card.appendChild(note); }
    list.appendChild(card);
  }
}
async function sendMessage(event) {
  event.preventDefault(); if (state.busy) return; const input = $('#chat-input'); const message = input.value.trim(); if (!message) return;
  state.busy = true; input.value = ''; renderMessage('customer', message);
  const submit = $('#chat-form button'); submit.disabled = true; submit.textContent = '…';
  try {
    const result = await api('/chat', { method: 'POST', body: JSON.stringify({ message, conversation_id: state.conversationId }) });
    state.conversationId = result.conversation_id; renderMessage('assistant', result.answer, result.citations || []);
    const banner = $('#escalation-banner');
    if (result.ticket) { banner.textContent = `A support request is open: ${result.ticket.subject}. A person will follow up here.`; banner.classList.remove('hidden'); }
    else banner.classList.add('hidden');
    await Promise.all([loadConversations(), loadMemories(), loadTickets()]);
  } catch (error) { showToast(error.message, true); }
  finally { state.busy = false; submit.disabled = false; submit.textContent = '↑'; input.focus(); }
}
async function loadAgentQueue() {
  const items = await api('/agent/escalations'); const queue = $('#agent-queue'); queue.replaceChildren();
  if (!items.length) { queue.innerHTML = '<p class="empty-small">No open escalations.</p>'; return; }
  for (const ticket of items) {
    const card = document.createElement('article'); card.className = 'queue-card';
    const top = document.createElement('div'); top.className = 'queue-top'; const left = document.createElement('div'); const title = document.createElement('h3'); title.textContent = ticket.subject;
    const customer = document.createElement('div'); customer.className = 'queue-customer'; customer.textContent = `${ticket.customer_name} · ${ticket.customer_id}`; left.append(title, customer);
    const reason = document.createElement('span'); reason.className = 'queue-reason'; reason.textContent = 'Open'; top.append(left, reason);
    const summary = document.createElement('p'); summary.className = 'queue-summary'; summary.textContent = ticket.summary;
    const form = document.createElement('form'); form.className = 'queue-reply'; const input = document.createElement('input'); input.placeholder = 'Write a reply…'; input.maxLength = 4000; input.required = true;
    const send = document.createElement('button'); send.textContent = 'Send reply'; form.append(input, send);
    form.addEventListener('submit', async (event) => { event.preventDefault(); try { await api(`/agent/tickets/${encodeURIComponent(ticket.id)}/reply`, { method: 'POST', body: JSON.stringify({ message: input.value }) }); showToast('Reply sent'); await loadAgentQueue(); } catch (error) { showToast(error.message, true); } });
    card.append(top, summary, form); queue.appendChild(card);
  }
}
async function enterApp() {
  try {
    const profile = await api('/auth/me'); state.role = profile.role; state.customerId = profile.customer_id;
    loginView.classList.add('hidden'); appView.classList.remove('hidden'); $('#logout').classList.remove('hidden'); $('#session-label').textContent = profile.role === 'agent' ? 'Support agent' : 'Customer account';
    if (profile.role === 'agent') {
      $('.sidebar').classList.add('hidden'); $('.main-column').classList.add('hidden'); $('#customer-panel').classList.add('hidden'); $('#agent-panel').classList.remove('hidden'); await loadAgentQueue();
    } else {
      $('#agent-panel').classList.add('hidden'); $('.sidebar').classList.remove('hidden'); $('.main-column').classList.remove('hidden'); $('#customer-panel').classList.remove('hidden');
      $('#chat-form').classList.add('hidden'); showWelcome(); await Promise.all([loadConversations(), loadMemories(), loadTickets()]);
    }
  } catch { signOut(); }
}

$('#login-form').addEventListener('submit', async (event) => {
  event.preventDefault(); const error = $('#login-error'); error.classList.add('hidden');
  try {
    const result = await api('/auth/login', { method: 'POST', body: JSON.stringify({ email: $('#email').value, password: $('#password').value }) });
    state.token = result.access_token; localStorage.setItem('memora_token', state.token); await enterApp();
  } catch (failure) { error.textContent = failure.message; error.classList.remove('hidden'); }
});
$('#logout').addEventListener('click', signOut);
$('#new-chat').addEventListener('click', startConversation);
$('#chat-form').addEventListener('submit', sendMessage);
$('#chat-input').addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); $('#chat-form').requestSubmit(); } });
$('#refresh-queue').addEventListener('click', () => loadAgentQueue().catch(error => showToast(error.message, true)));
if (state.token) enterApp();
