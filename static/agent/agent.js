/* Ask the recall agent. Live mode: POST /api/agent/ask then poll GET /api/agent/run/{id}?since=n.
   Static copy (no backend): falls back to recorded runs in /static/agent/replay-*.json, same animations.
   Own-key mode (byok.js): with the visitor's OpenRouter key, the agent loop runs in this tab, same animations.
   Interface texts: static/i18n (SPI18n); recorded runs and agent answers keep their own language. */
// The live agent API is on the same origin (/api/agent/, rewritten to the API host by the showcase); the showcase
// snapshot script rewrites this line to '' as well.
const API_BASE = "";
(function(){
'use strict';
const $ = s => document.querySelector(s);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const I = window.SPI18n;
const B = window.WpkByok || null;   // own-key mode (byok.js), absent = recorded runs only
const t = (k, v) => I.t(k, v);   // plain text
const T = (k, v) => I.h(k, v);   // HTML-safe
const fmt = n => I.num(Number(n));
const dec1 = n => I.num(Number(n), {minimumFractionDigits: 1, maximumFractionDigits: 1});

// suggested questions: the text follows the interface language, the recorded run stays the one of the file
const SUGG = [
  {k:'sugg1', file:'replay-17265.json', cls:'red'},
  {k:'sugg2', file:'replay-nestle.json', cls:'blue'},
  {k:'sugg3', file:'replay-sept-2022.json', cls:''},
];
const sq = s => t('agent.' + s.k + '_q');
const findSugg = q => SUGG.find(x => sq(x) === String(q || '').trim());
const DEFAULT_REPLAY = 'replay-17265.json';
const REPLAY_SPEED = 0.6;   // recorded runs play a bit faster than real time
const LIMIT_S = 120;

let live = true;            // false once the API is known to be missing (static copy)
let token = 0;              // cancels an older run or replay
let clockT0 = 0, clockRate = 1, clockTimer = null, curFinal = null;
const stepsById = {};
let busy = false;
let shown = [];             // events of the current run, to redraw it in another language
let curRecorded = false, curSugg = null, runState = null, lastNotice = null, lastMem = null;
let ledeKey = 'agent.lede_html';   // lede of the server mode (lede_or_html when the server agent runs on OpenRouter)

/* ---------- Cypher highlighting (tokenized, every token escaped) ---------- */
const KW = new Set('MATCH OPTIONAL WHERE RETURN WITH ORDER BY LIMIT SKIP AS AND OR NOT IN DISTINCT UNION ALL EXISTS DESC ASC CASE WHEN THEN ELSE END UNWIND CONTAINS STARTS ENDS IS NULL CALL YIELD XOR TRUE FALSE'.split(' '));
function hl(src){
  const re = /('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|(\/\/[^\n]*)|(:[A-Za-z_][A-Za-z0-9_]*)|(\$[A-Za-z_]\w*)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)(?=\s*\()|([A-Za-z_][A-Za-z0-9_]*)/g;
  let out = '', last = 0, m;
  while((m = re.exec(src))){
    out += esc(src.slice(last, m.index)); last = re.lastIndex;
    const tok = m[0];
    if(m[1]) out += `<span class="str">${esc(tok)}</span>`;
    else if(m[2]) out += `<span class="cm">${esc(tok)}</span>`;
    else if(m[3]) out += /^:[A-Z0-9_]+$/.test(tok) && tok.length > 2 && tok === tok.toUpperCase() ? `<span class="rel">${esc(tok)}</span>` : `<span class="lb">${esc(tok)}</span>`;
    else if(m[4]) out += `<span class="lb">${esc(tok)}</span>`;
    else if(m[5]) out += `<span class="num">${esc(tok)}</span>`;
    else if(m[6]) out += KW.has(tok.toUpperCase()) && tok === tok.toUpperCase() ? `<span class="kw">${esc(tok)}</span>` : `<span class="fn">${esc(tok)}</span>`;
    else out += KW.has(tok) ? `<span class="kw">${esc(tok)}</span>` : esc(tok);
  }
  return out + esc(src.slice(last));
}

/* ---------- answer Markdown (escape first, then a few tags) ---------- */
function linkify(html, ents){
  if(!ents) return html;
  const map = {};
  (ents.recalls||[]).forEach(v => map[v] = ['recall', '/#/recall/'+encodeURIComponent(v)]);
  (ents.plants||[]).forEach(v => map[v] = ['plant', '/#/plant/'+encodeURIComponent(v)]);
  (ents.products||[]).forEach(v => map[v] = ['product', '/#/search/'+encodeURIComponent(v)]);
  const keys = Object.keys(map).sort((a,b) => b.length - a.length).map(k => k.replace(/[-]/g, '\\-'));
  if(!keys.length) return html;
  const re = new RegExp('(?<![\\w-])(' + keys.join('|') + ')(?![\\w-])', 'g');
  return html.replace(re, v => { const [k, href] = map[v]; return `<a class="ent ${k}" href="${href}" title="${T('agent.open_' + k, {v})}">${v}</a>`; });
}
// [text](url): a link only when a tool result returned that exact URL (ents.urls, own-key runs); otherwise plain text.
// Links are set aside before linkify, so an id inside a URL is never turned into a chip.
function inline(s, ents){
  const links = [], ok = new Set(((ents && ents.urls) || []).map(esc));
  let h = esc(s).replace(/\[([^\]\n]{1,80})\]\((https?:\/\/[^\s)]+)\)/g, (_, txt, url) => { links.push([txt, url]); return `@@L${links.length - 1}@@`; });
  h = h.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>');
  h = linkify(h, ents);
  return h.replace(/@@L(\d+)@@/g, (_, i) => { const [txt, url] = links[+i];
    return ok.has(url) ? `<a class="src" href="${url}" target="_blank" rel="noopener noreferrer nofollow">${txt}</a>` : txt; });
}
function md(src, ents){
  const blocks = [];
  const text = String(src||'').replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => { blocks.push(code.trim()); return `\n@@B${blocks.length-1}@@\n`; });
  let html = '', list = false;
  for(const raw of text.split('\n')){
    const line = raw.trim();
    const b = line.match(/^@@B(\d+)@@$/);
    if(list && !/^[-*] /.test(line)){ html += '</ul>'; list = false; }
    if(b){ html += `<div class="termhead"><span>${T('agent.main_query')}</span><span>${T('agent.read_only')}</span></div><pre class="term">${hl(blocks[+b[1]])}</pre>`; continue; }
    if(!line) continue;
    if(/^[-*] /.test(line)){ if(!list){ html += '<ul>'; list = true; } html += `<li>${inline(line.slice(2), ents)}</li>`; continue; }
    html += `<p>${inline(line.replace(/^#+\s*/, ''), ents)}</p>`;
  }
  if(list) html += '</ul>';
  return html;
}

