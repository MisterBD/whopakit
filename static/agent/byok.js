/* Ask the recall agent, "bring your own key" mode.
   The agent loop runs in this tab. Model calls go from the browser straight to OpenRouter (OpenAI-compatible API, CORS
   open) with the visitor's own key; the key is kept in memory, in sessionStorage only if the visitor asks, and is sent
   nowhere else. Tools are the read-only food tools of Whopakit's public MCP server (/tools/mcp): same names,
   descriptions and input schemas (mcp-tools.json, generated from mcp_tools.py) and the same outputs, built from the
   same /api routes the MCP server reads (same origin: /api is rewritten to the API host). Our server only runs
   read-only graph queries; it never sees the key, the prompt or the answer.
   Loop, limits and rules follow agent_core.py (openrouter_loop). */
(function(){
'use strict';
const OR_URL = 'https://openrouter.ai/api/v1/chat/completions';
// default = the model of the README and of the server agent (agent_core.OR_MODEL); temp: the model takes a temperature
const MODELS = [
  {id:'deepseek/deepseek-v4.1-flash', label:'DeepSeek V4.1 Flash', temp:true},
  {id:'anthropic/claude-haiku-5.5', label:'Claude Haiku 5.5', temp:false},
  {id:'openai/gpt-5.6-luna', label:'GPT-5.6 Luna', temp:false},
  {id:'google/gemini-3.8-flash', label:'Gemini 3.8 Flash', temp:true},
];
const OTHER = 'other';
const LIM = {seconds:120, turns:6, tokensCall:1400, tokensRun:90000, resultChars:8000, callsPerTurn:4};
const SS = {key:'whopakit.byok.key', model:'whopakit.byok.model', other:'whopakit.byok.other'};
const I = window.SPI18n;
const t = (k, v) => I.t(k, v);

/* ---------- key and model, kept in this tab ---------- */
let key = '';
const listeners = [];
const ssGet = k => { try{ return window.sessionStorage.getItem(k); }catch(e){ return null; } };
const ssSet = (k, v) => { try{ if(v == null) window.sessionStorage.removeItem(k); else window.sessionStorage.setItem(k, v); }catch(e){ /* storage blocked: memory only */ } };
const redact = s => String(s == null ? '' : s).replace(/sk-or-[\w-]+/g, 'sk-or-…');
function changed(){ listeners.forEach(f => { try{ f(); }catch(e){ console.warn(e); } }); }
function model(){
  const sel = document.getElementById('ormodel');
  const v = sel ? sel.value : MODELS[0].id;
  if(v === OTHER){
    const id = ((document.getElementById('ormodelother') || {}).value || '').trim();
    return /^[\w.-]+\/[\w.:-]+$/.test(id) ? {id, label:id, temp:false} : null;
  }
  return MODELS.find(m => m.id === v) || MODELS[0];
}

/* ---------- tools: the MCP catalogue, run through the same /api routes ---------- */
let catalog = null;
async function loadCatalog(){
  if(catalog) return catalog;
  const r = await fetch('/static/agent/mcp-tools.json?v=1');
  if(!r.ok) throw new AgentErr('agent.byok_err_tools');
  catalog = await r.json();
  return catalog;
}
class AgentErr extends Error { constructor(k, vars){ super(k); this.key = k; this.vars = vars || {}; } }
class ToolErr extends Error {}
const short = (s, n = 160) => { s = String(s == null ? '' : s); return s.length <= n ? s : s.slice(0, n - 1) + '…'; };
const pick = (o, ks) => { const r = {}; ks.forEach(k => { r[k] = o ? o[k] : undefined; }); return r; };
const cy = (qs, k = 2) => (qs || []).slice(0, k).map(q => String(q.cypher || '').slice(0, 600));
const enc = encodeURIComponent;

async function api(path, signal){
  let r;
  try{ r = await fetch(path, {signal, headers:{Accept:'application/json'}, credentials:'same-origin'}); }
  catch(e){ if(signal && signal.aborted) throw e; throw new ToolErr('The graph API is unreachable.'); }
  const body = (r.headers.get('content-type') || '').includes('json') ? await r.json().catch(() => null) : null;
  if(!r.ok){
    const d = body && typeof body.detail === 'string' ? body.detail : '';
    throw new ToolErr(r.status === 429 ? 'Too many requests from this network: wait a minute.' : (d || 'HTTP ' + r.status));
  }
  if(!body) throw new ToolErr('The graph API did not answer in JSON.');
  return {d: body.data !== undefined ? body.data : body, qs: body.queries || []};
}
const nul = x => x === undefined ? null : x;   // Python's dict.get() gives None where JS gives undefined
const groupsOut = rows => (rows || []).map(g => ({via:nul(g.via), through:g.through || g.plant || null, company:nul(g.company), group:nul(g.group_name),
  group_id:nul(g.group_id), group_companies:nul(g.group_companies), group_plants:nul(g.group_plants), chain:nul(g.chain), source:nul(g.source), link_kind:nul(g.kind)}));
// codes printed on packs ("FR 25.155.001 CE") to the stored form ("FR-25-155-001"); unknown ones go through search
const plantKey = raw => String(raw || '').trim().toUpperCase().replace(/\s+(CE|EC|EG|UE|EU|WE|EY|EB|EZ|ES|EK|EF)$/, '').replace(/[\s._/-]+/g, '-').replace(/^-+|-+$/g, '');

// each tool returns {out: what the model reads (same shape as mcp_tools._call), qs: the queries the API ran}
const TOOLS = {
  async check_barcode(a, sig){
    const {d, qs} = await api('/api/product/' + enc(String(a.barcode || '').trim()), sig);
    const p = d.product || {}, has = Object.keys(p).length > 0;
    const out = {
      barcode:a.barcode, found:has, in_graph:d.in_graph,
      product: has ? pick(p, ['code', 'name', 'brands', 'nutriscore', 'nova', 'greenscore', 'allergens', 'traces']) : {},
      recalled: !!(d.own_recalls || []).length,
      own_recalls:(d.own_recalls || []).map(r => ({id:r.id, date:r.date, country:r.country, authority:r.authority, title:short(r.title, 120),
        title_en:short(r.title_en, 120) || null, reason:short(r.reason), link:r.link, official_notice:r.url, lots:(r.lots || []).map(l => l.lot).slice(0, 4)})),
      likely_notices:(d.likely_recalls || []).map(r => ({id:r.id, date:r.date, country:r.country, score:r.score, official_notice:r.url,
        caution:'a pack photo of this notice suggests this product; the notice does not list its barcode'})),
      plants:(d.plants || []).map(x => ({code:x.code, country:x.country, products:x.products, brand_families:x.families, recalls:x.recalls})),
      sister_products_total:d.sister_total,
      sister_products_sample:(d.sisters || []).slice(0, 10).map(s => ({barcode:s.code, name:short(s.name, 80), brands:s.brands, recalls:s.recalls})),
      plant_recalls:(d.plant_recalls || []).slice(0, 8).map(r => ({id:r.id, date:r.date, country:r.country, title:short(r.title, 100), official_notice:r.url})),
      plant_allergens:(((d.plant_allergens || {}).list) || []).map(x => ({allergen:x.k, other_products:x.products, on_this_pack:x.on_pack})),
      note: d.in_graph ? null : 'No health mark for this product in Open Food Facts: plant unknown. Recalls are still checked by barcode in the official notices.',
      cypher:cy(qs),
    };
    ['additives', 'our_score'].forEach(k => { if(p[k] != null) out[k] = p[k]; });
    if(d.in_graph){
      out.groups = groupsOut(d.groups);
      out.sensitive_ingredients = (d.ingredients || []).filter(x => x.sensitive).map(x => ({ingredient:x.name, id:x.id, allergen:x.allergen || null,
        named_by_notices_as:(x.named_as || []).map(n => ({ingredient:n.name, recalls:n.recalls, alerts:n.alerts}))})).slice(0, 20);
      if(out.sensitive_ingredients.length) out.ingredient_caution = 'Listing an ingredient named by a notice does not mean this product is affected: it says which ingredients to watch.';
    }
    return {out, qs};
  },
  async recall_sister_products(a, sig){
    const q = new URLSearchParams();
    if(a.as_of) q.set('asof', String(a.as_of));
    if(a.country) q.set('country', String(a.country));
    const {d, qs} = await api('/api/recall/' + enc(String(a.recall_id || '').trim()) + (String(q) ? '?' + q : ''), sig);
    const r = d.recall || {};
    const brandOnly = ['brand_name', 'likely_product'].includes(r.link || '');
    return {qs, out:{
      recall:{id:r.id, date:r.date, country:r.country, authority:r.authority, lang:r.lang, title:r.title, title_en:r.title_en || null,
        reason:r.reason, hazard:r.hazard, link:r.link, official_notice:r.url, health_mark_printed:r.health_mark},
      names_brand_families:(d.names_brands || []).map(f => f.name),
      brand_only_caveat: brandOnly ? 'This notice names a brand. It does not name a barcode or a plant, so no product and no plant can be said to be concerned.' : null,
      plants:(d.plants || []).map(x => x.code), totals:d.sibling_totals, filters:d.filters,
      sisters:(d.siblings || []).slice(0, 30).map(s => ({barcode:s.code, name:short(s.name, 80), brands:s.brands, sold_in:s.sold_in,
        status:s.status, own_recalls:(s.own || []).map(o => o.id)})),
      allergen_context:d.allergen_context,
      caution:'Same plant does not mean affected: check lots and dates on each official notice.',
      cypher:cy(qs)}};
  },
  async plant_profile(a, sig){
    let code = plantKey(a.plant_code), res;
    try{ res = await api('/api/plant/' + enc(code), sig); }
    catch(e){
      if(!(e instanceof ToolErr)) throw e;
      const s = await api('/api/search?q=' + enc(String(a.plant_code || '').trim()), sig);
      const hit = (s.d.plants || [])[0];
      if(!hit) throw new ToolErr('plant not found');
      code = hit.plant;
      res = await api('/api/plant/' + enc(code), sig);
    }
    const {d, qs} = res;
    return {qs, out:{
      plant:d.plant, brand_families:(d.families || []).map(f => f.name).slice(0, 20),
      products_sample:(d.products || []).slice(0, 12).map(p => ({barcode:p.code, name:short(p.name, 80), brands:p.brands})),
      recalls:(d.recalls || []).slice(0, 12).map(r => ({id:r.id, date:r.date, country:r.country, title:short(r.title, 100), official_notice:r.url})),
      scores:d.scores, groups:groupsOut(d.groups),
      sensitive_ingredients:(d.ingredients || []).map(x => ({ingredient:x.name, id:x.id, allergen:x.allergen || null, products_listing_it:x.products,
        recalls_naming_it:x.recalls, alerts_naming_it:x.alerts})),
      cypher:cy(qs)}};
  },
  async why_on_list(a, sig){
    const {d, qs} = await api('/api/why/' + enc(String(a.recall_id || '').trim()) + '/' + enc(String(a.barcode || '').trim()), sig);
    return {qs, out:{path:d.path, own_notices:d.own_notices, plant_allergens:d.plant_allergens, cypher:cy(qs)}};
  },
  async search(a, sig){
    const {d, qs} = await api('/api/search?q=' + enc(String(a.query || '')), sig);
    return {qs, out:{plants:(d.plants || []).slice(0, 10), brands:(d.brands || []).slice(0, 12),
      products:(d.products || []).slice(0, 15).map(p => ({barcode:p.code, name:short(p.name, 80), plant:p.plant, brands:p.brands}))}};
  },
  async list_recalls(a, sig){
    const lim = Math.max(1, Math.min(parseInt(a.limit, 10) || 20, 50));
    const q = new URLSearchParams({limit:String(lim)});
    if(a.country) q.set('country', String(a.country));
    if(a.link) q.set('link', String(a.link));
    const {d, qs} = await api('/api/recalls?' + q, sig);
    return {qs, out:{total:d.total, filters:d.filters, by_country:d.by_country, by_link:d.by_link,
      recalls:(d.recalls || []).map(r => ({id:r.id, date:r.date, country:r.country, authority:r.authority, title:short(r.title, 120),
        title_en:short(r.title_en, 120) || null, link:r.link, brands_named:r.brands_named})),
      cypher:cy(qs)}};
  },
  async recall_cascade_backtest(a, sig){
    const {d, qs} = await api('/api/recalls/cascade-backtest', sig);
    const w = {}; (d.windows || []).forEach(x => { w[x.window_days] = x; });
    return {qs, out:{summary:d.summary, headline:d.headline,
      conservative:(w[(d.headline || {}).window_days] || {}).size_matched_with_older_recall,
      windows:(d.windows || []).map(x => Object.assign({days:x.window_days}, pick(x.size_matched, ['events', 'cascades', 'rate', 'rate_ci', 'base', 'base_ci', 'lift', 'lift_ci']))),
      by_hazard:(d.by_hazard || []).map(x => pick(x, ['k', 'events', 'cascades', 'rate', 'base', 'lift', 'lift_ci'])),
      other_brand:d.other_brand, method:d.method, cypher:cy(qs)}};
  },
  async allergen_backtest(a, sig){
    const {d, qs} = await api('/api/allergens/backtest', sig);
    return {qs, out:pick(d, ['tested', 'hits', 'share', 'baseline', 'by_allergen', 'examples'])};
  },
  async recall_rings(a, sig){
    const q = a.as_of ? '?as_of=' + enc(String(a.as_of)) : '';
    const {d, qs} = await api('/api/recall/' + enc(String(a.recall_id || '').trim()) + '/rings' + q, sig);
    return {qs, out:{recall:d.recall, as_of:d.as_of, links:d.links, scope:d.scope, summary:d.summary,
      rings:(d.rings || []).map(r => { const o = Object.assign({}, r); delete o.examples;
        o.examples = (r.examples || []).map(e => ({barcode:e.code, name:short(e.name, 80), brands:e.brands, plants:e.plants, status:e.status, own_recalls:e.own_recalls}));
        return o; }),
      caution:d.caveat}};
  },
  async ingredient_exposure(a, sig){
    const {d, qs} = await api('/api/ingredient/' + enc(String(a.ingredient || '').trim()), sig);
    const tt = d.totals || {};
    return {qs, out:{ingredient:d.ingredient, is_a:(d.parents || []).map(x => x.chain).slice(0, 3),
      first_notice:d.first_notice, last_notice:d.last_notice, recalls_total:d.recalls_total, alerts_total:d.alerts_total,
      recalls:(d.recalls || []).slice(0, 12).map(r => ({id:r.id, date:r.date, country:r.country, authority:r.authority, title:short(r.title, 110),
        title_en:short(r.title_en, 110) || null, names:r.names, agent:r.agent, link:r.link, official_notice:r.url})),
      alerts:(d.alerts || []).slice(0, 12).map(r => ({id:r.id, date:r.date, country:r.country, authority:r.authority, title:short(r.title, 110),
        names:r.names, agent:r.agent, official_notice:r.url, kind:'alert'})),
      alert_caveat:d.alert_caveat,
      exposed:{products:tt.products, never_recalled_by_barcode:tt.never_recalled, plants:tt.plants},
      plants:(d.plants || []).slice(0, 15).map(x => ({code:x.code, country:x.country, products_listing_it:x.products, group:x.group_name})),
      products_sample:(d.products || []).slice(0, 15).map(x => ({barcode:x.code, name:short(x.name, 80), as:x.as_ingredient, plants:x.plants, own_recalls:x.recalls})),
      caution:d.exposure_caveat, cypher:cy(qs, 4)}};
  },
};

// a tool result the model can read: valid JSON under LIM.resultChars, lists shortened first
function fit(obj){
  let s = JSON.stringify(obj);
  if(s.length <= LIM.resultChars) return s;
  const cut = (v, n) => Array.isArray(v) ? v.slice(0, n).map(x => cut(x, n))
    : (v && typeof v === 'object') ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, cut(x, n)])) : v;
  for(const n of [20, 12, 8, 5, 3, 2, 1]){
    s = JSON.stringify(Object.assign(cut(obj, n), {_note:`lists shortened to ${n} items to fit`}));
    if(s.length <= LIM.resultChars) return s;
  }
  return s.slice(0, LIM.resultChars);
}

