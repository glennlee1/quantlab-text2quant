(() => {
  const $ = (selector) => document.querySelector(selector);
  const stageNames = { strategist: '策略设计 Agent', grounding: '数据契约 Agent', coder: '代码 Agent', backtester: '模拟回测 Agent', reviewer: '可靠性审查 Agent', validator: '稳健性验证 Agent' };
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let seen = 0;
  let activeRun = false;
  let currentPrompt = '';
  let confirmedAssumptions = [];
  let latestSpec = null;
  let latestCode = '';
  let configOverrides = {};
  const HISTORY_KEY = 'text2quant.research-history.v1';

  function readHistory() {
    try {
      const value = JSON.parse(window.localStorage.getItem(HISTORY_KEY) || '[]');
      return Array.isArray(value) ? value.slice(0, 8) : [];
    } catch (error) {
      return [];
    }
  }

  function renderHistory() {
    const list = $('#runHistoryList');
    if (!list) return;
    const history = readHistory();
    if (!history.length) {
      list.innerHTML = '<span class="history-empty">本次会话还没有完成的研究运行</span>';
      return;
    }
    list.innerHTML = history.map((item) => `<button class="history-row" type="button" data-history-id="${escapeHtml(item.id)}"><span class="history-status ${String(item.status || '').toLowerCase()}"></span><span class="history-main"><strong>${escapeHtml(item.name || '未命名策略')}</strong><small>${escapeHtml(item.period || '周期待确认')} · ${escapeHtml(item.validation || '待复核')}</small></span><code>${escapeHtml(item.id || '—')}</code></button>`).join('');
    list.querySelectorAll('[data-history-id]').forEach((button) => button.addEventListener('click', () => {
      const item = history.find((entry) => entry.id === button.dataset.historyId);
      if (item) loadHistoryRun(item.id);
    }));
  }

  async function loadHistoryRun(runId) {
    try {
      const response = await fetch(`/api/runs/${encodeURIComponent(runId)}`);
      if (!response.ok) throw new Error('运行记录不存在');
      const detail = await response.json();
      // A historical run must carry only its own confirmations. Otherwise a
      // confirmation entered for the currently active strategy could appear
      // against a different run loaded from history.
      const historicalConfirmations = Array.isArray(detail.confirmations)
        ? detail.confirmations
        : Array.isArray(detail.manifest?.confirmed_assumptions)
          ? detail.manifest.confirmed_assumptions
          : [];
      const historicalOverrides = detail.config_overrides && typeof detail.config_overrides === 'object'
        ? detail.config_overrides
        : detail.manifest?.config_overrides && typeof detail.manifest.config_overrides === 'object'
          ? detail.manifest.config_overrides
          : {};
      confirmedAssumptions = historicalConfirmations;
      configOverrides = historicalOverrides;
      const job = {
        job_id: detail.run_id,
        status: detail.status,
        prompt: detail.prompt || detail.manifest?.prompt || '',
        events: detail.events || [],
        data: detail.data || {},
        error: detail.error || null,
        confirmations: historicalConfirmations,
        config_overrides: historicalOverrides,
      };
      seen = 0;
      if ($('#traceList')) $('#traceList').innerHTML = '';
      consume(job);
      if (window.text2quantApi) window.text2quantApi.showToast(`已载入运行 ${runId}`);
    } catch (error) {
      if (window.text2quantApi) window.text2quantApi.showToast(`无法载入运行：${error.message || error}`);
    }
  }

  async function hydrateHistory() {
    try {
      const response = await fetch('/api/runs?limit=8');
      if (!response.ok) return;
      const payload = await response.json();
      const serverRuns = Array.isArray(payload.runs) ? payload.runs : [];
      if (!serverRuns.length) return;
      const current = readHistory();
      const merged = [...serverRuns.map((item) => ({
        id: item.run_id,
        name: item.strategy_name || item.strategy_type || '自然语言策略',
        period: item.period?.start && item.period?.end ? `${item.period.start} 至 ${item.period.end}` : item.period?.preset || '周期待确认',
        validation: item.review_overall || item.backtest_status || '待复核',
        status: item.review_overall === 'BLOCK' ? 'blocked' : item.status,
      })), ...current];
      const deduped = [];
      const seenIds = new Set();
      merged.forEach((item) => { if (item.id && !seenIds.has(item.id)) { seenIds.add(item.id); deduped.push(item); } });
      try { window.localStorage.setItem(HISTORY_KEY, JSON.stringify(deduped.slice(0, 8))); } catch (error) { /* local history is optional */ }
      renderHistory();
    } catch (error) {
      // The UI remains usable when the server-side history endpoint is unavailable.
    }
  }

  function rememberRun(job) {
    if (!job || !['completed', 'failed'].includes(job.status)) return;
    const id = job.job_id || job.id;
    if (!id) return;
    const spec = job.data?.spec || {};
    const period = spec.backtest_period || {};
    const range = period.start && period.end ? `${period.start} 至 ${period.end}` : period.preset || '周期待确认';
    const validation = job.data?.review?.overall || job.data?.spec_validation?.overall || (job.status === 'failed' ? '失败' : '待复核');
    const current = readHistory().filter((item) => item.id !== id);
    current.unshift({ id, name: spec.strategy_name || spec.strategy_type || '自然语言策略', period: range, validation, status: validation === 'BLOCK' ? 'blocked' : job.status });
    try { window.localStorage.setItem(HISTORY_KEY, JSON.stringify(current.slice(0, 8))); } catch (error) { /* local history is optional */ }
    renderHistory();
  }

  renderHistory();
  hydrateHistory();
  window.text2quantHistory = {
    clear() {
      try { window.localStorage.removeItem(HISTORY_KEY); } catch (error) { /* local history is optional */ }
      renderHistory();
      if (window.text2quantApi) window.text2quantApi.showToast('最近运行已清除');
    },
  };

  function formatDate(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
  }

  function updatePeriodFromPreset() {
    const preset = $('#periodPreset');
    const start = $('#periodStart');
    const end = $('#periodEnd');
    if (!preset || !start || !end || preset.value === 'custom') return;
    const years = Number.parseInt(preset.value, 10);
    if (!Number.isFinite(years)) return;
    const endDate = new Date(`${end.value || '2026-12-23'}T00:00:00`);
    endDate.setFullYear(endDate.getFullYear() - years);
    start.value = formatDate(endDate);
    const hint = $('#periodHint');
    if (hint) hint.textContent = `已选择近 ${years} 年，${start.value} 至 ${end.value}`;
  }

  function selectedPeriod() {
    return {
      period_preset: $('#periodPreset')?.value || '10y',
      period_start: $('#periodStart')?.value || null,
      period_end: $('#periodEnd')?.value || null,
    };
  }

  function setConfigValue(id, value) {
    const node = $(`#${id}`);
    if (node && value !== undefined && value !== null) node.value = String(value);
  }

  function populateConfigForm(spec = latestSpec) {
    if (!spec || Object.keys(configOverrides).length) return;
    const execution = spec.execution || {};
    const fees = execution.fees || {};
    const period = spec.backtest_period || {};
    const derived = spec.derived_parameters || {};
    const universe = Array.isArray(spec.universe) ? spec.universe.map((item) => item?.symbol || item?.name).filter(Boolean) : [];
    setConfigValue('configUniverse', universe.join(', '));
    setConfigValue('configPeriodPreset', period.preset || $('#periodPreset')?.value || '10y');
    setConfigValue('configPeriodStart', period.start || $('#periodStart')?.value || '');
    setConfigValue('configPeriodEnd', period.end || $('#periodEnd')?.value || '');
    setConfigValue('configLookback', spec.lookback || 20);
    const frequency = derived.rebalance_frequency || (String(spec.rebalance || '').includes('周') ? '1wk' : String(spec.rebalance || '').includes('月') ? '1mo' : '1d');
    setConfigValue('configRebalance', frequency);
    setConfigValue('configMaxWeight', derived.default_max_position_weight ?? 0.5);
    setConfigValue('configCommission', fees.commission_rate ?? 0.0003);
    setConfigValue('configSlippage', execution.slippage ?? 0.0005);
    setConfigValue('configFillTime', execution.fill_time || 'next_open');
    setConfigValue('configBenchmark', spec.benchmark || '');
    const cash = $('#configAllowCash');
    if (cash) cash.checked = (spec.risk_controls || []).some((item) => String(item).includes('允许空仓'));
    const tPlusOne = $('#configTPlusOne');
    if (tPlusOne) tPlusOne.checked = Boolean(execution.t_plus_one);
    configOverrides = {};
    const state = $('#configEditorState');
    if (state) state.textContent = '当前规格';
  }

  function readConfigForm() {
    const symbols = String($('#configUniverse')?.value || '').split(',').map((item) => item.trim().toUpperCase()).filter(Boolean);
    const period = {
      preset: $('#configPeriodPreset')?.value || '10y',
      start: $('#configPeriodStart')?.value || null,
      end: $('#configPeriodEnd')?.value || null,
    };
    const numberValue = (id, fallback) => {
      const value = Number.parseFloat($(`#${id}`)?.value);
      return Number.isFinite(value) ? value : fallback;
    };
    return {
      universe: symbols,
      backtest_period: period,
      lookback: Math.max(1, Math.round(numberValue('configLookback', 20))),
      rebalance_frequency: $('#configRebalance')?.value || '1wk',
      max_position_weight: Math.min(1, Math.max(0, numberValue('configMaxWeight', 0.5))),
      benchmark: String($('#configBenchmark')?.value || '').trim(),
      allow_cash: Boolean($('#configAllowCash')?.checked),
      execution: {
        fill_time: $('#configFillTime')?.value || 'next_open',
        t_plus_one: Boolean($('#configTPlusOne')?.checked),
        slippage: Math.min(1, Math.max(0, numberValue('configSlippage', 0.0005))),
        fees: { commission_rate: Math.min(1, Math.max(0, numberValue('configCommission', 0.0003))) },
      },
    };
  }

  function syncPeriodControls(period) {
    if (!period) return;
    setConfigValue('periodPreset', period.preset || '10y');
    setConfigValue('periodStart', period.start || '');
    setConfigValue('periodEnd', period.end || '');
    const hint = $('#periodHint');
    if (hint && period.start && period.end) hint.textContent = `配置已应用，${period.start} 至 ${period.end}`;
  }

  function openConfigEditor() {
    const panel = $('#configEditorPanel');
    if (!panel) return;
    populateConfigForm(latestSpec);
    panel.hidden = false;
    panel.scrollIntoView({behavior: 'smooth', block: 'center'});
    window.setTimeout(() => $('#configUniverse')?.focus(), 250);
  }

  function saveConfig({run = false} = {}) {
    if (!latestSpec && !currentPrompt) {
      window.text2quantApi?.showToast('请先运行策略，让 Agent 生成可编辑配置');
      return;
    }
    configOverrides = readConfigForm();
    syncPeriodControls(configOverrides.backtest_period);
    const state = $('#configEditorState');
    if (state) state.textContent = '已保存，待重新生成';
    window.text2quantApi?.showToast('配置已保存，将作为下一次策略生成的覆盖项');
    if (run && currentPrompt) window.text2quantTransport?.run({prompt: currentPrompt, confirmations: confirmedAssumptions});
  }

  window.text2quantConfig = {
    refresh: () => populateConfigForm(),
    save: saveConfig,
    getOverrides: () => ({...configOverrides}),
  };

  $('#periodPreset')?.addEventListener('change', updatePeriodFromPreset);
  $('#periodStart')?.addEventListener('change', () => {
    const hint = $('#periodHint');
    if (hint) hint.textContent = `自定义周期，${$('#periodStart').value} 至 ${$('#periodEnd').value}`;
    if ($('#periodPreset')) $('#periodPreset').value = 'custom';
  });
  $('#periodEnd')?.addEventListener('change', () => {
    const hint = $('#periodHint');
    if (hint) hint.textContent = `自定义周期，${$('#periodStart').value} 至 ${$('#periodEnd').value}`;
    if ($('#periodPreset')) $('#periodPreset').value = 'custom';
  });

  function renderSpec(spec) {
    if (!spec) return;
    latestSpec = spec;
    populateConfigForm(spec);
    const strip = $('#assumptionStrip');
    const assumptions = [...(Array.isArray(spec.assumptions) ? spec.assumptions : []), spec.rebalance, spec.execution?.t_plus_one ? 'T+1' : 'T+0'].filter(Boolean).slice(0, 4);
    if (strip) {
      strip.innerHTML = `<span class="assumption-label">已识别假设</span>${assumptions.map((x) => `<span class="assumption-pill">${escapeHtml(x)}</span>`).join('')}<button class="text-button" type="button" data-action="edit-assumptions">查看并编辑</button>`;
      strip.querySelector('[data-action="edit-assumptions"]')?.addEventListener('click', openConfigEditor);
    }
    const title = $('#promptTitle');
    if (title && spec.strategy_name) title.textContent = spec.strategy_name;
    const preview = $('#specPreview');
    if (preview) {
      const asText = (value) => {
        if (value === undefined || value === null || value === '') return '待确认';
        if (typeof value === 'string') return value;
        return JSON.stringify(value, null, 0);
      };
      const universe = (Array.isArray(spec.universe) ? spec.universe : []).map((item) => item?.name || item?.symbol).filter(Boolean);
      const derived = Object.entries(spec.derived_parameters || {}).map(([key, value]) => `${key}=${asText(value)}`);
      const features = [...(Array.isArray(spec.signal_features) ? spec.signal_features : []).map((item) => asText(item)), ...derived].filter(Boolean).slice(0, 6);
      const questions = (Array.isArray(spec.open_questions) ? spec.open_questions : []).map((item) => asText(item)).filter(Boolean).slice(0, 3);
      preview.innerHTML = `<div class="spec-preview-head"><span>量化化后的策略规格</span><b>${escapeHtml(spec.strategy_type || '待识别策略')}</b></div><p class="spec-normalized">${escapeHtml(asText(spec.normalized_strategy || spec.objective))}</p><div class="spec-grid"><div><small>标的范围</small><strong>${escapeHtml(universe.length ? universe.join(' · ') : '等待用户指定')}</strong></div><div><small>信号与调仓</small><strong>${escapeHtml(asText(spec.signal_logic))}</strong></div><div><small>组合构建</small><strong>${escapeHtml(asText(spec.portfolio_construction || spec.rebalance))}</strong></div><div><small>成交口径</small><strong>${escapeHtml(asText(spec.execution?.fill_time || 'next_open'))} · ${spec.execution?.t_plus_one ? 'T+1' : 'T+0'}</strong></div></div>${features.length ? `<div class="spec-tags">${features.map((item) => `<span>${escapeHtml(item)}</span>`).join('')}</div>` : ''}${questions.length ? `<div class="spec-questions"><div class="spec-questions-label"><small>需要你确认</small><button class="text-button spec-confirm-link" type="button" data-action="jump-confirmations">填写确认</button></div>${questions.map((item) => `<span>${escapeHtml(item)}</span>`).join('')}</div>` : ''}`;
      const jumpButton = preview.querySelector('[data-action="jump-confirmations"]');
      const confirmationPanel = $('#confirmationPanel');
      jumpButton?.addEventListener('click', () => {
        confirmationPanel?.scrollIntoView({behavior: 'smooth', block: 'center'});
        window.setTimeout(() => preview.querySelector('[data-confirmation-index]')?.focus(), 250);
      });
      preview.hidden = false;
    }
  }

  function renderCode(code, path) {
    const editor = $('#codeEditor');
    if (code) latestCode = code;
    if (editor && code && document.querySelector('.code-tab.active')?.dataset.file !== 'config') editor.textContent = code;
    const title = $('#codeTitle');
    if (title && path) title.textContent = `策略代码 · ${path.split('\\').slice(-1)[0]}`;
  }

  function renderResearchContract(job) {
    const contract = $('#researchContract');
    if (!contract) return;
    const spec = job?.data?.spec;
    if (!spec) {
      contract.hidden = true;
      // A new run starts without a StrategySpec. Clear the previous run's
      // confirmation form so stale assumptions cannot be edited or submitted
      // while the new plan is still being generated.
      const confirmationPanel = $('#confirmationPanel');
      if (confirmationPanel) confirmationPanel.hidden = true;
      return;
    }
    const validation = job.data?.spec_validation || spec.spec_validation || {};
    const review = job.data?.review || {};
    const fingerprint = spec.strategy_spec_fingerprint || validation.fingerprint || '—';
    const plan = spec.validation_plan || '待补充样本外验证';
    const period = spec.backtest_period || {};
    const oos = period.out_of_sample_start && period.out_of_sample_end ? ` · OOS ${period.out_of_sample_start} 至 ${period.out_of_sample_end}` : '';
    const execution = spec.execution || {};
    const frequency = spec.data_frequency || '频率待确认';
    const fill = execution.fill_time || '成交时点待确认';
    const settlement = execution.t_plus_one ? 'T+1' : 'T+0';
    const status = validation.overall || review.overall || 'WARN';
    const statusText = status === 'PASS' ? '可进入回测' : status === 'BLOCK' ? '需要修复' : '需要复核';
    const title = $('#contractTitle');
    const statusNode = $('#contractStatus');
    const fingerprintNode = $('#contractFingerprint');
    const validationNode = $('#contractValidation');
    const benchmarkNode = $('#contractBenchmark');
    const executionNode = $('#contractExecution');
    if (title) title.textContent = spec.strategy_name || spec.strategy_type || '研究契约';
    if (statusNode) { statusNode.textContent = statusText; statusNode.className = `contract-status ${status.toLowerCase()}`; }
    if (fingerprintNode) fingerprintNode.textContent = fingerprint;
    if (validationNode) validationNode.textContent = `${plan}${oos}`;
    if (benchmarkNode) benchmarkNode.textContent = spec.benchmark || '待确认基准';
    if (executionNode) executionNode.textContent = `${frequency} · ${fill} · ${settlement}`;
    contract.hidden = false;
    const workflow = { plan: true, ground: Boolean(spec.data_requirements?.length), execute: job.data?.backtest?.status && !['WAITING_CONFIRMATION', 'BLOCKED'].includes(job.data.backtest.status), validate: Boolean(job.data?.review), revisit: Boolean((spec.open_questions || []).length || (job.data?.review?.warnings || []).length) };
    document.querySelectorAll('[data-workflow]').forEach((node) => node.classList.toggle('complete', Boolean(workflow[node.dataset.workflow])));
    renderConfirmationPanel(job);
  }

  function defaultConfirmation(question) {
    const text = String(question || '');
    if (text.includes('持仓') || text.includes('权重')) return '接受当前默认的等权配置和仓位约束';
    if (text.includes('样本外') || text.includes('基准')) return '接受当前验证计划，运行前再复核样本外区间和基准';
    if (text.includes('代码') || text.includes('标的')) return '接受当前已识别标的，代码映射由数据阶段再次检查';
    return '接受当前策略规格中的默认值';
  }

  function renderConfirmationPanel(job) {
    const panel = $('#confirmationPanel');
    const list = $('#confirmationQuestions');
    if (!panel || !list) return;
    const spec = job?.data?.spec;
    const questions = Array.isArray(spec?.open_questions) ? spec.open_questions.filter(Boolean) : [];
    if (!questions.length) {
      panel.hidden = true;
      return;
    }
    const existing = Array.isArray(job?.confirmations) && job.confirmations.length ? job.confirmations : confirmedAssumptions;
    if (existing.length) confirmedAssumptions = existing;
    const isConfirmed = confirmedAssumptions.length > 0;
    list.innerHTML = questions.map((question, index) => {
      const value = isConfirmed ? (confirmedAssumptions[index] || `接受当前默认值：${defaultConfirmation(question)}`) : '';
      return `<div class="confirmation-question"><label for="confirmation-${index}">${escapeHtml(question)}</label><input id="confirmation-${index}" data-confirmation-index="${index}" type="text" value="${escapeHtml(value)}" placeholder="留空即接受：${escapeHtml(defaultConfirmation(question))}" ${isConfirmed ? 'disabled' : ''}></div>`;
    }).join('');
    const state = $('#confirmationState');
    if (state) {
      state.textContent = isConfirmed ? '已确认' : '等待确认';
      state.className = `confirmation-state${isConfirmed ? ' confirmed' : ''}`;
    }
    const confirmButton = $('#confirmSpecButton');
    if (confirmButton) { confirmButton.textContent = isConfirmed ? '已确认当前研究口径' : '确认当前研究口径'; confirmButton.disabled = isConfirmed; }
    panel.hidden = false;
  }

  function collectConfirmations() {
    const specQuestions = [...document.querySelectorAll('[data-confirmation-index]')];
    confirmedAssumptions = specQuestions.map((input) => {
      const question = input.closest('.confirmation-question')?.querySelector('label')?.textContent || '研究口径';
      const answer = input.value.trim() || defaultConfirmation(question);
      return `${question}。用户选择：${answer}`;
    });
    const state = $('#confirmationState');
    if (state) { state.textContent = '已确认'; state.className = 'confirmation-state confirmed'; }
    const button = $('#confirmSpecButton');
    if (button) { button.textContent = '已确认当前研究口径'; button.disabled = true; }
    document.querySelectorAll('[data-confirmation-index]').forEach((input) => { input.disabled = true; });
    if (window.text2quantApi) window.text2quantApi.showToast('研究口径已确认，可以继续回测');
    return confirmedAssumptions;
  }

  function renderEquityChart(backtest) {
    const chart = $('#equityChart');
    const empty = $('#equityEmpty');
    const legend = $('#equityLegend');
    if (!chart || !empty) return;
    const source = backtest?.equity_series || backtest?.equity_curve || backtest?.equity || [];
    const rows = (Array.isArray(source) ? source : [])
      .map((row, index) => typeof row === 'number' ? {date: String(index + 1), strategy: row} : {...row, date: row?.date || row?.timestamp || row?.time || String(index + 1)})
      .filter((row) => Number.isFinite(Number(row?.strategy ?? row?.value)));
    rows.forEach((row) => { if (row.strategy === undefined) row.strategy = row.value; });
    if (rows.length < 2) {
      chart.hidden = true;
      if (legend) legend.hidden = true;
      empty.hidden = false;
      return;
    }
    const strategyBase = Number(rows[0].strategy) || 1;
    const benchmarkBase = Number(rows[0].benchmark) || strategyBase;
    const points = rows.map((row) => ({
      date: String(row.date || ''),
      strategy: (Number(row.strategy) / strategyBase) * 100,
      benchmark: Number.isFinite(Number(row.benchmark)) ? (Number(row.benchmark) / benchmarkBase) * 100 : null,
    }));
    const values = points.flatMap((row) => [row.strategy, row.benchmark].filter((value) => value !== null));
    let min = Math.min(...values);
    let max = Math.max(...values);
    if (!Number.isFinite(min) || !Number.isFinite(max)) return;
    if (max - min < 1) { min -= 1; max += 1; }
    const left = 55, right = 780, top = 18, bottom = 220;
    const x = (index) => left + (index / Math.max(points.length - 1, 1)) * (right - left);
    const y = (value) => bottom - ((value - min) / (max - min)) * (bottom - top);
    const path = (key) => {
      let output = '';
      let started = false;
      points.forEach((row, index) => {
        if (!Number.isFinite(Number(row[key]))) { started = false; return; }
        output += `${started ? 'L' : 'M'} ${x(index).toFixed(2)} ${y(row[key]).toFixed(2)} `;
        started = true;
      });
      return output.trim();
    };
    const benchmarkPath = points.some((row) => row.benchmark !== null)
      ? `<path class="line-path benchmark-path" d="${path('benchmark')}"/>`
      : '';
    const grid = [0, 1, 2, 3].map((index) => {
      const value = max - ((max - min) * index / 3);
      const yy = y(value).toFixed(2);
      return `<line x1="${left}" x2="${right}" y1="${yy}" y2="${yy}"/><text x="8" y="${(Number(yy) + 4).toFixed(2)}">${value.toFixed(0)}</text>`;
    }).join('');
    const labels = [0, Math.floor((points.length - 1) / 2), points.length - 1]
      .filter((index, position, valuesAt) => valuesAt.indexOf(index) === position)
      .map((index) => `<text x="${x(index).toFixed(2)}" y="248" text-anchor="middle">${escapeHtml(points[index].date.slice(0, 7))}</text>`)
      .join('');
    chart.innerHTML = `<defs><linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#16846d" stop-opacity=".22"/><stop offset="100%" stop-color="#16846d" stop-opacity="0"/></linearGradient></defs><g class="chart-grid">${grid}</g><path class="area-path" d="${path('strategy')} L ${x(points.length - 1).toFixed(2)} ${bottom} L ${left} ${bottom} Z"/><path class="line-path strategy-path" d="${path('strategy')}"/>${benchmarkPath}<circle class="chart-end" cx="${x(points.length - 1).toFixed(2)}" cy="${y(points[points.length - 1].strategy).toFixed(2)}" r="4"/>${points[points.length - 1].benchmark !== null ? `<circle class="benchmark-end" cx="${x(points.length - 1).toFixed(2)}" cy="${y(points[points.length - 1].benchmark).toFixed(2)}" r="3"/>` : ''}${labels}`;
    chart.hidden = false;
    if (legend) legend.hidden = false;
    empty.hidden = true;
  }

  function renderMetrics(backtest) {
    const chartTitle = $('#equityEmptyTitle');
    const chartText = $('#equityEmptyText');
    const chartCaption = $('#equityChartCaption');
    const resultId = document.querySelector('.result-id');
    if (resultId) resultId.textContent = backtest?.run_id || (backtest ? '未生成结果' : '尚未运行');
    if (!backtest) {
      renderEquityChart(null);
      if (chartTitle) chartTitle.textContent = '等待回测数据';
      if (chartText) chartText.textContent = '先选择回测周期并运行策略。未生成真实曲线前不会显示示意数据。';
      if (chartCaption) chartCaption.textContent = '完成回测后显示策略与基准';
      return;
    }
    const m = backtest?.metrics || {};
    if (!Object.keys(m).length) {
      renderEquityChart(backtest);
      document.querySelectorAll('.metric-card strong').forEach((node) => { node.textContent = '—'; });
      document.querySelectorAll('.metric-card small').forEach((node) => { node.textContent = backtest.status === 'WAITING_CONFIRMATION' ? '等待允许本地回测' : '暂无指标'; });
      if (chartTitle) chartTitle.textContent = backtest.status === 'WAITING_CONFIRMATION' ? '等待允许本地回测' : '等待回测数据';
      if (chartText) chartText.textContent = backtest.status === 'WAITING_CONFIRMATION' ? '当前策略尚未执行。勾选“允许本地执行策略代码”后才会生成真实结果。' : '回测没有返回可绘制的权益序列。';
      if (chartCaption) chartCaption.textContent = '尚未生成结果';
      return;
    }
    const cards = document.querySelectorAll('.metric-card');
    renderEquityChart(backtest);
    const values = [
      [`${Number(m.total_return_pct ?? 0).toFixed(2)}%`, `年化 ${Number(m.cagr_pct ?? 0).toFixed(2)}%`],
      [`${Number(m.max_drawdown_pct ?? 0).toFixed(2)}%`, '相对历史高点'],
      [Number(m.sharpe ?? 0).toFixed(2), '每日收益，0% 无风险利率'],
      ['—', '等待完整成交明细'],
    ];
    cards.forEach((card, i) => {
      const strong = card.querySelector('strong');
      const small = card.querySelector('small');
      if (strong) strong.textContent = values[i][0];
      if (small) small.textContent = values[i][1];
      if (i === 1 && strong) strong.classList.add('negative');
    });
    if (chartTitle) chartTitle.textContent = '回测指标已返回';
    if (chartText) chartText.textContent = '曲线已按所选周期绘制策略与等权基准。';
    if (chartCaption) {
      const coverage = backtest.coverage || {};
      chartCaption.textContent = coverage.start && coverage.end ? `${coverage.start} 至 ${coverage.end}` : '真实数据';
    }
    if (resultId && backtest?.run_id) resultId.textContent = backtest.run_id;
  }

  function renderReview(review) {
    if (!review) return;
    const pane = $('#reliabilityPane');
    if (!pane) return;
    const overall = review.overall || 'WARN';
    const score = review.score ?? '—';
    pane.innerHTML = `<div class="reliability-header ${overall.toLowerCase()}"><span class="reliability-score">${escapeHtml(score)}</span><div><strong>可靠性评分 · ${overall === 'PASS' ? '通过' : overall === 'BLOCK' ? '阻断' : '需复核'}</strong><p>以下检查由规则 Agent、本地 Codex 和 StrategySpec 门禁合并生成。</p></div></div><div class="checks-grid">${(review.checks || []).map((c) => { const state = c.status === 'PASS' ? 'pass' : c.status === 'BLOCK' ? 'block' : 'warn'; return `<div class="check-row ${state}"><span>${c.status === 'PASS' ? '✓' : c.status === 'BLOCK' ? '×' : '!'}</span><div><strong>${escapeHtml(c.name)}</strong><small>${escapeHtml(c.evidence)}<br/>${escapeHtml(c.recommendation)}</small></div><b>${c.status === 'PASS' ? '通过' : c.status === 'BLOCK' ? '阻断' : '关注'}</b></div>`; }).join('')}</div>`;
  }

  function consume(job) {
    if (!job) return;
    if (job.prompt) currentPrompt = job.prompt;
    if (job.config_overrides && typeof job.config_overrides === 'object' && Object.keys(job.config_overrides).length) configOverrides = job.config_overrides;
    if (job.events) {
      job.events.slice(seen).forEach((event) => {
        if (window.text2quantApi) window.text2quantApi.addAgentEvent({title: stageNames[event.stage] || event.stage, detail: event.message, status: event.status === 'completed' ? 'done' : event.status === 'failed' || event.status === 'blocked' ? 'error' : 'active', time: new Date(event.time).toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'})});
      });
      seen = job.events.length;
    }
    renderSpec(job.data?.spec);
    renderResearchContract(job);
    renderCode(job.data?.code, job.data?.strategy_path);
    renderMetrics(job.data?.backtest);
    renderReview(job.data?.review);
    if (job.status === 'completed' || job.status === 'failed') rememberRun(job);
  }

  window.text2quantTransport = {
    async run({ prompt, confirmations = [] }) {
      if (activeRun) return null;
      activeRun = true;
      seen = 0;
      const execute = Boolean($('#executeToggle')?.checked);
      const demo = !execute;
      const period = selectedPeriod();
      const button = $('#runButton');
      const traceList = $('#traceList');
      if (button) {
        button.disabled = true;
        button.innerHTML = '<span class="spinner"></span> Agent 运行中';
      }
      if (traceList) traceList.innerHTML = '';
      if (window.text2quantApi) window.text2quantApi.setRunState('running', 'Agent 运行中');
      try {
        if (prompt !== currentPrompt) {
          confirmedAssumptions = [];
          configOverrides = {};
        }
        if (Array.isArray(confirmations) && confirmations.length) confirmedAssumptions = confirmations;
        currentPrompt = prompt;
        if (Object.keys(configOverrides).length) configOverrides = {...configOverrides, backtest_period: period};
        const response = await fetch('/api/jobs', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({prompt, demo, execute, confirmations: confirmedAssumptions, config_overrides: configOverrides, ...period})});
        if (!response.ok) throw new Error(`任务创建失败 ${response.status}`);
        const created = await response.json();
        let done = false;
        const deadline = Date.now() + 15 * 60 * 1000;
        while (!done) {
          if (Date.now() > deadline) throw new Error('任务运行超过 15 分钟，已停止轮询。请查看本地 Codex 日志');
          const item = await fetch(`/api/jobs/${created.job_id}`).then((r) => r.json());
          consume(item);
          done = item.status === 'completed' || item.status === 'failed';
          if (!done) await new Promise((resolve) => setTimeout(resolve, 850));
        }
        const final = await fetch(`/api/jobs/${created.job_id}`).then((r) => r.json());
        consume(final);
        rememberRun(final);
        if (window.text2quantApi) window.text2quantApi.renderRun({status: final.status === 'completed' ? 'done' : 'error', error: final.error ? {message: final.error} : null});
        if (window.text2quantApi) window.text2quantApi.showToast(final.status === 'completed' ? '多 Agent 研究闭环已完成' : '研究任务失败，请查看轨迹');
        return final;
      } finally {
        activeRun = false;
        if (button) {
          button.disabled = false;
          button.innerHTML = '<span class="play-icon">▶</span>再次运行';
        }
      }
    },
  };

  $('#confirmSpecButton')?.addEventListener('click', collectConfirmations);
  $('#confirmAndRunButton')?.addEventListener('click', () => {
    const confirmations = confirmedAssumptions.length ? confirmedAssumptions : collectConfirmations();
    const toggle = $('#executeToggle');
    if (toggle) toggle.checked = true;
    if (!currentPrompt) {
      if (window.text2quantApi) window.text2quantApi.showToast('请先运行一次策略，让 Agent 生成待确认条件');
      return;
    }
    window.text2quantTransport.run({prompt: currentPrompt, confirmations});
  });
  $('#saveConfigButton')?.addEventListener('click', () => window.text2quantConfig?.save());
  document.querySelectorAll('.code-tab').forEach((tab) => tab.addEventListener('click', () => {
    const file = tab.dataset.file || 'strategy';
    const editorWrap = $('#editorWrap');
    const configPanel = $('#configEditorPanel');
    if (file === 'config') {
      if (editorWrap) editorWrap.hidden = true;
      if (configPanel) configPanel.hidden = false;
      window.text2quantConfig?.refresh();
    } else {
      if (editorWrap) editorWrap.hidden = false;
      if (configPanel) configPanel.hidden = true;
      if (file === 'strategy' && latestCode && $('#codeEditor')) $('#codeEditor').textContent = latestCode;
    }
  }));
  document.querySelectorAll('[data-action="edit-assumptions"]').forEach((button) => button.addEventListener('click', openConfigEditor));
  $('#resetConfigButton')?.addEventListener('click', () => {
    configOverrides = {};
    populateConfigForm(latestSpec);
    window.text2quantApi?.showToast('已恢复当前策略规格');
  });
  $('#applyConfigButton')?.addEventListener('click', () => {
    const toggle = $('#executeToggle');
    if (toggle) toggle.checked = true;
    window.text2quantConfig?.save({run: true});
  });
})();