/* ---------- UI pieces ---------- */
function renderSuggestions(){
  const box = $('#suggest');
  box.innerHTML = '';
  SUGG.forEach(s => {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'sug'; b.disabled = busy;
    b.innerHTML = `<span class="tag ${s.cls}">${T('agent.' + s.k + '_tag')}</span><span>${esc(sq(s))}</span>`;
    b.addEventListener('click', () => { $('#question').value = sq(s); updateCount(); start(sq(s), s.file); });
    box.appendChild(b);
  });
}
function updateCount(){ $('#count').textContent = `${fmt($('#question').value.length)} / ${fmt(300)}`; paintBtn(); }
// the main button: "Play this question" only when it will replay a recorded run (no key, no server agent, a suggested question)
function paintBtn(){
  const l = $('#askbtnl');
  if(!l) return;
  const replays = !live && !(B && B.active()) && (!B || !!findSugg($('#question').value));
  const k = replays ? 'agent.play_btn' : 'agent.ask_btn';
  if(l.getAttribute('data-i18n') !== k){ l.setAttribute('data-i18n', k); l.textContent = t(k); }
}
// notices are kept as a key, so a language switch redraws them
function notice(key, info, vars){
  const n = $('#notice');
  lastNotice = key ? {key, info, vars} : null;
  if(!key){ n.hidden = true; return; }
  n.textContent = t(key, vars); n.className = 'notice' + (info ? ' info' : ''); n.hidden = false;
}
function setBusy(b){ busy = b; $('#askbtn').disabled = b; $('#replaybtn').disabled = b; document.querySelectorAll('.sug').forEach(x => x.disabled = b); }

