(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const toast = (message) => {
    const node = $('#toast');
    node.textContent = message;
    node.classList.add('visible');
    window.clearTimeout(toast.timer);
    toast.timer = window.setTimeout(() => node.classList.remove('visible'), 2400);
  };

  const traceList = $('#traceList');
  const runState = $('#runState');
  const runButton = $('#runButton');
  const traceTimer = $('#traceTimer');
  const initialTrace = traceList.innerHTML;

  function setRunState(state, label) {
    runState.innerHTML = `<span class="state-dot ${state}"></span>${label}`;
  }

  function renderTrace(event = {}) {
    const item = document.createElement('li');
    item.className = `trace-item ${event.status || 'active'}`;
    const marker = event.status === 'done' ? '✓' : event.status === 'error' ? '!' : '<span class="spinner"></span>';
    item.innerHTML = `<span class="trace-marker">${marker}</span><div><strong>${event.title || '运行步骤'}</strong><span>${event.detail || '处理中'}</span></div><time>${event.time || '现在'}</time>`;
    traceList.appendChild(item);
    traceList.scrollTop = traceList.scrollHeight;
  }

  async function demoRun() {
    if (runButton.disabled) return;
    runButton.disabled = true;
    runButton.innerHTML = '<span class="spinner"></span> 正在运行';
    setRunState('running', '运行中');
    traceList.innerHTML = '';
    const steps = [
      { title: '解析需求', detail: '识别标的、调仓频率、总收益与成交口径', time: '00:01' },
      { title: '校验数据集', detail: '检查交易日、折算事件、分红与重复行', time: '00:04' },
      { title: '生成策略', detail: '写入 etf_rotation.py，静态检查通过', time: '00:08' },
      { title: '执行回测', detail: 'AKQuant · 2,566 个交易日 · 5 个标的', time: '00:12' },
    ];
    for (const step of steps) {
      renderTrace({ ...step, status: 'active' });
      await new Promise((resolve) => window.setTimeout(resolve, 430));
      const last = traceList.lastElementChild;
      last.classList.remove('active');
      last.classList.add('done');
      last.querySelector('.trace-marker').textContent = '✓';
    }
    renderTrace({ title: '生成可靠性报告', detail: '通过数据完整性与未来函数检查，发现 2 项关注项', time: '完成', status: 'done' });
    setRunState('', '已完成');
    runButton.disabled = false;
    runButton.innerHTML = '<span class="play-icon">▶</span>再次运行';
    toast('回测完成，结果与可靠性报告已更新');
  }

  runButton.addEventListener('click', () => {
    const transport = window.text2quantTransport;
    if (transport && typeof transport.run === 'function') {
      transport.run({ prompt: $('#promptInput').value }).catch((error) => {
        toast(`运行失败：${error.message || error}`);
        setRunState('', '失败');
        runButton.disabled = false;
      });
      return;
    }
    demoRun();
  });

  $$('.code-tab').forEach((tab) => tab.addEventListener('click', () => {
    $$('.code-tab').forEach((node) => { node.classList.remove('active'); node.setAttribute('aria-selected', 'false'); });
    tab.classList.add('active'); tab.setAttribute('aria-selected', 'true');
    const file = tab.dataset.file;
    const editor = $('#codeEditor');
    if (file === 'config') editor.innerHTML = '<span class="punct">{</span>\n  <span class="key">&quot;broker_profile&quot;</span>: <span class="str">&quot;cn_stock_standard&quot;</span>,\n  <span class="key">&quot;t_plus_one&quot;</span>: <span class="bool">true</span>,\n  <span class="key">&quot;slippage&quot;</span>: <span class="num">0.0002</span>,\n  <span class="key">&quot;start_time&quot;</span>: <span class="str">&quot;2016-06-01&quot;</span>,\n  <span class="key">&quot;end_time&quot;</span>: <span class="str">&quot;2026-12-23&quot;</span>\n<span class="punct">}</span>';
    else if (file === 'manifest') editor.innerHTML = '<span class="key">dataset_id</span>: <span class="str">&quot;rotation_bundle_v3&quot;</span>\n<span class="key">source</span>: <span class="str">&quot;local-parquet&quot;</span>\n<span class="key">price_for_fill</span>: <span class="str">&quot;raw&quot;</span>\n<span class="key">price_for_signal</span>: <span class="str">&quot;total_return&quot;</span>\n<span class="key">corporate_actions</span>: <span class="num">12</span>\n<span class="key">quality_status</span>: <span class="str">&quot;verified_with_warnings&quot;</span>';
    else editor.innerHTML = '<span class="kw">class</span> <span class="type">GeneratedStrategy</span>(<span class="type">Strategy</span>):\n    <span class="str">&quot;&quot;&quot;由自然语言策略规格生成，信号和成交时点分离。&quot;&quot;&quot;</span>\n    <span class="kw">def</span> <span class="fn">on_bar</span>(<span class="self">self</span>, bar: <span class="type">Bar</span>):\n        <span class="cm"># 只使用当前及历史数据，成交时点单独处理</span>\n        <span class="kw">if</span> <span class="self">self</span>.is_rebalance_day(bar.timestamp):\n            signal_value = <span class="self">self</span>.compute_signal(bar.symbol)\n            <span class="self">self</span>.apply_position(signal_value, fill_time=<span class="str">&quot;next_open&quot;</span>)\n        <span class="self">self</span>.risk_guard(max_drawdown=<span class="num">0.20</span>)';
    }));

  $$('.result-tab').forEach((tab) => tab.addEventListener('click', () => {
    $$('.result-tab').forEach((node) => { node.classList.remove('active'); node.setAttribute('aria-selected', 'false'); });
    tab.classList.add('active'); tab.setAttribute('aria-selected', 'true');
    const selected = tab.dataset.resultTab;
    ['summary', 'trades', 'reliability'].forEach((name) => $(`#${name}Pane`).classList.toggle('hidden', name !== selected));
  }));

  $$('[data-action]').forEach((button) => button.addEventListener('click', () => {
    const action = button.dataset.action;
    if (action === 'clear-trace') { traceList.innerHTML = initialTrace; toast('已恢复本次运行轨迹'); }
    else if (action === 'open-logs') toast('日志面板将在 FastAPI 接入后打开');
    else if (action === 'open-git') toast('Git 历史接口：GET /api/projects/{id}/commits');
    else if (action === 'edit-assumptions') toast('可编辑交易口径、数据口径与验证窗口');
    else if (action === 'clear-history' && window.text2quantHistory) window.text2quantHistory.clear();
    else if (action === 'download-trades') toast('成交明细导出已准备');
    else if (action === 'export') toast('结果导出接口：GET /api/runs/{run_id}/report');
  }));

  window.text2quantApi = {
    setRunState,
    addAgentEvent: renderTrace,
    showToast: toast,
    renderRun(result = {}) {
      setRunState('', result.status === 'error' ? '失败' : '已完成');
      if (result.status === 'error') renderTrace({ title: '回测失败', detail: result.error?.message || '请查看完整日志', status: 'error' });
    },
  };
})();