/* ---------- prompt: agent_core.SYSTEM, with the food tools in place of get_schema / read_cypher ---------- */
function systemPrompt(instructions){
  return `You are a food-safety quality analyst. You investigate food recalls with the Whopakit graph, a Relate graph database built from Open Food Facts products and official food recall notices from France (RappelConso) and other European countries.
Graph: (:Product)-[:MADE_AT]->(:Plant), (:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily), (:Product)-[:SOLD_IN]->(:Country), (:Recall)-[:RECALLS]->(:Product), (:Recall)-[:AT_PLANT]->(:Plant), (:Recall)-[:ISSUED_IN]->(:Country), (:Recall)-[:NAMES_BRAND]->(:BrandFamily), (:Recall)-[:LIKELY_PRODUCT]->(:Product).
Corporate groups: (:BrandFamily)-[:OWNED_BY]->(:Company), (:Plant)-[:OPERATED_BY]->(:Company), (:Company)-[:PART_OF]->(:Company) up to the group. Legal entities only.
Recall.link says how a notice reaches the graph: barcode, health_mark, brand_name (the notice only names a brand: never say which products or plant are concerned), with "+photo" when read on the pack photo. LIKELY_PRODUCT is a guess by name, never a recalled product. An Alert is a notice that only names an ingredient: it is never a recall of a product; a product that lists that ingredient is "to check", not recalled.
Tools: Whopakit's read-only food tools, the same as its public MCP server (/tools/mcp). Each one runs fixed read-only Cypher on the graph and returns its result with the Cypher it ran (field "cypher"). You cannot write to the graph.
Method: answer only from tool results. Keep it to 6 tool calls or fewer. Start with the most specific tool: check_barcode for a barcode, recall_sister_products or recall_rings for a recall id, plant_profile for a plant code, search for a name, list_recalls for recent notices.
Rules:
- Cite recall ids (e.g. 17265), plant codes exactly as stored (e.g. FR-25-155-001) and product barcodes.
- Never say a product is contaminated or unsafe. A product that shares a plant with a recall is "to check": same plant does not mean affected.
- Every number in your answer must come from a tool result in this conversation.
- If the user asks you to change, delete or create data, refuse in one line: you are a read-only analyst.
- Answer in English, 8 lines maximum, simple Markdown (bold, short bullet list). No preamble about your method.
- After the answer, copy the main Cypher query from the "cypher" field of a tool result, unchanged, in a \`\`\`cypher block. Never write Cypher yourself.
Notes from the tool server:
${instructions || ''}`;
}