function startClock(rate){
  stopClock(); clockT0 = performance.now(); clockRate = rate;
  clockTimer = setInterval(() => {
    const sec = (performance.now() - clockT0) / 1000 / clockRate;
    $('#clock').textContent = dec1(sec) + ' s';
    $('#limitbar').style.width = Math.min(100, sec / LIMIT_S * 100) + '%';
  }, 100);
}
function stopClock(sec){ if(clockTimer) clearInterval(clockTimer); clockTimer = null; if(sec != null) $('#clock').textContent = dec1(sec) + ' s'; }

// run status line: a key + the "recorded" tag, redrawn on a language switch
function setState(key, vars){ runState = {key, vars}; paintState(); }
function paintState(){
  if(!runState) return;
  $('#rstate').innerHTML = T(runState.key, runState.vars) + (curRecorded ? ` <span class="tagrec">${T('agent.tag_recorded')}</span>` : '');
}

function resetRun(question, recorded){
  $('#steps').innerHTML = ''; for(const k in stepsById) delete stepsById[k];
  shown = [];
  $('#emptysteps').hidden = true;
  $('#runhead').hidden = false;
  $('#runq').textContent = question;
  curRecorded = !!recorded;
  setState(recorded ? 'agent.st_replaying' : 'agent.st_working');
  $('#pulse').className = 'pulse';
  $('#ameta').textContent = '';
  $('#abody').innerHTML = `<p class="placeholder" data-i18n="agent.answer_wait">${T('agent.answer_wait')}</p>`;
  $('#touched').hidden = true;
  $('#answer').classList.remove('live');
  curFinal = null;
}

function addStep(cls, inner, quiet){
  const li = document.createElement('li');
  li.className = 'step ' + (cls||'');
  li.innerHTML = inner;
  $('#steps').appendChild(li);
  if(!quiet) li.scrollIntoView({block:'nearest', behavior:'smooth'});
  return li;
}

