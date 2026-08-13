const $ = id => document.getElementById(id);
const pretty = value => JSON.stringify(value, null, 2);
const escapeHtml = value => String(value ?? '')
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#039;');

function normalizeBriefText(value) {
  const lines = String(value ?? '')
    .replaceAll('\\r\\n', '\n')
    .replaceAll('\\n', '\n')
    .replaceAll('\\t', '  ')
    .replace(/\r\n?/g, '\n')
    .split('\n');
  while (lines.length && (!lines.at(-1).trim() || /^(?:[*_`#~\-]\s*){1,12}$/.test(lines.at(-1).trim()))) lines.pop();
  return lines.join('\n').trim();
}

function renderInlineMarkdown(value) {
  let html = escapeHtml(value);
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  return html;
}

function renderMarkdown(value) {
  const lines = normalizeBriefText(value).split('\n');
  const output = [];
  const knownHeadings = new Map([
    ['EXECUTIVE BRIEF', 2],
    ['Цель', 3],
    ['Подтверждённый контекст', 3],
    ['Предлагаемый пилот', 3],
    ['Измеримые KPI', 3],
    ['Риски и ограничения', 3],
    ['Следующие шаги', 3],
    ['Пилот', 3],
    ['KPI', 3],
    ['Стоимость', 3],
    ['Ограничения', 3]
  ]);
  let listType = '';
  let paragraph = [];

  const flushParagraph = () => {
    if (!paragraph.length) return;
    output.push(`<p>${paragraph.map(renderInlineMarkdown).join('<br>')}</p>`);
    paragraph = [];
  };
  const closeList = () => {
    if (!listType) return;
    output.push(`</${listType}>`);
    listType = '';
  };
  const openList = type => {
    if (listType === type) return;
    closeList();
    flushParagraph();
    listType = type;
    output.push(`<${type}>`);
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();
    if (!trimmed) {
      flushParagraph();
      continue;
    }

    const plainHeadingLevel = knownHeadings.get(trimmed.replace(/[:：]$/, '').trim());
    if (plainHeadingLevel) {
      flushParagraph();
      closeList();
      output.push(`<h${plainHeadingLevel}>${renderInlineMarkdown(trimmed.replace(/[:：]$/, '').trim())}</h${plainHeadingLevel}>`);
      continue;
    }

    const heading = trimmed.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      closeList();
      const level = Math.min(heading[1].length + 1, 5);
      output.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }

    const standaloneBoldHeading = trimmed.match(/^\*\*([^*]+)\*\*$/);
    if (standaloneBoldHeading) {
      flushParagraph();
      closeList();
      output.push(`<h3>${renderInlineMarkdown(standaloneBoldHeading[1])}</h3>`);
      continue;
    }

    const ordered = trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (ordered) {
      openList('ol');
      output.push(`<li>${renderInlineMarkdown(ordered[1])}</li>`);
      continue;
    }

    const bullet = trimmed.match(/^[-•]\s+(.+)$/);
    if (bullet) {
      openList('ul');
      output.push(`<li>${renderInlineMarkdown(bullet[1])}</li>`);
      continue;
    }

    closeList();
    paragraph.push(trimmed);
  }

  flushParagraph();
  closeList();
  return output.join('');
}
let currentRun = '';
let allRuns = [];
let controlToken = '';
let currentJob = '';
let jobPollTimer = null;
let startupAiInspection = null;
let lastProviderDiscovery = null;
let inlineVllmJob = null;
let inlineLmStudioJob = null;
const LAST_CLIENT_RUN_KEY = 'enterprise-sales-ai-last-client-run';
const REFERENCE_RUNS_KEY = 'enterprise-sales-ai-reference-runs';
let lastClientRunId = localStorage.getItem(LAST_CLIENT_RUN_KEY) || '';
let referenceRunIds = (() => { try { return new Set(JSON.parse(localStorage.getItem(REFERENCE_RUNS_KEY) || '[]')); } catch { return new Set(); } })();

async function api(path, options = {}) {
  const response = await fetch(path, {headers: {'Content-Type': 'application/json'}, ...options});
  const text = await response.text();
  let data;
  try { data = JSON.parse(text); } catch { data = text; }
  if (!response.ok) throw new Error(data.detail || data.error || response.statusText);
  return data;
}

async function controlApi(path, options = {}) {
  if (!controlToken) {
    const session = await api('/api/control/session');
    controlToken = session.control_token;
  }
  const headers = {'Content-Type': 'application/json', 'X-Control-Token': controlToken, ...(options.headers || {})};
  return api(path, {...options, headers});
}

const titles = {
  client: 'Client Workspace', maturity: 'Platform Maturity', command: 'Command Center', trace: 'Live Execution Trace', agents: 'Agent Studio', integrations: 'Integrations',
  prompts: 'Prompt & Policy Registry', eval: 'Evaluation & Reliability', observability: 'Observability',
  architecture: 'Architecture', automation: 'One-click Setup & Validation'
};

function setEngineerConsole(open) {
  const panel = $('engineerNav');
  const toggle = $('engineerToggle');
  const chevron = $('engineerChevron');
  if (!panel || !toggle) return;
  panel.hidden = !open;
  toggle.setAttribute('aria-expanded', String(open));
  toggle.classList.toggle('open', open);
  if (chevron) chevron.textContent = open ? '▾' : '▸';
}

if ($('engineerToggle')) $('engineerToggle').onclick = () => {
  setEngineerConsole($('engineerNav').hidden);
};

document.querySelectorAll('nav button[data-tab]').forEach(button => button.onclick = async () => {
  document.querySelectorAll('nav button[data-tab],.tab').forEach(node => node.classList.remove('active'));
  button.classList.add('active');
  $('tab-' + button.dataset.tab).classList.add('active');
  $('title').textContent = titles[button.dataset.tab];
  if (button.dataset.tab === 'client') {
    setEngineerConsole(false);
    await refreshClientWorkspace();
  }
  if (button.dataset.tab === 'maturity') {
    setEngineerConsole(false);
    await loadMaturityReference();
  }
  if (button.dataset.tab === 'trace') await loadRuns();
  if (button.dataset.tab === 'observability') await loadMetrics();
  if (button.dataset.tab === 'automation') await refreshControl();
});

setEngineerConsole(false);

let maturityReferenceCache = '';
const MATURITY_REFERENCE_LENGTH = 8369;
const MATURITY_REFERENCE_SHA256 = 'd5fcda70e44a5f02ae977a8b3d0c870516ac0afa8239215692e339919c0964f0';

async function sha256Text(value) {
  const bytes = new TextEncoder().encode(value);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(digest)].map(part => part.toString(16).padStart(2, '0')).join('');
}

function recruiterExcerpt(reference) {
  const marker = 'Поэтому честная формулировка для рекрутера:';
  const start = reference.indexOf(marker);
  if (start < 0) return '';
  const quoteStart = reference.indexOf('> ', start);
  const quoteEnd = reference.indexOf('\n\nГлавный senior-принцип', quoteStart);
  if (quoteStart < 0) return '';
  return reference.slice(quoteStart, quoteEnd < 0 ? undefined : quoteEnd).replace(/^>\s?/gm, '').trim();
}

async function loadMaturityReference() {
  if (maturityReferenceCache) return maturityReferenceCache;
  const response = await fetch('platform-maturity-reference.txt', {cache: 'no-store'});
  if (!response.ok) throw new Error(`maturity_reference_http_${response.status}`);
  const reference = (await response.text()).replace(/\r\n?/g, '\n');
  const hash = await sha256Text(reference);
  const exact = reference.length === MATURITY_REFERENCE_LENGTH && hash === MATURITY_REFERENCE_SHA256;
  maturityReferenceCache = reference;
  $('maturityReferenceRendered').innerHTML = renderMarkdown(reference);
  $('maturityReferenceText').textContent = reference;
  $('maturityReferenceHash').textContent = exact ? `verified · ${reference.length} · ${hash.slice(0,12)}` : `mismatch · ${reference.length} · ${hash.slice(0,12)}`;
  $('maturityReferenceHash').className = `status-badge ${exact ? 'ready' : 'failed'}`;
  $('maturityCopyStatus').textContent = exact
    ? 'Эталон совпал: 8 369 символов, нормализованный SHA-256 подтверждён.'
    : 'ВНИМАНИЕ: эталонный текст не совпал с зафиксированной длиной или SHA-256.';
  return reference;
}

async function copyMaturityText(kind) {
  try {
    const reference = await loadMaturityReference();
    const value = kind === 'recruiter' ? recruiterExcerpt(reference) : reference;
    if (!value) throw new Error('maturity_copy_source_not_found');
    await navigator.clipboard.writeText(value);
    $('maturityCopyStatus').textContent = kind === 'recruiter' ? 'Ответ рекрутеру скопирован.' : 'Полный эталон скопирован слово в слово.';
  } catch (error) {
    $('maturityCopyStatus').textContent = `Не удалось скопировать: ${error.message}`;
  }
}

if ($('copyRecruiterAnswer')) $('copyRecruiterAnswer').onclick = () => copyMaturityText('recruiter');
if ($('copyMaturityReference')) $('copyMaturityReference').onclick = () => copyMaturityText('full');

async function loadStatus() {
  const status = await api('/api/status');
  $('health').textContent = 'API online';
  $('version').textContent = 'v' + status.version;
  const langOption = $('runtime').querySelector('option[value="langgraph"]');
  langOption.disabled = !status.runtime.langgraph.available;
  langOption.textContent = status.runtime.langgraph.available ? 'LangGraph StateGraph' : 'LangGraph (установите во вкладке 09)';
  $('statusBox').textContent = `Runs: ${status.runs} · Store: ${status.run_store.backend} · Local data: ${status.local_storage}\nLLM: ${status.llm.provider}/${status.llm.model || 'n/a'} · LangGraph: ${status.runtime.langgraph.available ? 'ready' : 'optional'} · Event bus: ${status.event_bus.backend}`;
  const accounts = await api('/api/accounts');
  const accountOptions = accounts.map(account => `<option value="${account.account_id}">${account.name} · ${account.industry} · синтетический demo</option>`).join('');
  $('account').innerHTML = accountOptions;
  if ($('clientAccount')) $('clientAccount').innerHTML = accountOptions;
  updateClientReadiness(status);
  const integrations = await api('/api/integrations');
  $('integrationTable').innerHTML = '<table><tr><th>Integration</th><th>Protocol</th><th>Status</th><th>Mode</th></tr>' + integrations.map(item => `<tr><td>${item.name}</td><td>${item.protocol}</td><td class="${item.ready ? 'ready' : 'optional'}">${item.ready ? 'ready' : 'optional'}</td><td>${item.mode}</td></tr>`).join('') + '</table>';
  const [prompts, policies] = await Promise.all([api('/api/prompts'), api('/api/policies')]);
  $('prompts').textContent = pretty(prompts);
  $('policies').textContent = pretty(policies);
}

$('run').onclick = async () => {
  try {
    const payload = {account_id: $('account').value, goal: $('goal').value, strategy: $('strategy').value, runtime: $('runtime').value, idempotency_key: $('idempotency').value, max_discount_pct: Number($('discount').value)};
    const response = await api('/api/runs', {method: 'POST', body: JSON.stringify(payload)});
    currentRun = response.run_id;
    $('runResponse').textContent = pretty(response);
    document.querySelector('[data-tab="trace"]').click();
    await watchRun(currentRun);
  } catch (error) { $('runResponse').textContent = error.message; }
};

function runGeneration(run) { return (run && run.final && run.final.generation) || {}; }
function runContract(run) {
  const generation = runGeneration(run);
  return generation.semantic_contract || (run && run.final && run.final.semantic_contract) || generation.format_contract || {};
}
function runModelLabel(run) { return runGeneration(run).model || (run.metrics && (run.metrics.llm_models || [])[0]) || 'unknown'; }
function runProviderLabel(run) {
  const generation = runGeneration(run);
  if (generation.gateway_upstream) return String(generation.gateway_upstream);
  const model = String(runModelLabel(run)); const lower = model.toLowerCase();
  if (lower.includes('smollm') || lower.includes('huggingfacetb/')) return 'Local vLLM CPU';
  if (model.includes(':')) return 'Ollama';
  if (lower.includes('nomic-embed') || lower.includes('qwen2.5-')) return 'LM Studio';
  if (model === 'sales-local') return 'AI Gateway';
  return generation.provider || 'unknown';
}
function runFallback(run) {
  const generation = runGeneration(run);
  return typeof generation.fallback_used === 'boolean' ? generation.fallback_used : Boolean(run.metrics && run.metrics.fallback_used);
}
function runContractState(run) {
  const valid = runContract(run).valid;
  return valid === true ? 'valid' : valid === false ? 'invalid' : 'unknown';
}
function isStrictSuccessfulRun(run) {
  const generation = runGeneration(run);
  return Boolean(run && run.status === 'completed' && !run.error && generation.fallback_used === false && generation.finish_reason === 'stop' && runContract(run).valid === true);
}
function formatRunDate(value) {
  if (!value) return 'дата неизвестна'; const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString('ru-RU',{year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).replace(',','');
}
function formatJobDuration(job) {
  const start = new Date(job.started_at || job.created_at || 0);
  if (Number.isNaN(start.getTime())) return '';
  const end = job.finished_at ? new Date(job.finished_at) : new Date();
  if (Number.isNaN(end.getTime())) return '';
  const seconds = Math.max(0, Math.round((end.getTime() - start.getTime()) / 1000));
  if (seconds < 60) return `${seconds} сек`;
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return `${minutes} мин ${rest} сек`;
}

function jobOptionLabel(job) {
  const when = formatRunDate(job.started_at || job.created_at);
  const duration = formatJobDuration(job);
  return `${when} · ${job.operation} · ${job.status} · ${job.progress || 0}%${duration ? ` · ${duration}` : ''} · ${job.job_id}`;
}

function jobTimeLabel(job) {
  const created = formatRunDate(job.created_at);
  const started = job.started_at ? formatRunDate(job.started_at) : 'ещё не запущено';
  const finished = job.finished_at ? formatRunDate(job.finished_at) : 'выполняется';
  const duration = formatJobDuration(job) || '—';
  return `Создано: ${created} · Запущено: ${started} · Завершено: ${finished} · Длительность: ${duration}`;
}

function runGoalExcerpt(run, limit=110) {
  const value=String((run.request&&run.request.goal)||'').replace(/\s+/g,' ').trim();
  return value.length>limit ? `${value.slice(0,limit-1).trimEnd()}…` : value || 'Без текста запроса';
}
function persistReferenceRuns(){ localStorage.setItem(REFERENCE_RUNS_KEY,JSON.stringify([...referenceRunIds])); }
function refillTraceFilter(id,values){ const select=$(id),previous=select.value; select.innerHTML='<option value="">Все</option>'+[...new Set(values.filter(v=>v&&v!=='unknown'))].sort((a,b)=>a.localeCompare(b,'ru')).map(v=>`<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join(''); if([...select.options].some(o=>o.value===previous))select.value=previous; }
function refreshRunFilterOptions(){ refillTraceFilter('traceProviderFilter',allRuns.map(runProviderLabel)); refillTraceFilter('traceModelFilter',allRuns.map(runModelLabel)); }
function filteredRuns(){
  const provider=$('traceProviderFilter').value,model=$('traceModelFilter').value,fallback=$('traceFallbackFilter').value,contract=$('traceContractFilter').value,refs=$('traceReferenceOnly').checked;
  return allRuns.filter(run=>(!provider||runProviderLabel(run)===provider)&&(!model||runModelLabel(run)===model)&&(!fallback||(runFallback(run)?'yes':'no')===fallback)&&(!contract||runContractState(run)===contract)&&(!refs||referenceRunIds.has(run.run_id)));
}
function renderRunHistory(){
  const rows=filteredRuns(); $('traceHistoryCount').textContent=`${rows.length} из ${allRuns.length}`;
  $('runSelect').innerHTML=allRuns.map(run=>`<option value="${escapeHtml(run.run_id)}">${escapeHtml(run.run_id)}</option>`).join(''); $('runSelect').value=currentRun||'';
  const message=$('runHistoryMessage');
  if(!rows.length){$('runHistoryList').innerHTML='';message.hidden=false;message.textContent='По выбранным фильтрам запусков нет.';return;} message.hidden=true;
  $('runHistoryList').innerHTML=rows.map(run=>{
    const generation=runGeneration(run),contract=runContractState(run),fallback=runFallback(run),strict=isStrictSuccessfulRun(run),selected=run.run_id===currentRun,starred=referenceRunIds.has(run.run_id),statusClass=run.status==='completed'?'completed':run.status==='invalid_output'?'invalid_output':run.status==='failed'?'failed':'running';
    const starTitle=strict?(starred?'Убрать отметку эталона':'Отметить как эталонный запуск'):'Эталон требует completed, error=null, fallback=no, finish=stop, contract=valid';
    return `<article class="run-history-item ${statusClass} ${selected?'selected':''} ${starred?'reference':''}" role="option" aria-selected="${selected}">
      <button class="run-history-main" type="button" data-run-open="${escapeHtml(run.run_id)}">
        <span class="run-history-primary"><b>${escapeHtml(formatRunDate(run.created_at||run.updated_at))}</b><i>·</i><strong>${escapeHtml(runProviderLabel(run))}</strong><i>·</i><span>${escapeHtml(runModelLabel(run))}</span></span>
        <span class="run-history-badges"><span class="run-badge status ${statusClass}">${run.status==='completed'?'✓':run.status==='invalid_output'?'!':run.status==='failed'?'✕':'●'} ${escapeHtml(run.status)}</span><span class="run-badge ${fallback?'bad':'good'}">fallback: ${fallback?'yes':'no'}</span><span class="run-badge ${contract==='valid'?'good':contract==='invalid'?'bad':'neutral'}">contract: ${escapeHtml(contract)}</span><span class="run-badge ${generation.finish_reason==='stop'?'good':'neutral'}">finish: ${escapeHtml(generation.finish_reason||'n/a')}</span></span>
        <span class="run-history-goal">«${escapeHtml(runGoalExcerpt(run))}»</span><code>${escapeHtml(run.run_id)}</code>
      </button><button class="run-reference-button ${starred?'active':''}" type="button" data-run-reference="${escapeHtml(run.run_id)}" title="${escapeHtml(starTitle)}" ${strict?'':'disabled'}>${starred?'★':'☆'}</button></article>`;
  }).join('');
  document.querySelectorAll('[data-run-open]').forEach(button=>button.onclick=()=>selectRunById(button.dataset.runOpen));
  document.querySelectorAll('[data-run-reference]').forEach(button=>button.onclick=event=>{event.stopPropagation();const id=button.dataset.runReference;if(referenceRunIds.has(id))referenceRunIds.delete(id);else referenceRunIds.add(id);persistReferenceRuns();renderRunHistory();});
}
async function selectRunById(runId,{openTrace=false}={}){
  if(!runId)return;currentRun=runId;
  if(openTrace&&!$('tab-trace').classList.contains('active')){document.querySelector('[data-tab="trace"]').click();return;}
  renderRunHistory();
  try{renderRun(await api('/api/runs/'+encodeURIComponent(runId)));}catch(error){$('runHistoryMessage').hidden=false;$('runHistoryMessage').textContent=`Не удалось открыть ${runId}: ${error.message}`;}
}
async function loadRuns(){
  const runs=await api('/api/runs?limit=100');allRuns=[...runs].sort((a,b)=>new Date(b.created_at||b.updated_at||0)-new Date(a.created_at||a.updated_at||0));refreshRunFilterOptions();
  if(!currentRun||!allRuns.some(run=>run.run_id===currentRun))currentRun=allRuns[0]?allRuns[0].run_id:'';renderRunHistory();
  if(currentRun)await selectRunById(currentRun);else{$('runState').innerHTML='';$('timeline').innerHTML='';$('finalOutput').textContent='Запусков пока нет.';}
}
$('runSelect').onchange=async()=>selectRunById($('runSelect').value);
['traceProviderFilter','traceModelFilter','traceFallbackFilter','traceContractFilter','traceReferenceOnly'].forEach(id=>$(id).addEventListener('change',renderRunHistory));
$('traceRefresh').onclick=loadRuns;
$('traceLastClient').onclick=async()=>{lastClientRunId=localStorage.getItem(LAST_CLIENT_RUN_KEY)||lastClientRunId;if(!lastClientRunId){$('runHistoryMessage').hidden=false;$('runHistoryMessage').textContent='В этой браузерной сессии ещё не было запросов из Client Workspace.';return;}await selectRunById(lastClientRunId);};
$('traceLastSuccessful').onclick=async()=>{const run=allRuns.find(isStrictSuccessfulRun);if(!run){$('runHistoryMessage').hidden=false;$('runHistoryMessage').textContent='Строго успешный запуск пока не найден: нужны completed, error=null, fallback=no, finish=stop и contract=valid.';return;}await selectRunById(run.run_id);};
async function watchRun(id) {
  for (let attempt = 0; attempt < 900; attempt++) {
    const run = await api('/api/runs/' + id); renderRun(run);
    if (['completed', 'failed', 'invalid_output'].includes(run.status)) break;
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  await loadRuns();
}
function renderRun(run) {
  const route = (run.metrics && run.metrics.workflow_mode) || (run.request && run.request.strategy) || 'workflow';
  $('runState').innerHTML = `<span class="pill">${escapeHtml(run.status)}</span><span class="pill">${escapeHtml(run.run_id)}</span><span class="pill">${escapeHtml(route)}</span>`;
  $('timeline').innerHTML = (run.events || []).map(event => `<div class="event"><small>${escapeHtml(event.event_type)}</small><b>${escapeHtml(event.source)}</b><span>${escapeHtml(event.payload.summary || pretty(event.payload))}</span></div>`).join('');
  $('finalOutput').textContent = pretty({final: run.final, metrics: run.metrics, error: run.error});
  renderConversation(run);
}

function renderConversation(run) {
  const brief = run.final && typeof run.final.brief === 'string' ? normalizeBriefText(run.final.brief) : '';
  const view = $('conversationView');
  if (!brief) { view.hidden = true; return; }
  const generation = run.final.generation || {};
  const contract = generation.semantic_contract || (run.final && run.final.semantic_contract) || generation.format_contract || {};
  const provider = generation.provider || 'unknown';
  const model = generation.model || 'unknown';
  const goal = run.request && run.request.goal ? run.request.goal : 'Сформировать итоговый результат';
  const account = run.request && run.request.account_id ? `Аккаунт: ${run.request.account_id}` : '';
  const metrics = run.metrics || {};
  view.hidden = false;
  $('chatSessionTitle').textContent = model === 'unknown' ? 'Enterprise Sales AI' : model;
  $('chatRuntimeStatus').textContent = `${provider} · ${metrics.workflow_mode || (run.request && run.request.strategy) || 'workflow'} · ${run.status}`;
  $('questionText').innerHTML = `<p>${renderInlineMarkdown(goal)}</p>${account ? `<p class="chat-context">${escapeHtml(account)}</p>` : ''}`;
  $('briefRendered').innerHTML = renderMarkdown(brief);
  const duration = Number(metrics.duration_ms || 0);
  const durationText = duration >= 1000 ? `${(duration / 1000).toFixed(1)} сек` : `${duration.toFixed(0)} мс`;
  $('agentRunSummary').innerHTML = [
    `<span>✦ ${escapeHtml(metrics.agent_count ?? 0)} агентов</span>`,
    `<span>${escapeHtml(metrics.tool_calls ?? 0)} tool calls</span>`,
    `<span>${escapeHtml(metrics.evidence_count ?? 0)} evidence</span>`,
    `<span>${escapeHtml(durationText)}</span>`
  ].join('<i>•</i>');
  const contractValid = contract.valid === true;
  const usage = generation.usage || {};
  const budget = generation.token_budget || {};
  const budgetLabel = budget.context_window ? `${budget.estimated_prompt_tokens || '?'} + ${budget.applied_max_tokens || '?'} / ${budget.context_window} tokens` : '';
  $('generationMeta').innerHTML = [
    `<span class="meta-chip">${escapeHtml(provider)}</span>`,
    `<span class="meta-chip">${escapeHtml(model)}</span>`,
    usage.total_tokens ? `<span class="meta-chip">${escapeHtml(usage.total_tokens)} tokens</span>` : '',
    budgetLabel ? `<span class="meta-chip ${budget.fits === false ? 'warn' : 'ok'}">budget: ${escapeHtml(budgetLabel)}</span>` : '',
    `<span class="meta-chip ${generation.finish_reason === 'stop' ? 'ok' : 'warn'}">finish: ${escapeHtml(generation.finish_reason || 'n/a')}</span>`,
    `<span class="meta-chip ${generation.fallback_used ? 'warn' : 'ok'}">fallback: ${generation.fallback_used ? 'yes' : 'no'}</span>`,
    `<span class="meta-chip ${contractValid ? 'ok' : 'warn'}">contract: ${contractValid ? 'valid' : 'invalid'}</span>`
  ].filter(Boolean).join('');
  const warnings = [];
  if (generation.finish_reason && generation.finish_reason !== 'stop') warnings.push(`Ответ завершён с finish_reason=${generation.finish_reason}; валидным считается только finish_reason=stop.`);
  if (contract.valid === false) {
    const missing = Array.isArray(contract.missing_sections) && contract.missing_sections.length ? ` Не хватает разделов: ${contract.missing_sections.join(', ')}.` : '';
    const empty = Array.isArray(contract.empty_sections) && contract.empty_sections.length ? ` Пустые разделы: ${contract.empty_sections.join(', ')}.` : '';
    const reasons = Array.isArray(contract.reasons) && contract.reasons.length ? ` Причины: ${contract.reasons.join(', ')}.` : '';
    warnings.push(`Контракт ответа не пройден.${missing}${empty}${reasons}`);
  }
  if (generation.semantic_default_injection_used) warnings.push(`В видимый ответ были добавлены семантические разделы вне raw model output: ${(generation.injected_sections || []).join(', ') || 'неизвестно'}. Ответ помечен invalid_output.`);
  if (generation.content_repair_used) warnings.push('Выполнена прозрачная повторная ревизия тем же провайдером; обе попытки сохранены в JSON и логах.');
  if (budget.adjusted) warnings.push(`Лимит ответа автоматически уменьшен: запрошено ${budget.requested_max_tokens}, применено ${budget.applied_max_tokens}, контекст ${budget.context_window}.`);
  if (budget.fits === false) warnings.push(`Запрос не помещался в контекст первого AI; Gateway должен переключиться на следующий доступный upstream.`);
  if (generation.fallback_used) warnings.push(`Использован fallback${generation.fallback_reason ? `: ${generation.fallback_reason}` : '.'}`);
  const warningBox = $('resultWarnings');
  warningBox.hidden = warnings.length === 0;
  warningBox.innerHTML = warnings.map(item => `<div>${escapeHtml(item)}</div>`).join('');
  $('copyBrief').dataset.brief = brief;
}

$('copyBrief').onclick = async () => {
  const brief = $('copyBrief').dataset.brief || '';
  if (!brief) return;
  try {
    await navigator.clipboard.writeText(brief);
    const previous = $('copyBrief').textContent;
    $('copyBrief').textContent = 'Скопировано';
    setTimeout(() => { $('copyBrief').textContent = previous; }, 1200);
  } catch {
    $('copyBrief').textContent = 'Не удалось скопировать';
  }
};

const agents = [['Account Research','CRM + hybrid RAG + evidence'],['Opportunity Scoring','probability, weighted pipeline, explainability'],['Next Best Action','actions, owners, milestones'],['Proposal Composer','pricing tool, measurable pilot'],['Risk Guard','injection, policy, tool allowlist'],['Sales Manager','fan-in, verification, human approval']];
$('agentCards').innerHTML = agents.map((agent, index) => `<article class="agentcard"><b>AGENT ${String(index + 1).padStart(2, '0')}</b><h2>${agent[0]}</h2><p>${agent[1]}</p></article>`).join('');

$('benchmark').onclick = async () => {
  try {
    $('benchmark').disabled = true; $('benchmarkOutput').textContent = 'Выполняется A/B benchmark…';
    $('benchmarkOutput').textContent = pretty(await api('/api/benchmark', {method: 'POST', body: '{}'}));
  } catch (error) { $('benchmarkOutput').textContent = error.message; }
  finally { $('benchmark').disabled = false; }
};
async function loadMetrics() { $('metrics').textContent = pretty(await api('/api/metrics')); }
$('metricsRefresh').onclick = loadMetrics;
$('refresh').onclick = async () => { await loadStatus(); if ($('tab-automation').classList.contains('active')) await refreshControl(); };
$('tests').onclick = async () => { const health = await api('/api/health'); alert(`Smoke OK: ${health.project} v${health.version}`); };
$('openAutomation').onclick = () => document.querySelector('[data-tab="automation"]').click();

function setBadge(id, state, text) {
  const badge = $(id); badge.className = `status-badge ${state}`; badge.textContent = text;
}

async function refreshControl() {
  try {
    const summary = await api('/api/control/summary');
    renderControlSummary(summary);
    await loadJobs();
  } catch (error) {
    $('stage1Summary').textContent = `Control API error: ${error.message}`;
  }
}

function renderControlSummary(summary) {
  setBadge('stage1Badge', summary.local.api_ready ? 'ready' : 'failed', summary.local.api_ready ? 'ready' : 'offline');
  $('stage1Summary').textContent = pretty({api: summary.local, current_integrations_ready: summary.integrations.filter(item => item.ready).map(item => item.name)});

  const langReady = Boolean(summary.langgraph.available);
  setBadge('stage2Badge', langReady ? 'ready' : 'optional', langReady ? 'ready' : 'not installed');
  $('langgraphSummary').textContent = pretty(summary.langgraph);

  const services = summary.enterprise.services || [];
  const enterpriseApp = services.find(item => item.name === 'enterprise_app');
  setBadge('stage3Badge', enterpriseApp && enterpriseApp.ready ? 'ready' : (summary.enterprise.docker_cli ? 'optional' : 'failed'), enterpriseApp && enterpriseApp.ready ? 'running' : (summary.enterprise.docker_cli ? 'stopped' : 'Docker missing'));
  $('enterpriseServices').innerHTML = services.map(service => `<div class="service-chip ${service.ready ? 'up' : 'down'}"><b>${service.name}</b><span>${service.host}:${service.port}</span><small>${service.ready ? 'ready' : 'stopped'}</small></div>`).join('');
  $('enterpriseLinks').innerHTML = Object.entries(summary.enterprise.links || {}).map(([name, url]) => `<a href="${url}" target="_blank" rel="noopener">${name} ↗</a>`).join('');

  const realLLM = summary.llm.provider === 'openai_compatible' && summary.llm.ready;
  setBadge('stage4Badge', realLLM ? 'ready' : 'optional', realLLM ? 'active' : 'deterministic');
  if (realLLM) {
    $('llmBaseUrl').value = summary.llm.base_url || $('llmBaseUrl').value;
    $('llmModel').value = summary.llm.model || $('llmModel').value;
    $('llmTimeout').value = summary.llm.timeout_seconds || $('llmTimeout').value || 300;
  }
  $('llmSummary').textContent = pretty(summary.llm);
  const localVllm = summary.local_vllm_cpu || {};
  setBadge('vllmCpuBadge', localVllm.ready ? 'ready' : (localVllm.wsl_cli ? 'optional' : 'failed'), localVllm.ready ? 'running' : (localVllm.wsl_cli ? 'stopped' : 'WSL missing'));
  if (localVllm.port) $('vllmCpuPort').value = localVllm.port;
  if (localVllm.model) { $('vllmCpuModel').value = localVllm.model; $('vllmCpuGatewayModel').value = localVllm.model; }
  if (localVllm.selected_distribution) $('vllmCpuDistro').value = localVllm.selected_distribution;
  $('vllmCpuSummary').textContent = pretty(localVllm);

  const gateway = summary.local_gateway || {};
  setBadge('gatewayBadge', gateway.running ? 'ready' : 'optional', gateway.running ? 'running' : 'stopped');
  if (gateway.port) $('gatewayPort').value = gateway.port;
  $('gatewaySummary').textContent = pretty(gateway);
}

async function startJob(operation, params = {}) {
  try {
    const job = await controlApi('/api/control/jobs', {method: 'POST', body: JSON.stringify({operation, params})});
    currentJob = job.job_id;
    if (operation === 'vllm_cpu_setup') {
      inlineVllmJob = job;
      if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
    }
    if (operation === 'lmstudio_server_start') {
      inlineLmStudioJob = job;
      if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
    }
    renderJob(job);
    await loadJobs();
    beginJobPolling();
    return job;
  } catch (error) {
    if ($('jobResult')) $('jobResult').textContent = `Не удалось запустить: ${error.message}`;
    if (operation === 'vllm_cpu_setup') {
      inlineVllmJob = {operation, status:'failed', progress:0, message:error.message, error:error.message};
      if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
    }
    if (operation === 'lmstudio_server_start') {
      inlineLmStudioJob = {operation, status:'failed', progress:100, message:error.message, error:error.message};
      if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
    }
    return null;
  }
}

async function loadJobs() {
  const jobs = await controlApi('/api/control/jobs?limit=30');
  const activeVllm = jobs.find(job => job.operation === 'vllm_cpu_setup' && ['queued','running','cancelling'].includes(job.status));
  if (activeVllm) inlineVllmJob = activeVllm;
  const activeLmStudio = jobs.find(job => job.operation === 'lmstudio_server_start' && ['queued','running','cancelling'].includes(job.status));
  if (activeLmStudio) inlineLmStudioJob = activeLmStudio;
  $('jobSelect').innerHTML = jobs.length ? jobs.map(job => `<option value="${job.job_id}">${escapeHtml(jobOptionLabel(job))}</option>`).join('') : '<option value="">Заданий пока нет</option>';
  if (currentJob && jobs.some(job => job.job_id === currentJob)) $('jobSelect').value = currentJob;
  if (!currentJob && jobs.length) currentJob = jobs[0].job_id;
  if (currentJob) {
    $('jobSelect').value = currentJob;
    const selected = jobs.find(job => job.job_id === currentJob);
    if (selected) renderJob(selected);
  }
}

$('jobSelect').onchange = async () => {
  currentJob = $('jobSelect').value;
  if (currentJob) renderJob(await controlApi('/api/control/jobs/' + currentJob));
};

function renderJob(job) {
  const state = job.status === 'completed' ? 'ready' : ['failed','cancelled'].includes(job.status) ? 'failed' : ['running','cancelling'].includes(job.status) ? 'running' : job.status === 'paused' ? 'optional' : 'optional';
  setBadge('jobStatus', state, job.status);
  $('jobMessage').textContent = `${job.operation}: ${job.message || ''}`;
  $('jobProgressText').textContent = `${job.progress || 0}%`;
  $('jobProgress').style.width = `${job.progress || 0}%`;
  $('jobTimeMeta').textContent = jobTimeLabel(job);
  const option = Array.from($('jobSelect').options).find(item => item.value === job.job_id);
  if (option) option.textContent = jobOptionLabel(job);
  $('jobLog').textContent = (job.log_tail || []).join('\n') || 'Операция ожидает запуска…';
  $('jobLog').scrollTop = $('jobLog').scrollHeight;
  $('jobResult').textContent = job.error ? pretty({error: job.error}) : job.result ? pretty(job.result) : 'Результат появится после завершения.';
  if (job.operation === 'full_bootstrap') renderClientBootstrap(job);
  if (job.operation === 'vllm_cpu_setup') {
    inlineVllmJob = job;
    if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
  }
  if (job.operation === 'lmstudio_server_start') {
    inlineLmStudioJob = job;
    if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
  }
}

function beginJobPolling() {
  if (jobPollTimer) clearInterval(jobPollTimer);
  jobPollTimer = setInterval(async () => {
    if (!currentJob) return;
    try {
      const job = await controlApi('/api/control/jobs/' + currentJob);
      renderJob(job);
      if (['completed', 'failed', 'cancelled', 'paused'].includes(job.status)) {
        clearInterval(jobPollTimer); jobPollTimer = null;
        await loadStatus(); await refreshControl();
        if (job.operation === 'vllm_cpu_setup' || job.operation === 'vllm_cpu_stop' || job.operation === 'vllm_cpu_check' || job.operation === 'lmstudio_server_start') {
          if (job.operation === 'vllm_cpu_setup') inlineVllmJob = null;
          if (job.operation === 'lmstudio_server_start') inlineLmStudioJob = null;
          try { await autoAttachExistingAI(); } catch (_error) {
            if (job.operation === 'vllm_cpu_setup') inlineVllmJob = job;
            if (job.operation === 'lmstudio_server_start') inlineLmStudioJob = job;
            if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
          }
        }
      }
    } catch (error) { console.error(error); }
  }, 900);
}


const DEFAULT_BOOTSTRAP_STEPS = [
  ['preflight','Проверка Windows, Python, диска и локального API'],
  ['python','Enterprise Python-пакеты и настоящий LangGraph'],
  ['wsl','WSL2 и Ubuntu 24.04'],
  ['vllm','Подготовка Local vLLM CPU и проверка памяти'],
  ['providers','Поиск доступных AI и разделение внешних runtime'],
  ['gateway','Local AI Gateway :8080 и alias sales-local'],
  ['agent_e2e','Реальный запуск AI-агентов через выбранный AI'],
  ['validation','Unit/integration, benchmark и resilience'],
  ['docker','Docker enterprise-контур — опционально'],
  ['inventory','Паспорт установки, путей и CPU/RAM/GPU/диска/сети'],
  ['ready','Клиентский чат готов']
];

const CLIENT_AI_MODE_KEY = 'enterprise-sales-ai-client-mode-v2';

function selectedClientMode() {
  return ($('clientProviderChoice') && $('clientProviderChoice').value) || 'gateway';
}

function clientModeSpec(mode = selectedClientMode()) {
  const specs = {
    gateway: {
      id: 'gateway', name: 'Local Gateway 8080', candidateName: 'Local gateway 8080',
      base_url: 'http://127.0.0.1:8080/v1', api_key: 'gateway-local', model: 'sales-local',
      strict: false, selection_mode: 'gateway_router'
    },
    vllm_cpu_strict: {
      id: 'vllm_cpu_strict', name: 'Local vLLM CPU', candidateName: 'Local vLLM CPU',
      base_url: 'http://127.0.0.1:8000/v1', api_key: 'vllm-local', model: 'HuggingFaceTB/SmolLM2-135M-Instruct',
      strict: true, selection_mode: 'strict_direct'
    },
    ollama_strict: {
      id: 'ollama_strict', name: 'Ollama', candidateName: 'Ollama OpenAI API',
      base_url: 'http://127.0.0.1:11434/v1', api_key: 'ollama', model: 'qwen2.5:1.5b',
      strict: true, selection_mode: 'strict_direct'
    },
    lmstudio_strict: {
      id: 'lmstudio_strict', name: 'LM Studio', candidateName: 'LM Studio',
      base_url: 'http://127.0.0.1:1234/v1', api_key: '', model: 'qwen2.5-1.5b-instruct',
      strict: true, selection_mode: 'strict_direct'
    },
    remote_strict: {
      id: 'remote_strict', name: 'Remote vLLM/TGI', candidateName: 'Remote vLLM/TGI',
      base_url: $('clientRemoteBaseUrl') ? $('clientRemoteBaseUrl').value.trim() : '',
      api_key: $('clientRemoteApiKey') ? $('clientRemoteApiKey').value : '',
      model: $('clientRemoteModel') ? $('clientRemoteModel').value.trim() : '',
      strict: true, selection_mode: 'strict_direct'
    }
  };
  return specs[mode] || specs.gateway;
}

function renderClientSelectionNotice() {
  if (!$('clientSelectionNotice')) return;
  const spec = clientModeSpec();
  $('clientSelectionNotice').className = `client-selection-notice ${spec.strict ? 'strict' : 'gateway'}`;
  $('clientSelectionNotice').innerHTML = spec.id === 'vllm_cpu_strict'
    ? '<strong>Local vLLM CPU 135M — измерительный режим.</strong> Модель остаётся доступной для A/B/C, но основной platform-QA блокируется capability gate. Для рабочего чата выберите Gateway, Ollama или LM Studio с Qwen 1.5B.'
    : spec.strict
    ? `<strong>${escapeHtml(spec.name)} — строгий режим.</strong> Если выбранный AI недоступен, запрос блокируется. Другой AI и резервный шаблон не используются.`
    : '<strong>Local Gateway 8080 — маршрутизация разрешена.</strong> Gateway выбирает upstream по политике из Engineer Console. Фактический AI и переключение показываются в каждом ответе и trace.';
}

function clientGatewayPayload(priority = null) {
  const modeToPriority = {
    gateway: 'auto', vllm_cpu_strict: 'vllm_cpu', ollama_strict: 'ollama',
    lmstudio_strict: 'lmstudio', remote_strict: 'remote'
  };
  return {
    port: 8080,
    gateway_api_key: 'gateway-local',
    gateway_model_alias: 'sales-local',
    priority: priority || modeToPriority[selectedClientMode()] || 'auto',
    ollama_model: 'qwen2.5:1.5b',
    lmstudio_model: 'qwen2.5-1.5b-instruct',
    vllm_cpu_base_url: 'http://127.0.0.1:8000/v1',
    vllm_cpu_model: 'HuggingFaceTB/SmolLM2-135M-Instruct',
    vllm_cpu_api_key: 'vllm-local',
    vllm_cpu_max_model_len: Number($('vllmCpuMaxLen') && $('vllmCpuMaxLen').value) || 2048,
    remote_base_url: $('clientRemoteBaseUrl') ? $('clientRemoteBaseUrl').value.trim() : '',
    remote_model: $('clientRemoteModel') ? $('clientRemoteModel').value.trim() : '',
    remote_api_key: $('clientRemoteApiKey') ? $('clientRemoteApiKey').value : '',
    timeout_seconds: 900,
    probe_timeout_seconds: 5
  };
}

function bootstrapPayload() {
  const gateway = clientGatewayPayload();
  return {
    model: gateway.vllm_cpu_model, vllm_port: 8000, vllm_api_key: gateway.vllm_cpu_api_key,
    max_model_len: 2048, kv_cache_gb: 1, startup_timeout_seconds: 900,
    gateway_port: gateway.port, gateway_api_key: gateway.gateway_api_key, gateway_model_alias: gateway.gateway_model_alias,
    provider_priority: gateway.priority,
    ollama_model: gateway.ollama_model, lmstudio_model: gateway.lmstudio_model,
    remote_base_url: gateway.remote_base_url, remote_model: gateway.remote_model, remote_api_key: gateway.remote_api_key,
    run_validation: true, include_docker: false
  };
}

function renderClientSteps(steps = []) {
  const source = steps.length ? steps : DEFAULT_BOOTSTRAP_STEPS.map(([id,label]) => ({id,label,status:'pending',message:'Ожидает запуска'}));
  $('clientSetupSteps').innerHTML = source.map(step => `<div class="client-step ${escapeHtml(step.status || 'pending')}"><span class="step-dot"></span><div><strong>${escapeHtml(step.label)}</strong><small>${escapeHtml(step.message || '')}</small></div><span class="client-step-state">${escapeHtml(step.status || 'pending')}</span></div>`).join('');
}

function currentVllmStartupState() {
  return startupAiInspection && startupAiInspection.vllm_cpu ? startupAiInspection.vllm_cpu : null;
}

function renderVllmStartupState(resultOrState) {
  const button = $('vllmCpuSetup');
  const label = $('vllmCpuSetupLabel');
  const stampNode = $('vllmCpuSetupStamp');
  if (!button || !label || !stampNode) return;
  const state = resultOrState && resultOrState.vllm_cpu ? resultOrState.vllm_cpu : resultOrState;
  button.classList.remove('runtime-ready','runtime-start-only','runtime-repair','runtime-install');
  if (!state) {
    button.disabled = false;
    label.textContent = 'Проверить / запустить vLLM CPU';
    stampNode.textContent = 'состояние ещё не проверено';
    return;
  }
  const checked = state.checked_at_display || (state.checked_at ? formatRunDate(state.checked_at) : 'время неизвестно');
  stampNode.textContent = `Проверено: ${checked}`;
  if (state.state === 'ready_no_reinstall' && state.ready) {
    button.classList.add('runtime-ready');
    button.disabled = true;
    label.textContent = 'ГОТОВО · ПЕРЕУСТАНАВЛИВАТЬ НЕ НУЖНО';
  } else if (state.state === 'installed_stopped' || state.state === 'configuration_mismatch') {
    button.classList.add('runtime-start-only');
    button.disabled = false;
    label.textContent = state.state === 'installed_stopped'
      ? 'УСТАНОВЛЕНО · НУЖНО ТОЛЬКО ЗАПУСТИТЬ'
      : 'УСТАНОВЛЕНО · НУЖНО ПЕРЕЗАПУСТИТЬ / ПЕРЕКЛЮЧИТЬ';
  } else if (state.state === 'install_required') {
    button.classList.add('runtime-install');
    button.disabled = false;
    label.textContent = 'НЕ УСТАНОВЛЕНО · НУЖНО УСТАНОВИТЬ';
  } else {
    button.classList.add('runtime-repair');
    button.disabled = false;
    label.textContent = 'ОШИБКА · НУЖНО ВОССТАНОВИТЬ / ПЕРЕУСТАНОВИТЬ';
  }
  if ($('vllmCpuSummary') && state.message) $('vllmCpuSummary').textContent = `${state.message}\nПроверено: ${checked}`;
}

function updateVllmStateFromDiscovery(discovery) {
  const row = ((discovery && discovery.candidates) || []).find(item => item.name === 'Local vLLM CPU');
  if (!row) return;
  if (row.ready) {
    const state = {
      state:'ready_no_reinstall', ready:true, reinstall_required:false, start_required:false,
      checked_at:row.checked_at, checked_at_display:row.checked_at_display,
      message:'vLLM уже READY. Переустанавливать и повторно запускать не нужно.'
    };
    if (!startupAiInspection) startupAiInspection = {};
    startupAiInspection.vllm_cpu = state;
    renderVllmStartupState(state);
  } else if (startupAiInspection && startupAiInspection.vllm_cpu && startupAiInspection.vllm_cpu.ready) {
    const state = {
      ...startupAiInspection.vllm_cpu, ready:false, state:'unknown', start_required:true,
      checked_at:row.checked_at, checked_at_display:row.checked_at_display,
      message:'vLLM перестал отвечать после предыдущей READY-проверки. Нажмите кнопку для диагностики/запуска; переустановка пока не подтверждена.'
    };
    startupAiInspection.vllm_cpu = state;
    renderVllmStartupState(state);
  }
}

function inlineVllmJobActive() {
  return inlineVllmJob && inlineVllmJob.operation === 'vllm_cpu_setup' && ['queued','running','cancelling'].includes(inlineVllmJob.status);
}

function inlineLmStudioJobActive() {
  return inlineLmStudioJob && inlineLmStudioJob.operation === 'lmstudio_server_start' && ['queued','running','cancelling'].includes(inlineLmStudioJob.status);
}

async function startInlineLmStudioFromProviderCard(button) {
  if (inlineLmStudioJobActive()) return;
  if (button) button.disabled = true;
  inlineLmStudioJob = {operation:'lmstudio_server_start',status:'queued',progress:0,message:'Запуск LM Studio Server поставлен в очередь…',created_at:new Date().toISOString()};
  if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
  await startJob('lmstudio_server_start',{port:1234,model:'qwen2.5-1.5b-instruct'});
}

function inlineVllmElapsed(job) {
  if (!job) return '';
  const duration = formatJobDuration(job);
  return duration ? ` · прошло ${duration}` : '';
}

async function startInlineVllmFromProviderCard(button) {
  if (inlineVllmJobActive()) return;
  if (button) button.disabled = true;
  inlineVllmJob = {
    operation:'vllm_cpu_setup', status:'queued', progress:0,
    message:'Запуск поставлен в очередь…', created_at:new Date().toISOString()
  };
  if (lastProviderDiscovery) renderClientProviderInventory(lastProviderDiscovery);
  await startJob('vllm_cpu_setup', vllmCpuJobParams());
}

function renderClientProviderInventory(discovery) {
  if (!$('clientProviderInventory')) return;
  lastProviderDiscovery = discovery || lastProviderDiscovery;
  const rows = (discovery && discovery.candidates) || [];
  const providerRows = rows.filter(row => !String(row.name || '').toLowerCase().includes('gateway'));
  $('clientProviderInventory').innerHTML = rows.length ? rows.map(row => {
    const ready = Boolean(row.ready);
    const isGateway = String(row.name || '').toLowerCase().includes('gateway');
    const isVllm = row.name === 'Local vLLM CPU';
    const models = (row.models || []).slice(0, 2).join(', ');
    const platformCapability = row.task_capabilities && row.task_capabilities.platform_qa;
    const capabilityText = platformCapability === 'blocked_by_measured_capability_gate'
      ? ' · platform QA: только C/benchmark, основной grounded chat блокируется capability gate'
      : '';
    const checked = row.checked_at_display || (row.checked_at ? formatRunDate(row.checked_at) : (discovery && discovery.checked_at_display) || 'время неизвестно');
    const vllmState = isVllm ? currentVllmStartupState() : null;
    const vllmStarting = isVllm && inlineVllmJobActive();
    const vllmProgress = vllmStarting ? Math.max(0, Math.min(100, Number(inlineVllmJob.progress) || 0)) : 0;
    const vllmMessage = vllmStarting ? String(inlineVllmJob.message || 'Запускаю Local vLLM CPU…') : '';
    const lmStudioStarting = row.name === 'LM Studio' && inlineLmStudioJobActive();
    const lmStudioProgress = lmStudioStarting ? Math.max(0, Math.min(100, Number(inlineLmStudioJob.progress) || 0)) : 0;
    const lmStudioMessage = lmStudioStarting ? String(inlineLmStudioJob.message || 'Запускаю LM Studio Server…') : '';
    const maintenance = ready
      ? 'Переустановка не нужна.'
      : row.name === 'LM Studio'
        ? 'Переустановка не нужна: Local Server можно запустить прямо из этой карточки через LM Studio CLI.'
        : vllmState && vllmState.message
          ? vllmState.message
          : (row.maintenance_message || 'Endpoint сейчас не отвечает; это ещё не означает необходимость переустановки.');
    const detail = vllmStarting
      ? `Запуск ${vllmProgress}% · ${escapeHtml(vllmMessage)}`
      : lmStudioStarting
        ? `Server start ${lmStudioProgress}% · ${escapeHtml(lmStudioMessage)}`
      : ready
        ? `${isGateway ? 'маршрутизатор готов' : 'endpoint готов'}${models ? ` · ${escapeHtml(models)}` : ''}${escapeHtml(capabilityText)}`
        : escapeHtml(row.detail || 'не запущен');
    const kind = isGateway ? 'router' : 'ai';
    const attention = !ready && ((vllmState && vllmState.reinstall_required) || row.maintenance_state === 'model_missing' || row.maintenance_state === 'needs_attention');
    const stateText = vllmStarting
      ? `${vllmProgress}%`
      : lmStudioStarting
        ? `${lmStudioProgress}%`
      : ready
        ? (isGateway ? 'router' : platformCapability === 'blocked_by_measured_capability_gate' ? 'benchmark' : 'ready')
        : attention ? 'исправить' : 'offline';

    let actionHtml = '';
    if (isVllm && !ready) {
      if (vllmStarting) {
        actionHtml = `<div class="provider-inline-runtime running"><div class="provider-inline-progress-head"><strong>Local vLLM запускается здесь</strong><span>${vllmProgress}%${escapeHtml(inlineVllmElapsed(inlineVllmJob))}</span></div><div class="provider-inline-progress"><i style="width:${vllmProgress}%"></i></div><small>${escapeHtml(vllmMessage)}</small><button type="button" class="provider-inline-button" disabled>Запуск ${vllmProgress}%</button></div>`;
      } else {
        const installRequired = Boolean(vllmState && (vllmState.reinstall_required || vllmState.state === 'install_required'));
        const actionLabel = installRequired
          ? 'Диагностировать / восстановить Local vLLM'
          : 'Запустить Local vLLM здесь';
        const actionHint = installRequired
          ? 'Проверка определила проблему runtime/model. Кнопка запустит штатную диагностику и восстановление.'
          : 'Runtime и модель уже установлены: вкладку One-click Setup открывать не нужно.';
        actionHtml = `<div class="provider-inline-runtime ${installRequired ? 'repair' : 'start'}"><small>${escapeHtml(actionHint)}</small><button type="button" class="provider-inline-button" data-provider-action="vllm-start">${escapeHtml(actionLabel)}</button></div>`;
      }
    } else if (row.name === 'LM Studio' && !ready) {
      actionHtml = lmStudioStarting
        ? `<div class="provider-inline-runtime running"><div class="provider-inline-progress-head"><strong>LM Studio Server запускается здесь</strong><span>${lmStudioProgress}%${escapeHtml(inlineVllmElapsed(inlineLmStudioJob))}</span></div><div class="provider-inline-progress"><i style="width:${lmStudioProgress}%"></i></div><small>${escapeHtml(lmStudioMessage)}</small><button type="button" class="provider-inline-button" disabled>Запуск ${lmStudioProgress}%</button></div>`
        : `<div class="provider-inline-runtime start"><small>Не нужно открывать Developer вручную: попробуем включить Local Server через установленную команду lms. Скрытого fallback нет.</small><button type="button" class="provider-inline-button" data-provider-action="lmstudio-start">▶ Запустить LM Studio Server здесь</button><button type="button" class="provider-inline-button" data-provider-action="refresh">Повторить проверку</button></div>`;
    }

    return `<div class="client-provider-card ${ready ? 'ready' : 'offline'} ${attention ? 'needs-attention' : ''} ${vllmStarting ? 'starting' : ''} ${kind}"><span class="provider-dot"></span><div class="provider-card-body"><strong>${escapeHtml(row.name || 'AI')}</strong><small>${detail}</small><span class="provider-time">Проверено: ${escapeHtml(checked)} · ${escapeHtml(maintenance)}</span>${actionHtml}</div><b>${escapeHtml(stateText)}</b></div>`;
  }).join('') : '<span class="provider-empty">Провайдеры не найдены.</span>';
  const readyCount = providerRows.filter(row => row.ready).length;
  const checked = (discovery && discovery.checked_at_display) || (rows[0] && rows[0].checked_at_display) || '';
  $('clientProviderBadge').className = `status-badge ${readyCount ? 'ready' : 'optional'}`;
  $('clientProviderBadge').textContent = readyCount ? `endpoint готово: ${readyCount}${checked ? ` · ${checked}` : ''}` : `нет готовых endpoint${checked ? ` · ${checked}` : ''}`;
  updateVllmStateFromDiscovery(discovery);
  const inlineStart = $('clientProviderInventory').querySelector('[data-provider-action="vllm-start"]');
  if (inlineStart) inlineStart.onclick = () => startInlineVllmFromProviderCard(inlineStart);
  const lmStudioStart = $('clientProviderInventory').querySelector('[data-provider-action="lmstudio-start"]');
  if (lmStudioStart) lmStudioStart.onclick = () => startInlineLmStudioFromProviderCard(lmStudioStart);
  for (const refreshButton of $('clientProviderInventory').querySelectorAll('[data-provider-action="refresh"]')) {
    refreshButton.onclick = async () => {
      refreshButton.disabled = true;
      refreshButton.textContent = 'Проверяю…';
      try { await refreshClientProviders(); } finally { if (document.body.contains(refreshButton)) refreshButton.disabled = false; }
    };
  }
}

async function autoAttachExistingAI() {
  const payload = clientGatewayPayload();
  const result = await controlApi('/api/control/startup/attach', {method:'POST', body:JSON.stringify(payload)});
  startupAiInspection = result;
  renderVllmStartupState(result);
  if (result.discovery) renderClientProviderInventory(result.discovery);
  if ($('gatewaySummary')) {
    const upstreams = (result.selected_upstreams || []).map(row => row.name).join(', ') || 'нет готовых upstream';
    $('gatewaySummary').textContent = `Автоподключение при старте: ${result.gateway_action}. Проверено ${result.checked_at_display}. Upstream: ${upstreams}. Установка и cold-start модели НЕ запускались.`;
  }
  return result;
}

async function refreshClientProviders() {
  if (!$('clientProviderInventory')) return null;
  const payload = clientGatewayPayload();
  const discovery = await controlApi('/api/control/llm/discover', {method:'POST', body:JSON.stringify({
    vllm_cpu_base_url: payload.vllm_cpu_base_url,
    vllm_cpu_api_key: payload.vllm_cpu_api_key,
    remote_base_url: payload.remote_base_url,
    remote_api_key: payload.remote_api_key,
    gateway_api_key: payload.gateway_api_key
  })});
  renderClientProviderInventory(discovery);
  return discovery;
}

async function applyClientProvider(options = {}) {
  const button = $('clientApplyProvider');
  const spec = clientModeSpec();
  try {
    if (button) button.disabled = true;
    if (!options.silent) $('clientProviderMessage').textContent = `Проверяю ${spec.name}…`;
    const discovery = await refreshClientProviders();
    const row = ((discovery && discovery.candidates) || []).find(item => item.name === spec.candidateName);
    if (!spec.base_url || !spec.model) {
      throw new Error(`${spec.name}: заполните Base URL и Model. Запросы остаются заблокированными.`);
    }
    if (!row || !row.ready) {
      throw new Error(`${spec.name} недоступен. Запросы заблокированы; другой AI не будет использован.`);
    }
    if (row.models && row.models.length && !row.models.includes(spec.model)) {
      throw new Error(`${spec.name}: модель ${spec.model} не найдена. Запросы заблокированы.`);
    }
    const result = await controlApi('/api/control/llm/activate', {method:'POST', body:JSON.stringify({
      base_url: spec.base_url,
      api_key: spec.api_key,
      model: spec.model,
      timeout_seconds: 900,
      strict_errors: spec.strict,
      selection_mode: spec.selection_mode,
      selection_name: spec.name
    })});
    localStorage.setItem(CLIENT_AI_MODE_KEY, spec.id);
    $('clientProviderMessage').textContent = spec.strict
      ? `Активирован ${spec.name}: СТРОГО. При ошибке запрос блокируется, подмена запрещена.`
      : 'Активирован Local Gateway 8080. Маршрутизация разрешена; фактический AI будет явно указан в ответе.';
    await Promise.all([loadStatus(), refreshControl()]);
    return result;
  } catch (error) {
    $('clientProviderMessage').textContent = `⛔ ${error.message}`;
    $('clientSend').disabled = true;
    $('clientChatBadge').className = 'status-badge failed';
    $('clientChatBadge').textContent = 'выбор не применён';
    throw error;
  } finally {
    if (button) button.disabled = false;
  }
}

function updateClientReadiness(status) {
  if (!$('clientReadyText')) return;
  const llm = status.llm || {};
  const providerReady = Boolean(llm.ready && llm.provider === 'openai_compatible');
  const strict = Boolean(llm.strict_errors);
  const explicitSelection = strict
    ? llm.selection_mode === 'strict_direct'
    : llm.selection_mode === 'gateway_router' && llm.selection_name === 'Local Gateway 8080';
  const ready = Boolean(providerReady && explicitSelection);
  const selectionName = llm.selection_name || llm.model || 'AI';
  $('clientReadyDot').className = `client-ready-dot ${ready ? 'ready' : 'pending'}`;
  $('clientReadyText').textContent = ready ? 'Система готова к работе' : providerReady ? 'Примените явный режим AI' : 'Система ещё не настроена';
  $('clientProvider').textContent = ready ? `${selectionName} · ${strict ? 'СТРОГО' : 'Gateway'}` : 'Локальная установка';
  $('clientModel').textContent = ready ? `Модель: ${llm.model || 'sales-local'} · подмена ${strict ? 'запрещена' : 'разрешена через Gateway'}` : 'Модель не активирована';
  $('clientChatBadge').className = `status-badge ${ready ? 'ready' : 'optional'}`;
  $('clientChatBadge').textContent = ready ? (strict ? 'готов · строго' : 'готов · gateway') : 'ожидает настройки';
  $('clientSend').disabled = !ready;
}

function renderClientBootstrap(job) {
  renderClientSteps(job.steps || []);
  $('clientSetupPercent').textContent = `${job.progress || 0}%`;
  const state = job.status;
  $('clientReadyDot').className = `client-ready-dot ${state === 'completed' && job.result && job.result.ready ? 'ready' : state === 'failed' ? 'failed' : state === 'paused' ? 'paused' : 'running'}`;
  $('clientReadyText').textContent = state === 'completed' && job.result && job.result.ready ? 'Система полностью готова' : state === 'paused' ? job.message : state === 'failed' ? 'Установка остановилась на конкретном шаге' : job.message || 'Установка выполняется';
  $('clientBootstrapHint').textContent = state === 'paused' ? 'Выполните указанное действие и нажмите ту же кнопку — установка продолжится без повторного скачивания.' : state === 'failed' ? 'Откройте вкладку 09 для технического лога. После исправления нажмите кнопку повторно.' : 'Не закрывайте приложение. Уже завершённые шаги переиспользуются.';
  if (state === 'completed' && job.result && job.result.ready) {
    $('clientChatBadge').className = 'status-badge ready'; $('clientChatBadge').textContent = 'готов'; $('clientSend').disabled = false;
  }
}

async function startFullBootstrap() {
  const buttons = [$('fullBootstrap'), $('fullBootstrapEngineer')].filter(Boolean);
  buttons.forEach(button => { button.disabled = true; button.textContent = 'Подготовка запущена…'; });
  document.querySelector('[data-tab="client"]').click();
  try {
    const job = await controlApi('/api/control/jobs', {method:'POST', body:JSON.stringify({operation:'full_bootstrap', params:bootstrapPayload()})});
    currentJob = job.job_id; renderJob(job); await loadJobs(); beginJobPolling();
  } catch (error) {
    $('clientReadyDot').className = 'client-ready-dot failed'; $('clientReadyText').textContent = error.message;
  } finally {
    buttons.forEach(button => { button.disabled = false; button.textContent = 'Установить и запустить всё'; });
  }
}

$('fullBootstrap').onclick = startFullBootstrap;
$('fullBootstrapEngineer').onclick = startFullBootstrap;
if ($('clientProviderChoice')) {
  const savedMode = localStorage.getItem(CLIENT_AI_MODE_KEY);
  if (savedMode && Array.from($('clientProviderChoice').options).some(option => option.value === savedMode)) $('clientProviderChoice').value = savedMode;
  $('clientProviderChoice').onchange = () => {
    renderClientSelectionNotice(); updateDirectHistoryStatus();
    $('clientSend').disabled = true;
    $('clientChatBadge').className = 'status-badge optional';
    $('clientChatBadge').textContent = 'примените выбор';
    $('clientProviderMessage').textContent = 'Режим изменён в интерфейсе. Нажмите «Применить выбор»; до этого новые запросы заблокированы.';
  };
  renderClientSelectionNotice();
}
if ($('clientApplyProvider')) $('clientApplyProvider').onclick = () => applyClientProvider().catch(() => {});
if ($('clientRefreshProviders')) $('clientRefreshProviders').onclick = async () => {
  try { $('clientProviderMessage').textContent = 'Проверяю доступность AI…'; await refreshClientProviders(); $('clientProviderMessage').textContent = 'Доступность обновлена.'; }
  catch (error) { $('clientProviderMessage').textContent = `Проверка не выполнена: ${error.message}`; }
};

async function refreshClientWorkspace() {
  renderClientSteps();
  try {
    const [status, jobs] = await Promise.all([api('/api/status'), controlApi('/api/control/jobs?limit=30')]);
    updateClientReadiness(status);
    try { await refreshClientProviders(); } catch (_error) { /* provider inventory is supplemental */ }
    const latest = jobs.find(job => job.operation === 'full_bootstrap');
    if (latest) { currentJob = latest.job_id; renderClientBootstrap(latest); }
    await refreshLogCatalog();
    await restoreExperimentResults();
  } catch (error) { $('clientReadyText').textContent = error.message; }
}

function appendClientMessage(role, html, metrics='', runId='') {
  const box = $('clientChatMessages');
  const empty = box.querySelector('.client-chat-empty'); if (empty) empty.remove();
  const node = document.createElement('div'); node.className = `client-chat-message ${role}`;
  node.innerHTML = html + (metrics ? `<div class="chat-metrics">${metrics}</div>` : '') + (runId ? `<button class="open-message-trace" type="button">Открыть trace этого ответа</button>` : '');
  if (runId) node.querySelector('.open-message-trace').onclick = () => selectRunById(runId, {openTrace:true});
  box.appendChild(node); box.scrollTop = box.scrollHeight;
  return node;
}

const CLIENT_CHAT_MODE_KEY = 'enterprise-sales-ai-chat-mode-v168';
let clientChatMode = localStorage.getItem(CLIENT_CHAT_MODE_KEY) || 'direct_chat';
const directChatHistories = Object.create(null);
function directHistoryKey() { return selectedClientMode(); }
function activeDirectChatHistory() {
  const key=directHistoryKey();
  if (!Array.isArray(directChatHistories[key])) directChatHistories[key]=[];
  return directChatHistories[key];
}
const CHAT_MODE_COPY = {
  direct_chat: {
    className:'raw', placeholder:'Напишите любой вопрос выбранной модели',
    html:'<strong>RAW · без grounding/semantic validation.</strong> Один API-вызов, видимые system prompt/history/temperature/top_p/max_tokens. Ответ может быть ошибочным.'
  },
  grounded_qa: {
    className:'grounded', placeholder:'Например: перечисли три подтверждённые технические возможности платформы',
    html:'<strong>GROUNDED · один LLM-вызов выбирает evidence → платформа рендерит trusted Russian claims → Grounding/Policy/Language.</strong> Модель не переписывает уже проверенные факты второй раз; внутренний JSON остаётся в trace, клиент видит обычный русский ответ с подтверждениями.'
  },
  sales_agents: {
    className:'agents', placeholder:'Например: подготовь executive brief, оцени возможности и предложи измеримый AI-пилот',
    html:'<strong>AI AGENTS · sales workflow.</strong> CRM fixture, инструменты и LangGraph запускаются только здесь — для настоящей sales-задачи.'
  }
};

function updateDirectHistoryStatus() {
  const history=activeDirectChatHistory(); const spec=clientModeSpec();
  if ($('directHistoryStatus')) $('directHistoryStatus').textContent = `История ${spec.name}: ${history.length} сообщений. У каждого AI своя история; при переключении чужой контекст автоматически не передаётся.`;
}

function setClientChatMode(mode) {
  if (!CHAT_MODE_COPY[mode]) return;
  clientChatMode=mode;localStorage.setItem(CLIENT_CHAT_MODE_KEY,mode);
  document.querySelectorAll('[data-chat-mode]').forEach(button=>button.classList.toggle('active',button.dataset.chatMode===mode));
  const copy=CHAT_MODE_COPY[mode];$('chatModeNotice').className=`chat-mode-notice ${copy.className}`;$('chatModeNotice').innerHTML=copy.html;
  $('directChatSettings').hidden=mode!=='direct_chat';$('clientAccount').hidden=mode!=='sales_agents';$('clientMessage').placeholder=copy.placeholder;
  $('clientChatMessages').closest('.client-chat-panel').dataset.mode=mode;
  $('clientChatMessages').nextElementSibling.style.gridTemplateColumns=mode==='sales_agents' ? 'minmax(190px,.5fr) minmax(340px,2fr) auto' : 'minmax(340px,2fr) auto';
}

document.querySelectorAll('[data-chat-mode]').forEach(button=>button.onclick=()=>setClientChatMode(button.dataset.chatMode));
if ($('directClearHistory')) $('directClearHistory').onclick=()=>{directChatHistories[directHistoryKey()]=[];updateDirectHistoryStatus();};
setClientChatMode(clientChatMode);updateDirectHistoryStatus();

async function preflightSelectedClientAI() {
  const status = await api('/api/status');
  const llm = status.llm || {};
  const spec = clientModeSpec();
  if (!llm.ready) throw new Error('AI не активирован. Сначала примените выбор.');
  const activeMatches = spec.strict
    ? Boolean(llm.strict_errors && llm.selection_mode === 'strict_direct' && llm.selection_name === spec.name)
    : Boolean(!llm.strict_errors && llm.selection_mode === 'gateway_router' && llm.selection_name === 'Local Gateway 8080');
  if (!activeMatches) {
    throw new Error('ЗАПРОС ЗАБЛОКИРОВАН: выбранный режим ещё не применён. Нажмите «Применить выбор».');
  }
  if (!spec.strict) return status;
  try {
    const discovery = await refreshClientProviders();
    const row = ((discovery && discovery.candidates) || []).find(item => item.name === spec.candidateName);
    if (!row || !row.ready) throw new Error(`${spec.name}: endpoint недоступен`);
    if (row.models && row.models.length && !row.models.includes(spec.model)) {
      throw new Error(`${spec.name}: модель ${spec.model} не загружена`);
    }
  } catch (error) {
    throw new Error(`ЗАПРОС ЗАБЛОКИРОВАН: ${spec.name} недоступен. Резервный AI не использовался. ${error.message}`);
  }
  return status;
}

function friendlyClientRunError(run) {
  const raw = String(run && run.error || 'Workflow не завершился');
  const generation = run && run.final && run.final.generation || {};
  const budget = generation.token_budget || {};
  const structured = generation.structured_output || {};
  if (structured.failure_class === 'schema_unsupported') {
    const keywords = Array.isArray(structured.unsupported_keywords) && structured.unsupported_keywords.length
      ? structured.unsupported_keywords.join(', ') : 'неизвестный ключ';
    return `⛔ Structured Output остановлен до инференса: JSON Schema несовместима с backend выбранного AI (${keywords}). Модель не генерировала ответ; другой AI и шаблон не подставлялись. Полный HTTP-ответ сохранён в trace.`;
  }
  if (raw.includes('strict_ai_request_blocked')) {
    const context = Number(budget.context_window || 0);
    const input = Number(budget.actual_prompt_tokens || budget.provider_prompt_token_lower_bound || budget.estimated_prompt_tokens || 0);
    const inputLabel = budget.actual_prompt_tokens ? String(input) : budget.provider_prompt_token_lower_bound ? `не менее ${input}` : String(input || 'неизвестно');
    const requested = Number(budget.requested_max_tokens || budget.original_applied_max_tokens || 0);
    const parts = [
      `⛔ Запрос заблокирован выбранным строгим режимом ${generation.selection_name || generation.actual_ai || 'AI'}.`,
      'Другой AI и резервный шаблон не использовались.'
    ];
    if (context) parts.push(`Контекст модели: ${context} токенов; вход: ${inputLabel}; запрошенный ответ: ${requested || 'неизвестно'}.`);
    return parts.join(' ');
  }
  if (run && run.status === 'invalid_output') {
    const contract = generation.semantic_contract || (run.final && run.final.semantic_contract) || {};
    const reasons = Array.isArray(contract.reasons) ? contract.reasons.join(', ') : 'semantic_contract_failed';
    if ((contract.reasons || []).includes('model_capability_below_grounded_generation_floor')) {
      return `⛔ Быстрая проверка остановила запрос до генерации: выбранная ${generation.model || '135M-модель'} не прошла измеренный порог для grounded-ответа. Выберите Ollama или LM Studio с Qwen 1.5B. Другой AI не подставлялся, токены не тратились.`;
    }
    return `⛔ AI ответил, но ответ не соответствует вопросу и не показан как успешный. Статус invalid_output: ${reasons}. Raw model output и все попытки сохранены в trace и логах.`;
  }
  return raw;
}

$('clientSend').onclick = async () => {
  const text = $('clientMessage').value.trim(); if (!text) return;
  const button = $('clientSend'); button.disabled = true;
  appendClientMessage('user', renderInlineMarkdown(text)); $('clientMessage').value = '';
  const waiting = appendClientMessage('system', clientChatMode==='direct_chat' ? 'Выбранная модель отвечает…' : clientChatMode==='grounded_qa' ? 'Grounded pipeline проверяет ответ…' : 'AI-агенты выполняют задачу…');
  try {
    const status = await preflightSelectedClientAI();
    const selectedMode=selectedClientMode();
    if (selectedMode==='vllm_cpu_strict' && clientChatMode!=='direct_chat') throw new Error('Local vLLM 135M разрешён в Direct AI Chat и benchmark C; Grounded/Agents заблокированы измеренным capability gate.');
    const runtime = clientChatMode==='sales_agents' && status.runtime && status.runtime.langgraph && status.runtime.langgraph.available ? 'langgraph' : 'custom_async';
    const priorHistory=activeDirectChatHistory().slice();
    const payload={
      account_id:$('clientAccount').value,goal:text,strategy:'parallel_reflection',runtime,
      workflow_mode:'auto',experience_mode:clientChatMode,
      idempotency_key:`client-${Date.now()}-${Math.random().toString(16).slice(2)}`,max_discount_pct:8
    };
    if (clientChatMode==='direct_chat') Object.assign(payload,{
      chat_history:priorHistory,system_prompt:$('directSystemPrompt').value,
      temperature:Number($('directTemperature').value),top_p:Number($('directTopP').value),max_tokens:Number($('directMaxTokens').value)
    });
    const response = await api('/api/runs', {method:'POST', body:JSON.stringify(payload)});
    currentRun = response.run_id; lastClientRunId = response.run_id; localStorage.setItem(LAST_CLIENT_RUN_KEY, lastClientRunId);
    let run;
    for (let i=0;i<900;i++) { run=await api('/api/runs/'+response.run_id); if (['completed','failed','invalid_output'].includes(run.status)) break; await new Promise(resolve=>setTimeout(resolve,1000)); }
    waiting.remove();
    if (!run || run.status !== 'completed') throw new Error(friendlyClientRunError(run));
    const output=clientChatMode==='grounded_qa' ? run.final && run.final.client_answer : run.final && run.final.brief;
    const brief=normalizeBriefText(output || ''); const m=run.metrics || {}; const g=run.final && run.final.generation || {}; const tb=g.token_budget || {};
    const shownPrompt=tb.actual_prompt_tokens || (tb.provider_prompt_token_lower_bound ? `≥${tb.provider_prompt_token_lower_bound}` : tb.estimated_prompt_tokens || '?');
    const retryInfo=tb.retry_count ? ` · retry ${tb.retry_count}` : '';
    const trimInfo=tb.history_messages_trimmed ? ` · история сокращена ${tb.history_messages_trimmed}; отправлено ${tb.history_messages_sent || 0}/${tb.history_messages_input || 0}` : '';
    const tokenInfo=tb.context_window ? ` · tokens ${shownPrompt}+${tb.applied_max_tokens || '?'}/${tb.context_window}${retryInfo}${trimInfo}` : trimInfo;
    const selectedAi=g.selection_name || (g.strict_mode ? g.model : 'Local Gateway 8080');
    const actualAi=g.actual_ai || g.gateway_upstream || g.model || 'неизвестно';
    const routeInfo=g.selection_mode === 'task_router'
      ? 'локальный task router · LLM не запускалась'
      : g.strict_mode
        ? `выбран ${selectedAi} · фактический AI ${actualAi} · СТРОГО`
        : `выбран Local Gateway 8080 · фактический AI ${actualAi} · переключение ${(g.gateway_failover_count || 0) > 0 ? 'да' : 'нет'}`;
    const templateInfo=g.fallback_used ? ' · резервный шаблон: ДА' : '';
    const languageRetryInfo=g.language_retry_used ? ` · language retry: ${g.language_retry_original || 'non-ru'} → ru · calls ${m.llm_calls || 2}` : '';
    const semanticLabel=clientChatMode==='direct_chat' ? 'НЕ ПРОВЕРЯЛСЯ · RAW' : (g.semantic_contract || {}).valid === true ? 'valid' : 'invalid';
    appendClientMessage('assistant', renderMarkdown(brief), `${m.workflow_mode || 'workflow'} · ${m.agent_count || 0} исполнителей · ${m.tool_calls || 0} действий · ${m.evidence_count || 0} фактов · ${routeInfo}${tokenInfo}${templateInfo}${languageRetryInfo} · origin ${g.answer_origin || 'unknown'} · semantic ${semanticLabel}`, run.run_id);
    if (clientChatMode==='direct_chat') {const history=activeDirectChatHistory();history.push({role:'user',content:text},{role:'assistant',content:brief});directChatHistories[directHistoryKey()]=history.slice(-12);updateDirectHistoryStatus();}
  } catch (error) { waiting.remove(); appendClientMessage('system', `Ошибка: ${escapeHtml(error.message)}`); }
  finally { button.disabled = false; }
};

$('clientMessage').addEventListener('keydown', event => { if (event.ctrlKey && event.key === 'Enter') $('clientSend').click(); });

let matrix3CurrentId='';
let matrix3PollTimer=null;
const MATRIX3_STATUS_LABELS={
  pending:'pending',running:'выполняется',pass:'PASS',
  raw_completed_unvalidated:'RAW COMPLETED · UNVALIDATED',raw_degraded:'RAW DEGRADED',
  capability_blocked:'CAPABILITY BLOCKED',presentation_format_failure:'PRESENTATION FORMAT FAILURE',
  content_failure:'CONTENT FAILURE',language_failure:'LANGUAGE FAILURE',grounding_failure:'GROUNDING FAILURE',
  evidence_failure:'EVIDENCE FAILURE',schema_failure:'SCHEMA FAILURE',policy_failure:'POLICY FAILURE',
  transport_failure:'TRANSPORT FAILURE',semantic_failure:'SEMANTIC FAILURE',stopped:'stopped'
};

function matrix3FailureLabel(cell) {
  return MATRIX3_STATUS_LABELS[cell && cell.status] || MATRIX3_STATUS_LABELS[cell && cell.failure_class] || String(cell && cell.status || 'pending');
}


function renderMatrix3(matrix) {
  if (!matrix || !matrix.matrix_run_id) return;
  matrix3CurrentId=matrix.matrix_run_id;
  if ($('matrix3RunId')) $('matrix3RunId').textContent=`matrix_run_id: ${matrix.matrix_run_id}`;
  const status=String(matrix.status || 'pending');
  if ($('matrix3Status')) { $('matrix3Status').textContent=status; $('matrix3Status').className=`status-badge ${['completed'].includes(status)?'ready':['failed','stopped'].includes(status)?'offline':'optional'}`; }
  const done=Number(matrix.completed_cells || 0), total=Number(matrix.total_cells || 9), progress=Number(matrix.progress || 0);
  if ($('matrix3ProgressText')) $('matrix3ProgressText').textContent=`выполнено ${done} / ${total} · ${Math.round(progress)}%`;
  if ($('matrix3Progress')) $('matrix3Progress').style.width=`${Math.max(0,Math.min(100,progress))}%`;
  const summary=matrix.summary || {};
  if ($('matrix3Summary')) { const target=summary.validated_pass_target || 4; const rc=summary.acceptance_ready ? ' · GITHUB RC READY ✅' : ''; $('matrix3Summary').textContent=`Validated PASS: ${summary.validated_pass || 0}/${target} RC target · RAW: ${summary.raw_completed || 0} · expected blocked: ${summary.expected_blocked || 0} · validation failures: ${summary.failed_validation || 0}${rc}`; }
  const current=(matrix.cells || []).find(cell=>cell.cell_id===matrix.current_cell);
  if ($('matrix3Current')) $('matrix3Current').textContent=current ? `Сейчас ${current.ordinal}/9: ${current.provider} · ${current.mode_label} · завершено ${done}/${total}` : status==='completed' ? `Матрица завершена ${done}/${total} · выполнение 100% ≠ PASS 100%` : status==='stopped' ? 'Остановлено после текущей ячейки' : status==='failed' ? `Ошибка матрицы: ${matrix.error || 'unknown'}` : 'Ожидание следующей ячейки';
  for (const cell of matrix.cells || []) {
    const node=$(`matrixCell-${cell.cell_id}`); if (!node) continue;
    node.className=`matrix3-cell ${escapeHtml(String(cell.status || 'pending').replace(/_/g,'-'))}`;
    const label=matrix3FailureLabel(cell);
    const duration=cell.duration_ms ? `${(Number(cell.duration_ms)/1000).toFixed(1)} c` : '';
    const runButton=cell.run_id ? `<button type="button" data-matrix-trace="${escapeHtml(cell.run_id)}">trace</button>` : '';
    node.innerHTML=`<strong>${escapeHtml(label)}</strong>${duration?`<small>${escapeHtml(duration)}</small>`:''}${runButton}`;
    const button=node.querySelector('[data-matrix-trace]'); if (button) button.onclick=()=>selectRunById(cell.run_id,{openTrace:true});
  }
  const active=['queued','running','stopping'].includes(status);
  if ($('matrix3Start')) $('matrix3Start').disabled=active;
  if ($('matrix3Stop')) $('matrix3Stop').disabled=!['queued','running'].includes(status);
  if ($('matrix3Export')) $('matrix3Export').disabled=!['completed','stopped','failed'].includes(status);
  if (!active && matrix3PollTimer) { clearTimeout(matrix3PollTimer); matrix3PollTimer=null; }
}

async function pollMatrix3() {
  if (!matrix3CurrentId) return;
  try {
    const matrix=await api(`/api/matrix/3x3/${encodeURIComponent(matrix3CurrentId)}`); renderMatrix3(matrix);
    if (['queued','running','stopping'].includes(String(matrix.status || ''))) matrix3PollTimer=setTimeout(pollMatrix3,900);
  } catch (error) {
    if ($('matrix3Current')) $('matrix3Current').textContent=`Ошибка чтения matrix log: ${error.message}`;
  }
}

if ($('matrix3Start')) $('matrix3Start').onclick=async()=>{
  try {
    for (const node of document.querySelectorAll('.matrix3-cell')) { node.className='matrix3-cell'; node.textContent='pending'; }
    const matrix=await api('/api/matrix/3x3',{method:'POST',body:JSON.stringify({question:$('matrix3Question').value,account_id:$('clientAccount').value})});
    renderMatrix3(matrix);matrix3CurrentId=matrix.matrix_run_id;pollMatrix3();
  } catch (error) { if ($('matrix3Current')) $('matrix3Current').textContent=`Не удалось запустить 3×3: ${error.message}`; }
};
if ($('matrix3Stop')) $('matrix3Stop').onclick=async()=>{ if (!matrix3CurrentId) return; try { renderMatrix3(await api(`/api/matrix/3x3/${encodeURIComponent(matrix3CurrentId)}/stop`,{method:'POST',body:'{}'})); } catch(error) { $('matrix3Current').textContent=error.message; } };
if ($('matrix3Export')) $('matrix3Export').onclick=()=>{ if (matrix3CurrentId) window.location.href=`/api/matrix/3x3/${encodeURIComponent(matrix3CurrentId)}/export`; };

async function restoreLatestMatrix3() {
  try { const matrix=await api('/api/matrix/3x3/latest'); if (matrix && matrix.matrix_run_id) { renderMatrix3(matrix); if (['queued','running','stopping'].includes(matrix.status)) pollMatrix3(); } } catch (_error) { /* optional */ }
}

// C/D is an engineering lab; keep it out of the product Client Workspace.
const experimentPanelNode=$('experimentPanel');
if (experimentPanelNode && $('tab-eval')) $('tab-eval').appendChild(experimentPanelNode);
restoreLatestMatrix3();

const experimentRuns = new Map();
let experimentBusy = false;
const EXPERIMENT_CONTROL_QUESTION = 'Перечисли три подтверждённые технические возможности платформы Enterprise Sales AI Agent Platform, реализованной в этом проекте.';
const EXPERIMENT_PAGE_SESSION = new URLSearchParams(window.location.search).get('run') || `page-${Date.now()}`;
const EXPERIMENT_RUNS_KEY = `enterprise-sales-ai-cd-session-v2:${EXPERIMENT_PAGE_SESSION}`;
let experimentRunIds = (() => { try { return JSON.parse(sessionStorage.getItem(EXPERIMENT_RUNS_KEY) || '{}'); } catch { return {}; } })();

async function restoreExperimentResults() {
  // Only restore runs started in THIS browser/app launch. Historical terminal
  // results belong to Trace History and must never masquerade as current C/D.
  for (const variant of ['C','D']) {
    const runId = experimentRunIds[variant];
    if (!runId) continue;
    try { renderExperimentResult(variant, await api('/api/runs/' + encodeURIComponent(runId))); } catch (_error) { /* current-session run may be gone */ }
  }
}

function resetExperimentSession() {
  if (experimentBusy) return;
  experimentRuns.clear(); experimentRunIds = {}; sessionStorage.removeItem(EXPERIMENT_RUNS_KEY);
  const box = $('experimentResults');
  if (box) box.innerHTML = '<div class="experiment-empty">Чистая C/D-сессия. В этой сессии C и D ещё не запускались. Старые результаты сохранены только в Trace History и логах.</div>';
  if ($('experimentConclusion')) $('experimentConclusion').hidden = true;
  if ($('experimentStatus')) { $('experimentStatus').className='status-badge optional'; $('experimentStatus').textContent='чистая сессия · C/D не запускались'; }
}

if ($('experimentNewSession')) $('experimentNewSession').onclick = resetExperimentSession;

function experimentFailureClass(run, contract, structured) {
  if ((run && run.status) === 'failed') return 'transport_failure';
  if (structured && structured.failure_class === 'schema_unsupported') return 'transport_failure';
  if (contract && contract.failure_class) return String(contract.failure_class);
  const gates = contract && contract.gates || {};
  if (gates.schema && gates.schema.valid === false) return 'schema_failure';
  if (gates.evidence && gates.evidence.valid === false) return 'evidence_failure';
  if (contract && contract.content_valid === false) return 'content_failure';
  if (gates.language && gates.language.valid === false) return 'language_failure';
  if (gates.grounding && gates.grounding.valid === false) return 'grounding_failure';
  if (gates.policy && gates.policy.valid === false) return 'policy_failure';
  return '';
}

function experimentFailureLabel(value) {
  const labels = {
    transport_failure:'TRANSPORT FAILURE', schema_failure:'SCHEMA FAILURE', evidence_failure:'EVIDENCE FAILURE',
    content_failure:'CONTENT FAILURE', language_failure:'LANGUAGE FAILURE', grounding_failure:'GROUNDING FAILURE',
    policy_failure:'POLICY FAILURE'
  };
  return labels[value] || '';
}

function renderExperimentResult(variant, run) {
  experimentRuns.set(variant, run);
  const box = $('experimentResults');
  const empty = box.querySelector('.experiment-empty'); if (empty) empty.remove();
  let card = box.querySelector(`[data-experiment-variant="${variant}"]`);
  if (!card) { card = document.createElement('article'); card.dataset.experimentVariant = variant; box.appendChild(card); }
  const status = run.status || 'running';
  const badgeState = status === 'completed' ? 'ready' : status === 'invalid_output' ? 'invalid_output' : status === 'failed' ? 'failed' : 'running';
  const final = run.final || {}; const generation = final.generation || {}; const metrics = run.metrics || {};
  const contract = generation.semantic_contract || final.semantic_contract || {};
  const rawAnswer = normalizeBriefText(generation.raw_model_output || final.brief || '');
  const answer = normalizeBriefText(final.presented_model_answer || generation.presented_model_answer || renderStructuredModelAnswerText(rawAnswer) || rawAnswer);
  const structured = generation.structured_output || {};
  const failureClass = experimentFailureClass(run, contract, structured);
  const failureLabel = experimentFailureLabel(failureClass);
  const unsupportedKeywords = Array.isArray(structured.unsupported_keywords) ? structured.unsupported_keywords.join(', ') : '';
  const failureText = structured.failure_class === 'schema_unsupported'
    ? `Structured Output остановлен до инференса: schema_unsupported (${unsupportedKeywords || 'неизвестный ключ'}). Модель не запускалась, токены не тратились, другой AI не подставлялся. Raw HTTP-ошибка сохранена в trace.`
    : (run.error || 'Ожидание ответа…');
  const duration = Number(metrics.duration_ms || 0); const durationText = duration ? `${(duration / 1000).toFixed(1)} сек` : '—';
  const usage = generation.usage || {}; const actual = generation.actual_ai || generation.gateway_upstream || generation.model || '—';
  const reasons = Array.isArray(contract.reasons) && contract.reasons.length ? contract.reasons.join(', ') : '';
  const gates=contract.gates || {};
  const gateHtml=['schema','evidence','grounding','policy','language'].map(name=>{
    const gate=gates[name] || {};const state=gate.valid===true?'pass':gate.valid===false?'fail':'unknown';
    return `<span class="experiment-gate ${state}" title="${escapeHtml((gate.reasons || []).join(', '))}">${escapeHtml(name.toUpperCase())}: ${gate.valid===true?'PASS':gate.valid===false?'FAIL':'—'}</span>`;
  }).join('');
  card.className = `experiment-result ${status}`;
  const promptAudit = generation.prompt_audit || {}; const promptHash = promptAudit.prompt_sha256 || metrics.prompt_sha256 || '';
  const answerLabel = status === 'completed'
    ? 'ОТВЕТ МОДЕЛИ · ПРОШЁЛ ПРОВЕРКИ'
    : status === 'invalid_output' ? `ОТВЕТ МОДЕЛИ · ${failureLabel || 'НЕ ПРОШЁЛ ПРОВЕРКИ'}` : 'ОТВЕТ МОДЕЛИ';
  const rawDetails = rawAnswer ? `<details class="raw-details experiment-raw-details"><summary>Технический RAW JSON / trace transport</summary><pre>${escapeHtml(rawAnswer)}</pre></details>` : '';
  card.innerHTML = `<header><strong>${escapeHtml(variant)} · ${escapeHtml(generation.workflow_mode || (status === 'running' ? 'выполняется' : '—'))}</strong><span class="status-badge ${escapeHtml(badgeState)}">${escapeHtml(status === 'invalid_output' && failureLabel ? failureLabel : status)}</span></header>
    <div class="experiment-answer"><span class="experiment-output-label">${escapeHtml(answerLabel)}</span>${answer ? renderMarkdown(answer) : `<p>${escapeHtml(failureText)}</p>`}${rawDetails}</div>
    <div class="experiment-result-meta">
      <span>AI: ${escapeHtml(actual)}</span><span>semantic: ${contract.valid === true ? 'valid' : contract.valid === false ? 'invalid' : '—'}</span>
      <span>origin: ${escapeHtml(generation.answer_origin || '—')}</span><span>language retry: ${generation.language_retry_used ? 'yes' : 'no'}</span><span>content repair: ${generation.same_provider_revision_used ? 'yes' : 'no'}</span>
      <span>calls: ${escapeHtml(metrics.llm_calls ?? '—')}</span><span>tokens: ${escapeHtml(usage.total_tokens ?? '—')}</span><span>${escapeHtml(durationText)}</span>
      ${promptHash ? `<span>prompt: ${escapeHtml(promptHash.slice(0,12))}</span>` : ''}
    </div><div class="experiment-gates">${gateHtml}</div>${reasons ? `<div class="result-warnings inline-warning">${escapeHtml(reasons)}</div>` : ''}
    ${run.run_id ? '<button class="open-message-trace" type="button">Открыть полный trace</button>' : ''}`;
  const trace = card.querySelector('.open-message-trace'); if (trace) trace.onclick = () => selectRunById(run.run_id, {openTrace:true});
  renderExperimentConclusion();
}

function renderStructuredModelAnswerText(raw) {
  const value = String(raw || '').trim();
  if (!value || (!value.startsWith('{') && !value.startsWith('['))) return '';
  try {
    const payload = JSON.parse(value);
    const items = Array.isArray(payload.items) ? payload.items : [];
    const rows = items.map((item, index) => {
      if (!item || typeof item !== 'object') return '';
      const capability = String(item.capability || '').trim();
      const ids = Array.isArray(item.evidence_ids) ? item.evidence_ids.map(String).filter(Boolean) : [];
      if (!capability) return '';
      return `${index + 1}. ${capability}${ids.length ? ` — подтверждение фактами проекта: ${ids.join(', ')}` : ''}`;
    }).filter(Boolean);
    return rows.join('\n');
  } catch (_error) { return ''; }
}

function renderExperimentOutput(answer) { return renderMarkdown(String(answer || '')); }

function experimentStats(variant) {
  const run = experimentRuns.get(variant); if (!run) return null;
  const final = run.final || {}; const generation = final.generation || {}; const metrics = run.metrics || {};
  const contract = generation.semantic_contract || final.semantic_contract || {};
  const usage = generation.usage || {}; const reasons = Array.isArray(contract.reasons) ? contract.reasons : [];
  return {
    variant, status:run.status || 'running', valid:contract.valid === true,
    failureClass: experimentFailureClass(run, contract, generation.structured_output || {}),
    detected:Number(contract.detected_count || 0), relevant:Number(contract.relevant_count || 0),
    evidenceLinked:Number(contract.evidence_linked_count || 0),
    factIds:Array.isArray(contract.cited_evidence_ids) ? contract.cited_evidence_ids.length : 0,
    tokens:Number(usage.total_tokens || metrics.cost_proxy_tokens || 0),
    seconds:Number(metrics.duration_ms || 0) / 1000, reasons,
    calls:Number(metrics.llm_calls || 0), revision:Boolean(generation.same_provider_revision_used),
    protocol:String((generation.prompt_audit || {}).benchmark_protocol || metrics.benchmark_protocol || ''),
    promptHash:String((generation.prompt_audit || {}).prompt_sha256 || metrics.prompt_sha256 || ''),
    schemaHash:String((generation.prompt_audit || {}).schema_sha256 || ''),
    jsonValid:contract.json_valid === true && contract.structure_valid === true,
  };
}

function reduction(before, after) {
  if (!(before > 0) || !(after >= 0)) return '—';
  const percent = Math.round(Math.abs(1 - after / before) * 100);
  return after <= before ? `на ${percent}% меньше` : `на ${percent}% больше`;
}

function renderExperimentConclusion() {
  const panel = $('experimentConclusion'); const body = $('experimentConclusionBody');
  if (!panel || !body) return;
  const rows = ['C','D'].map(experimentStats).filter(Boolean);
  const terminal = rows.filter(row => ['completed','invalid_output','failed'].includes(row.status));
  if (!terminal.length) { panel.hidden = true; return; }
  panel.hidden = false;
  $('experimentConclusionBadge').textContent = `${terminal.length}/2 активных измерено`;
  $('experimentConclusionBadge').className = `status-badge ${terminal.some(row => row.valid) ? 'ready' : 'optional'}`;
  const cells = terminal.map(row => `<tr><th>${escapeHtml(row.variant)}</th><td>${row.valid ? 'valid' : escapeHtml(experimentFailureLabel(row.failureClass) || row.status)}</td><td>${row.jsonValid ? 'valid' : 'invalid'}</td><td>${row.detected}/3</td><td>${row.evidenceLinked}/3</td><td>${row.factIds}</td><td>${row.calls || '—'}</td><td>${row.promptHash ? escapeHtml(row.promptHash.slice(0,10)) : '—'}</td><td>${row.schemaHash ? escapeHtml(row.schemaHash.slice(0,10)) : '—'}</td><td>${row.tokens || '—'}</td><td>${row.seconds ? row.seconds.toFixed(1) + ' сек' : '—'}</td></tr>`).join('');
  const byName = Object.fromEntries(terminal.map(row => [row.variant, row]));
  const conclusions = [];
  const c = byName.C, d = byName.D;
  conclusions.push('<strong>A/B архивированы:</strong> их кнопки и API-запуски заблокированы; старые trace остаются только историческим доказательством ошибок маршрутизации и отсутствия grounding.');
  if (c) conclusions.push(`<strong>C v7:</strong> модель вернула ${c.detected}/3 структурных пункта, связала evidence с ${c.evidenceLinked}/3 пунктами и сослалась на ${c.factIds} уникальных F-ID. Четыре gate отдельно показывают, где именно сломался ответ.`);
  if (c && d) {
    const fair = c.protocol === 'structured_capability_same_schema_v7' && d.protocol === 'structured_capability_same_schema_v7' && c.promptHash && c.promptHash === d.promptHash && c.schemaHash && c.schemaHash === d.schemaHash && c.calls === 1 && d.calls === 1 && !c.revision && !d.revision;
    if (!fair) conclusions.push('<strong>C/D несопоставимы:</strong> SHA prompt/schema, число вызовов или режим ревизии различаются. Победитель не определяется.');
    else if (d.valid && !c.valid) conclusions.push(`<strong>C/D — результат одного контролируемого кейса:</strong> при одинаковом prompt C не прошёл, D прошёл semantic contract; токенов ${reduction(c.tokens,d.tokens)}, latency ${reduction(c.seconds,d.seconds)}. Это не доказывает глобальное превосходство Qwen на других задачах.`);
    else if (c.valid && d.valid) conclusions.push('<strong>C/D — оба прошли этот кейс:</strong> выбирать runtime можно по latency, памяти и стабильности. Один вопрос не является рейтингом моделей.');
    else if (!c.valid && !d.valid) conclusions.push(`<strong>C/D — оба не прошли, но причины различаются:</strong> C = ${escapeHtml(experimentFailureLabel(c.failureClass) || c.status)}, D = ${escapeHtml(experimentFailureLabel(d.failureClass) || d.status)}. Эти классы нельзя смешивать в один «invalid_output»: CONTENT FAILURE означает деградацию содержания, LANGUAGE FAILURE — нарушение языка при потенциально осмысленном выборе evidence.`);
    else conclusions.push('<strong>C/D — C прошёл, D не прошёл:</strong> это результат данного endpoint и данного запуска, а не универсальный вывод о семействах моделей.');
  }
  body.innerHTML = `<div class="experiment-comparison-table"><table><thead><tr><th>Вариант</th><th>Причина / статус</th><th>JSON</th><th>Пунктов</th><th>Evidence-linked</th><th>F-ID</th><th>Calls</th><th>Prompt SHA</th><th>Schema SHA</th><th>Токены</th><th>Latency</th></tr></thead><tbody>${cells}</tbody></table></div><ol class="experiment-conclusion-list">${conclusions.map(value => `<li>${value}</li>`).join('')}</ol>`;
}

async function runExperimentVariant(variant) {
  if (variant === 'A' || variant === 'B') return;
  if (experimentBusy) return;
  const question = EXPERIMENT_CONTROL_QUESTION;
  $('experimentQuestion').value = question;
  experimentBusy = true;
  const button = $(`runVariant${variant}`); const original = button.textContent;
  ['C','D'].forEach(name => { $(`runVariant${name}`).disabled = true; }); $('clientSend').disabled = true; button.textContent = `C/D: ${variant}…`;
  $('experimentStatus').className = 'status-badge running'; $('experimentStatus').textContent = `${variant} выполняется`;
  renderExperimentResult(variant, {status:'running', final:{generation:{workflow_mode:'ожидание'}}, metrics:{}});
  try {
    if ($('experimentLowRamIsolation') && $('experimentLowRamIsolation').checked) {
      const target = experimentTarget(variant);
      $('experimentStatus').textContent = `${variant}: освобождаю нецелевые AI`;
      await runControlJobToCompletion('low_ram_prepare', {target, distro: $('vllmCpuDistro') ? $('vllmCpuDistro').value.trim() : ''}, 240000);
    }
    let status = null;
    if (variant === 'C' && selectedClientMode() !== 'vllm_cpu_strict') throw new Error('Для C выберите «Local vLLM CPU 135M» и нажмите «Применить выбор».');
    if (variant === 'C') status = await preflightSelectedClientAI();
    const runtime = 'custom_async';
    const response = await api('/api/runs', {method:'POST', body:JSON.stringify({
      account_id:$('clientAccount').value, goal:question, strategy:'parallel_reflection', runtime,
      workflow_mode:'auto', experiment_variant:variant,
      d_provider:$('experimentDProvider').value, idempotency_key:`experiment-${variant}-${Date.now()}-${Math.random().toString(16).slice(2)}`,
      max_discount_pct:8
    })});
    experimentRunIds[variant] = response.run_id; sessionStorage.setItem(EXPERIMENT_RUNS_KEY, JSON.stringify(experimentRunIds));
    let run;
    for (let i=0;i<900;i++) { run=await api('/api/runs/'+response.run_id); if (['completed','failed','invalid_output'].includes(run.status)) break; await new Promise(resolve=>setTimeout(resolve,1000)); }
    renderExperimentResult(variant, run || {run_id:response.run_id,status:'failed',error:'experiment_timeout'});
    $('experimentStatus').className = `status-badge ${run && run.status === 'completed' ? 'ready' : 'invalid_output'}`;
    $('experimentStatus').textContent = `${variant}: ${run ? run.status : 'timeout'}`;
    await refreshLogCatalog();
  } catch (error) {
    renderExperimentResult(variant, {status:'failed',error:error.message,final:{},metrics:{}});
    $('experimentStatus').className = 'status-badge failed'; $('experimentStatus').textContent = `${variant}: failed`;
  } finally {
    experimentBusy = false; ['C','D'].forEach(name => { $(`runVariant${name}`).disabled = false; }); button.textContent = original;
    try { updateClientReadiness(await api('/api/status')); } catch (_error) { $('clientSend').disabled = true; }
  }
}

['C','D'].forEach(variant => { const button = $(`runVariant${variant}`); if (button) button.onclick = () => runExperimentVariant(variant); });

function experimentTarget(variant) {
  if (variant === 'D') return $('experimentDProvider').value === 'lmstudio' ? 'lmstudio' : 'ollama';
  return 'vllm_cpu';
}

async function runControlJobToCompletion(operation, params = {}, timeoutMs = 180000) {
  let job = await controlApi('/api/control/jobs', {method:'POST', body:JSON.stringify({operation, params})});
  currentJob = job.job_id;
  const deadline = Date.now() + timeoutMs;
  while (!['completed','failed','cancelled','paused'].includes(job.status) && Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 500));
    job = await controlApi('/api/control/jobs/' + encodeURIComponent(job.job_id));
  }
  if (job.status !== 'completed') throw new Error(`${operation}: ${job.error || job.message || 'timeout'}`);
  return job.result || {};
}

async function runClientResourceAction(buttonId, operation, params, confirmation = '') {
  const button = $(buttonId); const original = button.textContent;
  if (confirmation && !confirm(confirmation)) return;
  try {
    button.disabled = true; button.textContent = 'Выполняется…';
    $('clientResourceStatus').textContent = `${operation}: выполняется…`;
    const result = await runControlJobToCompletion(operation, params, 240000);
    const snapshot=result.snapshot_after || result;
    const windows=snapshot.windows || {};
    const vhdx=Array.isArray(windows.wsl_vhdx) ? windows.wsl_vhdx : [];
    const free=(snapshot.disk && snapshot.disk.project_volume_free_bytes) || 0;
    const gib=value=>`${(Number(value || 0)/1024/1024/1024).toFixed(2)} GiB`;
    const diskSummary=vhdx.length ? `WSL VHDX: ${vhdx.map(row=>`${row.path} = ${gib(row.size_bytes)}`).join(' · ')}` : 'WSL VHDX в стандартных каталогах не найден.';
    $('clientResourceStatus').textContent = `${operation}: завершено. ${diskSummary}${free ? ` · свободно ${gib(free)}` : ''}`;
    if ($('clientResourceDetails')) {$('clientResourceDetails').hidden=false;$('clientResourceDetails').textContent=JSON.stringify(result,null,2);}
    await Promise.all([loadStatus(), refreshControl(), refreshClientProviders().catch(() => null)]);
  } catch (error) {
    $('clientResourceStatus').textContent = `⛔ ${operation}: ${error.message}`;
  } finally { button.disabled = false; button.textContent = original; }
}

if ($('clientResourceSnapshot')) $('clientResourceSnapshot').onclick = () => runClientResourceAction('clientResourceSnapshot','resource_snapshot',{});
if ($('clientReleaseMemory')) $('clientReleaseMemory').onclick = () => runClientResourceAction(
  'clientReleaseMemory','release_ai_memory',{terminate_wsl:true,stop_lmstudio_daemon:true},
  'Освободить память всех локальных AI? Текущий AI будет деактивирован, vLLM/Ubuntu остановлен, модели Ollama и LM Studio выгружены.'
);
if ($('clientForceLmStudio')) $('clientForceLmStudio').onclick = () => runClientResourceAction(
  'clientForceLmStudio','force_lmstudio_runtime_stop',{confirm:'KILL_LMSTUDIO_RUNTIME'},
  'Аварийно завершить только allowlist-процессы LM Studio runtime (lmstudio_service/llmster/llama-server)? GUI LM Studio закрыт не будет.'
);

async function refreshLogCatalog() {
  if (!$('logCatalogSummary')) return;
  try {
    const catalog = await controlApi('/api/control/logs/catalog');
    const mib = (Number(catalog.total_bytes || 0) / 1024 / 1024).toFixed(1);
    $('logCatalogSummary').textContent = `${catalog.trace_count || 0} trace-папок · ${catalog.file_count || 0} файлов · ${mib} MiB · версии: ${(catalog.versions || []).join(', ') || 'пока нет'} · ${catalog.root || ''}`;
  } catch (error) { $('logCatalogSummary').textContent = `Каталог пока недоступен: ${error.message}`; }
}

if ($('downloadAllLogs')) $('downloadAllLogs').onclick = async () => {
  const button = $('downloadAllLogs'); const original = button.textContent;
  try {
    button.disabled = true; button.textContent = 'Собираю полный ZIP…';
    if (!controlToken) { const session = await api('/api/control/session'); controlToken = session.control_token; }
    const response = await fetch('/api/control/logs/export', {headers:{'X-Control-Token':controlToken}});
    if (!response.ok) throw new Error((await response.text()) || response.statusText);
    const blob = await response.blob(); const disposition = response.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="([^"]+)"/); const filename = match ? match[1] : 'EnterpriseSalesAI-all-logs.zip';
    const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href=url; link.download=filename;
    document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
    button.textContent = 'ZIP скачан'; setTimeout(() => { button.textContent = original; }, 1600);
  } catch (error) { button.textContent = `Ошибка: ${error.message}`; }
  finally { button.disabled = false; }
};


$('cancelJob').onclick = async () => {
  if (!currentJob) return;
  try {
    const job = await controlApi(`/api/control/jobs/${currentJob}/cancel`, {method: 'POST', body: '{}'});
    renderJob(job); beginJobPolling();
  } catch (error) { $('jobResult').textContent = `Cancel failed: ${error.message}`; }
};

$('controlRefresh').onclick = refreshControl;
$('runCurrentChecks').onclick = () => startJob('current_checks');
$('runUnitTests').onclick = () => startJob('unit_tests');
$('runFailureDrill').onclick = () => startJob('failure_drill');
$('runLoadTest').onclick = () => startJob('load_test', {requests: Number($('loadRequests').value), concurrency: Number($('loadConcurrency').value)});
$('installLangGraph').onclick = () => startJob('install_langgraph');
$('installEnterpriseDeps').onclick = () => startJob('install_enterprise');
$('runLangGraphE2E').onclick = () => startJob('langgraph_e2e');
$('checkDocker').onclick = () => startJob('docker_check');
$('startEnterprise').onclick = () => startJob('docker_start');
$('runEnterpriseE2E').onclick = () => startJob('enterprise_e2e');
$('stopEnterprise').onclick = () => { if (confirm('Остановить контейнеры enterprise-контура? Данные volumes сохранятся.')) startJob('docker_stop'); };

function llmPayload() {
  return {base_url: $('llmBaseUrl').value.trim(), model: $('llmModel').value.trim(), api_key: $('llmApiKey').value, timeout_seconds: Number($('llmTimeout').value)};
}

$('discoverLLM').onclick = async () => {
  try {
    $('llmSummary').textContent = 'Проверяю локальные endpoints…';
    const result = await controlApi('/api/control/llm/discover', {method: 'POST', body: JSON.stringify({vllm_cpu_base_url: `http://127.0.0.1:${Number($('vllmCpuPort').value) || 8000}/v1`, vllm_cpu_api_key: $('vllmCpuApiKey').value, remote_base_url: $('remoteBaseUrl').value.trim(), remote_api_key: $('remoteApiKey').value, gateway_api_key: $('gatewayApiKey').value})});
    $('llmSummary').textContent = pretty(result);
    const ready = result.candidates.find(item => item.ready);
    if (ready) {
      $('llmBaseUrl').value = ready.base_url;
      if (!$('llmModel').value && ready.models.length) $('llmModel').value = ready.models[0];
    }
  } catch (error) { $('llmSummary').textContent = error.message; }
};

async function performLLM(path, button) {
  try {
    button.disabled = true; $('llmSummary').textContent = 'Выполняется строгий OpenAI-compatible test…';
    const result = await controlApi(path, {method: 'POST', body: JSON.stringify(llmPayload())});
    $('llmSummary').textContent = pretty(result);
    await loadStatus(); await refreshControl();
  } catch (error) { $('llmSummary').textContent = `LLM test failed: ${error.message}`; }
  finally { button.disabled = false; }
}
$('testLLM').onclick = () => performLLM('/api/control/llm/test', $('testLLM'));
$('activateLLM').onclick = () => performLLM('/api/control/llm/activate', $('activateLLM'));
$('resetLLM').onclick = async () => {
  try {
    const result = await controlApi('/api/control/llm/reset', {method: 'POST', body: '{}'});
    $('llmApiKey').value = '';
    $('llmSummary').textContent = pretty(result);
    await loadStatus(); await refreshControl();
  } catch (error) { $('llmSummary').textContent = error.message; }
};

function useRemoteFields() {
  $('llmBaseUrl').value = $('remoteBaseUrl').value.trim();
  $('llmModel').value = $('remoteModel').value.trim();
  $('llmApiKey').value = $('remoteApiKey').value;
}

function gatewayUpstreams() {
  const rows = {
    ollama: {name: 'Ollama', base_url: 'http://127.0.0.1:11434/v1', api_key: 'ollama', model: $('gatewayOllamaModel').value.trim(), enabled: Boolean($('gatewayOllamaModel').value.trim()), timeout_seconds: Number($('llmTimeout').value)},
    lmstudio: {name: 'LM Studio', base_url: 'http://127.0.0.1:1234/v1', api_key: '', model: $('gatewayLmStudioModel').value.trim(), enabled: Boolean($('gatewayLmStudioModel').value.trim()), timeout_seconds: Number($('llmTimeout').value)},
    vllm_cpu: {name: 'Local vLLM CPU', base_url: `http://127.0.0.1:${Number($('vllmCpuPort').value) || 8000}/v1`, api_key: $('vllmCpuGatewayApiKey').value, model: $('vllmCpuGatewayModel').value.trim(), enabled: Boolean($('vllmCpuGatewayModel').value.trim()), timeout_seconds: Number($('llmTimeout').value)},
    remote: {name: 'Remote vLLM/TGI', base_url: $('remoteBaseUrl').value.trim(), api_key: $('remoteApiKey').value, model: $('remoteModel').value.trim(), enabled: Boolean($('remoteBaseUrl').value.trim() && $('remoteModel').value.trim()), timeout_seconds: Number($('llmTimeout').value)}
  };
  const orders = {
    vllm_cpu: ['vllm_cpu','ollama','lmstudio','remote'],
    ollama: ['ollama','lmstudio','vllm_cpu','remote'],
    lmstudio: ['lmstudio','ollama','vllm_cpu','remote'],
    remote: ['remote','vllm_cpu','ollama','lmstudio']
  };
  return (orders[$('gatewayPriority').value] || orders.ollama).map(name => rows[name]).filter(row => row.enabled);
}



const VLLM_CPU_PROFILES = {
  low_ram: {model:'HuggingFaceTB/SmolLM2-135M-Instruct', max_model_len:2048, kv_cache_gb:1},
  qwen: {model:'Qwen/Qwen2.5-0.5B-Instruct', max_model_len:2048, kv_cache_gb:1}
};
function applyVllmCpuProfile() {
  const profile = VLLM_CPU_PROFILES[$('vllmCpuProfile').value];
  if (!profile) return;
  $('vllmCpuModel').value = profile.model;
  $('vllmCpuGatewayModel').value = profile.model;
  $('vllmCpuMaxLen').value = profile.max_model_len;
  $('vllmCpuKvCache').value = profile.kv_cache_gb;
  $('vllmCpuSummary').textContent = $('vllmCpuProfile').value === 'low_ram'
    ? 'Low RAM: компактная модель, контекст 2048 токенов, batch 512 и KV cache 1 GiB.'
    : 'Qwen 0.5B: memory preflight может пропустить запуск на компьютере с 8 GB RAM.';
}
if ($('vllmCpuProfile')) $('vllmCpuProfile').onchange = applyVllmCpuProfile;

function vllmCpuJobParams() {
  return {
    distro: $('vllmCpuDistro').value.trim(),
    model: $('vllmCpuModel').value.trim(),
    port: Number($('vllmCpuPort').value),
    api_key: $('vllmCpuApiKey').value,
    max_model_len: Number($('vllmCpuMaxLen').value),
    kv_cache_gb: Number($('vllmCpuKvCache').value),
    startup_timeout_seconds: 600,
    gateway_port: Number($('gatewayPort').value),
    gateway_api_key: $('gatewayApiKey').value,
    gateway_model_alias: $('gatewayModelAlias').value.trim(),
    ollama_model: $('gatewayOllamaModel').value.trim(),
    lmstudio_model: $('gatewayLmStudioModel').value.trim(),
    remote_base_url: $('remoteBaseUrl').value.trim(),
    remote_model: $('remoteModel').value.trim(),
    remote_api_key: $('remoteApiKey').value,
    timeout_seconds: Math.max(600, Number($('llmTimeout').value) || 600)
  };
}

$('vllmCpuCheck').onclick = () => {
  $('vllmCpuSummary').textContent = 'Проверяю WSL2 и локальный vLLM CPU…';
  startJob('vllm_cpu_check', {distro: $('vllmCpuDistro').value.trim()});
};
$('vllmCpuInstallWsl').onclick = () => {
  if (confirm('Windows запросит права администратора для установки WSL2. Продолжить?')) {
    $('vllmCpuSummary').textContent = 'Запускаю установщик WSL2 с правами администратора…';
    startJob('vllm_cpu_install_wsl');
  }
};
$('vllmCpuSetup').onclick = () => {
  const kv = Number($('vllmCpuKvCache').value);
  if (!Number.isInteger(kv) || kv < 1 || kv > 64) {
    $('vllmCpuSummary').textContent = 'KV cache для vLLM CPU должен быть целым числом от 1 до 64 GiB. Используйте профиль Low RAM.';
    return;
  }
  $('vllmCpuGatewayModel').value = $('vllmCpuModel').value.trim();
  $('vllmCpuGatewayApiKey').value = $('vllmCpuApiKey').value;
  $('gatewayPriority').value = 'vllm_cpu';
  $('vllmCpuSummary').textContent = 'Запущена фоновая установка настоящего vLLM CPU. Ход выполнения показан ниже в Live log.';
  startJob('vllm_cpu_setup', vllmCpuJobParams());
};
$('vllmCpuStop').onclick = () => {
  if (confirm('Остановить локальный vLLM CPU и завершить выбранную Ubuntu WSL2, чтобы освободить память vmmemWSL?')) startJob('vllm_cpu_stop', {distro: $('vllmCpuDistro').value.trim(), terminate_wsl:true});
};

$('autoGatewaySetup').onclick = async () => {
  const button = $('autoGatewaySetup');
  try {
    button.disabled = true;
    button.textContent = 'Автонастройка выполняется…';
    $('gatewaySummary').textContent = [
      '1/4 Проверяю Local vLLM CPU, Ollama, LM Studio и remote vLLM/TGI…',
      '2/4 Соберу только доступные upstream…',
      '3/4 Запущу Local Gateway…',
      '4/4 Выполню реальный chat-completions test и активирую gateway…'
    ].join('\n');
    const payload = {
      port: Number($('gatewayPort').value),
      gateway_api_key: $('gatewayApiKey').value,
      gateway_model_alias: $('gatewayModelAlias').value.trim(),
      priority: $('gatewayPriority').value,
      ollama_model: $('gatewayOllamaModel').value.trim(),
      lmstudio_model: $('gatewayLmStudioModel').value.trim(),
      vllm_cpu_base_url: `http://127.0.0.1:${Number($('vllmCpuPort').value) || 8000}/v1`,
      vllm_cpu_model: $('vllmCpuGatewayModel').value.trim(),
      vllm_cpu_api_key: $('vllmCpuGatewayApiKey').value,
      remote_base_url: $('remoteBaseUrl').value.trim(),
      remote_model: $('remoteModel').value.trim(),
      remote_api_key: $('remoteApiKey').value,
      timeout_seconds: Number($('llmTimeout').value),
      probe_timeout_seconds: 3
    };
    const result = await controlApi('/api/control/gateway/auto', {method: 'POST', body: JSON.stringify(payload)});
    $('gatewaySummary').textContent = pretty(result);
    $('llmBaseUrl').value = result.provider_status.base_url || `http://127.0.0.1:${payload.port}/v1`;
    $('llmModel').value = result.provider_status.model || payload.gateway_model_alias;
    $('llmApiKey').value = $('gatewayApiKey').value;
    $('llmSummary').textContent = pretty(result.provider_status);
    await loadStatus();
    await refreshControl();
  } catch (error) {
    $('gatewaySummary').textContent = `One-click gateway setup failed: ${error.message}`;
  } finally {
    button.disabled = false;
    button.textContent = 'Настроить Gateway и активировать LLM одной кнопкой';
  }
};

$('testRemoteLLM').onclick = async () => {
  useRemoteFields();
  await performLLM('/api/control/llm/test', $('testRemoteLLM'));
};
$('activateRemoteLLM').onclick = async () => {
  useRemoteFields();
  await performLLM('/api/control/llm/activate', $('activateRemoteLLM'));
};
$('startGateway').onclick = async () => {
  try {
    $('startGateway').disabled = true;
    $('gatewaySummary').textContent = 'Запускаю OpenAI-compatible gateway на 127.0.0.1:8080…';
    const payload = {port: Number($('gatewayPort').value), gateway_api_key: $('gatewayApiKey').value, gateway_model_alias: $('gatewayModelAlias').value.trim(), upstreams: gatewayUpstreams()};
    const result = await controlApi('/api/control/gateway/start', {method: 'POST', body: JSON.stringify(payload)});
    $('gatewaySummary').textContent = pretty(result);
    await refreshControl();
  } catch (error) { $('gatewaySummary').textContent = `Gateway start failed: ${error.message}`; }
  finally { $('startGateway').disabled = false; }
};
$('stopGateway').onclick = async () => {
  try {
    const result = await controlApi('/api/control/gateway/stop', {method: 'POST', body: '{}'});
    $('gatewaySummary').textContent = pretty(result);
    await refreshControl();
  } catch (error) { $('gatewaySummary').textContent = `Gateway stop failed: ${error.message}`; }
};
$('activateGateway').onclick = async () => {
  $('llmBaseUrl').value = `http://127.0.0.1:${Number($('gatewayPort').value) || 8080}/v1`;
  $('llmModel').value = $('gatewayModelAlias').value.trim() || 'sales-local';
  $('llmApiKey').value = $('gatewayApiKey').value;
  await performLLM('/api/control/llm/activate', $('activateGateway'));
};

async function bootstrap() {
  try {
    const session = await api('/api/control/session'); controlToken = session.control_token;
    await loadStatus();
    let attached = null;
    try { attached = await autoAttachExistingAI(); }
    catch (error) {
      renderVllmStartupState(null);
      if ($('clientProviderMessage')) $('clientProviderMessage').textContent = `Автопроверка AI не завершена: ${error.message}`;
    }
    if (attached && attached.discovery) {
      const spec = clientModeSpec();
      const row = (attached.discovery.candidates || []).find(item => item.name === spec.candidateName);
      if (row && row.ready) {
        try { await applyClientProvider({silent:true}); }
        catch (_error) { /* explicit mode remains selected; UI shows the exact failure */ }
      }
    }
    await refreshClientWorkspace();
  } catch (error) { $('health').textContent = error.message; }
}
bootstrap();
