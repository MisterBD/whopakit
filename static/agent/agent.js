/* Ask the recall agent. Live mode: POST /api/agent/ask then poll GET /api/agent/run/{id}?since=n.
   Static copy (no backend): falls back to recorded runs in /static/agent/replay-*.json, same animations. */
// Same origin by default. A static copy can set window.SAME_PLANT_API_BASE to a public instance (see docs/AGENT-API.md).
const API_BASE = window.SAME_PLANT_API_BASE || '';
(function(){
'use strict';
const $ = s => document.querySelector(s);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = n => Number(n).toLocaleString('en-US');

const SUGG = [
  {q:'Recall 17265 hit a plant. Which sister products are sold outside France, and which already have their own recall?', file:'replay-17265.json', tag:'Recall cascade', cls:'red'},
  {q:'Which plants supply both Nestlé and a supermarket own label?', file:'replay-nestle.json', tag:'Hidden suppliers', cls:'blue'},
  {q:'In September 2022, which plant triggered the most recall notices, and for which brands?', file:'replay-sept-2022.json', tag:'Recall spike', cls:''},
];
const DEFAULT_REPLAY = 'replay-17265.json';
const REPLAY_SPEED = 0.6;   // recorded runs play a bit faster than real time
const LIMIT_S = 120;

let live = true;            // false once the API is known to be missing (static copy)
let token = 0;              // cancels an older run or replay
let clockT0 = 0, clockRate = 1, clockTimer = null, curFinal = null;
const stepsById = {};

/* ---------- Cypher highlighting (tokenized, every token escaped) ---------- */
const KW = new Set('MATCH OPTIONAL WHERE RETURN WITH ORDER BY LIMIT SKIP AS AND OR NOT IN DISTINCT UNION ALL EXISTS DESC ASC CASE WHEN THEN ELSE END UNWIND CONTAINS STARTS ENDS IS NULL CALL YIELD XOR TRUE FALSE'.split(' '));
function hl(src){
  const re = /('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|(\/\/[^\n]*)|(:[A-Za-z_][A-Za-z0-9_]*)|(\$[A-Za-z_]\w*)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)(?=\s*\()|([A-Za-z_][A-Za-z0-9_]*)/g;
  let out = '', last = 0, m;
  while((m = re.exec(src))){
    out += esc(src.slice(last, m.index)); last = re.lastIndex;
    const t = m[0];
    if(m[1]) out += `<span class="str">${esc(t)}</span>`;
    else if(m[2]) out += `<span class="cm">${esc(t)}</span>`;
    else if(m[3]) out += /^:[A-Z0-9_]+$/.test(t) && t.length > 2 && t === t.toUpperCase() ? `<span class="rel">${esc(t)}</span>` : `<span class="lb">${esc(t)}</span>`;
    else if(m[4]) out += `<span class="lb">${esc(t)}</span>`;
    else if(m[5]) out += `<span class="num">${esc(t)}</span>`;
    else if(m[6]) out += KW.has(t.toUpperCase()) && t === t.toUpperCase() ? `<span class="kw">${esc(t)}</span>` : `<span class="fn">${esc(t)}</span>`;
    else out += KW.has(t) ? `<span class="kw">${esc(t)}</span>` : esc(t);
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
  return html.replace(re, v => { const [k, href] = map[v]; return `<a class="ent ${k}" href="${href}" title="Open ${k} ${esc(v)}">${v}</a>`; });
}
function inline(s, ents){
  let h = esc(s);
  h = h.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>');
  return linkify(h, ents);
}
function md(src, ents){
  const blocks = [];
  const text = String(src||'').replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => { blocks.push(code.trim()); return `\n@@B${blocks.length-1}@@\n`; });
  let html = '', list = false;
  for(const raw of text.split('\n')){
    const line = raw.trim();
    const b = line.match(/^@@B(\d+)@@$/);
    if(list && !/^[-*] /.test(line)){ html += '</ul>'; list = false; }
    if(b){ html += `<div class="termhead"><span>Main Cypher query</span><span>read-only</span></div><pre class="term">${hl(blocks[+b[1]])}</pre>`; continue; }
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
    b.type = 'button'; b.className = 'sug';
    b.innerHTML = `<span class="tag ${s.cls}">${esc(s.tag)}</span><span>${esc(s.q)}</span>`;
    b.addEventListener('click', () => { $('#question').value = s.q; updateCount(); start(s.q, s.file); });
    box.appendChild(b);
  });
}
function updateCount(){ $('#count').textContent = $('#question').value.length + ' / 300'; }
function notice(msg, info){ const n = $('#notice'); if(!msg){ n.hidden = true; return; } n.textContent = msg; n.className = 'notice' + (info ? ' info' : ''); n.hidden = false; }
function setBusy(b){ $('#askbtn').disabled = b; $('#replaybtn').disabled = b; document.querySelectorAll('.sug').forEach(x => x.disabled = b); }

function startClock(rate){
  stopClock(); clockT0 = performance.now(); clockRate = rate;
  clockTimer = setInterval(() => {
    const t = (performance.now() - clockT0) / 1000 / clockRate;
    $('#clock').textContent = t.toFixed(1) + ' s';
    $('#limitbar').style.width = Math.min(100, t / LIMIT_S * 100) + '%';
  }, 100);
}
function stopClock(t){ if(clockTimer) clearInterval(clockTimer); clockTimer = null; if(t != null) $('#clock').textContent = Number(t).toFixed(1) + ' s'; }

function resetRun(question, recorded){
  $('#steps').innerHTML = ''; for(const k in stepsById) delete stepsById[k];
  $('#emptysteps').hidden = true;
  $('#runhead').hidden = false;
  $('#runq').textContent = question;
  $('#rstate').innerHTML = recorded ? 'Replaying a recorded run <span class="tagrec">recorded</span>' : 'Agent at work';
  $('#pulse').className = 'pulse';
  $('#ameta').textContent = '';
  $('#abody').innerHTML = '<p class="placeholder">The answer appears when the agent has enough evidence from the graph.</p>';
  $('#touched').hidden = true;
  $('#answer').classList.remove('live');
  curFinal = null;
}

function addStep(cls, inner){
  const li = document.createElement('li');
  li.className = 'step ' + (cls||'');
  li.innerHTML = inner;
  $('#steps').appendChild(li);
  li.scrollIntoView({block:'nearest', behavior:'smooth'});
  return li;
}

let nQuery = 0;
function render(e){
  const t = `<span class="st">${e.t != null ? Number(e.t).toFixed(1)+' s' : ''}</span>`;
  switch(e.kind){
    case 'start': nQuery = 0; break;
    case 'memory':
      addStep('mem', `<div class="sh"><span class="sname">Recalls its memory</span>${t}</div>
        <p class="sd">Read <b>${esc(e.runs)} past run${e.runs>1?'s':''}</b> back from <code>(:AgentRun)</code> nodes before starting.</p>`);
      break;
    case 'init':
      addStep('', `<div class="sh"><span class="sname">Agent connected</span>${t}</div>
        <p class="sd">${esc(e.model || 'model')} · tools: <b>${esc((e.tools||[]).map(x => String(x).replace('mcp__sameplant__','')).join(', '))}</b> (read-only)</p>`);
      break;
    case 'tool': {
      const isSchema = e.name === 'get_schema';
      if(!isSchema) nQuery++;
      const li = addStep('pending', `<div class="sh"><span class="sname">${isSchema ? 'Reads the graph schema <span class="mono">get_schema</span>' : 'Query ' + nQuery + ' <span class="mono">read_cypher</span>'}</span>${t}</div>
        ${isSchema ? '' : `<pre class="term">${hl(e.cypher||'')}</pre>`}
        <span class="rows wait">running on the graph</span>`);
      stepsById[e.id] = li;
      break;
    }
    case 'tool_result': {
      const li = stepsById[e.id];
      if(!li) break;
      li.classList.remove('pending');
      const badge = li.querySelector('.rows');
      if(e.error){ li.classList.add('err'); badge.className = 'rows err'; badge.textContent = 'refused or failed: ' + String(e.preview||'error').slice(0, 140); }
      else if(e.name === 'get_schema'){ badge.className = 'rows'; badge.textContent = `${e.rows} node labels: ${e.preview||''}`; }
      else { badge.className = 'rows'; badge.textContent = (e.rows == null ? 'done' : `${fmt(e.rows)} row${e.rows === 1 ? '' : 's'}`) + (e.ms != null ? ` · ${Number(e.ms).toFixed(1)} ms` : ''); }
      break;
    }
    case 'text': {
      if(curFinal && e.text.trim() === curFinal.trim()) break;
      const li = addStep('', `<div class="sh"><span class="sname">Thinks aloud</span>${t}</div><div class="note"></div>`);
      li.querySelector('.note').textContent = e.text.length > 400 ? e.text.slice(0, 400) + '...' : e.text;
      li.dataset.text = e.text.trim();
      break;
    }
    case 'final': {
      document.querySelectorAll('.step[data-text]').forEach(li => { if(li.dataset.text === (e.answer||'').trim()) li.remove(); });
      const en = e.entities || {recalls:[], plants:[], products:[]};
      const nE = (en.recalls||[]).length + (en.plants||[]).length + (en.products||[]).length;
      addStep('mem', `<div class="sh"><span class="sname">${e.remembered ? 'Writes the run back to the graph' : 'Answer ready'}</span>${t}</div>
        <p class="sd">${e.remembered ? `<code>(:AgentRun)</code> + ${esc(e.n_queries)} <code>(:AgentQuery)</code> via <code>[:RAN]</code> + ${nE} <code>[:ABOUT]</code> links to recalls, plants and products.` : `${esc(e.n_queries)} Cypher queries.`}</p>`);
      showAnswer(e);
      break;
    }
    case 'error':
      addStep('err', `<div class="sh"><span class="sname">Stopped</span>${t}</div><p class="sd"></p>`).querySelector('.sd').textContent = e.message || 'The agent stopped.';
      break;
  }
}

function showAnswer(e){
  const en = e.entities || {};
  $('#abody').innerHTML = md(e.answer, en);
  $('#ameta').textContent = `${Number(e.seconds).toFixed(1)} s · ${e.n_queries} Cypher quer${e.n_queries === 1 ? 'y' : 'ies'}`;
  const chips = [];
  (en.recalls||[]).forEach(v => chips.push(`<a class="ent recall" href="/#/recall/${encodeURIComponent(v)}">Recall ${esc(v)}</a>`));
  (en.plants||[]).forEach(v => chips.push(`<a class="ent plant" href="/#/plant/${encodeURIComponent(v)}">${esc(v)}</a>`));
  (en.products||[]).forEach(v => chips.push(`<a class="ent product" href="/#/search/${encodeURIComponent(v)}">${esc(v)}</a>`));
  const box = $('#touched');
  if(chips.length){ box.innerHTML = '<span class="lbl">Touched in the graph</span>' + chips.join(''); box.hidden = false; }
  $('#answer').classList.add('live');
  $('#abody').scrollTop = 0;
}

function finish(status, seconds){
  stopClock(seconds);
  $('#pulse').className = 'pulse ' + (status === 'done' ? 'off' : 'err');
  const rec = $('#rstate').querySelector('.tagrec');
  $('#rstate').innerHTML = (status === 'done' ? 'Answered' : status === 'timeout' ? 'Stopped at the time limit' : 'Stopped') + (rec ? ' <span class="tagrec">recorded</span>' : '');
  setBusy(false);
}

/* ---------- live run ---------- */
async function start(question, replayFile){
  question = (question||'').trim();
  if(question.length < 8){ notice('Ask a real question (8 characters or more).'); return; }
  notice(null);
  if(!live) return replay(replayFile || DEFAULT_REPLAY, true, question);
  const my = ++token;
  setBusy(true);
  let r;
  try{
    r = await fetch(API_BASE + '/api/agent/ask', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({question})});
  }catch(err){ r = null; }
  if(!r || r.status === 404 || r.status === 405 || r.status === 503 || r.status >= 500 || !(r.headers.get('content-type')||'').includes('json')){
    goStatic();
    setBusy(false);
    return replay(replayFile || DEFAULT_REPLAY, true, question);
  }
  const j = await r.json().catch(() => ({}));
  if(r.status !== 200){ setBusy(false); notice((j.detail || 'The agent is busy.') + ' You can replay a recorded run meanwhile.'); return; }
  resetRun(question, false);
  startClock(1);
  let since = 0, status = 'queued', seconds = null;
  while(my === token){
    let d;
    try{ d = await (await fetch(API_BASE + `/api/agent/run/${encodeURIComponent(j.id)}?since=${since}`)).json(); }
    catch(err){ await sleep(1200); continue; }
    if(d.status === 'queued' && d.position){ $('#rstate').textContent = `Waiting in line (position ${d.position})`; }
    else if(d.status === 'running' && since === 0){ $('#rstate').textContent = 'Agent at work'; }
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

/* ---------- replay ---------- */
async function replay(file, auto, typed){
  const my = ++token;
  setBusy(true);
  let data;
  try{ data = await (await fetch('/static/agent/' + file)).json(); }
  catch(err){
    try{ data = await (await fetch('/static/agent/' + DEFAULT_REPLAY)).json(); }catch(e2){ setBusy(false); notice('No recorded run is available.'); return; }
  }
  if(typed && typed !== data.question && !live) notice('Live questions need the running agent. Showing the closest recorded run.', true);
  $('#question').value = data.question; updateCount();
  resetRun(data.question, true);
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
  $('#ribbon').hidden = false;
  $('#askbtn').firstChild.textContent = 'Play this question ';
}

/* ---------- memory ---------- */
function memItem(r, fresh){
  const li = document.createElement('li');
  li.className = 'mitem' + (fresh ? ' fresh' : '');
  const q = document.createElement('div'); q.className = 'mq'; q.textContent = r.question; q.title = 'Ask this again';
  q.addEventListener('click', () => { $('#question').value = r.question; updateCount(); $('#question').focus(); });
  const m = document.createElement('div'); m.className = 'mm';
  const when = r.at ? new Date(r.at) : null;
  m.textContent = `${r.n_queries} Cypher quer${r.n_queries === 1 ? 'y' : 'ies'} · ${r.seconds} s` + (when && !isNaN(when) ? ' · ' + when.toLocaleString('en-GB', {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'}) : '');
  const c = document.createElement('div'); c.className = 'mchips';
  const add = (cls, v, href, label) => { const a = document.createElement('a'); a.className = 'ent ' + cls; a.href = href; a.textContent = label || v; c.appendChild(a); };
  (r.recalls||[]).slice(0, 4).forEach(v => add('recall', v, '/#/recall/' + encodeURIComponent(v), 'Recall ' + v));
  (r.plants||[]).slice(0, 3).forEach(v => add('plant', v, '/#/plant/' + encodeURIComponent(v)));
  const extra = Math.max(0, (r.recalls||[]).length - 4) + Math.max(0, (r.plants||[]).length - 3) + (r.products||[]).length;
  if(extra){ const s = document.createElement('span'); s.className = 'more'; const nb = (r.products||[]).length; s.textContent = `+${extra} more` + (nb ? ` (${nb} barcode${nb > 1 ? 's' : ''})` : ''); c.appendChild(s); }
  li.append(q, m, c);
  return li;
}
async function loadMemory(fresh){
  let d = null;
  if(live){ try{ const r = await fetch(API_BASE + '/api/agent/memory?limit=6'); if(r.ok && (r.headers.get('content-type')||'').includes('json')) d = await r.json(); }catch(e){} }
  if(!d || !d.runs || !d.runs.length){ try{ d = await (await fetch('/static/agent/memory-snapshot.json')).json(); d.source = 'snapshot'; }catch(e){ d = {runs:[], total:0}; } }
  const list = $('#mlist'); list.innerHTML = '';
  (d.runs||[]).slice(0, 6).forEach((r, i) => list.appendChild(memItem(r, fresh && i === 0)));
  if(!(d.runs||[]).length){ list.innerHTML = '<li class="mitem"><div class="mm">No run stored yet. Ask the first question.</div></li>'; }
  $('#mmeta').textContent = `${d.total || (d.runs||[]).length} run${(d.total||0) === 1 ? '' : 's'} in the graph`;
  $('#mcypher').innerHTML = hl(d.cypher || 'MATCH (a:AgentRun)-[:ABOUT]->(e) RETURN a.question, labels(e), e LIMIT 25');
}

/* ---------- boot ---------- */
async function boot(){
  renderSuggestions(); updateCount();
  $('#question').addEventListener('input', updateCount);
  $('#question').addEventListener('keydown', e => { if(e.key === 'Enter' && !e.shiftKey){ e.preventDefault(); $('#askform').requestSubmit(); } });
  $('#askform').addEventListener('submit', e => { e.preventDefault(); const q = $('#question').value; const s = SUGG.find(x => x.q === q.trim()); start(q, s ? s.file : null); });
  $('#replaybtn').addEventListener('click', () => { const q = $('#question').value.trim(); const s = SUGG.find(x => x.q === q); notice(null); replay(s ? s.file : DEFAULT_REPLAY); });
  try{
    const r = await fetch(API_BASE + '/api/agent/status');
    if(!r.ok || !(r.headers.get('content-type')||'').includes('json')) throw 0;
    const st = await r.json();
    if(st.available === false) throw 0;
    if(st.provider === 'openrouter'){
      document.querySelector('.w-claude b').textContent = 'DeepSeek V4.1';
      document.querySelector('.w-claude .w-s').textContent = 'via OpenRouter, 2 tools';
      document.querySelector('.w-relate b').textContent = 'Relate CLI';
      document.querySelector('.w-relate .w-s').textContent = 'read-only copy';
      document.querySelector('.lede').innerHTML = 'A tool-calling agent (DeepSeek V4.1 Flash via OpenRouter) on this Relate file, read-only: <code>get_schema</code>, <code>read_cypher</code>. Every answer is grounded in Cypher on the graph, and each run is written back to the graph as agent memory. Locally, the same page runs Claude Code through Relate\'s MCP server.';
    }
  }catch(e){ goStatic(); }
  loadMemory(false);
  const auto = new URLSearchParams(location.search).get('replay');
  if(auto != null){ const s = SUGG[+auto] || SUGG[0]; $('#question').value = s.q; updateCount(); replay(s.file); }
}
boot();
})();
