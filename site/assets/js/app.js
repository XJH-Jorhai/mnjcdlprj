/* =====================================================================
   8-bit SAR ADC 工程看板 · 渲染脚本（零依赖、零构建）
   全部内容来自 data/project_status.json；行为级曲线额外读取
   project.metricsSummary 指向的 sim/outputs/metrics_summary.json。
   前端代码无需随项目进度修改 —— 只改 JSON。
   ===================================================================== */
(function () {
  'use strict';

  var DATA_URL = 'data/project_status.json';

  /* ---------------- 状态词表（JSON 里写 key，这里决定显示） ---------------- */
  var STAGE_STATUS = {
    done: { label: '已完成', cls: 'good', icon: 'check' },
    running: { label: '进行中', cls: 'warn', icon: 'clock' },
    pending: { label: '待测试', cls: '', icon: 'circle' }
  };
  var MODULE_FLOW = ['pending', 'presim', 'integrated'];
  var MODULE_STATUS = {
    pending: { label: '待启动', cls: '', icon: 'circle' },
    presim: { label: '前仿中', cls: 'warn', icon: 'clock' },
    integrated: { label: '已联调', cls: 'good', icon: 'check' },
    presim_pass: { label: '前仿通过', cls: 'good', icon: 'check' },
    lvs_pass: { label: '版图LVS通过', cls: 'good', icon: 'check' },
    pex_signoff: { label: 'PEX签核', cls: 'good', icon: 'shield' },
    blocked: { label: '受阻', cls: 'bad', icon: 'alert' }
  };
  var SPEC_STATUS = {
    pending: { label: '待验证', cls: '', icon: 'circle' },
    running: { label: '仿真中', cls: 'warn', icon: 'clock' },
    pass: { label: '达标', cls: 'good', icon: 'check' },
    fail: { label: '未达标', cls: 'bad', icon: 'x' }
  };
  var GATE_STATUS = {
    pending: { label: '未开始', cls: '', icon: 'circle' },
    active: { label: '进行中', cls: 'warn', icon: 'clock' },
    done: { label: '已完成', cls: 'good', icon: 'check' },
    signed: { label: '已签核', cls: 'good', icon: 'check' }
  };
  var ROLE_VAR = {
    role_a: 'var(--role-a)', role_b: 'var(--role-b)', role_c: 'var(--role-c)',
    top: 'var(--role-top)', behavioral: 'var(--role-behavioral)'
  };
  var SHORT_TO_ID = { A: 'role_a', B: 'role_b', C: 'role_c' };

  /* ---------------- 图标 ---------------- */
  var ICONS = {
    check: '<path d="M5 12.5l4.2 4.2L19 7"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    circle: '<circle cx="12" cy="12" r="8" stroke-dasharray="3 3"/>',
    alert: '<path d="M12 3l9.5 17h-19z"/><path d="M12 10v4.5M12 17.5v.5"/>',
    shield: '<path d="M12 3l7.5 3v5.5c0 4.6-3.2 8.2-7.5 9.5-4.3-1.3-7.5-4.9-7.5-9.5V6z"/><path d="M8.5 12.2l2.4 2.4 4.6-4.8"/>',
    zoom: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M11 8v6M8 11h6"/>',
    image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="M20.5 16l-5-5-9 8.5"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    ext: '<path d="M14 4h6v6M20 4l-9 9M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    box: '<path d="M3 7.5L12 3l9 4.5v9L12 21l-9-4.5z"/><path d="M3 7.5l9 4.5 9-4.5M12 12v9"/>',
    pointer: '<path d="M9 3v10.5l-2.3-2.3a1.6 1.6 0 0 0-2.3 2.3L9.5 19A5 5 0 0 0 13 20.5h1.5a5 5 0 0 0 5-5V11a1.5 1.5 0 0 0-3 0v-.5a1.5 1.5 0 0 0-3 0V10a1.5 1.5 0 0 0-3 0V3a1.5 1.5 0 0 0-3 0z"/>'
  };
  function icon(name, extra) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"' +
      (extra ? ' ' + extra : '') + '>' + (ICONS[name] || '') + '</svg>';
  }

  /* ---------------- 工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  // 允许 JSON 文本中用 `反引号` 标出代码
  function rich(s) { return esc(s).replace(/`([^`]+)`/g, '<code>$1</code>'); }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function isNum(v) { return typeof v === 'number' && isFinite(v); }
  function val(v) { return v && typeof v === 'object' ? v.value : v; }
  function pmOf(v) { return v && typeof v === 'object' ? v.pm : null; }
  function badge(map, key, extraLabel) {
    var s = map[key] || map.pending || { label: key, cls: '', icon: 'circle' };
    return '<span class="badge ' + s.cls + '">' + icon(s.icon) + esc(extraLabel || s.label) + '</span>';
  }
  function roleColor(id) { return ROLE_VAR[id] || 'var(--role-top)'; }
  function roleChip(id, label) {
    return '<span class="role-chip"><span class="role-dot" style="--rc:' + roleColor(id) + '"></span>' + esc(label) + '</span>';
  }

  var D = null;      // project_status.json
  var MS = null;     // metrics_summary.json（可选）
  var MOD = {};      // module id → module

  function base() { return (D.project && D.project.assetBase != null) ? D.project.assetBase : '../'; }
  function asset(p) {
    if (!p) return '#';
    if (/^(https?:)?\/\//.test(p) || /^data:/.test(p)) return p;
    return base() + String(p).replace(/^\.?\//, '');
  }
  function repoUrl() { return (D.project.repoUrl || '').replace(/\/+$/, ''); }
  function blob(p) { return repoUrl() ? repoUrl() + '/blob/' + (D.project.defaultBranch || 'main') + '/' + p : asset(p); }
  function tree(p) { return repoUrl() ? repoUrl() + '/tree/' + (D.project.defaultBranch || 'main') + '/' + p : asset(p); }
  // 仓库内 Markdown 若已列入 documents，则在站内文档中心打开
  function docHref(p) {
    if (p && p === D.project.netlist) return 'netlist.html';
    var d = (D.documents || []).filter(function (x) { return x.path === p; })[0];
    return d ? 'docs.html?doc=' + encodeURIComponent(d.id) : null;
  }
  function branchUrl(b) { return repoUrl() && /^[\w.\-\/]+$/.test(b || '') ? repoUrl() + '/tree/' + b : null; }

  /* ---------------- 指标判定 ---------------- */
  var OP_SYM = { '>=': '≥', '>': '>', '<=': '≤', '<': '<' };
  function targetFor(metric, stageId) {
    if (!metric.target) return null;
    var t = { op: metric.target.op, value: metric.target.value };
    if (metric.targetByStage && metric.targetByStage[stageId] != null) t.value = metric.targetByStage[stageId];
    return t;
  }
  function meets(t, v) {
    if (!t || !isNum(v)) return null;
    switch (t.op) {
      case '>=': return v >= t.value;
      case '>': return v > t.value;
      case '<=': return v <= t.value;
      case '<': return v < t.value;
    }
    return null;
  }
  function targetText(metric) {
    if (metric.targetText) return metric.targetText;
    if (!metric.target) return '—';
    return (OP_SYM[metric.target.op] || metric.target.op) + ' ' + metric.target.value;
  }
  // 返回 { v, pm, auto }；Walden FoM 未填写时自动计算
  function stageValue(stage, metric) {
    var raw = stage[metric.key];
    var v = val(raw);
    if (isNum(v)) return { v: v, pm: pmOf(raw), auto: false };
    if (metric.auto === 'walden') {
      var p = val(stage.power_uW), e = val(stage.enob), fs = val(stage.fs_Hz) || D.project.fs_Hz || 1e6;
      if (isNum(p) && isNum(e)) return { v: (p * 1e-6) / (fs * Math.pow(2, e)) * 1e12, pm: null, auto: true };
    }
    return { v: null, pm: null, auto: false };
  }
  function fmt(v, digits) { return isNum(v) ? v.toFixed(digits == null ? 2 : digits) : '—'; }

  /* =====================================================================
     Hero
     ===================================================================== */
  function renderHero() {
    var p = D.project;
    var week = p.currentWeek || 1, weeks = p.totalWeeks || 4;
    var gates = D.gates || [];
    var signed = gates.filter(function (g) { return g.status === 'signed' || g.status === 'done'; }).length;
    var active = gates.filter(function (g) { return g.status === 'active'; })[0];

    var latest = null;
    (D.stages || []).forEach(function (s) {
      var e = val(s.enob);
      if (isNum(e)) latest = { stage: s, v: e, pm: pmOf(s.enob) };
    });
    var roleMods = (D.modules || []).filter(function (m) { return m.id !== 'top'; });
    var passIdx = MODULE_FLOW.indexOf('integrated');
    var modPassed = roleMods.filter(function (m) { return MODULE_FLOW.indexOf(m.status) >= passIdx; }).length;
    var decs = sortedDecisions();

    var segs = '', labels = '';
    for (var w = 1; w <= weeks; w++) {
      var g = gates.filter(function (x) { return x.week === w; })[0];
      var cls = w < week ? 'past' : (w === week ? 'now' : '');
      var fill = '';
      if (w === week && g) {
        var t = taskStats(g, 'all');
        fill = ' style="--fill:' + Math.max(8, t.total ? Math.round(100 * t.done / t.total) : 0) + '%"';
      }
      segs += '<div class="seg ' + cls + '"' + fill + '></div>';
      labels += '<div class="' + (w === week ? 'now' : '') + '">第 ' + w + ' 周' + (g ? '<span class="wk-g"> · ' + esc(shortGate(g)) + '</span>' : '') + '</div>';
    }

    var specs = (p.keySpecs || []).map(function (k) {
      return '<div><dt>' + esc(k.label) + '</dt><dd>' + esc(k.value) + '</dd></div>';
    }).join('');

    var repoPath = repoUrl().replace(/^https?:\/\/(www\.)?github\.com\//, '');

    return '' +
      '<section class="hero" id="hero"><div class="wrap">' +
      '<div class="hero-grid"><div>' +
      '<p class="eyebrow">' + esc(p.name) + '</p>' +
      '<h1>' + esc(p.title || p.name) + '</h1>' +
      (p.course ? '<p class="subtitle">' + esc(p.course) + '</p>' : '') +
      '<div class="hero-badges">' +
      '<span class="stage-badge"><span class="pulse"></span>Week ' + esc(week) + ' · ' + esc(p.currentStage || '') + '</span>' +
      '<span class="chip-dark">' + icon('box') + esc(p.process) + '</span>' +
      (repoUrl() ? '<a class="chip-dark" href="' + esc(repoUrl()) + '" target="_blank" rel="noopener">' + icon('ext') + esc(repoPath || 'GitHub') + '</a>' : '') +
      (p.lastUpdated ? '<span class="chip-dark">更新于 ' + esc(p.lastUpdated) + '</span>' : '') +
      '</div>' +
      (specs ? '<dl class="spec-strip">' + specs + '</dl>' : '') +
      '<div class="week-track" style="--weeks:' + weeks + '"><div class="bar">' + segs + '</div><div class="labels">' + labels + '</div></div>' +
      '</div>' +
      '<div class="hero-tiles">' +
      tile('最新 ENOB', latest ? fmt(latest.v, 2) : '—', 'bit', latest ? latest.stage.label : '暂无数据') +
      tile('已完成阶段', signed, '/ ' + gates.length, active ? '当前：' + shortGate(active) : '') +
      tile('已接入整机前仿', modPassed, '/ ' + roleMods.length, '角色 A · B · C') +
      tile('工程决策', decs.length, '条', decs[0] ? '最近：' + decs[0].id : '') +
      '</div></div></div></section>';
  }
  function tile(label, value, unit, foot) {
    return '<div class="tile"><div class="label">' + esc(label) + '</div><div class="value tnum">' + esc(value) +
      (unit ? '<small>' + esc(unit) + '</small>' : '') + '</div>' + (foot ? '<div class="foot">' + esc(foot) + '</div>' : '') + '</div>';
  }
  function shortGate(g) { return (g.title || g.id || '').replace(/^Gate\s*\d+\s*[·:：-]\s*/, ''); }

  /* =====================================================================
     模块 1：行为级与前仿指标
     ===================================================================== */
  function renderOverview() {
    var stages = D.stages || [], metrics = D.metrics || [];
    var flow = stages.map(function (s, i) {
      return '<div class="stage-step ' + esc(s.status) + '"><div class="idx">STAGE ' + (i + 1) + '</div>' +
        '<div class="name">' + esc(s.label) + '</div>' + badge(STAGE_STATUS, s.status) +
        (s.sub ? '<div class="sub">' + esc(s.sub) + '</div>' : '') + '</div>';
    }).join('');

    var head = '<tr><th scope="col" style="text-align:left">指标</th>' + stages.map(function (s) {
      return '<th scope="col">' + esc(s.label) + '<span class="th-sub">' + esc(s.sub || '') + '</span></th>';
    }).join('') + '<th scope="col" class="target">设计目标</th></tr>';

    var body = metrics.map(function (m) {
      var cells = stages.map(function (s) {
        var r = stageValue(s, m);
        if (!isNum(r.v)) {
          if (s.status === 'pending' || s.status === 'running') {
            return '<td><span class="pending-pill">' + (s.status === 'running' ? '测试中' : '待测试') + '</span></td>';
          }
          return '<td><span class="na" title="该阶段不评估此项">—</span></td>';
        }
        var ok = meets(targetFor(m, s.id), r.v);
        var cls = ok === true ? 'pass' : ok === false ? 'fail' : '';
        var ic = ok === true ? icon('check') : ok === false ? icon('x') : '';
        var tip = ok === true ? '达标' : ok === false ? '未达标' : '';
        return '<td class="' + (cls ? 'cell-' + cls : '') + '"><span class="mval ' + cls + '" title="' + tip + '">' + ic + fmt(r.v, m.digits) +
          (isNum(r.pm) ? '<span class="pm">± ' + fmt(r.pm, m.digits) + '</span>' : '') +
          (r.auto ? '<span class="auto" title="由 平均功耗 / (fs · 2^ENOB) 自动计算">auto</span>' : '') +
          '</span>' + (tip ? '<span class="sr-only">（' + tip + '）</span>' : '') + '</td>';
      }).join('');
      return '<tr><th scope="row">' + esc(m.label) + '<span class="unit">' + esc(m.unit || '') + '</span></th>' + cells +
        '<td class="target">' + esc(targetText(m)) + '</td></tr>';
    }).join('');

    var notes = stages.filter(function (s) { return s.note; }).map(function (s) {
      return '<span><b>' + esc(s.label) + '：</b>' + rich(s.note) + '</span>';
    }).join('');

    return '' +
      '<section id="overview"><div class="wrap">' +
      sectionHead('01', '行为级与前仿指标', '整机动态指标取 TT 27 °C 长记录。静态非线性采用分段阶梯区间上界，详见报告。') +
      '<div class="stage-flow">' + flow + '</div>' +
      '<div class="metrics-layout">' +
      '<div class="card"><div class="table-scroll"><table class="metrics"><thead>' + head + '</thead><tbody>' + body + '</tbody></table></div>' +
      '<div class="legend-line"><span class="mval pass">' + icon('check') + '达标</span><span class="mval fail">' + icon('x') + '未达标</span>' +
      '<span><span class="pending-pill">待测试</span></span><span><span class="na">—</span>&nbsp;该阶段不评估</span>' +
      '<span><span class="mval"><span class="auto">auto</span></span>&nbsp;FoM 自动计算</span></div>' +
      (notes ? '<div class="legend-line">' + notes + '</div>' : '') +
      '<div class="sync-line" id="sync-line">' + icon('clock') + '<span>正在比对 metrics_summary.json …</span></div>' +
      '</div>' +
      '<div class="card chart-card"><p class="chart-title">ENOB 演进</p><p class="chart-sub">各阶段 ENOB 与前仿目标</p>' +
      '<div id="enob-chart"></div></div>' +
      '</div></div></section>';
  }
  function sectionHead(num, title, desc, right) {
    return '<div class="section-head"><div><h2><span class="num">' + num + '</span>' + esc(title) + '</h2>' +
      (desc ? '<p>' + rich(desc) + '</p>' : '') + '</div>' + (right || '') + '</div>';
  }

  function drawEnobChart() {
    var host = $('#enob-chart');
    if (!host) return;
    var stages = D.stages || [];
    var enobMetric = (D.metrics || []).filter(function (m) { return m.key === 'enob'; })[0] || { digits: 2 };
    var pts = stages.map(function (s, i) {
      var r = stageValue(s, enobMetric);
      return { i: i, s: s, v: r.v, pm: r.pm };
    });
    var refs = [];
    var seen = {};
    stages.forEach(function (s) {
      var t = targetFor(enobMetric, s.id);
      if (t && !seen[t.value]) { seen[t.value] = 1; refs.push({ v: t.value, label: (s.id === 'postsim' ? '后仿 ≥ ' : '前仿 ≥ ') + t.value }); }
    });
    var vals = pts.filter(function (p) { return isNum(p.v); }).map(function (p) { return p.v; }).concat(refs.map(function (r) { return r.v; }));
    var lo = Math.floor((Math.min.apply(null, vals.concat([7.0])) - 0.15) * 5) / 5;
    var hi = Math.ceil((Math.max.apply(null, vals.concat([8.0])) + 0.15) * 5) / 5;

    var W = 340, H = 250, m = { l: 40, r: 14, t: 16, b: 44 };
    var iw = W - m.l - m.r, ih = H - m.t - m.b;
    var n = Math.max(1, stages.length);
    var x = function (i) { return m.l + iw * (i + 0.5) / n; };
    var y = function (v) { return m.t + ih * (1 - (v - lo) / (hi - lo)); };
    var ticks = niceTicks(lo, hi, 5);
    var s = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="各阶段 ENOB 演进">';
    ticks.forEach(function (t) {
      s += '<line class="gridline" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y(t) + '" y2="' + y(t) + '"/>' +
        '<text class="tick" x="' + (m.l - 6) + '" y="' + (y(t) + 4) + '" text-anchor="end">' + t.toFixed(1) + '</text>';
    });
    refs.forEach(function (r) {
      s += '<line class="ref ref-good" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + y(r.v) + '" y2="' + y(r.v) + '"/>' +
        '<text class="ref-label" x="' + (W - m.r) + '" y="' + (y(r.v) - 4) + '" text-anchor="end">' + esc(r.label) + '</text>';
    });
    s += '<line class="axisline" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + (m.t + ih) + '" y2="' + (m.t + ih) + '"/>';
    var have = pts.filter(function (p) { return isNum(p.v); });
    if (have.length > 1) {
      s += '<path class="series" d="' + have.map(function (p, k) { return (k ? 'L' : 'M') + x(p.i) + ',' + y(p.v); }).join('') + '"/>';
    }
    pts.forEach(function (p) {
      var cx = x(p.i);
      var lab = esc(p.s.short || p.s.label);
      s += '<text class="tick" x="' + cx + '" y="' + (H - m.b + 18) + '" text-anchor="middle">' + lab + '</text>';
      if (isNum(p.v)) {
        if (isNum(p.pm) && p.pm > 0) {
          s += '<line class="series" x1="' + cx + '" x2="' + cx + '" y1="' + y(p.v + p.pm) + '" y2="' + y(p.v - p.pm) + '"/>';
        }
        s += '<circle class="marker" cx="' + cx + '" cy="' + y(p.v) + '" r="5"/>' +
          '<text class="val-label" x="' + cx + '" y="' + (y(p.v) - 11) + '" text-anchor="middle">' + fmt(p.v, 2) + '</text>';
      } else {
        s += '<text class="tick" x="' + cx + '" y="' + (m.t + ih - 8) + '" text-anchor="middle" style="fill:var(--ink-3)">待测试</text>';
      }
      s += '<rect x="' + (cx - iw / n / 2) + '" y="' + m.t + '" width="' + (iw / n) + '" height="' + ih + '" fill="transparent" data-i="' + p.i + '"/>';
    });
    s += '</svg>';
    host.innerHTML = s;
    $all('rect[data-i]', host).forEach(function (r) {
      var p = pts[+r.getAttribute('data-i')];
      var t = targetFor(enobMetric, p.s.id);
      bindTip(r, function () {
        return '<div><b>' + esc(p.s.label) + '</b></div><div><span class="k">ENOB </span><b>' +
          (isNum(p.v) ? fmt(p.v, 2) + (isNum(p.pm) ? ' ± ' + fmt(p.pm, 2) : '') + ' bit' : '待测试') + '</b></div>' +
          (t ? '<div class="k">目标 ' + OP_SYM[t.op] + ' ' + t.value + ' bit</div>' : '');
      });
    });
  }

  /* 与 metrics_summary.json 的一致性校验（只读比对，不覆盖 JSON 中的值） */
  function syncCheck() {
    var line = $('#sync-line');
    if (!line) return;
    var src = D.project.metricsSummary;
    if (!MS) {
      line.className = 'sync-line';
      line.innerHTML = icon('circle') + '<span>未能读取 ' + (src ? '<code>' + esc(src) + '</code>' : 'metrics_summary.json') + '，跳过行为级数据一致性校验。</span>';
      return;
    }
    var checks = [];
    try {
      var f = MS.ideal_fft.N1024_M293;
      checks.push(['ideal', 'sndr', f.SNDR_dB], ['ideal', 'sfdr', f.SFDR_dB], ['ideal', 'enob', f.ENOB]);
      var mm = MS.sweeps.mismatch, st = MS.static;
      var k = mm.sigma_cu.indexOf(st.sigma_cu);
      if (k >= 0) checks.push(['nonideal', 'enob', mm.mean_ENOB[k]]);
      checks.push(['nonideal', 'dnl', Math.max(Math.abs(st.DNL_min), Math.abs(st.DNL_max))]);
      checks.push(['nonideal', 'inl', Math.max(Math.abs(st.INL_min), Math.abs(st.INL_max))]);
    } catch (e) { /* 结构变化时只校验能读到的项 */ }
    var bad = [];
    var n = 0;
    checks.forEach(function (c) {
      var stage = (D.stages || []).filter(function (s) { return s.id === c[0]; })[0];
      var metric = (D.metrics || []).filter(function (m) { return m.key === c[1]; })[0];
      if (!stage || !metric || !isNum(c[2])) return;
      n++;
      var mine = val(stage[c[1]]);
      var tol = 0.5 * Math.pow(10, -(metric.digits == null ? 2 : metric.digits)) + 1e-9;
      if (!isNum(mine) || Math.abs(mine - c[2]) > tol) {
        bad.push(stage.label + ' ' + metric.label + '：看板 ' + (isNum(mine) ? mine : '空') + ' / 仿真 ' + fmt(c[2], metric.digits));
      }
    });
    if (bad.length) {
      line.className = 'sync-line warn';
      line.innerHTML = icon('alert') + '<span>有 ' + bad.length + ' 项与 <code>' + esc(src) + '</code> 不一致：' + esc(bad.join('；')) + '</span>';
    } else {
      line.className = 'sync-line ok';
      line.innerHTML = icon('check') + '<span>行为级 ' + n + ' 项数值与 <a href="' + esc(asset(src)) + '" target="_blank" rel="noopener"><code>' + esc(src) + '</code></a> 一致' +
        (MS.seed != null ? '（seed ' + esc(MS.seed) + '）' : '') + '。</span>';
    }
  }

  /* =====================================================================
     模块 2：系统架构 + 接口宪法
     ===================================================================== */
  // 框图几何（viewBox 1000 × 450）。模块内容来自 JSON，位置固定在这里。
  var BLOCKS = {
    role_a: { x: 150, y: 76, w: 260, h: 130 },
    role_b: { x: 590, y: 76, w: 260, h: 130 },
    role_c: { x: 355, y: 286, w: 290, h: 120 }
  };
  var WIRES = [
    { sig: 'pre', d: 'M4,101 H148', lx: 78, ly: 101, text: 'pre' },
    { sig: 'vip, vin', d: 'M4,141 H148', lx: 78, ly: 141, text: 'vip / vin' },
    { sig: 'vtop_p, vtop_n', d: 'M410,141 H588', lx: 500, ly: 141, text: 'vtop_p / vtop_n' },
    { sig: 'outp, outn', d: 'M800,206 V346 H647', lx: 800, ly: 276, text: 'outp / outn' },
    { sig: 'eval', d: 'M620,286 V208', lx: 620, ly: 246, text: 'eval' },
    { sig: 'smp', d: 'M385,286 V208', lx: 385, ly: 246, text: 'smp' },
    { sig: 'bpp[6:0], bpn[6:0]', d: 'M355,336 H250 V208', lx: 250, ly: 270, text: 'bpp / bpn[6:0]' },
    { sig: 'clk', d: 'M4,366 H353', lx: 120, ly: 366, text: 'clk' },
    { sig: 'rst', d: 'M4,392 H353', lx: 200, ly: 392, text: 'rst' },
    { sig: 'd[7:0]', d: 'M645,380 H996', lx: 880, ly: 380, text: 'd[7:0]' }
  ];

  function renderArchitecture() {
    return '' +
      '<section id="architecture"><div class="wrap">' +
      sectionHead('02', '系统架构与接口', '点击模块查看工程目录、端口和指标。悬停连线可查看信号极性与时序。') +
      '<div class="card diagram-card"><div class="diagram-hint">' + icon('pointer', 'width="15" height="15"') + '点击模块或顶层外框查看详情；悬停连线查看极性，点击连线定位到接口表</div>' + diagramSvg() + '</div>' +
      '<div class="card detail-card" id="module-detail" aria-live="polite"></div>' +
      '<div class="card iface-card">' +
      '<div class="iface-tools"><div><h3>跨模块信号接口表</h3><span class="small muted">ABC 前仿基线 · 真实器件端口及外部激励' +
      (docHref('docs/TEAM_PLAN_AND_SPEC.md') ? ' · <a href="' + esc(docHref('docs/TEAM_PLAN_AND_SPEC.md')) + '">查看完整接口契约 →</a>' : '') + '</span></div>' +
      '<label class="search">' + icon('search') + '<span class="sr-only">筛选信号</span><input id="iface-search" type="search" placeholder="筛选信号 / 极性 / 时序…"></label></div>' +
      '<div class="table-scroll"><table class="plain iface"><thead><tr><th>信号</th><th>方向</th><th>电平与有效极性</th><th>时序与功能</th></tr></thead><tbody id="iface-body"></tbody></table></div>' +
      renderDomains() +
      '</div></div></section>';
  }

  function sideLabel(s) {
    var id = SHORT_TO_ID[s];
    return id ? '<span class="role-dot" style="--rc:' + roleColor(id) + '"></span>&nbsp;' + esc(s) : esc(s);
  }
  function renderIfaceRows(q) {
    var body = $('#iface-body');
    if (!body) return;
    q = (q || '').trim().toLowerCase();
    var rows = (D.interfaces || []).filter(function (r) {
      if (!q) return true;
      return [r.signal, r.from, r.to, r.level, r.timing].join(' ').toLowerCase().indexOf(q) >= 0;
    });
    body.innerHTML = rows.length ? rows.map(function (r) {
      return '<tr data-sig="' + esc(r.signal) + '"><td class="sig">' + esc(r.signal) + '</td>' +
        '<td class="flow">' + sideLabel(r.from) + '<span class="arrow">→</span>' + sideLabel(r.to) + '</td>' +
        '<td>' + rich(r.level) + '</td><td>' + rich(r.timing) + '</td></tr>';
    }).join('') : '<tr><td colspan="4" class="empty">没有匹配的信号</td></tr>';
  }
  function renderDomains() {
    var d = D.powerDomains || [];
    if (!d.length) return '';
    return '<div class="domains">' + d.map(function (x) {
      return '<div class="domain"><b>' + esc(x.domain) + '</b><code>' + esc(x.nets) + '</code><div class="muted small" style="margin-top:4px">' + rich(x.users) + '</div></div>';
    }).join('') + '</div>';
  }

  function diagramSvg() {
    var top = MOD.top;
    var s = '<svg class="arch" viewBox="0 0 1000 450" role="group" aria-label="SAR ADC 系统框图">' +
      '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
      '<path class="arrowhead" d="M0,1 L10,5 L0,9 z"/></marker></defs>';
    // 顶层外框（lib_top）
    s += '<g class="block top-frame" data-mod="top" tabindex="0" role="button" aria-label="顶层集成 sar_adc_8b" style="--rc:' + roleColor('top') + '">' +
      '<rect class="frame-hit" x="20" y="36" width="960" height="400" rx="14"/>' +
      '<rect class="frame" x="20" y="36" width="960" height="400" rx="14"/>' +
      '<text class="frame-label" x="22" y="24">' + esc(top ? (top.nameEn + ' · ' + top.lib.replace(/^cadence\//, '')) : 'Top Integration · lib_top') + '</text>' +
      (top ? statusDot(top.status, 976, 20, 'end') : '') +
      '</g>';
    // 连线
    WIRES.forEach(function (w) {
      var tw = w.text.length * 7 + 14;
      s += '<g class="sig" data-sig="' + esc(w.sig) + '" tabindex="0" role="button" aria-label="信号 ' + esc(w.sig) + '">' +
        '<path class="wire" d="' + w.d + '" marker-end="url(#arr)"/>' +
        '<path class="wire-hit" d="' + w.d + '"/>' +
        '<g class="w-label"><rect x="' + (w.lx - tw / 2) + '" y="' + (w.ly - 10) + '" width="' + tw + '" height="20" rx="4"/>' +
        '<text x="' + w.lx + '" y="' + (w.ly + 4) + '" text-anchor="middle">' + esc(w.text) + '</text></g></g>';
    });
    // 模块
    Object.keys(BLOCKS).forEach(function (id) {
      var b = BLOCKS[id], m = MOD[id];
      if (!m) return;
      var lines = String(m.nameEn || m.name).split(/\s\+\s/);
      var l1 = lines[0], l2 = lines.length > 1 ? '+ ' + lines.slice(1).join(' + ') : '';
      s += '<g class="block" data-mod="' + id + '" tabindex="0" role="button" aria-label="' + esc(m.role + ' ' + m.name) + '" style="--rc:' + roleColor(id) + '">' +
        '<rect class="body" x="' + b.x + '" y="' + b.y + '" width="' + b.w + '" height="' + b.h + '" rx="10"/>' +
        '<rect class="stripe" x="' + b.x + '" y="' + (b.y + 12) + '" width="5" height="' + (b.h - 24) + '" rx="2.5"/>' +
        '<text class="b-title" x="' + (b.x + 20) + '" y="' + (b.y + 28) + '">' + esc(l1) + '</text>' +
        (l2 ? '<text class="b-title" x="' + (b.x + 20) + '" y="' + (b.y + 47) + '">' + esc(l2) + '</text>' : '') +
        '<text class="b-sub" x="' + (b.x + 20) + '" y="' + (b.y + (l2 ? 70 : 52)) + '">' + esc(m.role + ' · ' + m.name) + '</text>' +
        '<text class="b-lib" x="' + (b.x + 20) + '" y="' + (b.y + b.h - 16) + '">' + esc(m.lib) + '</text>' +
        statusDot(m.status, b.x + b.w - 14, b.y + b.h - 16, 'end') +
        '</g>';
    });
    s += '</svg>';
    return s;
  }
  function statusDot(status, x, y, anchor) {
    var st = MODULE_STATUS[status] || MODULE_STATUS.pending;
    var color = st.cls === 'good' ? 'var(--good)' : st.cls === 'warn' ? 'var(--warn)' : st.cls === 'bad' ? 'var(--bad)' : 'var(--idle)';
    var tw = st.label.length * 11.5;
    var dx = anchor === 'end' ? x - tw - 12 : x;
    return '<circle class="st-dot" cx="' + dx + '" cy="' + (y - 4) + '" r="4.5" fill="' + color + '"/>' +
      '<text class="b-sub" x="' + (dx + 9) + '" y="' + y + '">' + esc(st.label) + '</text>';
  }

  function renderModuleDetail(id) {
    var m = MOD[id];
    var host = $('#module-detail');
    if (!host || !m) return;
    $all('svg.arch g.block').forEach(function (g) { g.classList.toggle('selected', g.getAttribute('data-mod') === id); });

    var cur = MODULE_FLOW.indexOf(m.status);
    var stepper = '<div class="stepper" aria-label="模块状态">' + MODULE_FLOW.map(function (k, i) {
      var cls = i < cur ? 'on' : i === cur ? 'cur' : '';
      if (cur === 0 && i === 0) cls = 'cur';
      return '<div class="s ' + cls + '"><i></i>' + esc(MODULE_STATUS[k].label) + '</div>';
    }).join('') + '</div>';

    var bUrl = branchUrl(m.branch);
    var specs = m.specs || [];
    var passed = specs.filter(function (s) { return s.status === 'pass'; }).length;

    var ports = (m.ports || []).length ? '<div class="table-scroll"><table class="plain"><thead><tr><th>端口</th><th>方向</th><th>极性 / 说明</th></tr></thead><tbody>' +
      m.ports.map(function (p) {
        var dir = String(p.dir || '').toLowerCase();
        var dl = { 'in': 'in', 'out': 'out', 'supply': 'pwr', 'inout': 'io' }[dir] || dir;
        return '<tr><td class="mono" style="white-space:nowrap;font-weight:600">' + esc(p.name) + '</td><td><span class="dir ' + esc(dir) + '">' + esc(dl) + '</span></td><td>' + rich(p.desc) + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '<div class="empty">尚未填写端口（modules[].ports）</div>';

    var specTable = specs.length ? '<div class="table-scroll"><table class="plain"><thead><tr><th>验收指标</th><th>目标</th><th>实测</th><th>状态</th></tr></thead><tbody>' +
      specs.map(function (s) {
        return '<tr><td><div class="spec-item">' + rich(s.item) + '</div>' + (s.method ? '<div class="spec-method">' + rich(s.method) + '</div>' : '') + '</td>' +
          '<td class="spec-target">' + rich(s.target) + '</td><td class="tnum">' + (s.measured != null && s.measured !== '' ? rich(s.measured) : '<span class="na">—</span>') + '</td>' +
          '<td>' + badge(SPEC_STATUS, s.status) + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '<div class="empty">尚未填写验收指标（modules[].specs）</div>';

    var decs = sortedDecisions().filter(function (d) { return (d.roles || []).indexOf(id) >= 0; });
    var decHtml = decs.length ? '<ul class="tasks">' + decs.map(function (d) {
      return '<li>' + icon('check') + '<span><a href="#adr-' + esc(d.id) + '" class="mono">' + esc(d.id) + '</a> ' + esc(d.title) + '</span></li>';
    }).join('') + '</ul>' : '<div class="small muted">暂无</div>';

    host.innerHTML = '<div class="detail-grid"><div class="detail-left">' +
      '<div class="detail-head"><div class="top">' + roleChip(id, m.role) + badge(MODULE_STATUS, m.status) + '</div>' +
      '<h3>' + esc(m.name) + '</h3><div class="en">' + esc(m.nameEn || '') + '</div>' +
      (m.summary ? '<p class="small muted" style="margin:8px 0 0">' + rich(m.summary) + '</p>' : '') +
      '<dl class="kv">' +
      '<dt>负责人</dt><dd>' + (m.owner ? esc(m.owner) : '<span class="na">待认领</span>') + '</dd>' +
      '<dt>工程目录</dt><dd><a class="mono" href="' + esc(tree(m.lib)) + '" target="_blank" rel="noopener">' + esc(m.lib) + '</a></dd>' +
      '<dt>Git 分支</dt><dd>' + (bUrl ? '<a class="mono" href="' + esc(bUrl) + '" target="_blank" rel="noopener">' + esc(m.branch) + '</a>' : '<span class="mono">' + esc(m.branch) + '</span>') + '</dd>' +
      (m.assetsDir ? '<dt>证据归档</dt><dd><a class="mono" href="' + esc(tree(m.assetsDir.replace(/\/$/, ''))) + '" target="_blank" rel="noopener">' + esc(m.assetsDir) + '</a></dd>' : '') +
      '</dl></div>' +
      '<div class="detail-body">' +
      '<h4>模块状态</h4>' + stepper +
      ((m.subckts || []).length ? '<h4>网表子电路（端口顺序）</h4>' + m.subckts.map(function (c) {
        return c.split(/\s*·\s*/).map(function (part) {
          var nm = /^(\w+)\s*\(/.exec(part);
          return nm && D.project.netlist
            ? '<a class="subckt" href="netlist.html#sub-' + esc(nm[1]) + '" title="在网表浏览器中查看 ' + esc(nm[1]) + '">' + esc(part) + '</a>'
            : '<code class="subckt">' + esc(part) + '</code>';
        }).join('');
      }).join('') : '') +
      '<h4>相关工程决策</h4>' + decHtml +
      '</div></div>' +
      '<div class="detail-right detail-body">' +
      '<h4>冻结端口与极性</h4>' + ports +
      '<h4><span>前仿检查项</span><span class="badge ' + (specs.length && passed === specs.length ? 'good' : '') + '">' + passed + ' / ' + specs.length + ' 达标</span></h4>' + specTable +
      '</div></div>';
  }

  function highlightSignal(sig, scroll) {
    $all('svg.arch g.sig').forEach(function (g) { g.classList.toggle('hl', g.getAttribute('data-sig') === sig); });
    var search = $('#iface-search');
    if (search && search.value) { search.value = ''; renderIfaceRows(''); }
    var row = null;
    $all('#iface-body tr').forEach(function (tr) {
      var on = tr.getAttribute('data-sig') === sig;
      tr.classList.toggle('hl', on);
      if (on) row = tr;
    });
    if (scroll && row) row.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  function bindArchitecture() {
    var svg = $('svg.arch');
    if (!svg) return;
    function pick(g) { renderModuleDetail(g.getAttribute('data-mod')); }
    $all('g.block', svg).forEach(function (g) {
      g.addEventListener('click', function (e) { e.stopPropagation(); pick(g); });
      g.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(g); } });
    });
    $all('g.sig', svg).forEach(function (g) {
      var sig = g.getAttribute('data-sig');
      var r = (D.interfaces || []).filter(function (x) { return x.signal === sig; })[0];
      if (r) {
        bindTip(g, function () {
          return '<div><b class="mono">' + esc(r.signal) + '</b>　<span class="k">' + esc(r.from) + ' → ' + esc(r.to) + '</span></div>' +
            '<div>' + esc(r.level) + '</div><div class="k">' + esc(r.timing) + '</div>';
        });
      }
      g.addEventListener('click', function (e) { e.stopPropagation(); highlightSignal(sig, true); });
      g.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); highlightSignal(sig, true); } });
    });
    var search = $('#iface-search');
    if (search) search.addEventListener('input', function () { renderIfaceRows(search.value); });
    renderIfaceRows('');
    var first = MOD.role_a ? 'role_a' : Object.keys(MOD)[0];
    if (first) renderModuleDetail(first);
  }

  /* =====================================================================
     模块 3：图库 + Lightbox
     ===================================================================== */
  var activeTab = null;
  function renderGallery() {
    var tabs = D.galleryTabs || [];
    var items = D.gallery || [];
    var tabBtns = tabs.map(function (t, i) {
      var all = items.filter(function (g) { return g.tab === t.id; });
      var ready = all.filter(function (g) { return g.image; }).length;
      return '<button class="tab" role="tab" type="button" id="tab-' + esc(t.id) + '" data-tab="' + esc(t.id) + '" aria-selected="' + (i === 0) + '" aria-controls="tabpanel">' +
        esc((i + 1) + ' · ' + t.label) + '<span class="count">' + ready + '/' + all.length + '</span></button>';
    }).join('');
    return '' +
      '<section id="gallery"><div class="wrap">' +
      sectionHead('03', '分阶段仿真图表与版图画廊', '点击任意图片放大查看（← → 切换、Z 切换原始尺寸、Esc 关闭）。新图放入 `docs/assets/role_x/` 并在 JSON 的 `gallery` 中填写 `image` 即可上墙。') +
      '<div class="tabs" role="tablist">' + tabBtns + '</div>' +
      '<div id="tabpanel" role="tabpanel"></div>' +
      '</div></section>';
  }
  function tabItems(tabId) { return (D.gallery || []).filter(function (g) { return g.tab === tabId; }); }
  function showTab(tabId) {
    activeTab = tabId;
    $all('.tab').forEach(function (b) { b.setAttribute('aria-selected', String(b.getAttribute('data-tab') === tabId)); });
    var t = (D.galleryTabs || []).filter(function (x) { return x.id === tabId; })[0] || {};
    var items = tabItems(tabId);
    var panel = $('#tabpanel');
    var cards = items.map(function (g, i) {
      var who = MOD[g.role] ? MOD[g.role].role : (g.role === 'behavioral' ? '行为级' : (g.role || ''));
      var media = g.image
        ? '<button class="thumb" type="button" data-lb="' + i + '" aria-label="放大查看：' + esc(g.title) + '"><img src="' + esc(asset(g.image)) + '" alt="' + esc(g.title) + '" loading="lazy" decoding="async" data-path="' + esc(g.image) + '"><span class="zoom">' + icon('zoom') + '</span></button>'
        : placeholder(g.expected);
      return '<article class="card shot">' + media + '<div class="meta"><h3>' + esc(g.title) + '</h3>' +
        (g.caption ? '<p>' + rich(g.caption) + '</p>' : '') +
        '<div class="foot">' + (who ? roleChip(g.role, who) : '<span></span>') +
        (g.image ? '<span class="path" title="' + esc(g.image) + '">' + esc(g.image) + '</span>' : '<span class="badge">' + icon('circle') + '待上传</span>') +
        '</div></div></article>';
    }).join('');
    panel.setAttribute('aria-labelledby', 'tab-' + tabId);
    panel.innerHTML = (t.desc ? '<p class="tab-desc">' + rich(t.desc) + '</p>' : '') +
      (cards ? '<div class="gallery-grid">' + cards + '</div>' : '<div class="card empty">此分组暂无条目，在 JSON 的 <code>gallery</code> 中添加 <code>"tab": "' + esc(tabId) + '"</code> 的记录。</div>') +
      (tabId === 'behavioral' ? interactiveBlock() : '');
    $all('img', panel).forEach(function (img) {
      img.addEventListener('error', function () {
        var btn = img.closest('.thumb');
        if (btn) btn.outerHTML = placeholder(img.getAttribute('data-path'), '图片未找到');
      });
    });
    if (tabId === 'behavioral') drawBehavioralCharts();
  }
  function placeholder(path, label) {
    return '<div class="placeholder"><div>' + icon('image') + '<div>' + esc(label || '待上传截图') + '</div>' +
      (path ? '<div style="margin-top:6px"><span class="ph-path">' + esc(path) + '</span></div>' : '') + '</div></div>';
  }

  /* ---- Lightbox ---- */
  var LB = { items: [], i: 0, lastFocus: null };
  function lbOpen(items, i) {
    LB.items = items; LB.i = i; LB.lastFocus = document.activeElement;
    $('#lightbox').classList.add('open');
    document.body.style.overflow = 'hidden';
    lbShow();
    $('#lb-close').focus();
  }
  function lbShow() {
    var g = LB.items[LB.i];
    if (!g) return;
    var stage = $('#lb-stage');
    stage.classList.remove('zoomed');
    var img = $('#lb-img');
    img.src = asset(g.image);
    img.alt = g.title || '';
    $('#lb-title').textContent = g.title || '';
    $('#lb-caption').innerHTML = rich(g.caption || '');
    $('#lb-count').textContent = (LB.i + 1) + ' / ' + LB.items.length;
    $('#lb-open').href = asset(g.image);
    var multi = LB.items.length > 1;
    $('#lb-prev').style.display = multi ? '' : 'none';
    $('#lb-next').style.display = multi ? '' : 'none';
  }
  function lbStep(d) { if (LB.items.length) { LB.i = (LB.i + d + LB.items.length) % LB.items.length; lbShow(); } }
  function lbClose() {
    $('#lightbox').classList.remove('open');
    document.body.style.overflow = '';
    $('#lb-img').removeAttribute('src');
    if (LB.lastFocus && LB.lastFocus.focus) LB.lastFocus.focus();
  }
  function lbZoom() { $('#lb-stage').classList.toggle('zoomed'); }
  function bindLightbox() {
    $('#lb-close').addEventListener('click', lbClose);
    $('#lb-prev').addEventListener('click', function () { lbStep(-1); });
    $('#lb-next').addEventListener('click', function () { lbStep(1); });
    $('#lb-zoom').addEventListener('click', lbZoom);
    $('#lb-img').addEventListener('click', function (e) { e.stopPropagation(); lbZoom(); });
    $('#lb-stage').addEventListener('click', function (e) { if (e.target.id === 'lb-stage') lbClose(); });
    document.addEventListener('keydown', function (e) {
      if (!$('#lightbox').classList.contains('open')) return;
      if (e.key === 'Escape') lbClose();
      else if (e.key === 'ArrowLeft') lbStep(-1);
      else if (e.key === 'ArrowRight') lbStep(1);
      else if (e.key === 'z' || e.key === 'Z') lbZoom();
      else if (e.key === 'Tab') {
        // 焦点留在对话框内
        var f = $all('#lightbox button, #lightbox a').filter(function (x) { return x.offsetParent !== null; });
        var idx = f.indexOf(document.activeElement);
        if (e.shiftKey && idx <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
        else if (!e.shiftKey && idx === f.length - 1) { e.preventDefault(); f[0].focus(); }
      }
    });
    document.addEventListener('click', function (e) {
      var btn = e.target.closest && e.target.closest('[data-lb]');
      if (!btn) return;
      var withImg = tabItems(activeTab).filter(function (g) { return g.image; });
      var g = tabItems(activeTab)[+btn.getAttribute('data-lb')];
      lbOpen(withImg, Math.max(0, withImg.indexOf(g)));
    });
  }

  /* ---- 交互式行为级曲线（来自 metrics_summary.json） ---- */
  function interactiveBlock() {
    if (!MS) {
      return '<h3 class="subhead">交互式数据</h3><div class="card empty">未能读取 <code>' + esc(D.project.metricsSummary || 'metrics_summary.json') + '</code>，交互曲线不可用（静态图不受影响）。</div>';
    }
    function card(id, title, sub) {
      return '<div class="card chart-card"><p class="chart-title">' + esc(title) + '</p><p class="chart-sub">' + rich(sub) + '</p><div id="' + id + '"></div></div>';
    }
    return '<h3 class="subhead">交互式数据 <span class="badge info">' + icon('check') + 'metrics_summary.json</span></h3>' +
      '<div class="grid-2">' +
      card('ch-mismatch', '电容失配 → ENOB', '30 die 蒙特卡洛：线为均值，阴影为 ±1σ，浅点为单 die；竖线为设计参考值 σcu ≤ 1%') +
      card('ch-noise', '比较器噪声 → ENOB', '输入参考热噪声扫描；竖线为比较器规格 < 2.5 mVrms') +
      card('ch-parasitic', '顶极板寄生 → 满摆幅衰减', 'Cp/Ctot 扫描；竖线为设计参考值 < 10%') +
      card('ch-static', '1% 失配下 DNL / INL', '131072 点斜坡，逐码静态误差') +
      '</div>';
  }

  function drawBehavioralCharts() {
    if (!MS) return;
    try {
      var mm = MS.sweeps.mismatch;
      var sx = mm.sigma_cu.map(function (v) { return v * 100; });
      var scatter = [];
      (mm.ENOB || []).forEach(function (row, i) { row.forEach(function (v) { scatter.push([sx[i], v]); }); });
      lineChart($('#ch-mismatch'), {
        xs: sx, ys: mm.mean_ENOB,
        band: [mm.mean_ENOB.map(function (v, i) { return v - mm.sample_sd_ENOB[i]; }), mm.mean_ENOB.map(function (v, i) { return v + mm.sample_sd_ENOB[i]; })],
        scatter: scatter, xTitle: 'σcu (%)', yTitle: 'ENOB (bit)', xFmt: function (v) { return v.toFixed(1); }, yFmt: function (v) { return v.toFixed(1); },
        refX: [{ v: 1, label: '规格 1%' }], refY: [{ v: 7.6, label: '前仿目标 7.6' }],
        tip: function (i) {
          return '<div><span class="k">σcu </span><b>' + sx[i].toFixed(1) + '%</b></div><div><span class="k">ENOB 均值 </span><b>' + mm.mean_ENOB[i].toFixed(3) + '</b> bit</div>' +
            '<div><span class="k">σ </span><b>' + mm.sample_sd_ENOB[i].toFixed(3) + '</b> · <span class="k">n = </span>' + (mm.dies || '') + '</div>';
        },
        table: { head: ['σcu (%)', 'ENOB 均值', 'σ'], rows: sx.map(function (x, i) { return [x.toFixed(1), mm.mean_ENOB[i].toFixed(3), mm.sample_sd_ENOB[i].toFixed(4)]; }) }
      });

      var cn = MS.sweeps.comparator_noise;
      lineChart($('#ch-noise'), {
        xs: cn.rms_mV, ys: cn.ENOB, xTitle: '噪声 (mVrms)', yTitle: 'ENOB (bit)',
        xFmt: function (v) { return String(v); }, yFmt: function (v) { return v.toFixed(1); },
        refX: [{ v: 2.5, label: '规格 2.5 mV' }], refY: [{ v: 7.6, label: '前仿目标 7.6' }], markers: true,
        tip: function (i) { return '<div><span class="k">σnoise </span><b>' + cn.rms_mV[i] + ' mVrms</b></div><div><span class="k">ENOB </span><b>' + cn.ENOB[i].toFixed(3) + '</b> bit</div>'; },
        table: { head: ['σnoise (mVrms)', 'ENOB'], rows: cn.rms_mV.map(function (x, i) { return [x, cn.ENOB[i].toFixed(3)]; }) }
      });

      var pa = MS.sweeps.parasitic;
      var px = pa.cp_ratio.map(function (v) { return v * 100; });
      lineChart($('#ch-parasitic'), {
        xs: px, ys: pa.dac_span_loss_pct, xTitle: 'Cp / Ctot (%)', yTitle: '满摆幅衰减 (%)',
        xFmt: function (v) { return v.toFixed(0); }, yFmt: function (v) { return v.toFixed(0); }, yMin: 0,
        refX: [{ v: 10, label: '规格 10%' }], markers: true,
        tip: function (i) { return '<div><span class="k">Cp/Ctot </span><b>' + px[i].toFixed(0) + '%</b></div><div><span class="k">满摆幅衰减 </span><b>' + pa.dac_span_loss_pct[i].toFixed(2) + '%</b></div>'; },
        table: { head: ['Cp/Ctot (%)', '衰减 (%)'], rows: px.map(function (x, i) { return [x.toFixed(0), pa.dac_span_loss_pct[i].toFixed(2)]; }) }
      });

      var st = MS.static;
      var host = $('#ch-static');
      host.innerHTML = '<div id="ch-dnl"></div><div id="ch-inl"></div>';
      var codes = st.DNL.map(function (_, i) { return i; });
      [['ch-dnl', 'DNL', st.DNL, 'var(--role-a)'], ['ch-inl', 'INL', st.INL, 'var(--role-c)']].forEach(function (c) {
        var arr = c[2], mx = Math.max.apply(null, arr.map(Math.abs));
        var lim = Math.ceil(mx * 20 + 0.5) / 20;
        lineChart($('#' + c[0]), {
          xs: codes, ys: arr, height: 150, color: c[3], xTitle: c[0] === 'ch-inl' ? '输出码' : '', yTitle: c[1] + ' (LSB)',
          xFmt: function (v) { return String(v); }, yFmt: function (v) { return v.toFixed(2); }, yMin: -lim, yMax: lim, xTicks: [0, 64, 128, 192, 255],
          zeroLine: true, annotateMax: true,
          tip: function (i) { return '<div><span class="k">码 </span><b>' + i + '</b></div><div><span class="k">' + c[1] + ' </span><b>' + arr[i].toFixed(4) + '</b> LSB</div>'; },
          table: { head: ['码', c[1] + ' (LSB)'], rows: codes.map(function (i) { return [i, arr[i].toFixed(4)]; }) }
        });
      });
    } catch (e) {
      console.warn('[dashboard] 行为级曲线绘制失败：', e);
    }
  }

  /* ---- 通用折线图（SVG，带十字准线与 tooltip） ---- */
  function niceTicks(lo, hi, count) {
    var span = hi - lo;
    if (!(span > 0)) return [lo];
    var step = Math.pow(10, Math.floor(Math.log10(span / count)));
    var err = span / count / step;
    if (err >= 7.5) step *= 10; else if (err >= 3.5) step *= 5; else if (err >= 1.5) step *= 2;
    var out = [];
    for (var v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }
  function lineChart(host, o) {
    if (!host) return;
    var W = o.width || 520, H = o.height || 230;
    var m = { l: 46, r: 16, t: 14, b: o.xTitle ? 40 : 24 };
    var iw = W - m.l - m.r, ih = H - m.t - m.b;
    var xs = o.xs, ys = o.ys;
    var xlo = Math.min.apply(null, xs), xhi = Math.max.apply(null, xs);
    var all = ys.slice();
    if (o.band) all = all.concat(o.band[0], o.band[1]);
    if (o.scatter) all = all.concat(o.scatter.map(function (p) { return p[1]; }));
    (o.refY || []).forEach(function (r) { all.push(r.v); });
    var ylo = o.yMin != null ? o.yMin : Math.min.apply(null, all);
    var yhi = o.yMax != null ? o.yMax : Math.max.apply(null, all);
    var pad = (yhi - ylo) * 0.08 || 0.5;
    if (o.yMin == null) ylo -= pad;
    if (o.yMax == null) yhi += pad;
    var yt = niceTicks(ylo, yhi, H < 180 ? 3 : 5);
    if (o.yMin == null) ylo = Math.min(ylo, yt[0]);
    var xt = o.xTicks || niceTicks(xlo, xhi, 6);
    var X = function (v) { return m.l + iw * (v - xlo) / ((xhi - xlo) || 1); };
    var Y = function (v) { return m.t + ih * (1 - (v - ylo) / ((yhi - ylo) || 1)); };
    var color = o.color || 'var(--accent)';

    var s = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" style="--series:' + color + '" role="img" aria-label="' + esc((o.yTitle || '') + ' vs ' + (o.xTitle || '')) + '">';
    yt.forEach(function (t) {
      if (t < ylo - 1e-9 || t > yhi + 1e-9) return;
      s += '<line class="gridline" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + Y(t) + '" y2="' + Y(t) + '"/>' +
        '<text class="tick" x="' + (m.l - 6) + '" y="' + (Y(t) + 4) + '" text-anchor="end">' + o.yFmt(t) + '</text>';
    });
    xt.forEach(function (t) {
      s += '<text class="tick" x="' + X(t) + '" y="' + (m.t + ih + 16) + '" text-anchor="middle">' + o.xFmt(t) + '</text>';
    });
    s += '<line class="axisline" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + (m.t + ih) + '" y2="' + (m.t + ih) + '"/>';
    if (o.zeroLine && ylo < 0 && yhi > 0) s += '<line class="axisline" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + Y(0) + '" y2="' + Y(0) + '"/>';
    if (o.xTitle) s += '<text class="axis-title" x="' + (m.l + iw / 2) + '" y="' + (H - 4) + '" text-anchor="middle">' + esc(o.xTitle) + '</text>';
    if (o.yTitle) s += '<text class="axis-title" transform="translate(11 ' + (m.t + ih / 2) + ') rotate(-90)" text-anchor="middle">' + esc(o.yTitle) + '</text>';
    (o.refY || []).forEach(function (r) {
      s += '<line class="ref ref-good" x1="' + m.l + '" x2="' + (W - m.r) + '" y1="' + Y(r.v) + '" y2="' + Y(r.v) + '"/>' +
        '<text class="ref-label" x="' + (W - m.r) + '" y="' + (Y(r.v) - 4) + '" text-anchor="end">' + esc(r.label) + '</text>';
    });
    (o.refX || []).forEach(function (r) {
      s += '<line class="ref" x1="' + X(r.v) + '" x2="' + X(r.v) + '" y1="' + m.t + '" y2="' + (m.t + ih) + '"/>' +
        '<text class="ref-label" x="' + (X(r.v) + 4) + '" y="' + (m.t + 10) + '">' + esc(r.label) + '</text>';
    });
    if (o.band) {
      var up = xs.map(function (x, i) { return X(x) + ',' + Y(o.band[1][i]); });
      var dn = xs.map(function (x, i) { return X(x) + ',' + Y(o.band[0][i]); }).reverse();
      s += '<path class="band" d="M' + up.join('L') + 'L' + dn.join('L') + 'Z"/>';
    }
    if (o.scatter) {
      s += o.scatter.map(function (p) { return '<circle class="scatter" cx="' + X(p[0]).toFixed(1) + '" cy="' + Y(p[1]).toFixed(1) + '" r="2.2"/>'; }).join('');
    }
    s += '<path class="series" d="' + xs.map(function (x, i) { return (i ? 'L' : 'M') + X(x).toFixed(2) + ',' + Y(ys[i]).toFixed(2); }).join('') + '"/>';
    if (o.markers || o.band) {
      s += xs.map(function (x, i) { return '<circle class="marker" cx="' + X(x) + '" cy="' + Y(ys[i]) + '" r="' + (xs.length > 12 ? 3 : 4) + '"/>'; }).join('');
    }
    if (o.annotateMax) {
      var bi = 0;
      ys.forEach(function (v, i) { if (Math.abs(v) > Math.abs(ys[bi])) bi = i; });
      var ax = X(xs[bi]), ay = Y(ys[bi]);
      var anchor = ax > W - 120 ? 'end' : 'start';
      s += '<circle class="marker" cx="' + ax + '" cy="' + ay + '" r="4"/>' +
        '<text class="val-label" x="' + (ax + (anchor === 'end' ? -8 : 8)) + '" y="' + (ys[bi] < 0 ? ay + 14 : ay - 6) + '" text-anchor="' + anchor + '">max |' + esc(o.yTitle.split(' ')[0]) + '| = ' + Math.abs(ys[bi]).toFixed(4) + '</text>';
    }
    s += '<line class="cross" x1="0" x2="0" y1="' + m.t + '" y2="' + (m.t + ih) + '" style="display:none"/>' +
      '<circle class="hover-dot" r="5" style="display:none"/>' +
      '<rect class="hit" x="' + m.l + '" y="' + m.t + '" width="' + iw + '" height="' + ih + '" fill="transparent"/>';
    s += '</svg>';
    if (o.table) {
      s += '<details class="data-table"><summary>查看数据表</summary><div class="tbl-wrap"><table><thead><tr>' +
        o.table.head.map(function (h) { return '<th>' + esc(h) + '</th>'; }).join('') + '</tr></thead><tbody>' +
        o.table.rows.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + esc(c) + '</td>'; }).join('') + '</tr>'; }).join('') +
        '</tbody></table></div></details>';
    }
    host.innerHTML = s;

    var svg = host.querySelector('svg'), hit = svg.querySelector('.hit'), cross = svg.querySelector('.cross'), dot = svg.querySelector('.hover-dot');
    var tip = $('#chart-tip');
    function locate(e) {
      var pt = svg.createSVGPoint();
      pt.x = e.clientX; pt.y = e.clientY;
      var p = pt.matrixTransform(svg.getScreenCTM().inverse());
      var xv = xlo + (p.x - m.l) / iw * (xhi - xlo);
      var bi = 0, bd = Infinity;
      xs.forEach(function (x, i) { var d = Math.abs(x - xv); if (d < bd) { bd = d; bi = i; } });
      return bi;
    }
    hit.addEventListener('pointermove', function (e) {
      var i = locate(e);
      var cx = X(xs[i]), cy = Y(ys[i]);
      cross.setAttribute('x1', cx); cross.setAttribute('x2', cx); cross.style.display = '';
      dot.setAttribute('cx', cx); dot.setAttribute('cy', cy); dot.style.display = '';
      showTip(e, o.tip(i));
    });
    hit.addEventListener('pointerleave', function () { cross.style.display = 'none'; dot.style.display = 'none'; hideTip(); });
  }

  /* ---- 共享 tooltip ---- */
  function showTip(e, html) {
    var tip = $('#chart-tip');
    tip.innerHTML = html;
    tip.classList.add('show');
    var r = tip.getBoundingClientRect();
    var x = e.clientX + 14, y = e.clientY + 14;
    if (x + r.width > window.innerWidth - 8) x = e.clientX - r.width - 14;
    if (y + r.height > window.innerHeight - 8) y = e.clientY - r.height - 14;
    tip.style.left = Math.max(8, x) + 'px';
    tip.style.top = Math.max(8, y) + 'px';
  }
  function hideTip() { $('#chart-tip').classList.remove('show'); }
  function bindTip(el, fn) {
    el.addEventListener('pointermove', function (e) { showTip(e, fn()); });
    el.addEventListener('pointerleave', hideTip);
    el.addEventListener('focus', function () {
      var r = el.getBoundingClientRect();
      showTip({ clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 }, fn());
    });
    el.addEventListener('blur', hideTip);
  }

  /* =====================================================================
     模块 4：Gate 里程碑 + 工程决策日志
     ===================================================================== */
  var roleFilter = 'all';
  function taskStats(g, role) {
    var t = g.tasks || {}, done = 0, total = 0;
    Object.keys(t).forEach(function (rid) {
      if (role !== 'all' && rid !== role) return;
      (t[rid] || []).forEach(function (x) { total++; if (x.done) done++; });
    });
    return { done: done, total: total };
  }
  function renderProgress() {
    var chips = [['all', '全部角色']].concat((D.modules || []).filter(function (m) { return m.id !== 'top'; }).map(function (m) { return [m.id, m.role]; }));
    var filters = '<div class="filters" role="group" aria-label="按角色筛选">' + chips.map(function (c) {
      return '<button type="button" class="fchip" data-role="' + esc(c[0]) + '" aria-pressed="' + (c[0] === roleFilter) + '">' +
        (c[0] !== 'all' ? '<span class="role-dot" style="--rc:' + roleColor(c[0]) + '"></span>' : '') + esc(c[1]) + '</button>';
    }).join('') + '</div>';
    return '' +
      '<section id="progress"><div class="wrap">' +
      sectionHead('04', '课程进度与工程决策', '本次递交范围为晶体管级前仿和课程报告。版图和后仿保留为扩展工作。', filters) +
      '<div class="gates" id="gates"></div>' +
      '<div class="adr-tools"><div><h3>工程决策与避坑日志（ADR）</h3><span class="small muted">按时间倒序 · 全队已达成共识的关键技术决策</span></div>' +
      '<label class="search">' + icon('search') + '<span class="sr-only">搜索决策</span><input id="adr-search" type="search" placeholder="搜索决策…"></label></div>' +
      '<div class="adr-list" id="adr-list"></div>' +
      '</div></section>';
  }
  function drawGates() {
    var host = $('#gates');
    if (!host) return;
    var week = D.project.currentWeek;
    host.innerHTML = (D.gates || []).map(function (g) {
      var st = taskStats(g, roleFilter);
      var pct = st.total ? Math.round(100 * st.done / st.total) : 0;
      var groups = Object.keys(g.tasks || {}).filter(function (rid) { return roleFilter === 'all' || rid === roleFilter; }).map(function (rid) {
        var mod = MOD[rid];
        var list = g.tasks[rid] || [];
        if (!list.length) return '';
        return '<div class="task-group"><div class="tg-head"><span class="role-dot" style="--rc:' + roleColor(rid) + '"></span>' + esc(mod ? mod.role : rid) + '</div><ul class="tasks">' +
          list.map(function (t) {
            return '<li class="' + (t.done ? 'done' : '') + '">' + icon(t.done ? 'check' : 'circle') + '<span>' + rich(t.text) + '<span class="sr-only">' + (t.done ? '（已完成）' : '（未完成）') + '</span></span></li>';
          }).join('') + '</ul></div>';
      }).join('');
      return '<article class="card gate ' + esc(g.status) + '">' +
        '<div class="g-head"><div class="g-week"><span>WEEK ' + esc(g.week) + (g.days ? ' · ' + esc(g.days) : '') + '</span>' +
        (g.week === week ? '<span class="nowtag">本周</span>' : '') + '</div>' +
        '<h3>' + esc(g.title) + '</h3><p class="criteria">' + rich(g.criteria) + '</p>' +
        '<div class="progress-row"><div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + pct + '"><i style="width:' + pct + '%"></i></div><span class="tnum">' + st.done + '/' + st.total + '</span></div></div>' +
        '<div class="g-body">' + (groups || '<div class="empty">无任务</div>') + '</div>' +
        '<div class="g-foot">' + badge(GATE_STATUS, g.status, g.status === 'signed' && g.signedDate ? '已签核 ' + g.signedDate : null) +
        (g.tag ? '<span>签核标签 <code>' + esc(g.tag) + '</code></span>' : '') + '</div>' +
        '</article>';
    }).join('');
  }
  function sortedDecisions() {
    return (D.decisions || []).slice().sort(function (a, b) {
      var d = String(b.date || '').localeCompare(String(a.date || ''));
      return d || String(b.id || '').localeCompare(String(a.id || ''), undefined, { numeric: true });
    });
  }
  function drawDecisions() {
    var host = $('#adr-list');
    if (!host) return;
    var q = (($('#adr-search') || {}).value || '').trim().toLowerCase();
    var list = sortedDecisions().filter(function (d) {
      if (roleFilter !== 'all' && (d.roles || []).indexOf(roleFilter) < 0) return false;
      if (!q) return true;
      return [d.id, d.title, d.category, d.context, d.decision, d.consequence].join(' ').toLowerCase().indexOf(q) >= 0;
    });
    host.innerHTML = list.length ? list.map(function (d) {
      var roles = (d.roles || []).map(function (r) { return MOD[r] ? roleChip(r, MOD[r].role) : ''; }).join('');
      var refs = (d.refs || []).map(function (r) {
        var inSite = !r.url && r.path && docHref(r.path);
        var href = r.url || inSite || (r.path ? blob(r.path) : '#');
        return '<a href="' + esc(href) + '"' + (inSite ? '' : ' target="_blank" rel="noopener"') + '>' + esc(r.label || r.path) + (inSite ? ' →' : ' ↗') + '</a>';
      }).join('');
      return '<article class="card adr" id="adr-' + esc(d.id) + '">' +
        '<div class="adr-side"><div class="adr-id">' + esc(d.id) + '</div><div class="adr-date">' + esc(d.date || '') + '</div>' +
        (d.category ? '<div class="adr-cat"><span class="badge info">' + esc(d.category) + '</span></div>' : '') + '</div>' +
        '<div class="adr-main"><h4>' + rich(d.title) + '</h4><dl>' +
        (d.context ? '<dt>背景</dt><dd>' + rich(d.context) + '</dd>' : '') +
        (d.decision ? '<dt>决策</dt><dd>' + rich(d.decision) + '</dd>' : '') +
        (d.consequence ? '<dt>影响</dt><dd>' + rich(d.consequence) + '</dd>' : '') +
        '</dl>' + ((roles || refs) ? '<div class="adr-foot">' + roles + refs + '</div>' : '') + '</div></article>';
    }).join('') : '<div class="card empty">没有匹配的决策记录</div>';
  }
  function bindProgress() {
    $all('.fchip').forEach(function (b) {
      b.addEventListener('click', function () {
        roleFilter = b.getAttribute('data-role');
        $all('.fchip').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        drawGates(); drawDecisions();
      });
    });
    var s = $('#adr-search');
    if (s) s.addEventListener('input', drawDecisions);
    drawGates(); drawDecisions();
  }

  /* =====================================================================
     模块 5：文档与文献
     ===================================================================== */
  var KIND = {
    pdf: { tag: 'PDF', cls: 'pdf' }, md: { tag: 'MD', cls: 'md' }, netlist: { tag: 'SCS', cls: '' },
    data: { tag: 'JSON', cls: '' }, code: { tag: 'PY', cls: '' }, paper: { tag: 'DOI', cls: 'paper' }, link: { tag: 'URL', cls: '' }
  };
  function renderResources() {
    var groups = [];
    (D.resources || []).forEach(function (r) { if (groups.indexOf(r.group) < 0) groups.push(r.group); });
    var html = groups.map(function (g) {
      var cards = (D.resources || []).filter(function (r) { return r.group === g; }).map(function (r) {
        var k = KIND[r.kind] || KIND.link;
        var primary, links = [];
        var reader = !r.url && r.path && docHref(r.path);
        if (r.url) {
          primary = r.url;
        } else if (reader) {
          primary = reader;
          if (r.kind === 'md') k = KIND.md;
          links.push('<a href="' + esc(reader) + '">' + (reader === 'netlist.html' ? '网表浏览器' : '在线阅读') + '</a>');
          links.push('<a href="' + esc(blob(r.path)) + '" target="_blank" rel="noopener">GitHub</a>');
        } else if (r.kind === 'pdf' || r.kind === 'data') {
          primary = asset(r.path);
          links.push('<a href="' + esc(primary) + '" target="_blank" rel="noopener">打开</a>');
          links.push('<a href="' + esc(primary) + '" download>下载</a>');
          links.push('<a href="' + esc(blob(r.path)) + '" target="_blank" rel="noopener">GitHub</a>');
        } else {
          primary = blob(r.path);
          links.push('<a href="' + esc(primary) + '" target="_blank" rel="noopener">GitHub 查看</a>');
          links.push('<a href="' + esc(asset(r.path)) + '" target="_blank" rel="noopener">原始文件</a>');
        }
        return '<div class="card res"><div class="ico ' + k.cls + '">' + k.tag + '</div><div style="min-width:0">' +
          '<a class="r-title" href="' + esc(primary) + '"' + (reader ? '' : ' target="_blank" rel="noopener"') + '>' + esc(r.title) + '</a>' +
          (r.desc ? '<div class="r-desc">' + rich(r.desc) + '</div>' : '') +
          (r.doi ? '<div class="r-doi">doi:' + esc(r.doi) + '</div>' : '') +
          (r.note ? '<div class="r-doi">' + esc(r.note) + '</div>' : '') +
          (r.path ? '<div class="r-doi">' + esc(r.path) + '</div>' : '') +
          (links.length ? '<div class="r-links">' + links.join('') + '</div>' : '') +
          '</div></div>';
      }).join('');
      return '<div class="res-group"><h3>' + esc(g) + '</h3><div class="res-grid">' + cards + '</div></div>';
    }).join('');
    var docCount = (D.documents || []).length;
    var docCenter = docCount ? '<a class="btn-ghost" href="docs.html">打开文档中心（' + docCount + ' 篇在线阅读）→</a>' : '';
    return '<section id="resources"><div class="wrap">' +
      sectionHead('05', '核心文档与文献', '课程实验报告、ABC 联调版本与历史仿真记录。', docCenter) + html + '</div></section>';
  }

  function renderFooter() {
    return '<footer class="site-foot"><div class="wrap">' +
      '<span>数据源：<code>site/data/project_status.json</code>' + (D.project.metricsSummary ? ' + <code>' + esc(D.project.metricsSummary) + '</code>' : '') + '</span>' +
      '<span>更新进度只需编辑 JSON 并推送 · 前端代码无需修改</span></div></footer>';
  }

  /* =====================================================================
     顶层：主题、导航高亮、启动
     ===================================================================== */
  function effectiveTheme() {
    var t = document.documentElement.getAttribute('data-theme');
    if (t) return t;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  function syncThemeIcon() {
    var b = $('#theme-toggle');
    if (b) b.innerHTML = icon(effectiveTheme() === 'dark' ? 'sun' : 'moon');
  }
  function bindTheme() {
    var b = $('#theme-toggle');
    syncThemeIcon();
    b.addEventListener('click', function () {
      var next = effectiveTheme() === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      try { localStorage.setItem('sar-theme', next); } catch (e) {}
      syncThemeIcon();
    });
  }
  function bindNavSpy() {
    if (!('IntersectionObserver' in window)) return;
    var links = $all('.nav a');
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { a.classList.toggle('active', a.getAttribute('href') === '#' + en.target.id); });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    ['overview', 'architecture', 'gallery', 'progress', 'resources'].forEach(function (id) { var el = document.getElementById(id); if (el) io.observe(el); });
  }

  function fetchJson(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status + ' · ' + url);
      return r.json();
    });
  }

  function render() {
    MOD = {};
    (D.modules || []).forEach(function (m) { MOD[m.id] = m; });
    document.title = (D.project.title || D.project.name) + ' · 工程看板';
    $('#brand-name').textContent = '8-bit SAR ADC 看板';
    var repo = $('#repo-link');
    if (repoUrl()) repo.href = repoUrl(); else repo.style.display = 'none';

    $('#app').innerHTML = '<main id="main">' + renderHero() + renderOverview() + renderArchitecture() + renderGallery() + renderProgress() + renderResources() + '</main>' + renderFooter();

    drawEnobChart();
    syncCheck();
    bindArchitecture();
    $all('.tab').forEach(function (b) { b.addEventListener('click', function () { showTab(b.getAttribute('data-tab')); }); });
    var tablist = $('.tabs');
    if (tablist) tablist.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      var tabs = $all('.tab'), i = tabs.indexOf(document.activeElement);
      if (i < 0) return;
      var n = tabs[(i + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
      n.focus(); n.click();
    });
    if ((D.galleryTabs || []).length) showTab(D.galleryTabs[0].id);
    bindProgress();
    bindNavSpy();
    if (location.hash) {
      var el = document.getElementById(location.hash.slice(1));
      if (el) setTimeout(function () { el.scrollIntoView(); }, 0);
    }
  }

  function showError(err) {
    var local = location.protocol === 'file:';
    $('#app').innerHTML = '<div class="boot error"><h2>看板数据加载失败</h2>' +
      '<p>无法读取 <code>' + esc(DATA_URL) + '</code>：' + esc(err && err.message || err) + '</p>' +
      (local ? '<p>浏览器禁止 <code>file://</code> 页面读取本地 JSON。请在<strong>仓库根目录</strong>启动一个静态服务器：</p><pre>python3 -m http.server 8000</pre><p>然后访问 <code>http://localhost:8000/site/</code>。</p>'
        : '<p>若刚编辑过 JSON，请检查语法（逗号、引号、括号）——可用 <code>python3 -m json.tool site/data/project_status.json</code> 快速校验。</p>') +
      '</div>';
  }

  document.addEventListener('DOMContentLoaded', function () {
    bindTheme();
    bindLightbox();
    fetchJson(DATA_URL).then(function (data) {
      D = data;
      D.project = D.project || {};
      var msUrl = D.project.metricsSummary ? asset(D.project.metricsSummary) : null;
      var msPromise = msUrl ? fetchJson(msUrl).catch(function (e) { console.warn('[dashboard] metrics_summary 读取失败：', e); return null; }) : Promise.resolve(null);
      return msPromise.then(function (ms) { MS = ms; render(); });
    }).catch(function (e) { console.error(e); showError(e); });
  });
})();