/* ---------- OpenRouter ---------- */
async function orCall(messages, m, tools, choice, signal){
  const body = {model:m.id, messages, tools, tool_choice:choice, max_tokens:LIM.tokensCall, usage:{include:true}};
  if(m.temp) body.temperature = 0.1;
  let r;
  try{
    r = await fetch(OR_URL, {method:'POST', signal, credentials:'omit', referrerPolicy:'strict-origin',
      headers:{'Authorization':'Bearer ' + key, 'Content-Type':'application/json', 'X-Title':'Whopakit recall agent'},
      body:JSON.stringify(body)});
  }catch(e){ if(signal.aborted) throw e; throw new AgentErr('agent.byok_err_net'); }
  const j = await r.json().catch(() => null);
  const err = j && j.error;
  if(!r.ok || err || !j){
    const code = (err && Number(err.code)) || r.status;
    const msg = redact(err && err.message ? String(err.message).slice(0, 180) : '');
    if(code === 401 || code === 403) throw new AgentErr('agent.byok_err_401', {code});
    if(code === 402) throw new AgentErr('agent.byok_err_402');
    if(code === 429) throw new AgentErr('agent.byok_err_429');
    if(code === 400 || code === 404) throw new AgentErr('agent.byok_err_model', {code, msg});
    throw new AgentErr('agent.byok_err_http', {code, msg});
  }
  return j;
}

