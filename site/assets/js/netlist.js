/* =====================================================================
   网表浏览器：运行时解析 project.netlist 指向的 Spectre 网表（单一数据源）
   - 行为级框图与单元框图（netlist-diagrams.js）
   - 层级树、子电路端口顺序、设计注释、MOS / 电容 / 子电路例化表
   - 参数表达式求值（全局 parameters + 子电路默认参数）
   - 一致性检查：端口数、未定义主体、单连接节点、未用端口、看板记录的端口顺序
   ===================================================================== */
(function () {
  'use strict';

  var DATA_URL = 'data/project_status.json';

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function $(s, r) { return (r || document).querySelector(s); }
  function $all(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  var ICONS = {
    moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    check: '<path d="M5 12.5l4.2 4.2L19 7"/>',
    alert: '<path d="M12 3l9.5 17h-19z"/><path d="M12 10v4.5M12 17.5v.5"/>',
    ext: '<path d="M14 4h6v6M20 4l-9 9M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>'
  };
  function icon(n) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[n] || '') + '</svg>';
  }
  var ROLE_VAR = { role_a: 'var(--role-a)', role_b: 'var(--role-b)', role_c: 'var(--role-c)', top: 'var(--role-top)' };

  var D = null, NL = null, OWNER = {}, METRICS = null;

  function base() { return D.project && D.project.assetBase != null ? D.project.assetBase : '../'; }
  function repo() { return (D.project.repoUrl || '').replace(/\/+$/, ''); }
  function blobLines(p, a, b) { return repo() + '/blob/' + (D.project.defaultBranch || 'main') + '/' + p + '#L' + a + (b && b !== a ? '-L' + b : ''); }

  /* ---------------- 主题 ---------------- */
  function effectiveTheme() {
    var t = document.documentElement.getAttribute('data-theme');
    if (t) return t;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  function bindTheme() {
    var b = $('#theme-toggle');
    var sync = function () { b.innerHTML = icon(effectiveTheme() === 'dark' ? 'sun' : 'moon'); };
    sync();
    b.addEventListener('click', function () {
      var next = effectiveTheme() === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      try { localStorage.setItem('sar-theme', next); } catch (e) {}
      sync();
    });
  }

  /* ---------------- 参数表达式 ---------------- */
  var SUFFIX = { T: 1e12, G: 1e9, M: 1e6, K: 1e3, k: 1e3, m: 1e-3, u: 1e-6, n: 1e-9, p: 1e-12, f: 1e-15, a: 1e-18 };
  function evalExpr(expr, scope, depth) {
    depth = depth || 0;
    if (depth > 20) throw new Error('参数递归过深');
    var toks = [], re = /\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)([a-zA-Z]*)|([A-Za-z_]\w*)|(\S))/g, m;
    while ((m = re.exec(expr)) && m[0] !== '') {
      if (m[1] != null) {
        var suf = m[2] || '', mul = 1;
        if (/^meg/i.test(suf)) mul = 1e6; else if (suf) mul = SUFFIX[suf[0]] || 1;
        toks.push({ t: 'n', v: parseFloat(m[1]) * mul });
      } else if (m[3] != null) toks.push({ t: 'id', v: m[3] });
      else toks.push({ t: 'op', v: m[4] });
    }
    var i = 0;
    function peek() { return toks[i]; }
    function factor() {
      var k = toks[i++];
      if (!k) throw new Error('表达式不完整');
      if (k.t === 'n') return k.v;
      if (k.t === 'id') {
        if (!(k.v in scope)) throw new Error('未定义参数 ' + k.v);
        var v = scope[k.v];
        return typeof v === 'number' ? v : evalExpr(String(v), scope, depth + 1);
      }
      if (k.v === '(') { var e = sum(); i++; return e; }
      if (k.v === '-') return -factor();
      if (k.v === '+') return factor();
      throw new Error('无法解析 ' + k.v);
    }
    function term() {
      var v = factor();
      while (peek() && (peek().v === '*' || peek().v === '/')) { var op = toks[i++].v; var r = factor(); v = op === '*' ? v * r : v / r; }
      return v;
    }
    function sum() {
      var v = term();
      while (peek() && (peek().v === '+' || peek().v === '-')) { var op = toks[i++].v; var r = term(); v = op === '+' ? v + r : v - r; }
      return v;
    }
    return sum();
  }
  function tryEval(expr, scope) { try { return evalExpr(expr, scope); } catch (e) { return null; } }
  function trimNum(v) { return String(+v.toPrecision(4)); }
  function fmtLen(v) { return v == null ? '—' : trimNum(v * 1e6) + ' µm'; }
  function fmtCap(v) {
    if (v == null) return '—';
    var a = Math.abs(v);
    if (a >= 1e-9) return trimNum(v * 1e9) + ' nF';
    if (a >= 1e-12) return trimNum(v * 1e12) + ' pF';
    return trimNum(v * 1e15) + ' fF';
  }

  /* ---------------- Spectre 解析 ---------------- */
  function kind(master) {
    if (/^(nmos|nch|n18|nfet)/i.test(master) || /nmos/i.test(master)) return 'N';
    if (/^(pmos|pch|p18|pfet)/i.test(master) || /pmos/i.test(master)) return 'P';
    if (/^cap/i.test(master) || /mimcap/i.test(master)) return 'C';
    if (/^res/i.test(master)) return 'R';
    return null;
  }
  function parseKV(s) {
    var out = {}, re = /(\w+)\s*=\s*([^\s=]+)/g, m;
    while ((m = re.exec(s))) out[m[1]] = m[2];
    return out;
  }
  function parseNetlist(text) {
    var res = { globals: {}, subckts: {}, order: [], header: [], lines: text.split(/\r?\n/), errors: [] };
    var cur = null, pending = [], headerSet = false, buf = '', bufLine = 0;
    res.lines.forEach(function (raw, idx) {
      var ln = idx + 1;
      var t = raw.trim();
      if (!buf && /^\/\//.test(t)) { pending.push(t.replace(/^\/\/\s?/, '')); return; }
      if (!buf && !t) { if (headerSet) pending = []; return; }
      var code = raw.replace(/\/\/.*$/, '').trim();
      if (/\\$/.test(code)) { if (!buf) bufLine = ln; buf += code.slice(0, -1) + ' '; return; }
      if (buf) { code = buf + code; ln = bufLine; buf = ''; }
      if (!code) return;
      var m;
      if (!cur && !headerSet && !/^subckt\b/.test(code)) { res.header = pending; headerSet = true; pending = []; }
      if (/^simulator\b/.test(code)) return;
      if ((m = /^parameters\s+(.*)$/.exec(code))) {
        var kv = parseKV(m[1]);
        Object.keys(kv).forEach(function (k) { (cur ? cur.params : res.globals)[k] = kv[k]; });
        return;
      }
      if ((m = /^subckt\s+(\w+)\s*\(?([^)]*)\)?/.exec(code))) {
        if (!headerSet) { headerSet = true; }
        cur = { name: m[1], ports: m[2].trim().split(/\s+/).filter(Boolean), params: {}, inst: [], notes: pending, start: ln, end: ln };
        pending = [];
        res.subckts[cur.name] = cur;
        res.order.push(cur.name);
        return;
      }
      if (/^ends\b/.test(code)) { if (cur) cur.end = ln; cur = null; pending = []; return; }
      if (!cur) return;
      if ((m = /^(\w+)\s*\(([^)]*)\)\s*(\w+)\s*(.*)$/.exec(code))) {
        cur.inst.push({ name: m[1], nodes: m[2].trim().split(/\s+/).filter(Boolean), master: m[3], params: parseKV(m[4]), line: ln });
      } else {
        res.errors.push('第 ' + ln + ' 行无法解析：' + code);
      }
    });
    analyse(res);
    return res;
  }

  var PRIM_PINS = { N: 4, P: 4, C: 2, R: 2 };
  var PIN_NAMES = { N: ['D', 'G', 'S', 'B'], P: ['D', 'G', 'S', 'B'], C: ['+', '−'], R: ['+', '−'] };

  function analyse(nl) {
    var S = nl.subckts;
    nl.usedBy = {};
    nl.order.forEach(function (n) { nl.usedBy[n] = []; });
    var checks = { pin: [], undef: [], single: [], unused: [], inst: 0 };
    nl.order.forEach(function (n) {
      var s = S[n], count = {};
      s.ports.forEach(function (p) { count[p] = 0; });
      s.inst.forEach(function (it) {
        checks.inst++;
        it.nodes.forEach(function (x) { count[x] = (count[x] || 0) + 1; });
        var k = kind(it.master);
        if (S[it.master]) {
          nl.usedBy[it.master].push({ parent: n, inst: it.name });
          if (S[it.master].ports.length !== it.nodes.length) checks.pin.push(n + '.' + it.name + '：' + it.nodes.length + ' 个节点，' + it.master + ' 定义 ' + S[it.master].ports.length + ' 个端口');
        } else if (k) {
          if (PRIM_PINS[k] !== it.nodes.length) checks.pin.push(n + '.' + it.name + '：' + it.master + ' 应有 ' + PRIM_PINS[k] + ' 个端子，实际 ' + it.nodes.length);
        } else {
          checks.undef.push(n + '.' + it.name + ' → ' + it.master);
        }
      });
      s.netCount = count;
      Object.keys(count).forEach(function (x) {
        if (s.ports.indexOf(x) < 0 && count[x] === 1) checks.single.push(n + '：' + x);
      });
      s.ports.forEach(function (p) { if (!count[p]) checks.unused.push(n + '：' + p); });
    });
    nl.checks = checks;
    // 展开统计（含实例参数覆盖不影响器件数）
    var memo = {};
    function flat(n, stack) {
      if (memo[n]) return memo[n];
      if (stack.indexOf(n) >= 0) return { N: 0, P: 0, C: 0, R: 0 };
      var r = { N: 0, P: 0, C: 0, R: 0 };
      S[n].inst.forEach(function (it) {
        var k = kind(it.master);
        if (S[it.master]) { var c = flat(it.master, stack.concat(n)); r.N += c.N; r.P += c.P; r.C += c.C; r.R += c.R; }
        else if (k) r[k]++;
      });
      return (memo[n] = r);
    }
    nl.order.forEach(function (n) { S[n].flat = flat(n, []); });
    nl.roots = nl.order.filter(function (n) { return !nl.usedBy[n].length; });
    // 自顶向下的展示顺序（BFS）
    var seen = {}, q = nl.roots.slice(), out = [];
    while (q.length) {
      var n = q.shift();
      if (seen[n]) continue;
      seen[n] = 1; out.push(n);
      S[n].inst.forEach(function (it) { if (S[it.master] && !seen[it.master]) q.push(it.master); });
    }
    nl.order.forEach(function (n) { if (!seen[n]) out.push(n); });
    nl.display = out;
  }

  /* ---------------- 子电路 → 负责角色 ---------------- */
  function computeOwners() {
    OWNER = {};
    (D.modules || []).forEach(function (m) {
      (m.subckts || []).forEach(function (s) {
        var re = /(\w+)\s*\(/g, k;
        while ((k = re.exec(s))) if (NL.subckts[k[1]] && !OWNER[k[1]]) OWNER[k[1]] = m.id;
      });
    });
    // 未登记的子电路：若所有上层使用者属于同一角色，则继承
    for (var pass = 0; pass < 4; pass++) {
      NL.order.forEach(function (n) {
        if (OWNER[n]) return;
        var owners = {};
        NL.usedBy[n].forEach(function (u) { if (OWNER[u.parent]) owners[OWNER[u.parent]] = 1; });
        var ks = Object.keys(owners);
        if (ks.length === 1) OWNER[n] = ks[0];
      });
    }
  }
  function roleChip(n) {
    var id = OWNER[n];
    var m = (D.modules || []).filter(function (x) { return x.id === id; })[0];
    if (!m) return '';
    return '<span class="role-chip"><span class="role-dot" style="--rc:' + (ROLE_VAR[id] || 'var(--role-top)') + '"></span>' + esc(m.role) + '</span>';
  }

  /* 看板 JSON 中 modules[].subckts 记录的端口顺序是否与网表一致 */
  function jsonPortChecks() {
    var bad = [], n = 0;
    (D.modules || []).forEach(function (m) {
      (m.subckts || []).forEach(function (s) {
        s.split('·').forEach(function (part) {
          var k = /^\s*(\w+)\s*\(([^)]*)\)/.exec(part);
          if (!k || /\.\./.test(k[2]) || !NL.subckts[k[1]]) return;
          n++;
          var want = NL.subckts[k[1]].ports.join(' '), got = k[2].trim().split(/\s+/).join(' ');
          if (want !== got) bad.push(m.role + ' · ' + k[1] + '：看板记录 (' + got + ')，网表为 (' + want + ')');
        });
      });
    });
    return { n: n, bad: bad };
  }

  /* ---------------- 渲染 ---------------- */
  function net(x) { return '<span class="net" role="button" tabindex="0" data-net="' + esc(x) + '">' + esc(x) + '</span>'; }
  function anchor(n) { return 'sub-' + n; }

  function renderTree() {
    var S = NL.subckts;
    function node(n, count, depth, stack) {
      var s = S[n];
      var kids = [], seen = {};
      s.inst.forEach(function (it) {
        if (!S[it.master]) return;
        if (!seen[it.master]) { seen[it.master] = 0; kids.push(it.master); }
        seen[it.master]++;
      });
      var mos = s.flat.N + s.flat.P;
      var html = '<li><a href="#' + anchor(n) + '" data-sub="' + esc(n) + '"><span class="tn mono">' + esc(n) + '</span>' +
        (count > 1 ? '<span class="tx mono">×' + count + '</span>' : '') + '<span class="tc tnum">' + mos + ' MOS</span></a>';
      if (kids.length && stack.indexOf(n) < 0) {
        html += '<ul>' + kids.map(function (k) { return node(k, seen[k], depth + 1, stack.concat(n)); }).join('') + '</ul>';
      }
      return html + '</li>';
    }
    $('#nl-tree').innerHTML = (window.SarDiagrams ? '<a href="#behavioral" class="nl-tree-behav" data-sub="behavioral">行为级框图</a>' : '') +
      '<ul>' + NL.roots.map(function (r) { return node(r, 1, 0, []); }).join('') + '</ul>';
    $('#nl-select').innerHTML = (window.SarDiagrams ? '<option value="behavioral">行为级框图</option>' : '') + NL.display.map(function (n) { return '<option value="' + esc(n) + '">' + esc(n) + '</option>'; }).join('');
  }

  function checkRow(ok, okText, badText, details, warnOnly) {
    var cls = ok ? 'ok' : (warnOnly ? 'warn' : 'bad');
    return '<li class="' + cls + '">' + icon(ok ? 'check' : 'alert') + '<div><div>' + (ok ? okText : badText) + '</div>' +
      (!ok && details.length ? '<ul class="nl-issues">' + details.slice(0, 12).map(function (d) { return '<li class="mono">' + esc(d) + '</li>'; }).join('') + (details.length > 12 ? '<li>… 共 ' + details.length + ' 项</li>' : '') + '</ul>' : '') + '</div></li>';
  }

  function renderSummary(path) {
    var c = NL.checks, top = NL.roots[0] && NL.subckts[NL.roots[0]];
    var jp = jsonPortChecks();
    var globals = Object.keys(NL.globals).map(function (k) { return '<code>' + esc(k) + '=' + esc(NL.globals[k]) + '</code>'; }).join(' ');
    var cdac = NL.subckts.cdac_8b_single;
    var cdacC = null;
    if (cdac) {
      var scope = Object.assign({}, NL.globals, cdac.params);
      cdacC = cdac.inst.filter(function (it) { return kind(it.master) === 'C'; }).reduce(function (a, it) {
        var v = it.params.c != null ? tryEval(it.params.c, scope) : null;
        return a == null || v == null ? null : a + v;
      }, 0);
    }
    var tiles = [
      ['子电路', NL.order.length, '个'],
      ['顶层展开 MOS', top ? top.flat.N + top.flat.P : '—', top ? 'N ' + top.flat.N + ' · P ' + top.flat.P : ''],
      ['电容', top ? top.flat.C : '—', cdacC ? '单边 CDAC ' + fmtCap(cdacC) : ''],
      ['例化语句', c.inst, '处']
    ];
    var ok1 = !c.pin.length, ok2 = !c.undef.length, ok3 = !c.single.length && !c.unused.length, ok4 = !jp.bad.length;
    return '' +
      '<div class="section-head"><div><h2><span class="num">NET</span>网表与框图</h2>' +
      '<p>由 <a href="' + esc(base() + path) + '" target="_blank" rel="noopener"><code>' + esc(path) + '</code></a> 实时解析（行为级仿真任务的同步交付物）。先看行为级框图，再从框图逐层点进各单元；每个单元的器件明细默认折叠，点击节点名可高亮其全部连接。</p></div>' +
      '<a class="btn-ghost" href="' + esc(repo() + '/blob/' + (D.project.defaultBranch || 'main') + '/' + path) + '" target="_blank" rel="noopener">' + icon('ext') + '在 GitHub 查看源文件</a></div>' +
      renderBehavioral() +
      '<div class="nl-tiles">' + tiles.map(function (t) {
        return '<div class="card nl-tile"><div class="label">' + esc(t[0]) + '</div><div class="value tnum">' + esc(t[1]) + '</div><div class="foot">' + esc(t[2]) + '</div></div>';
      }).join('') + '</div>' +
      '<div class="grid-2 nl-top">' +
      '<div class="card card-pad"><h3>一致性检查</h3><ul class="nl-checks">' +
      checkRow(ok1, '全部 ' + c.inst + ' 处例化的端口 / 端子数与定义一致', '端口数不一致 ' + c.pin.length + ' 处', c.pin) +
      checkRow(ok2, '所有例化主体均已定义（子电路或 MOS / 电容原语）', '有 ' + c.undef.length + ' 处例化的主体未定义', c.undef) +
      checkRow(ok3, '无单连接内部节点，无未使用端口', '可能悬空：单连接节点 ' + c.single.length + ' 个，未用端口 ' + c.unused.length + ' 个', c.single.concat(c.unused), true) +
      checkRow(ok4, '看板记录的 ' + jp.n + ' 条子电路端口顺序与网表一致', '看板记录的端口顺序与网表不符 ' + jp.bad.length + ' 处（请更新 project_status.json）', jp.bad, true) +
      (NL.errors.length ? checkRow(false, '', '有 ' + NL.errors.length + ' 行未能解析', NL.errors, true) : '') +
      '</ul></div>' +
      '<div class="card card-pad"><h3>文件说明</h3>' +
      (NL.header.length ? '<p class="nl-notes">' + esc(NL.header.join('\n')) + '</p>' : '') +
      (globals ? '<p class="small muted" style="margin:10px 0 0">全局参数：' + globals + '</p>' : '') +
      '<p class="small muted" style="margin:6px 0 0">MOS 端子顺序为 D G S B；尺寸为网表中的初始值，需按实际 PDK 器件核对。</p>' +
      '</div></div>';
  }

  function renderBehavioral() {
    if (!window.SarDiagrams) return '';
    var ms = D.project.metricsSummary;
    return '<section class="card nl-behav" id="behavioral" data-sub="behavioral">' +
      '<div class="nl-sub-head"><div class="nl-sub-title"><h3>行为级框图</h3><span class="badge">sim/sar_model.py</span></div>' +
      (ms ? '<a class="btn-ghost" href="' + esc(base() + ms) + '" target="_blank" rel="noopener">' + icon('ext') + '扫描数据</a>' : '') + '</div>' +
      '<div class="nl-sub-body"><p class="small muted" style="margin:0 0 10px">行为级 Python 模型的信号流。每个模块下方注明实现它的子电路，点击可跳到对应的单元框图；带圈数字标出模型中可扫描的非理想因素，范围与结果读自仿真输出。</p>' +
      window.SarDiagrams.behavioral({
        metrics: METRICS,
        has: function (n) { return !!NL.subckts[n]; },
        roleOf: function (n) { return OWNER[n] || null; }
      }) + '</div></section>';
  }

  function renderSub(n, path) {
    var s = NL.subckts[n];
    var scope = Object.assign({}, NL.globals, s.params);
    var mos = s.inst.filter(function (it) { var k = kind(it.master); return k === 'N' || k === 'P'; });
    var caps = s.inst.filter(function (it) { var k = kind(it.master); return k === 'C' || k === 'R'; });
    var subs = s.inst.filter(function (it) { return NL.subckts[it.master]; });
    var other = s.inst.filter(function (it) { return !NL.subckts[it.master] && !kind(it.master); });

    function valCell(expr, fmtFn) {
      if (expr == null) return '<span class="na">—</span>';
      var v = tryEval(expr, scope);
      var plain = /^[\d.]+[a-zA-Z]*$/.test(expr);
      return '<span class="tnum">' + esc(fmtFn(v)) + '</span>' + (!plain || v == null ? '<span class="nl-expr mono">' + esc(expr) + '</span>' : '');
    }
    function extraParams(p, skip) {
      var ks = Object.keys(p).filter(function (k) { return skip.indexOf(k) < 0; });
      return ks.length ? ks.map(function (k) { return '<code>' + esc(k) + '=' + esc(p[k]) + '</code>'; }).join(' ') : '';
    }

    var mosTable = mos.length ? '<h4>MOS 管 <span class="muted">（' + mos.length + '）</span></h4><div class="table-scroll"><table class="plain nl-table"><thead><tr><th>实例</th><th>类型</th><th>D</th><th>G</th><th>S</th><th>B</th><th>W</th><th>L</th><th>m</th><th>其他</th></tr></thead><tbody>' +
      mos.map(function (it) {
        var k = kind(it.master);
        return '<tr><td class="mono strong">' + esc(it.name) + '</td><td><span class="mos-k ' + k + '" title="' + esc(it.master) + '">' + (k === 'N' ? 'NMOS' : 'PMOS') + '</span></td>' +
          it.nodes.slice(0, 4).map(function (x) { return '<td>' + net(x) + '</td>'; }).join('') +
          '<td>' + valCell(it.params.w, fmtLen) + '</td><td>' + valCell(it.params.l, fmtLen) + '</td>' +
          '<td class="tnum">' + esc(it.params.m || '1') + '</td><td>' + extraParams(it.params, ['w', 'l', 'm']) + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '';

    var capTable = caps.length ? '<h4>电容 / 电阻 <span class="muted">（' + caps.length + '）</span></h4><div class="table-scroll"><table class="plain nl-table"><thead><tr><th>实例</th><th>+</th><th>−</th><th>数值</th><th>其他</th></tr></thead><tbody>' +
      caps.map(function (it) {
        var k = kind(it.master);
        return '<tr><td class="mono strong">' + esc(it.name) + '</td><td>' + net(it.nodes[0]) + '</td><td>' + net(it.nodes[1]) + '</td>' +
          '<td>' + (k === 'C' ? valCell(it.params.c, fmtCap) : esc(it.params.r || '—')) + '</td><td>' + extraParams(it.params, ['c', 'r']) + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '';

    var subTable = subs.length ? '<h4>子电路例化 <span class="muted">（' + subs.length + '）</span></h4><div class="table-scroll"><table class="plain nl-table"><thead><tr><th>实例</th><th>主体</th><th>端口 → 节点</th><th>参数覆盖</th></tr></thead><tbody>' +
      subs.map(function (it) {
        var ports = NL.subckts[it.master].ports;
        return '<tr><td class="mono strong">' + esc(it.name) + '</td><td><a class="mono" href="#' + anchor(it.master) + '">' + esc(it.master) + '</a></td>' +
          '<td><div class="pinmap">' + it.nodes.map(function (x, i) {
            return '<span class="pm"><span class="pp mono">' + esc(ports[i] || '?') + '</span>' + net(x) + '</span>';
          }).join('') + '</div></td><td>' + (extraParams(it.params, []) || '<span class="na">—</span>') + '</td></tr>';
      }).join('') + '</tbody></table></div>' : '';

    var otherTable = other.length ? '<h4>其他器件</h4><ul class="small">' + other.map(function (it) {
      return '<li class="mono">' + esc(it.name) + ' (' + esc(it.nodes.join(' ')) + ') ' + esc(it.master) + '</li>';
    }).join('') + '</ul>' : '';

    var usedBy = {};
    NL.usedBy[n].forEach(function (u) { usedBy[u.parent] = (usedBy[u.parent] || 0) + 1; });
    var usedHtml = Object.keys(usedBy).length ? Object.keys(usedBy).map(function (p) {
      return '<a class="mono" href="#' + anchor(p) + '">' + esc(p) + '</a>' + (usedBy[p] > 1 ? ' ×' + usedBy[p] : '');
    }).join('，') : '<span class="muted">顶层（无上层例化）</span>';

    var params = Object.keys(s.params).map(function (k) { return '<code>' + esc(k) + '=' + esc(s.params[k]) + '</code>'; }).join(' ');
    var src = NL.lines.slice(s.start - 1, s.end).map(function (l, i) {
      return '<span class="ln">' + (s.start + i) + '</span>' + highlight(l);
    }).join('\n');
    var f = s.flat;

    return '<section class="card nl-sub" id="' + anchor(n) + '" data-sub="' + esc(n) + '">' +
      '<div class="nl-sub-head"><div class="nl-sub-title"><h3 class="mono">' + esc(n) + '</h3>' + roleChip(n) +
      '<span class="badge">' + (f.N + f.P) + ' MOS' + (f.C ? ' · ' + f.C + ' C' : '') + '（展开）</span></div>' +
      '<a class="btn-ghost" href="' + esc(blobLines(path, s.start, s.end)) + '" target="_blank" rel="noopener">' + icon('ext') + 'L' + s.start + '–' + s.end + '</a></div>' +
      '<div class="nl-sub-body">' +
      '<div class="nl-ports"><span class="k">端口顺序</span><span class="ports">(' + s.ports.map(function (p, i) {
        return '<span class="port"><sup>' + (i + 1) + '</sup>' + net(p) + '</span>';
      }).join(' ') + ')</span></div>' +
      (params ? '<div class="nl-ports"><span class="k">默认参数</span><span>' + params + '</span></div>' : '') +
      '<div class="nl-ports"><span class="k">被例化于</span><span>' + usedHtml + '</span></div>' +
      (s.notes.length ? '<div class="nl-notes-box">' + icon('info') + '<p class="nl-notes">' + esc(s.notes.join('\n')) + '</p></div>' : '') +
      '<figure class="nl-diagram-fig"><div class="nl-diagram" data-sub="' + esc(n) + '"><div class="nl-d-ph">框图生成中 …</div></div>' +
      '<figcaption class="small muted">' + (subs.length
        ? '单元方框图：左侧输入、右侧输出' + (mos.length ? '；本单元的 MOS 管合并为“晶体管级核心”方框' : '') + '；电源 / 地端口省略。点击方框跳到该子电路，悬停连线显示节点名。'
        : '晶体管级简图：自动排版，衬底按常规接法省略（非常规接法标在尺寸后）。悬停连线显示节点名。') + '</figcaption></figure>' +
      '<p class="nl-net-info small muted" aria-live="polite"></p>' +
      '<details class="nl-detail"><summary>器件与连接明细（' + [mos.length ? mos.length + ' MOS' : '', caps.length ? caps.length + ' 个电容 / 电阻' : '', subs.length ? subs.length + ' 处子电路例化' : ''].filter(Boolean).join(' · ') + '）</summary>' +
      mosTable + capTable + subTable + otherTable + '</details>' +
      '<details class="nl-src"><summary>网表源码（第 ' + s.start + '–' + s.end + ' 行）</summary><pre class="code">' + src + '</pre></details>' +
      '</div></section>';
  }

  function highlight(line) {
    var ci = line.indexOf('//');
    var code = ci >= 0 ? line.slice(0, ci) : line, cm = ci >= 0 ? line.slice(ci) : '';
    var h, m;
    if ((m = /^(\s*)(subckt|ends|parameters|simulator)\b(.*)$/.exec(code))) {
      h = esc(m[1]) + '<span class="k">' + m[2] + '</span>' + esc(m[3]).replace(/(\w+)(=)/g, '<span class="p">$1</span>$2');
      if (m[2] === 'subckt' || m[2] === 'ends') h = h.replace(/(<\/span>\s+)(\w+)/, '$1<span class="i">$2</span>');
    } else if ((m = /^(\s*)(\w+)(\s*\()([^)]*)(\)\s*)(\w+)(.*)$/.exec(code))) {
      h = esc(m[1]) + '<span class="i">' + esc(m[2]) + '</span>' + esc(m[3]) + '<span class="n">' + esc(m[4]) + '</span>' + esc(m[5]) +
        '<span class="m">' + esc(m[6]) + '</span>' + esc(m[7]).replace(/(\w+)(=)/g, '<span class="p">$1</span>$2');
    } else h = esc(code);
    return h + (cm ? '<span class="c">' + esc(cm) + '</span>' : '');
  }

  function bindInteractions() {
    function toggleNet(el) {
      var card = el.closest('.nl-sub');
      if (!card) return;
      var name = el.getAttribute('data-net');
      var on = !el.classList.contains('on');
      $all('.net.on', card).forEach(function (x) { x.classList.remove('on'); });
      var info = $('.nl-net-info', card);
      if (on) {
        var hits = $all('.net[data-net="' + CSS.escape(name) + '"]', card);
        hits.forEach(function (x) { x.classList.add('on'); });
        var s = NL.subckts[card.getAttribute('data-sub')];
        var isPort = s.ports.indexOf(name) >= 0;
        info.innerHTML = '节点 <code>' + esc(name) + '</code>' + (isPort ? '（端口 #' + (s.ports.indexOf(name) + 1) + '）' : '（内部节点）') + '：在本子电路中连接 ' + (s.netCount[name] || 0) + ' 个器件端子。';
      } else info.textContent = '';
    }
    document.addEventListener('click', function (e) {
      if (!e.target.closest) return;
      var el = e.target.closest('.net');
      if (el) { toggleNet(el); return; }
      var lk = e.target.closest('.nl-d-link');
      if (lk) { location.hash = anchor(lk.getAttribute('data-target')); return; }
      var w = e.target.closest('.nl-d-wire');
      if (w && w.getAttribute('data-net')) {
        var card = w.closest('.nl-sub');
        var first = card && $('.net[data-net="' + CSS.escape(w.getAttribute('data-net')) + '"]', card);
        if (first) toggleNet(first);
      }
    });
    function wireHover(e, on) {
      var w = e.target.closest && e.target.closest('.nl-d-wire');
      if (!w) return;
      var svg = w.closest('svg'), nn = w.getAttribute('data-net');
      $all('.nl-d-wire.hl', svg).forEach(function (x) { x.classList.remove('hl'); });
      var tip = svg.parentNode.querySelector('.nl-d-tip');
      if (on && nn) {
        $all('.nl-d-wire[data-net="' + CSS.escape(nn) + '"]', svg).forEach(function (x) { x.classList.add('hl'); });
        if (!tip) { tip = document.createElement('div'); tip.className = 'nl-d-tip mono'; svg.parentNode.appendChild(tip); }
        tip.textContent = nn;
        tip.hidden = false;
      } else if (tip) tip.hidden = true;
    }
    document.addEventListener('mouseover', function (e) { wireHover(e, true); });
    document.addEventListener('mouseout', function (e) { wireHover(e, false); });
    document.addEventListener('keydown', function (e) {
      if ((e.key === 'Enter' || e.key === ' ') && e.target.classList && e.target.classList.contains('net')) { e.preventDefault(); toggleNet(e.target); }
      if (e.key === 'Enter' && e.target.classList && e.target.classList.contains('nl-d-link')) location.hash = anchor(e.target.getAttribute('data-target'));
    });
    $('#nl-select').addEventListener('change', function () { location.hash = this.value === 'behavioral' ? 'behavioral' : anchor(this.value); });
    if ('IntersectionObserver' in window) {
      var links = $all('#nl-tree a');
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (!en.isIntersecting) return;
          var n = en.target.getAttribute('data-sub');
          links.forEach(function (a) { a.classList.toggle('active', a.getAttribute('data-sub') === n); });
          $('#nl-select').value = n;
        });
      }, { rootMargin: '-80px 0px -70% 0px' });
      $all('.nl-sub, .nl-behav').forEach(function (s) { io.observe(s); });
    }
  }

  // 跳转到某张卡片后，上方的框图陆续生成会把它挤下去：生成后若用户没有手动滚动，就重新对齐
  var pending = null;
  function setPending() {
    var id = decodeURIComponent(location.hash.slice(1));
    var el = id && document.getElementById(id);
    pending = el ? { el: el, t: Date.now() } : null;
  }
  function realign() {
    if (pending && Date.now() - pending.t < 5000) pending.el.scrollIntoView({ behavior: 'instant' });
  }
  ['wheel', 'touchstart', 'keydown', 'mousedown'].forEach(function (ev) {
    window.addEventListener(ev, function () { pending = null; }, { passive: true });
  });
  window.addEventListener('hashchange', setPending);

  function bindDiagrams() {
    if (!window.SarDiagrams) return;
    var hosts = $all('.nl-diagram');
    function draw(h) {
      if (h.getAttribute('data-drawn')) return;
      h.setAttribute('data-drawn', '1');
      window.SarDiagrams.cell(h, { NL: NL, name: h.getAttribute('data-sub'), kind: kind, tryEval: tryEval, globals: NL.globals }).then(realign);
    }
    if (!('IntersectionObserver' in window)) { hosts.forEach(draw); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { io.unobserve(en.target); draw(en.target); } });
    }, { rootMargin: '600px 0px' });
    hosts.forEach(function (h) { io.observe(h); });
  }

  document.addEventListener('DOMContentLoaded', function () {
    bindTheme();
    fetch(DATA_URL, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status + ' · ' + DATA_URL);
      return r.json();
    }).then(function (data) {
      D = data; D.project = D.project || {};
      var rl = $('#repo-link');
      if (repo()) rl.href = repo(); else rl.style.display = 'none';
      var path = D.project.netlist || 'netlist/sar_adc_8b_template.scs';
      return fetch(base() + path, { cache: 'no-cache' }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status + ' · ' + path);
        return r.text();
      }).then(function (text) {
        NL = parseNetlist(text);
        computeOwners();
        renderTree();
        var ms = D.project.metricsSummary;
        return (ms ? fetch(base() + ms, { cache: 'no-cache' }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }) : Promise.resolve(null)).then(function (m) {
        METRICS = m;
        $('#nl-app').innerHTML = renderSummary(path) + NL.display.map(function (n) { return renderSub(n, path); }).join('');
        bindInteractions();
        bindDiagrams();
        if (location.hash) { setPending(); realign(); }
        });
      });
    }).catch(function (e) {
      $('#nl-app').innerHTML = '<div class="boot error"><h2>网表加载失败</h2><p>' + esc(e.message) +
        '</p><p>本地预览请在仓库根目录运行 <code>python3 -m http.server 8000</code>，然后访问 <code>http://localhost:8000/site/netlist.html</code>。</p></div>';
    });
  });
})();