let nQuery = 0;
function render(e, quiet){
  if(!quiet) shown.push(e);
  const ts = `<span class="st">${e.t != null ? dec1(e.t) + ' s' : ''}</span>`;
  switch(e.kind){
    case 'start': nQuery = 0; break;
    case 'memory':
      addStep('mem', `<div class="sh"><span class="sname">${T('agent.s_memory')}</span>${ts}</div>
        <p class="sd">${T('agent.s_memory_d_html', {n: Number(e.runs) || 0})}</p>`, quiet);
      break;
    case 'init':
      addStep('', `<div class="sh"><span class="sname">${T('agent.s_connected')}</span>${ts}</div>
        <p class="sd">${e.byok ? T('agent.s_byok_html', {model: e.model || 'model', n: Number(e.n_tools) || 0})
          : T('agent.s_tools_html', {model: e.model || 'model', tools: (e.tools||[]).map(x => String(x).replace('mcp__sameplant__','')).join(', ')})}</p>`, quiet);
      break;
    case 'tool': {
      if(e.mcp){   // own-key mode: a food tool of the MCP catalogue, its arguments, then the Cypher it ran
        nQuery++;
        const li = addStep('pending', `<div class="sh"><span class="sname">${T('agent.s_tool', {n: nQuery})} <span class="mono">${esc(e.name)}</span></span>${ts}</div>
          <p class="sargs mono"></p><span class="rows wait">${T('agent.s_running')}</span>`, quiet);
        li.querySelector('.sargs').textContent = JSON.stringify(e.args || {});
        stepsById[e.id] = li;
        break;
      }
      const isSchema = e.name === 'get_schema';
      if(!isSchema) nQuery++;
      const li = addStep('pending', `<div class="sh"><span class="sname">${isSchema ? T('agent.s_schema') + ' <span class="mono">get_schema</span>' : T('agent.s_query', {n: nQuery}) + ' <span class="mono">read_cypher</span>'}</span>${ts}</div>
        ${isSchema ? '' : `<pre class="term">${hl(e.cypher||'')}</pre>`}
        <span class="rows wait">${T('agent.s_running')}</span>`, quiet);
      stepsById[e.id] = li;
      break;
    }
    case 'tool_result': {
      const li = stepsById[e.id];
      if(!li) break;
      li.classList.remove('pending');
      const badge = li.querySelector('.rows');
      if(e.mcp){
        if(e.error){ li.classList.add('err'); badge.className = 'rows err'; badge.textContent = t('agent.s_failed', {msg: String(e.preview||'error').slice(0, 140)}); break; }
        badge.className = 'rows';
        badge.textContent = t('agent.s_tool_done', {n: Number(e.queries) || 0}) + (e.ms != null ? ` · ${fmt(e.ms)} ms` : '');
        if((e.cypher||[]).length){
          const pre = document.createElement('pre'); pre.className = 'term';
          pre.innerHTML = hl(e.cypher.join('\n\n'));
          li.appendChild(pre);
        }
        break;
      }
      if(e.error){ li.classList.add('err'); badge.className = 'rows err'; badge.textContent = t('agent.s_failed', {msg: String(e.preview||'error').slice(0, 140)}); }
      else if(e.name === 'get_schema'){ badge.className = 'rows'; badge.textContent = t('agent.s_labels', {n: Number(e.rows) || 0, list: e.preview || ''}); }
      else { badge.className = 'rows'; badge.textContent = (e.rows == null ? t('agent.s_done') : t('agent.s_rows', {n: Number(e.rows)})) + (e.ms != null ? ` · ${dec1(e.ms)} ms` : ''); }
      break;
    }
    case 'text': {
      if(curFinal && e.text.trim() === curFinal.trim()) break;
      const li = addStep('', `<div class="sh"><span class="sname">${T('agent.s_thinks')}</span>${ts}</div><div class="note"></div>`, quiet);
      li.querySelector('.note').textContent = e.text.length > 400 ? e.text.slice(0, 400) + '...' : e.text;
      li.dataset.text = e.text.trim();
      break;
    }
    case 'final': {
      document.querySelectorAll('.step[data-text]').forEach(li => { if(li.dataset.text === (e.answer||'').trim()) li.remove(); });
      const en = e.entities || {recalls:[], plants:[], products:[]};
      const nE = (en.recalls||[]).length + (en.plants||[]).length + (en.products||[]).length;
      const nq = Number(e.n_queries) || 0;
      if(e.byok) addStep('mem', `<div class="sh"><span class="sname">${T('agent.s_ready')}</span>${ts}</div>
        <p class="sd">${T('agent.s_byok_done', {n: Number(e.n_tools) || 0})}</p>`, quiet);
      else addStep('mem', `<div class="sh"><span class="sname">${T(e.remembered ? 'agent.s_writeback' : 'agent.s_ready')}</span>${ts}</div>
        <p class="sd">${e.remembered ? T('agent.s_wb_d_html', {q: nq, e: nE}) : T('agent.n_queries', {n: nq}) + '.'}</p>`, quiet);
      showAnswer(e);
      break;
    }
    case 'error':
      addStep('err', `<div class="sh"><span class="sname">${T('agent.st_stopped')}</span>${ts}</div><p class="sd"></p>`, quiet).querySelector('.sd').textContent = e.key ? t(e.key, e.vars) : (e.message || t('agent.err_stopped'));
      break;
  }
}