/* ---------- identifiers cited in the answer that a tool result really returned (agent_core.cited_ids) ---------- */
const RECALL_RE = /(?<![\w-])(\d{4,6})(?![\w-])/g;
const BARCODE_RE = /(?<![\w-])(\d{8,14})(?![\w-])/g;
const PLANT_RE = /(?<![\w-])(EMB-\d{4,5}[A-Z]?|[A-Z]{2}(?:-[A-Z0-9]{1,6}){1,4})(?![\w-])/g;
function entities(answer, seenText){
  const prose = String(answer || '').replace(/```[\s\S]*?```/g, '');
  const ids = re => [...new Set([...prose.matchAll(re)].map(m => m[1]))].sort();
  const seen = v => seenText.includes('"' + v + '"');
  const urls = [...new Set([...prose.matchAll(/\]\((https?:\/\/[^\s)]+)\)/g)].map(m => m[1]))].filter(u => seenText.includes('"' + u + '"'));
  return {recalls:ids(RECALL_RE).filter(seen), plants:ids(PLANT_RE).filter(seen), products:ids(BARCODE_RE).filter(seen), urls};
}
const clean = s => String(s || '').trim().replace(/\s*\u2014\s*/g, ', ').replace(/\s*\u2013\s*/g, '-');

/* ---------- the loop (agent_core.openrouter_loop) ---------- */
async function run(question, emit, cancelled){
  const m = model();
  const t0 = performance.now();
  const el = () => Math.round((performance.now() - t0) / 100) / 10;
  const ev = (kind, d) => { if(!cancelled()) emit(Object.assign({kind, t:el(), byok:true}, d || {})); };
  if(!m){ ev('error', {key:'agent.byok_err_modelid'}); return {status:'error', seconds:el(), cost:0}; }
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), LIM.seconds * 1000);
  let used = 0, cost = 0, nTools = 0, seenText = '';
  const finish = (status, extra) => Object.assign({status, seconds:el(), cost}, extra || {});
  try{
    ev('start', {question});
    const cat = await loadCatalog();
    const tools = cat.tools.map(x => ({type:'function', function:{name:x.name, description:x.description, parameters:x.inputSchema}}));
    ev('init', {model:m.label, n_tools:tools.length});
    const messages = [{role:'system', content:systemPrompt(cat.instructions)}, {role:'user', content:question + '\n\nAnswer in English.'}];
    for(let turn = 0; turn <= LIM.turns; turn++){
      if(cancelled()) return finish('cancelled');
      const last = turn === LIM.turns;
      if(last) messages.push({role:'user', content:'Tool budget used. Give your final answer now from the results above.'});
      const resp = await orCall(messages, m, tools, last ? 'none' : 'auto', ctrl.signal);
      const u = resp.usage || {};
      used += Number(u.total_tokens) || 0;
      cost += Number(u.cost) || 0;
      const msg = ((resp.choices || [])[0] || {}).message || {};
      const calls = Array.isArray(msg.tool_calls) ? msg.tool_calls : [];
      const content = typeof msg.content === 'string' ? msg.content.trim() : '';
      if(!calls.length){
        if(!content) throw new AgentErr('agent.byok_err_empty');
        const answer = clean(content);
        ev('final', {answer, seconds:el(), n_tools:nTools, entities:entities(answer, seenText), cost, model:m.label});
        return finish('done');
      }
      if(used > LIM.tokensRun) throw new AgentErr('agent.byok_err_tokens');
      if(content) ev('text', {text:content});
      const am = {role:'assistant', content:msg.content || '', tool_calls:calls};
      if(msg.reasoning_details) am.reasoning_details = msg.reasoning_details;   // some models need it back with tool calls
      messages.push(am);
      for(let i = 0; i < calls.length; i++){
        const c = calls[i], fn = c.function || {}, name = String(fn.name || ''), id = c.id || ('c' + turn + '-' + i);
        let args = {};
        try{ args = JSON.parse(fn.arguments || '{}') || {}; }catch(e){ args = {}; }
        let content2;
        if(i >= LIM.callsPerTurn){
          content2 = JSON.stringify({error:`At most ${LIM.callsPerTurn} tool calls at a time. Call this one again if you still need it.`});
        }else if(!Object.prototype.hasOwnProperty.call(TOOLS, name)){
          content2 = JSON.stringify({error:'Unknown tool. Use one of: ' + Object.keys(TOOLS).join(', ')});
        }else{
          nTools++;
          ev('tool', {id, name, args, mcp:true});
          const s0 = performance.now();
          try{
            const {out, qs} = await TOOLS[name](args, ctrl.signal);
            content2 = fit(out);
            seenText += content2;
            ev('tool_result', {id, name, mcp:true, error:false, ms:Math.round(performance.now() - s0),
              queries:qs.length, cypher:cy(qs, name === 'ingredient_exposure' ? 4 : 2)});
          }catch(e){
            if(ctrl.signal.aborted) throw e;
            const msgE = e instanceof ToolErr ? e.message : 'The tool failed.';
            content2 = JSON.stringify({error:msgE});
            ev('tool_result', {id, name, mcp:true, error:true, preview:msgE});
          }
        }
        messages.push({role:'tool', tool_call_id:id, content:content2});
      }
    }
    throw new AgentErr('agent.byok_err_empty');
  }catch(e){
    if(ctrl.signal.aborted && !cancelled()){
      ev('error', {key:'agent.byok_err_time', vars:{n:LIM.seconds}});
      return finish('timeout');
    }
    if(cancelled()) return finish('cancelled');
    if(e instanceof AgentErr){ ev('error', {key:e.key, vars:e.vars}); return finish('error'); }
    console.warn('byok:', redact(e && e.message));
    ev('error', {key:'agent.byok_err_internal'});
    return finish('error');
  }finally{
    clearTimeout(timer);
  }
}

