(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const MODES = ['native', 'chat', 'explore', 'challenge'];
  const HISTORY_KEY = 'seth-ios-conversations-v2';
  const TOKEN_KEY = 'seth-ios-token';
  const MODE_KEY = 'seth-ios-selected-mode-v2';
  const TAB_KEY = 'seth-ios-selected-tab-v2';
  const MAX_ENTRIES = 48;
  const MAX_SAVED_BYTES = 85000;
  const MAX_CONTEXT_BYTES = 11000;
  let token = safeGet(TOKEN_KEY) || '';
  let ready = false;
  let pollInFlight = false;
  let sending = false;
  let pendingReload = false;
  let registration;
  let lastClientEvent = 0;
  let selectedHours = 1;
  let lastProbeMs = null;
  let currentTab = 'home';
  let conversations = readConversations();
  const friendlyMode = mode => mode === 'native' ? 'Native Seth' : `Ollama / ${mode}`;

  function safeGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
  function safeSet(key, value) { try { localStorage.setItem(key, value); return true; } catch { return false; } }
  function safeRemove(key) { try { localStorage.removeItem(key); } catch {} }
  function emptySession() { return {entries: [], draft: ''}; }
  function readConversations() {
    const store = Object.fromEntries(MODES.map(m => [m, emptySession()]));
    try {
      const raw = safeGet(HISTORY_KEY);
      if (!raw || raw.length > MAX_SAVED_BYTES * MODES.length) return store;
      const saved = JSON.parse(raw);
      for (const mode of MODES) {
        const session = saved?.[mode];
        if (!session || !Array.isArray(session.entries)) continue;
        store[mode].entries = session.entries.slice(-MAX_ENTRIES).filter(e =>
          e && ['user','assistant','error'].includes(e.role) && typeof e.content === 'string'
          && e.content.length <= 32000 && typeof e.time === 'number'
        ).map(e => ({role:e.role, content:e.content, time:e.time,
                     metadata:typeof e.metadata === 'string' ? e.metadata.slice(0,120) : '', eligible:e.eligible === true}));
        if (typeof session.draft === 'string') store[mode].draft = session.draft.slice(0,4096);
      }
    } catch { /* Keep a usable empty app if stored data is corrupt or unavailable. */ }
    return store;
  }
  function saveConversations() {
    for (const mode of MODES) {
      const s = conversations[mode];
      if (s.entries.length > MAX_ENTRIES) s.entries = s.entries.slice(-MAX_ENTRIES);
      while (s.entries.length && new TextEncoder().encode(JSON.stringify(s)).length > MAX_SAVED_BYTES) s.entries.shift();
    }
    return safeSet(HISTORY_KEY, JSON.stringify(conversations));
  }
  async function api(path, options = {}) {
    if (!token) throw new Error('Not paired');
    const headers = {'Authorization': 'Bearer ' + token, ...(options.body ? {'Content-Type': 'application/json'} : {})};
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), options.method === 'POST' && path === '/api/chat' ? 110000 : 7000);
    const start = performance.now();
    try {
      const res = await fetch(path, {...options, headers, signal:controller.signal, credentials:'same-origin', cache:'no-store'});
      lastProbeMs = Math.round(performance.now()-start);
      if (!res.ok) throw new Error(res.status === 401 || res.status === 403 ? 'Incorrect pairing token' : `Bridge returned HTTP ${res.status}`);
      return res.json();
    } finally {clearTimeout(timeout);}
  }
  function clientEvent(event) {
    if (!token || !ready || document.visibilityState === 'hidden') return;
    const now = Date.now();
    if (event === 'visible' && now - lastClientEvent < 10000) return;
    lastClientEvent = now;
    // Fixed, non-identifying codes only: no locations, logs, prompts, sensor data or identifiers.
    api('/api/client-event',{method:'POST',body:JSON.stringify({event})}).catch(()=>{});
  }

  function connection(state, text) {
    $('connection').className = 'connection ' + state;
    $('connection-text').textContent = text;
    $('host-status').textContent = state === 'online' ? '● LIVE HOST LINK' : state === 'offline' ? 'HOST UNREACHABLE' : 'AWAITING PAIRING';
    $('host-status').classList.toggle('live', state === 'online');
    ready = state === 'online';
  }
  function usage(id, value) {
    const num = $(id + '-num'), bar = $(id + '-fill');
    if (Number.isFinite(value)) {
      num.replaceChildren(document.createTextNode(String(Math.round(value))), Object.assign(document.createElement('small'), {textContent: '%'}));
      bar.style.width = Math.max(0, Math.min(100, value)) + '%';
    } else { num.textContent = '--'; bar.style.width = '0%'; }
  }
  function engine(id, state) {
    $(id + '-state').textContent = state?.available ? 'AVAILABLE' : 'UNAVAILABLE';
    $(id + '-state').classList.toggle('good', Boolean(state?.available));
    $(id + '-description').textContent = state?.model ? String(state.model) : 'Not configured';
  }
  function report(id, data) {
    $(id + '-details').textContent = data ? JSON.stringify(data, null, 2) : 'No report available yet';
    $(id + '-status').textContent = data ? 'FOUND' : 'NOT FOUND';
  }
  function sparkline(id, points, key) {
    const valid = (points || []).filter(x => Number.isFinite(x?.[key])).slice(-48);
    if (valid.length < 2) { $(id).setAttribute('points',''); return; }
    const step = 140 / (valid.length - 1);
    $(id).setAttribute('points', valid.map((p,i) => `${(i*step).toFixed(1)},${(30-p[key]*0.28).toFixed(1)}`).join(' '));
  }
  function ageText(age) {
    if (!Number.isFinite(age)) return 'Age unknown';
    if (age < 60) return 'just now';
    if (age < 3600) return `${Math.floor(age/60)}m ago`;
    if (age < 86400) return `${Math.floor(age/3600)}h ago`;
    return `${Math.floor(age/86400)}d ago`;
  }
  function renderProject(key, data) {
    const s = data || {present:false, freshness:'unavailable'};
    const pill = $(key + '-health');
    pill.textContent = !s.present ? 'MISSING' : s.freshness === 'stale' ? 'STALE' : 'SNAPSHOT';
    pill.classList.toggle('live', Boolean(s.present && s.freshness === 'recent'));
    $(key + '-summary').textContent = s.present
      ? `Report last saved ${ageText(s.age_seconds)}. ${s.freshness === 'stale' ? 'This record may be outdated.' : 'A saved snapshot is available.'}`
      : 'No validated report available on this host.';
    const parent = $(key + '-metrics'); parent.replaceChildren();
    if (!s.present) return;
    const items = [];
    if (s.revision) items.push(['Revision', s.revision]);
    for (const [label, field] of [['Lines','lines'], ['Matched','matched_lines'], ['Faults','low_address_faults'],
      ['Frames','native_frame_count'], ['Exit','reported_exit_code']]) {
      const value = s.metrics?.[field]; if (Number.isInteger(value)) items.push([label,value]);
    }
    if (key === 'mailbox') {
      items.push(['Requests',s.requests ?? 0]);
      for (const [status,value] of Object.entries(s.statuses || {})) items.push([status,value]);
    }
    for (const [label, value] of items.slice(0,8)) {
      const badge = document.createElement('span'); badge.textContent = `${label}: ${value}`; parent.appendChild(badge);
    }
    if (!items.length) {const badge = document.createElement('span'); badge.textContent = 'No numerical evidence in report';parent.appendChild(badge);}
  }
  function renderEvents(events) {
    const list = $('event-list'); list.replaceChildren();
    if (!events?.length) {
      const empty = document.createElement('div');empty.className='empty-mini';empty.textContent='No changes observed yet.'; list.appendChild(empty); return;
    }
    for (const entry of events.slice(0,20)) {
      const row = document.createElement('div');row.className='event-row';
      const dot = document.createElement('span');dot.className='event-dot';
      const title = document.createElement('div');
      const heading=document.createElement('b');heading.textContent=String(entry.source).replace(/^project:|^system:/,'');
      const small=document.createElement('small');small.textContent=`${entry.kind} · ${entry.detail}`;
      title.append(heading,small);
      const time=document.createElement('time');time.textContent=new Date(entry.timestamp*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
      row.append(dot,title,time);list.appendChild(row);
    }
  }
  async function poll() {
    if (pollInFlight || !token || document.visibilityState === 'hidden') return;
    pollInFlight = true;
    try {
      // One lightweight request. Host-side monitor performs costly probes independently.
      const snapshot = await api('/api/snapshot');
      const overview = snapshot.overview, diag = snapshot.diagnostics, projects = snapshot.projects;
      const telemetry = selectedHours === 1 ? snapshot.telemetry : await api(`/api/telemetry?hours=${selectedHours}`);
      connection('online','Connected');
      $('last-sync').textContent = 'Synced ' + new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'});
      usage('cpu',overview.cpu_percent);usage('ram',overview.memory?.percent);usage('gpu',overview.gpu?.percent);
      $('ram-sub').textContent = overview.memory ? `${overview.memory.used_gib} / ${overview.memory.total_gib} GiB` : 'Memory unavailable';
      $('gpu-sub').textContent = overview.gpu ? `${overview.gpu.vram_used_mib} / ${overview.gpu.vram_total_mib} MiB VRAM` : 'GPU unavailable';
      const uptime = overview.uptime_seconds;
      $('uptime-num').replaceChildren(document.createTextNode(uptime < 3600 ? String(Math.floor(uptime/60)) : String(Math.floor(uptime/3600))),
        Object.assign(document.createElement('small'), {textContent:uptime < 3600 ? 'm' : 'h'}));
      $('uptime-fill').style.width = (Math.min(100, uptime/86400*100)) + '%';
      sparkline('cpu-spark',telemetry.points,'cpu');sparkline('gpu-spark',telemetry.points,'gpu');
      $('sample-count').textContent = `Host collects every ${overview.collection?.interval_seconds || '?'}s while Seth.main runs · ${telemetry.points?.length || 0} chart buckets · 7-day local retention.`;
      $('link-latency').textContent = Number.isFinite(lastProbeMs) ? `${lastProbeMs} ms` : 'Unknown';
      $('collector-state').textContent = overview.collection?.last_sample_at
        ? `ACTIVE · ${ageText(Math.max(0,Date.now()/1000-overview.collection.last_sample_at))}` : 'AWAITING SAMPLE';
      engine('native', overview.chat?.native);engine('ollama',overview.chat?.ollama);
      report('updater',diag.updater);report('verification',diag.verification);report('activation',diag.activation);
      for (const key of ['anubis','scale','scale-build','mailbox']) renderProject(key,projects.projects?.[key]);
      renderEvents(snapshot.events?.events || []);
      $('deployment-state').textContent = snapshot.update?.deployment?.status || 'NOT INSTALLED';
      $('host-version').textContent = snapshot.update?.installed || 'unknown';
      $('home-hint').textContent='Host telemetry runs while Seth.main is on, even if the iPhone app is closed. iOS may suspend web-app background activity.';
      $('pair-state').textContent = 'Paired';
      if (Number.isFinite(lastProbeMs) && lastProbeMs > 2000) clientEvent('slow-link');
    } catch (err) {
      connection('offline',err.message.includes('pairing token') ? 'Invalid token' : 'Offline');
      $('home-hint').textContent = err.message + '. The app shell and your saved chats remain available offline.';
      $('last-sync').textContent = 'Waiting for bridge';
    } finally {pollInFlight = false;}
  }

  function tab(name) {
    if (!['home','chat','projects','diag','settings'].includes(name)) name='home';
    currentTab=name;safeSet(TAB_KEY,name);
    for(const t of ['home','chat','projects','diag','settings']) $('view-'+t).classList.toggle('active',t===name);
    document.querySelectorAll('[data-tab]').forEach(button=>button.classList.toggle('selected',button.dataset.tab===name));
  }
  function bubble(entry) {
    const stage = $('chat-stage');const empty=stage.querySelector('.chat-empty');if(empty) empty.remove();
    const node=document.createElement('div');node.className='bubble'+(entry.role==='user'?' mine':'');node.textContent=entry.content;
    if(entry.metadata){const meta=document.createElement('div');meta.className='meta';meta.textContent=entry.metadata;node.appendChild(meta);}
    stage.appendChild(node);stage.scrollTop=stage.scrollHeight;
  }
  function selectedMode() {return $('chat-mode').value;}
  function renderChat() {
    const mode=selectedMode();const stage=$('chat-stage');stage.replaceChildren();
    const entries=conversations[mode].entries;
    if (!entries.length) {
      const empty=document.createElement('div');empty.className='chat-empty';
      const icon=document.createElement('div');icon.className='chat-star';icon.textContent='✳';
      const title=document.createElement('b');title.textContent='The channel is quiet.';
      const p=document.createElement('p');p.textContent='Conversations are stored separately for each engine on this device.';
      empty.append(icon,title,p);stage.appendChild(empty);
    } else entries.forEach(bubble);
    $('chat-input').value=conversations[mode].draft;
    $('chat-note').textContent=`${friendlyMode(mode)} · ${entries.length} saved messages · no automatic command execution`;
  }
  function contextFor(mode) {
    if (mode === 'native') return []; // The native adapter has no multi-turn context.
    const entries = conversations[mode].entries;
    const pairs = [];
    for (let i=0; i<entries.length-1; i++) {
      if (entries[i].role === 'user' && entries[i].eligible &&
          entries[i+1].role === 'assistant' && entries[i+1].eligible) {
        pairs.push([entries[i],entries[i+1]]); i++;
      }
    }
    const selected=[];let total=0;
    for (let i=pairs.length-1; i>=0; i--) {
      const pair=pairs[i],bytes=pair.reduce((n,e)=>n+new TextEncoder().encode(e.content).length,0);
      if (bytes>MAX_CONTEXT_BYTES || total+bytes>MAX_CONTEXT_BYTES || selected.length>=10) break;
      selected.unshift(...pair.map(e=>({role:e.role,content:e.content})));total+=bytes;
    }
    return selected;
  }
  async function sendMessage(event) {
    event.preventDefault();if(sending) return;
    const mode=selectedMode(),input=$('chat-input'),message=input.value.trim();
    if (!message) return;
    if (!token){tab('settings');$('pair-feedback').textContent='Pair the phone before sending messages.';return;}
    if (!ready){$('chat-note').textContent='Seth.main is offline. Your draft is preserved; nothing was sent.';return;}
    const history=contextFor(mode);
    sending=true;$('chat-send').disabled=true;$('chat-mode').disabled=true;
    const me={role:'user',content:message,time:Date.now(),metadata:'You',eligible:false};
    conversations[mode].entries.push(me);conversations[mode].draft='';input.value='';saveConversations();bubble(me);
    try {
      const response=await api('/api/chat',{method:'POST',body:JSON.stringify({message,mode,history})});
      const answer=String(response.answer || 'No reply');
      const eligible=mode !== 'native' && response.status === 'ok';
      me.eligible=eligible;
      const reply={role:'assistant',content:answer,time:Date.now(),eligible,metadata:`${response.engine || 'unknown'} · ${response.model || response.status || 'unknown'} · ${response.status || 'result'}`};
      conversations[mode].entries.push(reply);bubble(reply);saveConversations();
      $('chat-note').textContent=`Last reply: ${friendlyMode(mode)}. Messages never execute automatically.`;
    } catch (err) {
      const error={role:'error',content:'Delivery failed: '+err.message,time:Date.now(),metadata:'Not delivered'};
      conversations[mode].entries.push(error);bubble(error);saveConversations();
      $('chat-note').textContent='The message was not confirmed as delivered. Review before retrying.';
    } finally {sending=false;$('chat-send').disabled=false;$('chat-mode').disabled=false;
      if(pendingReload){pendingReload=false;location.reload();}
    }
  }
  function exportChat() {
    const mode=selectedMode();
    const data=JSON.stringify({format:'seth-ios-conversation-v1',mode,exported_at:new Date().toISOString(),entries:conversations[mode].entries},null,2);
    const url=URL.createObjectURL(new Blob([data],{type:'application/json'}));
    const link=document.createElement('a');link.href=url;link.download=`seth-ios-${mode}-chat.json`;document.body.appendChild(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function clearChat() {
    const mode=selectedMode();if(!window.confirm(`Erase the ${friendlyMode(mode)} conversation and draft from this device?`))return;
    conversations[mode]=emptySession();saveConversations();renderChat();
  }
  document.querySelectorAll('[data-tab]').forEach(el=>el.addEventListener('click',()=>tab(el.dataset.tab)));
  $('chat-form').addEventListener('submit',sendMessage);
  $('chat-mode').addEventListener('change',()=>{safeSet(MODE_KEY,selectedMode());renderChat();});
  $('chat-input').addEventListener('input',()=>{conversations[selectedMode()].draft=$('chat-input').value;saveConversations();});
  $('export-chat').addEventListener('click',exportChat);$('clear-chat').addEventListener('click',clearChat);
  $('pair-form').addEventListener('submit',async event=>{
    event.preventDefault();const candidate=$('pair-token').value.trim();if(!candidate)return;
    const prior=token;token=candidate;
    try {
      await api('/api/version');
      safeSet(TOKEN_KEY,candidate);$('pair-token').value='';$('pair-feedback').textContent='Paired. This device can reach the private Seth bridge.';
      poll();tab('home');clientEvent('online');
    } catch(err) {token=prior;$('pair-feedback').textContent='Pairing failed: '+err.message;}
  });
  $('unpair').addEventListener('click',()=>{
    if(!window.confirm('Forget pairing AND erase saved conversations on this device?'))return;
    safeRemove(TOKEN_KEY);safeRemove(HISTORY_KEY);token='';ready=false;
    conversations=Object.fromEntries(MODES.map(m=>[m,emptySession()]));renderChat();
    connection('','Unpaired');$('pair-state').textContent='Not paired';
    $('pair-feedback').textContent='Token and conversation history erased from this device.';
  });
  async function checkUpdates(){
    if(!registration){$('update-feedback').textContent='Service workers require HTTPS or localhost.';return;}
    try{await registration.update();$('update-feedback').textContent='Update checked. New interface files activate automatically when the host serves them.';}
    catch{$('update-feedback').textContent='Update check failed. It will retry later.';}
  }
  $('check-updates').addEventListener('click',checkUpdates);
  if('serviceWorker' in navigator){
    navigator.serviceWorker.addEventListener('controllerchange',()=>{
      if(!navigator.serviceWorker.controller || sessionStorage.getItem('seth-reloading'))return;
      sessionStorage.setItem('seth-reloading','1');clientEvent('update-applied');if(sending){pendingReload=true;return;}location.reload();
    });
    navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'}).then(reg=>{
      registration=reg;$('update-mode').textContent='ENABLED';
      $('update-feedback').textContent='Interface checks run while open and on reopen. Host deployment remains separate.';
      sessionStorage.removeItem('seth-reloading');reg.update().catch(()=>{});
      reg.addEventListener('updatefound',()=>{ $('update-feedback').textContent='New app shell detected. Applying when safe.';clientEvent('update-ready'); });
      setInterval(()=>{if(document.visibilityState==='visible' && navigator.onLine)reg.update().catch(()=>{});},60000);
    }).catch(()=>$('update-mode').textContent='UNAVAILABLE');
  } else $('update-mode').textContent='UNSUPPORTED';
  const lastMode=safeGet(MODE_KEY);if(MODES.includes(lastMode))$('chat-mode').value=lastMode;
  renderChat();tab(safeGet(TAB_KEY)||'home');
  if(token){connection('offline','Connecting');poll();}else connection('','Unpaired');
  setInterval(poll,10000);
  $('telemetry-hours').addEventListener('change',()=>{selectedHours=Number($('telemetry-hours').value)||1;poll();});
  window.addEventListener('online',()=>{poll();clientEvent('online');});
  window.addEventListener('offline',()=>clientEvent('offline'));
  window.addEventListener('error',()=>clientEvent('app-error'));
  window.addEventListener('unhandledrejection',()=>clientEvent('app-error'));
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'){poll();clientEvent('visible');if(registration)registration.update().catch(()=>{});}});
})();