function showAnswer(e){
  const en = e.entities || {};
  $('#abody').innerHTML = md(e.answer, en);
  // a recorded run is played as recorded (English): say so when the interface is in another language
  const badge = curRecorded && I.lang() !== 'en' ? ` <span class="sp-src" title="${T('lang.src_en')}">EN</span>` : '';
  const cost = e.byok && Number(e.cost) > 0 ? ' · ' + t('agent.byok_cost', {c: I.num(Number(e.cost), {style: 'currency', currency: 'USD', currencyDisplay: 'narrowSymbol', maximumSignificantDigits: 2})}) : '';
  $('#ameta').innerHTML = esc(`${dec1(e.seconds)} s · ${e.byok ? t('agent.n_tools', {n: Number(e.n_tools) || 0}) : t('agent.n_queries', {n: Number(e.n_queries) || 0})}${cost}`) + badge;
  const chips = [];
  (en.recalls||[]).forEach(v => chips.push(`<a class="ent recall" href="/#/recall/${encodeURIComponent(v)}">${T('agent.recall_chip', {v})}</a>`));
  (en.plants||[]).forEach(v => chips.push(`<a class="ent plant" href="/#/plant/${encodeURIComponent(v)}">${esc(v)}</a>`));
  (en.products||[]).forEach(v => chips.push(`<a class="ent product" href="/#/search/${encodeURIComponent(v)}">${esc(v)}</a>`));
  const box = $('#touched');
  if(chips.length){ box.innerHTML = `<span class="lbl">${T('agent.touched')}</span>` + chips.join(''); box.hidden = false; }
  $('#answer').classList.add('live');
  $('#abody').scrollTop = 0;
}

function finish(status, seconds){
  stopClock(seconds);
  $('#pulse').className = 'pulse ' + (status === 'done' ? 'off' : 'err');
  setState(status === 'done' ? 'agent.st_answered' : status === 'timeout' ? 'agent.st_timeout' : 'agent.st_stopped');
  setBusy(false);
}

/* ---------- live run ---------- */
async function start(question, replayFile){
  if(busy) return;   // Enter in the question box while a run is going on
  question = (question||'').trim();
  if(question.length < 8){ notice('agent.too_short'); return; }
  notice(null);
  if(B && B.active()) return runOwnKey(question);
  if(!live) return replayFile || !B ? replay(replayFile || DEFAULT_REPLAY, true, question) : askForKey();
  const my = ++token;
  setBusy(true);
  let r;
  try{
    r = await fetch(API_BASE + '/api/agent/ask', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({question})});
  }catch(err){ r = null; }
  if(!r || r.status === 404 || r.status === 405 || r.status === 503 || r.status >= 500 || !(r.headers.get('content-type')||'').includes('json')){
    goStatic();
    setBusy(false);
    return replayFile || !B ? replay(replayFile || DEFAULT_REPLAY, true, question) : askForKey();
  }
  const j = await r.json().catch(() => ({}));
  if(r.status !== 200){ setBusy(false); notice('agent.busy_more', false, {detail: j.detail || t('agent.busy')}); return; }
  curSugg = findSugg(question) || null;
  resetRun(question, false);
  startClock(1);
  let since = 0, status = 'queued', seconds = null;
  while(my === token){
    let d;
    try{ d = await (await fetch(API_BASE + `/api/agent/run/${encodeURIComponent(j.id)}?since=${since}`)).json(); }
    catch(err){ await sleep(1200); continue; }
    if(d.status === 'queued' && d.position){ setState('agent.st_waiting', {n: Number(d.position)}); }
    else if(d.status === 'running' && since === 0){ setState('agent.st_working'); }
    for(const e of d.events || []){ if(e.kind === 'final') curFinal = e.answer; render(e); await sleep(120); }
    since = d.next != null ? d.next : since;
    status = d.status; seconds = d.seconds;
    if(status !== 'running' && status !== 'queued') break;
    await sleep(700);
  }
  if(my !== token) return;
  finish(status, seconds);
  loadMemory(true);
}

// no key and no server agent: a question of one's own needs the visitor's key (the recorded runs only answer theirs)
function askForKey(){
  notice('agent.need_key', true);
  B.open();
}

/* ---------- own-key run: the loop runs in this tab (byok.js) ---------- */
async function runOwnKey(question){
  const my = ++token;
  setBusy(true);
  curSugg = findSugg(question) || null;
  resetRun(question, false);
  setState('agent.st_byok');
  startClock(1);
  let res;
  try{
    res = await B.run(question, e => {
      if(my !== token) return;
      if(e.kind === 'final') curFinal = e.answer;
      render(e);
    }, () => my !== token);
  }catch(err){ res = {status: 'error', seconds: null}; }
  if(my !== token) return;
  finish(res.status === 'done' ? 'done' : res.status, res.seconds);
}