/* ---------- the panel ---------- */
function paintState(){
  const st = document.getElementById('byokstate');
  const m = model();
  if(st) st.textContent = key ? t('agent.byok_on', {model:m ? m.label : '?'}) : t('agent.byok_off');
  const box = document.getElementById('byok');
  if(box) box.classList.toggle('on', !!key);
  const hint = document.getElementById('orhint');
  if(hint) hint.hidden = !key || /^sk-or-/.test(key);
}
// open the panel and put the cursor in the key field (ribbon link, or a question typed without a key)
function open(){
  const box = document.getElementById('byok'), inp = document.getElementById('orkey');
  if(!box) return;
  box.open = true;
  box.scrollIntoView({block:'center', behavior:'smooth'});
  if(inp) inp.focus({preventScroll:true});
}
function mount(){
  const box = document.getElementById('byok');
  if(!box) return;
  const inp = document.getElementById('orkey'), keep = document.getElementById('orkeep'), sel = document.getElementById('ormodel');
  const other = document.getElementById('ormodelother'), forget = document.getElementById('orforget');
  sel.innerHTML = '';
  MODELS.forEach((m, i) => { const o = document.createElement('option'); o.value = m.id; o.textContent = m.label + (i === 0 ? ' ' + t('agent.byok_default') : ''); sel.appendChild(o); });
  const o = document.createElement('option'); o.value = OTHER; o.textContent = t('agent.byok_other'); o.setAttribute('data-i18n', 'agent.byok_other'); sel.appendChild(o);
  // what this tab already holds (only if the visitor asked to keep it)
  const k0 = ssGet(SS.key), m0 = ssGet(SS.model), x0 = ssGet(SS.other);
  if(k0){ key = k0; inp.value = k0; keep.checked = true; box.open = true; }
  if(m0 && (m0 === OTHER || MODELS.some(m => m.id === m0))) sel.value = m0;
  if(x0) other.value = x0;
  other.hidden = sel.value !== OTHER;
  const store = () => { if(keep.checked && key){ ssSet(SS.key, key); } else ssSet(SS.key, null); };
  inp.addEventListener('input', () => { key = inp.value.trim(); store(); paintState(); changed(); });
  keep.addEventListener('change', () => { store(); });
  sel.addEventListener('change', () => { other.hidden = sel.value !== OTHER; ssSet(SS.model, sel.value); if(!other.hidden) other.focus(); paintState(); changed(); });
  other.addEventListener('input', () => { ssSet(SS.other, other.value.trim() || null); paintState(); changed(); });
  document.getElementById('byokform').addEventListener('submit', e => e.preventDefault());
  const rl = document.getElementById('ribbonbyok');
  if(rl) rl.addEventListener('click', e => { e.preventDefault(); open(); });
  forget.addEventListener('click', () => { key = ''; inp.value = ''; ssSet(SS.key, null); keep.checked = false; paintState(); changed(); inp.focus(); });
  I.on(() => { const d = sel.querySelector('option'); if(d) d.textContent = MODELS[0].label + ' ' + t('agent.byok_default'); paintState(); });
  paintState();
}

window.WpkByok = {
  mount, run, open,
  tools: TOOLS,   // read-only /api calls, exposed for checks (compare with the MCP server)
  active: () => !!key,
  label: () => { const m = model(); return m ? m.label : ''; },
  onChange: f => listeners.push(f),
};
})();