/* ---------- replay ---------- */
async function replay(file, auto, typed){
  const my = ++token;
  setBusy(true);
  let data, used = file;
  try{ data = await (await fetch('/static/agent/' + file)).json(); }
  catch(err){
    try{ data = await (await fetch('/static/agent/' + DEFAULT_REPLAY)).json(); used = DEFAULT_REPLAY; }catch(e2){ setBusy(false); notice('agent.no_replay'); return; }
  }
  curSugg = SUGG.find(x => x.file === used) || null;
  const shownQ = curSugg ? sq(curSugg) : data.question;
  if(typed && typed !== shownQ && typed !== data.question && !live) notice('agent.closest', true);
  $('#question').value = shownQ; updateCount();
  resetRun(shownQ, true);
  startClock(REPLAY_SPEED);
  curFinal = data.answer;
  let last = 0;
  for(const e of data.events || []){
    const gap = Math.min(Math.max((e.t - last) * 1000 * REPLAY_SPEED, e.kind === 'tool_result' ? 250 : 380), 2600);
    last = e.t || last;
    await sleep(gap);
    if(my !== token) return;
    render(e);
  }
  finish(data.status || 'done', data.seconds);
}

function goStatic(){
  if(!live) return;
  live = false;
  paintMode();
}
// what the page runs: own key (byok.js) > live server agent > recorded runs
function paintMode(){
  const own = !!(B && B.active());
  if(own && lastNotice && lastNotice.key === 'agent.need_key') notice(null);
  $('#ribbon').hidden = live || own;
  paintBtn();
  document.querySelector('.wiring').classList.toggle('byok', own);
  // the lede follows the mode (own key, or what the server runs)
  const lede = document.querySelector('.lede');
  const lk = own ? 'agent.lede_byok_html' : ledeKey;
  if(lede && lede.getAttribute('data-i18n') !== lk){ lede.setAttribute('data-i18n', lk); lede.innerHTML = T(lk); }
  const ml = document.getElementById('w-byok-model');
  if(ml && own) ml.textContent = B.label();
}

/* ---------- memory ---------- */
function memItem(r, fresh){
  const li = document.createElement('li');
  li.className = 'mitem' + (fresh ? ' fresh' : '');
  const q = document.createElement('div'); q.className = 'mq'; q.textContent = r.question; q.title = t('agent.ask_again');
  q.addEventListener('click', () => { $('#question').value = r.question; updateCount(); $('#question').focus(); });
  const m = document.createElement('div'); m.className = 'mm';
  const when = r.at ? new Date(r.at) : null;
  m.textContent = `${t('agent.n_queries', {n: Number(r.n_queries) || 0})} · ${I.num(Number(r.seconds))} s` + (when && !isNaN(when) ? ' · ' + I.dateTime(when, {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'}) : '');
  const c = document.createElement('div'); c.className = 'mchips';
  const add = (cls, v, href, label) => { const a = document.createElement('a'); a.className = 'ent ' + cls; a.href = href; a.textContent = label || v; c.appendChild(a); };
  (r.recalls||[]).slice(0, 4).forEach(v => add('recall', v, '/#/recall/' + encodeURIComponent(v), t('agent.recall_chip', {v})));
  (r.plants||[]).slice(0, 3).forEach(v => add('plant', v, '/#/plant/' + encodeURIComponent(v)));
  const extra = Math.max(0, (r.recalls||[]).length - 4) + Math.max(0, (r.plants||[]).length - 3) + (r.products||[]).length;
  if(extra){ const s = document.createElement('span'); s.className = 'more'; const nb = (r.products||[]).length; s.textContent = t('agent.more', {n: extra}) + (nb ? ' ' + t('agent.barcodes', {n: nb}) : ''); c.appendChild(s); }
  li.append(q, m, c);
  return li;
}
function paintMemory(d, fresh){
  const list = $('#mlist'); list.innerHTML = '';
  (d.runs||[]).slice(0, 6).forEach((r, i) => list.appendChild(memItem(r, fresh && i === 0)));
  if(!(d.runs||[]).length){ list.innerHTML = `<li class="mitem"><div class="mm">${T('agent.m_none')}</div></li>`; }
  $('#mmeta').textContent = t('agent.m_runs', {n: Number(d.total || (d.runs||[]).length) || 0});
  $('#mcypher').innerHTML = hl(d.cypher || 'MATCH (a:AgentRun)-[:ABOUT]->(e) RETURN a.question, labels(e), e LIMIT 25');
}
async function loadMemory(fresh){
  let d = null;
  if(live){ try{ const r = await fetch(API_BASE + '/api/agent/memory?limit=6'); if(r.ok && (r.headers.get('content-type')||'').includes('json')) d = await r.json(); }catch(e){} }
  if(!d || !d.runs || !d.runs.length){ try{ d = await (await fetch('/static/agent/memory-snapshot.json')).json(); d.source = 'snapshot'; }catch(e){ d = {runs:[], total:0}; } }
  lastMem = d;
  paintMemory(d, fresh);
}

/* ---------- language switch: redraw what is on screen ---------- */
function relang(){
  const prevQ = $('#question').value.trim();
  const wasSugg = !!prevQ && prevQ === $('#runq').textContent.trim();   // the box still shows the run's question
  renderSuggestions();
  if(curSugg){
    $('#runq').textContent = sq(curSugg);
    if(wasSugg || !prevQ) $('#question').value = sq(curSugg);
  }
  updateCount();
  paintState();
  if(lastNotice) notice(lastNotice.key, lastNotice.info, lastNotice.vars);
  if(lastMem) paintMemory(lastMem, false);
  if(!busy && shown.length){
    const evs = shown;
    $('#steps').innerHTML = ''; for(const k in stepsById) delete stepsById[k];
    nQuery = 0;
    evs.forEach(e => render(e, true));
  }
}

/* ---------- boot ---------- */
// the wiring diagram: open on a wide screen, folded under its title on a phone (the question box comes first)
function foldWiring(){
  const wf = document.getElementById('wirefold');
  if(!wf || !window.matchMedia) return;
  const mq = window.matchMedia('(max-width:640px)');
  const fit = () => { wf.open = !mq.matches; };
  fit();
  if(mq.addEventListener) mq.addEventListener('change', fit); else if(mq.addListener) mq.addListener(fit);
}
async function boot(){
  foldWiring();
  await I.ready.catch(e => console.warn(e));
  renderSuggestions(); updateCount();
  I.on(relang);
  if(B){ B.mount(); B.onChange(paintMode); paintMode(); }
  $('#question').addEventListener('input', updateCount);
  $('#question').addEventListener('keydown', e => { if(e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); $('#askform').requestSubmit(); } });
  $('#askform').addEventListener('submit', e => { e.preventDefault(); const q = $('#question').value; const s = findSugg(q); start(q, s ? s.file : null); });
  $('#replaybtn').addEventListener('click', () => { const s = findSugg($('#question').value); notice(null); replay(s ? s.file : DEFAULT_REPLAY); });
  try{
    const r = await fetch(API_BASE + '/api/agent/status');
    if(!r.ok || !(r.headers.get('content-type')||'').includes('json')) throw 0;
    const st = await r.json();
    if(st.available === false) throw 0;
    if(st.provider === 'openrouter'){
      const swap = (sel, key) => { const el = document.querySelector(sel); el.setAttribute('data-i18n', key); if(/_html$/.test(key)) el.innerHTML = T(key); else el.textContent = t(key); };
      document.querySelector('.w-claude b').textContent = 'DeepSeek V4.1';
      swap('.w-claude .w-s', 'agent.w_or_s');
      document.querySelector('.w-relate b').textContent = 'Relate CLI';
      swap('.w-relate .w-s', 'agent.w_relate_cli_s');
      ledeKey = 'agent.lede_or_html';
    }
  }catch(e){ goStatic(); }
  paintMode();
  loadMemory(false);
  const auto = new URLSearchParams(location.search).get('replay');
  if(auto != null){ const s = SUGG[+auto] || SUGG[0]; $('#question').value = sq(s); updateCount(); replay(s.file); }
}
boot();
})();
