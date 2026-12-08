/* =====================================================================
   网表浏览页的两层框图
   1) 行为级框图：sim/sar_model.py 的信号流，非理想因素的扫描范围读自
      metrics_summary.json；每个模块链接到实现它的子电路。
   2) 单元框图：把解析后的 Spectre 子电路转换成 Yosys 风格的 JSON，
      交给 netlistsvg + ELK 在浏览器里自动排版（assets/vendor/netlistsvg）。
      - 含子电路例化的单元 → 方框图；其中的 MOS 管合并成一个“晶体管级核心”方框
      - 只含 MOS / 电容的叶单元 → 晶体管级简图（电源与地画成符号）
   入口：window.SarDiagrams.behavioral(...) / .cell(...)，由 netlist.js 调用。
   ===================================================================== */
(function () {
  'use strict';

  var VENDOR = 'assets/vendor/netlistsvg/';
  var SCRIPTS = ['elk.bundled.js', 'netlistsvg.bundle.js'];   // netlistsvg 依赖全局 ELK，须先加载
  var SUPPLY_NET = /^(vdd\w*|vss\w*|gnd\w*|0)$/i;   // 电源 / 地节点
  var SUPPLY_PIN = /^(vdd|vss|vcc|vee|gnd)$/i;      // 子电路的电源端口：方框图中省略
  var GROUND_NET = /^(vss\w*|gnd\w*|0)$/i;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmtNum(v) { return String(+(+v).toPrecision(3)); }

  /* ---------------- 按需加载 netlistsvg ---------------- */
  var loading = null;
  function loadLib() {
    if (window.netlistsvg) return Promise.resolve(window.netlistsvg);
    if (loading) return loading;
    function add(src) {
      return new Promise(function (resolve, reject) {
        var s = document.createElement('script');
        s.src = VENDOR + src;
        s.onload = resolve;
        s.onerror = function () { reject(new Error('无法加载 ' + VENDOR + src)); };
        document.head.appendChild(s);
      });
    }
    loading = SCRIPTS.reduce(function (p, src) { return p.then(function () { return add(src); }); }, Promise.resolve()).then(function () {
      if (!window.netlistsvg || !window.ELK) throw new Error('netlistsvg / ELK 未加载');
      return window.netlistsvg;
    });
    return loading;
  }

  /* ---------------- 端口方向推断 ----------------
     端口接到 MOS 漏极，或接到下层子电路的输出端口 → 输出；其余 → 输入。 */
  function makeDirs(NL, kind) {
    var memo = {};
    function dirs(n) {
      if (memo[n]) return memo[n];
      var s = NL.subckts[n], out = {};
      memo[n] = {};
      s.inst.forEach(function (it) {
        var k = kind(it.master);
        if (k === 'N' || k === 'P') out[it.nodes[0]] = true;
        else if (NL.subckts[it.master]) {
          var cd = dirs(it.master);
          NL.subckts[it.master].ports.forEach(function (p, i) { if (cd[p] === 'out') out[it.nodes[i]] = true; });
        }
      });
      var r = {};
      s.ports.forEach(function (p) { r[p] = out[p] ? 'out' : 'in'; });
      return (memo[n] = r);
    }
    return dirs;
  }

  /* ---------------- 皮肤（符号库）生成 ---------------- */
  function textW(s, px) {
    px = px || 6.4;
    return Array.prototype.reduce.call(String(s), function (w, c) { return w + (/[\u2e80-\uffff]/.test(c) ? px * 1.85 : px); }, 0);
  }
  function skinOpen(dir) {
    var between = dir === 'RIGHT' ? 36 : 14, node = dir === 'RIGHT' ? 22 : 30;
    return '<svg xmlns="http://www.w3.org/2000/svg" xmlns:s="https://github.com/nturley/netlistsvg">' +
      '<s:properties constants="false" splitsAndJoins="' + (dir === 'RIGHT') + '" genericsLaterals="true">' +
      '<s:layoutEngine org.eclipse.elk.layered.spacing.nodeNodeBetweenLayers="' + between + '"' +
      ' org.eclipse.elk.spacing.nodeNode="' + node + '"' +
      (dir === 'DOWN' ? ' org.eclipse.elk.layered.compaction.postCompaction.strategy="4"' : '') +
      ' org.eclipse.elk.direction="' + dir + '"/></s:properties><style></style>';
  }
  var COMMON = '' +
    '<g s:type="inputExt" s:width="34" s:height="16"><s:alias val="$_inputExt_"/>' +
    '<text x="-4" y="12" class="nl-d-io-t end" s:attribute="ref">in</text>' +
    '<path d="M0,0 H24 L34,8 L24,16 H0 Z" class="nl-d-io $cell_id"/>' +
    '<g s:x="34" s:y="8" s:pid="Y" s:position="right"/></g>' +
    '<g s:type="outputExt" s:width="34" s:height="16"><s:alias val="$_outputExt_"/>' +
    '<text x="38" y="12" class="nl-d-io-t" s:attribute="ref">out</text>' +
    '<path d="M0,8 L10,0 H34 V16 H10 Z" class="nl-d-io $cell_id"/>' +
    '<g s:x="0" s:y="8" s:pid="A" s:position="left"/></g>' +
    '<g s:type="generic" s:width="40" s:height="30">' +
    '<text x="20" y="-4" class="nl-d-ref mid" s:attribute="ref">generic</text>' +
    '<rect width="40" height="30" s:generic="body" class="nl-d-box $cell_id"/>' +
    '<g transform="translate(40,10)" s:x="40" s:y="10" s:pid="out0" s:position="right"><text x="3" y="-3">out0</text></g>' +
    '<g transform="translate(40,20)" s:x="40" s:y="20" s:pid="out1" s:position="right"><text x="3" y="-3">out1</text></g>' +
    '<g transform="translate(0,10)" s:x="0" s:y="10" s:pid="in0" s:position="left"><text x="-3" y="-3" class="end">in0</text></g>' +
    '<g transform="translate(0,20)" s:x="0" s:y="20" s:pid="in1" s:position="left"><text x="-3" y="-3" class="end">in1</text></g></g>';

  var SPLITJOIN = '' +
    '<g s:type="split" s:width="4" s:height="30"><s:alias val="$_split_"/>' +
    '<rect width="4" height="30" class="nl-d-bar" s:generic="body"/>' +
    '<g s:x="0" s:y="15" s:pid="in"/>' +
    '<g transform="translate(4,8)" s:x="4" s:y="8" s:pid="out0"><text x="3" y="-2" class="nl-d-bit">hi:lo</text></g>' +
    '<g transform="translate(4,22)" s:x="4" s:y="22" s:pid="out1"><text x="3" y="-2" class="nl-d-bit">hi:lo</text></g></g>' +
    '<g s:type="join" s:width="4" s:height="30"><s:alias val="$_join_"/>' +
    '<rect width="4" height="30" class="nl-d-bar" s:generic="body"/>' +
    '<g s:x="4" s:y="15" s:pid="out"/>' +
    '<g transform="translate(0,8)" s:x="0" s:y="8" s:pid="in0"><text x="-3" y="-2" class="nl-d-bit end">hi:lo</text></g>' +
    '<g transform="translate(0,22)" s:x="0" s:y="22" s:pid="in1"><text x="-3" y="-2" class="nl-d-bit end">hi:lo</text></g></g>';

  // 电源 / 地符号：DOWN 布局中电源在上、地在下；RIGHT 布局中同样的符号
  var RAILS = '' +
    '<g s:type="vcc" s:width="20" s:height="22"><s:alias val="vcc"/>' +
    '<text x="10" y="-3" class="nl-d-rail mid" s:attribute="name">vdd</text>' +
    '<path d="M2,0 H18 M10,0 V22" class="nl-d-sym $cell_id"/>' +
    '<g s:x="10" s:y="22" s:pid="A" s:position="bottom"/></g>' +
    '<g s:type="gnd" s:width="20" s:height="22"><s:alias val="gnd"/>' +
    '<text x="22" y="20" class="nl-d-rail" s:attribute="name">vss</text>' +
    '<path d="M10,0 V12 M1,12 H19 M5,16.5 H15 M8.5,21 H11.5" class="nl-d-sym $cell_id"/>' +
    '<g s:x="10" s:y="0" s:pid="A" s:position="top"/></g>';

  // MOS：漏 / 源在上下，栅在左；体端不画（非常规接法写在尺寸标注里）
  var MOS = '' +
    '<g s:type="nmos" s:width="30" s:height="44"><s:alias val="nmos"/>' +
    '<text x="25" y="16" class="nl-d-ref" s:attribute="ref">M</text>' +
    '<text x="25" y="28" class="nl-d-val" s:attribute="size">w</text>' +
    '<path d="M0,22 H9 M9,13 V31 M13,11 V33 M13,14 H20 V0 M13,30 H20 V44" class="nl-d-sym $cell_id"/>' +
    '<path d="M20,30 L15.5,27.5 V32.5 Z" class="nl-d-fill $cell_id"/>' +
    '<g s:x="20" s:y="0" s:pid="D" s:position="top"/>' +
    '<g s:x="0" s:y="22" s:pid="G" s:position="left"/>' +
    '<g s:x="20" s:y="44" s:pid="S" s:position="bottom"/></g>' +
    '<g s:type="pmos" s:width="30" s:height="44"><s:alias val="pmos"/>' +
    '<text x="25" y="16" class="nl-d-ref" s:attribute="ref">M</text>' +
    '<text x="25" y="28" class="nl-d-val" s:attribute="size">w</text>' +
    '<circle cx="6.5" cy="22" r="2.6" class="nl-d-sym $cell_id"/>' +
    '<path d="M0,22 H3.9 M9,13 V31 M13,11 V33 M13,14 H20 V0 M13,30 H20 V44" class="nl-d-sym $cell_id"/>' +
    '<path d="M13,14 L17.5,11.5 V16.5 Z" class="nl-d-fill $cell_id"/>' +
    '<g s:x="20" s:y="0" s:pid="S" s:position="top"/>' +
    '<g s:x="0" s:y="22" s:pid="G" s:position="left"/>' +
    '<g s:x="20" s:y="44" s:pid="D" s:position="bottom"/></g>' +
    '<g s:type="cap_v" s:width="20" s:height="30"><s:alias val="cap_v"/>' +
    '<text x="24" y="12" class="nl-d-ref" s:attribute="ref">C</text>' +
    '<text x="24" y="24" class="nl-d-val" s:attribute="size">c</text>' +
    '<path d="M10,0 V12 M1,12 H19 M1,18 H19 M10,18 V30" class="nl-d-sym $cell_id"/>' +
    '<g s:x="10" s:y="0" s:pid="A" s:position="top"/>' +
    '<g s:x="10" s:y="30" s:pid="B" s:position="bottom"/></g>';

  // 横向电容（方框图中用）：左 = 第 2 个节点（底板），右 = 第 1 个节点（顶板）
  var CAP_H = '' +
    '<g s:type="cap_h" s:width="30" s:height="20"><s:alias val="cap_h"/>' +
    '<text x="15" y="-12" class="nl-d-ref mid" s:attribute="ref">C</text>' +
    '<text x="15" y="-2" class="nl-d-val mid" s:attribute="size">c</text>' +
    '<path d="M0,10 H12 M12,1 V19 M18,1 V19 M18,10 H30" class="nl-d-sym $cell_id"/>' +
    '<g s:x="0" s:y="10" s:pid="B" s:position="left"/>' +
    '<g s:x="30" s:y="10" s:pid="A" s:position="right"/></g>';

  // 子电路方框：标题在框内，左侧输入，右侧输出；实例名在框上方，参数覆盖在框下方
  function boxTpl(type, title, ins, outs, cls) {
    var maxIn = Math.max.apply(null, ins.map(function (p) { return p.length; }).concat(0));
    var maxOut = Math.max.apply(null, outs.map(function (p) { return p.length; }).concat(0));
    var w = Math.max(64, textW('x'.repeat(maxIn + maxOut), 6.2) + 30, textW(title, 6.8) + 18);
    w = Math.ceil(w / 4) * 4;
    var rows = Math.max(ins.length, outs.length, 1);
    var top = 26, gap = 15, h = top + rows * gap;
    var s = '<g s:type="' + esc(type) + '" s:width="' + w + '" s:height="' + h + '"><s:alias val="' + esc(type) + '"/>' +
      (cls === 'nl-d-core' ? '' : '<text x="0" y="-5" class="nl-d-ref" s:attribute="ref">X</text>') +
      '<text x="0" y="' + (h + 12) + '" class="nl-d-val" s:attribute="params">p</text>' +
      '<rect width="' + w + '" height="' + h + '" rx="3" class="nl-d-box ' + (cls || '') + ' $cell_id"/>' +
      '<text x="' + (w / 2) + '" y="15" class="nl-d-title mid">' + esc(title) + '</text>';
    ins.forEach(function (p, i) {
      var y = top + gap * i + 4;
      s += '<g transform="translate(0,' + y + ')" s:x="0" s:y="' + y + '" s:pid="' + esc(p) + '" s:position="left">' +
        '<text x="5" y="3.5" class="nl-d-pin">' + esc(p) + '</text></g>';
    });
    outs.forEach(function (p, i) {
      var y = top + gap * i + 4;
      s += '<g transform="translate(' + w + ',' + y + ')" s:x="' + w + '" s:y="' + y + '" s:pid="' + esc(p) + '" s:position="right">' +
        '<text x="-5" y="3.5" class="nl-d-pin end">' + esc(p) + '</text></g>';
    });
    return s + '</g>';
  }

  /* ---------------- 总线合并：连续的 sp6 sp5 … sp0 → sp[6:0] ---------------- */
  function groupPorts(list) {
    var out = [], i = 0;
    while (i < list.length) {
      var m = /^(.*?[A-Za-z_])(\d+)$/.exec(list[i]), j = i + 1;
      if (m) {
        while (j < list.length) {
          var k = /^(.*?[A-Za-z_])(\d+)$/.exec(list[j]);
          if (!k || k[1] !== m[1]) break;
          j++;
        }
      }
      if (m && j - i >= 3) {
        var last = /(\d+)$/.exec(list[j - 1])[1];
        out.push({ name: m[1] + '[' + m[2] + ':' + last + ']', members: list.slice(i, j) });
        i = j;
      } else { out.push({ name: list[i], members: [list[i]] }); i++; }
    }
    return out;
  }

  /* ---------------- 子电路 → Yosys JSON ---------------- */
  function buildCell(NL, name, kind, tryEval, globals) {
    var dirs = makeDirs(NL, kind);
    var s = NL.subckts[name];
    var scope = Object.assign({}, globals, s.params);
    var isMos = function (it) { var k = kind(it.master); return k === 'N' || k === 'P'; };
    var isPrim = function (it) { return !NL.subckts[it.master] && !!kind(it.master); };
    var subs = s.inst.filter(function (it) { return NL.subckts[it.master]; });
    var prims = s.inst.filter(isPrim);
    var mode = subs.length ? 'block' : 'device';
    var core = mode === 'block' && prims.some(isMos) ? prims : [];

    var bits = {}, next = 2, cells = {}, ports = {}, tpl = {}, netOf = {}, railN = 0;
    function bit(n) { if (!(n in bits)) { bits[n] = next++; netOf[bits[n]] = n; } return bits[n]; }
    function rail(n) {
      var b = next++; railN++;
      netOf[b] = n;
      cells['_rail' + railN] = { type: GROUND_NET.test(n) ? 'gnd' : 'vcc', port_directions: { A: GROUND_NET.test(n) ? 'input' : 'output' }, connections: { A: [b] }, attributes: { name: n } };
      return b;
    }
    function conn(n) { return SUPPLY_NET.test(n) ? rail(n) : bit(n); }

    var pd = dirs(name);
    var busLabel = {};
    var visPorts = s.ports.filter(function (p) { return !SUPPLY_NET.test(p); });
    (mode === 'block' ? groupPorts(visPorts) : visPorts.map(function (p) { return { name: p, members: [p] }; })).forEach(function (g) {
      var bb = g.members.map(bit);
      if (bb.length > 1) busLabel[bb.join(',')] = g.name;
      ports[g.name] = { direction: pd[g.members[0]] === 'out' ? 'output' : 'input', bits: bb };
    });

    function sizeOf(it) {
      var p = it.params, k = kind(it.master);
      if (k === 'C') { var v = p.c != null ? tryEval(p.c, scope) : null; return v != null ? fmtNum(v * 1e15) + 'f' : (p.c || ''); }
      var t = (p.w || '') + (p.m && p.m !== '1' ? '×' + p.m : '');
      var b = it.nodes[3], stdB = k === 'N' ? GROUND_NET.test(b) : SUPPLY_NET.test(b) && !GROUND_NET.test(b);
      if (b && !stdB && b !== it.nodes[2]) t += ' B=' + b;
      return t;
    }

    if (mode === 'device') {
      s.inst.forEach(function (it) {
        var k = kind(it.master);
        if (k === 'N' || k === 'P') {
          // 电流自上而下：PMOS 源→漏、NMOS 漏→源，ELK 会把电源放上、地放下
          cells[it.name] = {
            type: k === 'N' ? 'nmos' : 'pmos',
            port_directions: k === 'N' ? { D: 'input', G: 'input', S: 'output' } : { S: 'input', G: 'input', D: 'output' },
            connections: { D: [conn(it.nodes[0])], G: [conn(it.nodes[1])], S: [conn(it.nodes[2])] },
            attributes: { size: sizeOf(it) }
          };
        } else if (k === 'C' || k === 'R') {
          cells[it.name] = { type: 'cap_v', port_directions: { A: 'input', B: 'output' },
            connections: { A: [conn(it.nodes[0])], B: [conn(it.nodes[1])] }, attributes: { size: sizeOf(it) } };
        }
      });
      return { mods: mkModule(name, ports, cells), skin: skinOpen('DOWN') + COMMON + RAILS + MOS + '</svg>', netOf: netOf, links: {}, mode: mode };
    }

    // ---- 方框图 ----
    var skin = skinOpen('RIGHT') + COMMON + SPLITJOIN + RAILS + CAP_H;
    var links = {};
    // 晶体管级核心：合并所有原语器件
    if (core.length) {
      var touched = {}, drains = {};
      core.forEach(function (it) {
        var k = kind(it.master);
        it.nodes.slice(0, k === 'N' || k === 'P' ? 3 : 2).forEach(function (n) { touched[n] = true; });
        if (k === 'N' || k === 'P') drains[it.nodes[0]] = true;
      });
      var outside = {};
      subs.forEach(function (it) { it.nodes.forEach(function (n) { outside[n] = true; }); });
      var pins = Object.keys(touched).filter(function (n) {
        return !SUPPLY_NET.test(n) && (s.ports.indexOf(n) >= 0 || outside[n]);
      });
      var cin = pins.filter(function (n) { return !drains[n]; }), cout = pins.filter(function (n) { return drains[n]; });
      var nm = core.filter(isMos).length, nc = core.length - nm;
      skin += boxTpl('core', '晶体管级核心 · ' + nm + ' MOS' + (nc ? ' + ' + nc + ' C' : ''), cin, cout, 'nl-d-core');
      var cc = {}, cdir = {};
      cin.forEach(function (n) { cc[n] = [conn(n)]; cdir[n] = 'input'; });
      cout.forEach(function (n) { cc[n] = [conn(n)]; cdir[n] = 'output'; });
      cells['核心'] = { type: 'core', port_directions: cdir, connections: cc, attributes: {} };
    } else {
      prims.forEach(function (it) {
        cells[it.name] = { type: 'cap_h', port_directions: { A: 'output', B: 'input' },
          connections: { A: [conn(it.nodes[0])], B: [conn(it.nodes[1])] }, attributes: { size: sizeOf(it) } };
      });
    }
    var seenTpl = {};
    function busOf(bb, nets) {
      if (bb.length > 1 && !busLabel[bb.join(',')]) {
        var gg = groupPorts(nets);
        busLabel[bb.join(',')] = gg.length === 1 ? gg[0].name : nets[0] + '…' + nets[nets.length - 1];
      }
      return bb;
    }
    // 例化很多时（如 SAR 逻辑），把同一主体、名字只差末尾编号的一组例化折叠成阵列方框
    var items = subs.map(function (it) { return { one: it }; });
    if (subs.length > 16) {
      var byKey = {}, order = [];
      subs.forEach(function (it) {
        var m = /^(.*?)(\d+)$/.exec(it.name);
        var vis = NL.subckts[it.master].ports.filter(function (p) { return !SUPPLY_PIN.test(p); });
        var foldable = m && groupPorts(vis).length === vis.length;
        var k = foldable ? it.master + '|' + m[1] : '#' + it.name;
        if (!byKey[k]) { byKey[k] = []; order.push(k); }
        byKey[k].push(it);
      });
      items = [];
      order.forEach(function (k) {
        var g = byKey[k];
        if (g.length >= 3) items.push({ arr: g });
        else g.forEach(function (it) { items.push({ one: it }); });
      });
    }
    items.forEach(function (item) {
      var it0 = item.one || item.arr[0];
      var m = NL.subckts[it0.master], cd = dirs(it0.master);
      var vis = m.ports.filter(function (p) { return !SUPPLY_PIN.test(p); });
      var cc = {}, cdir = {}, ins = [], outs = [], key, type, title, ov;
      if (item.one) {
        var it = item.one;
        key = it.name; type = 'sub_' + it.master; title = it.master;
        groupPorts(vis).forEach(function (g) {
          var nets = g.members.map(function (p) { return it.nodes[m.ports.indexOf(p)]; });
          cc[g.name] = busOf(nets.map(conn), nets);
          cdir[g.name] = cd[g.members[0]] === 'out' ? 'output' : 'input';
          (cdir[g.name] === 'output' ? outs : ins).push(g.name);
        });
        ov = Object.keys(it.params).map(function (k) { return k + '=' + it.params[k]; }).join(' ');
      } else {
        var arr = item.arr;
        var idx = arr.map(function (x) { return /(\d+)$/.exec(x.name)[1]; });
        var range = '[' + idx[0] + ':' + idx[idx.length - 1] + ']';
        key = /^(.*?)\d+$/.exec(arr[0].name)[1] + range;
        type = 'arr_' + key.replace(/\W/g, '_');
        title = it0.master + ' ×' + arr.length;
        var notes = [];
        vis.forEach(function (p) {
          var i = m.ports.indexOf(p);
          var nets = arr.map(function (x) { return x.nodes[i]; });
          var sig = nets.filter(function (n) { return !SUPPLY_NET.test(n); });
          var uniq = sig.filter(function (n, k) { return sig.indexOf(n) === k; });
          // 只有一个信号、个别成员接电源 / 地（如复位与置位）：画成一根线，例外写在方框下方
          var scalar = uniq.length <= 1;
          if (scalar && sig.length && sig.length < nets.length) {
            var on = arr.filter(function (x, k) { return !SUPPLY_NET.test(nets[k]); }).map(function (x) { return x.name; });
            var off = arr.filter(function (x, k) { return SUPPLY_NET.test(nets[k]); });
            var railName = nets.filter(function (n) { return SUPPLY_NET.test(n); })[0];
            notes.push(on.length <= off.length
              ? p + ' 仅 ' + on.join('、') + ' 接 ' + uniq[0] + '，其余接 ' + railName
              : p + ' 中 ' + off.map(function (x) { return x.name; }).join('、') + ' 接 ' + railName);
          }
          var pin = scalar ? p : p + range;
          if (scalar) cc[pin] = [conn(uniq[0] || nets[0])];
          else cc[pin] = busOf(nets.map(conn), nets);
          cdir[pin] = cd[p] === 'out' ? 'output' : 'input';
          (cdir[pin] === 'output' ? outs : ins).push(pin);
        });
        var ovs = arr.map(function (x) { return Object.keys(x.params).map(function (k) { return k + '=' + x.params[k]; }).join(' '); });
        ov = ovs.every(function (o) { return o === ovs[0]; }) ? ovs[0] : '参数各不相同';
        if (notes.length) ov = (ov ? ov + '；' : '') + notes.join('；');
      }
      if (!seenTpl[type]) { seenTpl[type] = 1; skin += boxTpl(type, title, ins, outs); }
      cells[key] = { type: type, port_directions: cdir, connections: cc, attributes: ov ? { params: ov } : {} };
      links[key] = it0.master;
    });
    Object.keys(busLabel).forEach(function (k) { netOf[k] = busLabel[k]; });
    return { mods: mkModule(name, ports, cells), skin: skin + '</svg>', netOf: netOf, links: links, mode: mode };
  }
  function mkModule(name, ports, cells) { var m = {}; m[name] = { ports: ports, cells: cells }; return { modules: m }; }

  /* ---------------- 渲染一个单元框图 ---------------- */
  var queue = Promise.resolve();
  function cell(host, opts) {
    var b = buildCell(opts.NL, opts.name, opts.kind, opts.tryEval, opts.globals);
    host.classList.add('loading');
    // netlistsvg 把皮肤存在全局变量里，并发渲染会互相覆盖，所以排队逐个渲染
    var job = queue.then(function () { return loadLib(); }).then(function (lib) { return lib.render(b.skin, b.mods); });
    queue = job.catch(function () {});
    return job.then(function (svgText) {
      host.classList.remove('loading');
      var doc = new DOMParser().parseFromString(svgText, 'image/svg+xml');
      var svg = doc.documentElement;
      if (!svg || svg.nodeName.toLowerCase() !== 'svg') throw new Error('排版失败');
      Array.prototype.slice.call(svg.querySelectorAll('style')).forEach(function (x) { x.remove(); });
      var w = parseFloat(svg.getAttribute('width')), h = parseFloat(svg.getAttribute('height'));
      var padR = b.mode === 'block' ? 64 : 8;   // 输出端口名画在节点外侧，右边多留一些
      w += padR - 8;
      svg.setAttribute('viewBox', '-4 -4 ' + (w + 8) + ' ' + (h + 8));
      svg.removeAttribute('width'); svg.removeAttribute('height');
      svg.setAttribute('class', 'nl-d-svg');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', opts.name + (b.mode === 'block' ? ' 单元方框图' : ' 晶体管级简图'));
      svg.style.width = Math.min(w + 8, opts.maxWidth || 1e9) + 'px';
      svg.style.maxWidth = '100%';
      // 连线：标注所属节点，悬停时整网高亮
      Array.prototype.slice.call(svg.querySelectorAll('line, circle')).forEach(function (el) {
        var m = /(?:^|\s)net_([\d,]+)/.exec(el.getAttribute('class') || '');
        if (!m) return;
        var nn = b.netOf[m[1]];
        if (m[1].indexOf(',') >= 0) el.classList.add('bus');
        if (nn) el.setAttribute('data-net', nn);
        if (el.nodeName === 'circle') el.removeAttribute('style');
        el.classList.add('nl-d-wire');
      });
      // 总线分支 / 汇合：把位序号换成节点名
      Array.prototype.slice.call(svg.querySelectorAll('g[id^="cell_$split$"], g[id^="cell_$join$"]')).forEach(function (g) {
        var bitsArr = g.getAttribute('id').replace(/^cell_\$(split|join)\$/, '').split(',').filter(Boolean);
        Array.prototype.slice.call(g.querySelectorAll('text')).forEach(function (t) {
          var mm = /^(\d+)(?::(\d+))?$/.exec(t.textContent.trim());
          if (!mm) return;
          var a = +mm[1], z = mm[2] != null ? +mm[2] : a;
          var names = bitsArr.slice(a, z + 1).map(function (x) { return b.netOf[x] || '?'; });
          var gg = groupPorts(names);
          t.textContent = names.length === 1 ? names[0] : (gg.length === 1 ? gg[0].name : names[0] + '…' + names[names.length - 1]);
        });
      });
      // 子电路方框：点击跳转到对应卡片
      Object.keys(b.links).forEach(function (inst) {
        var g = svg.querySelector('[id="cell_' + inst + '"]');
        if (!g) return;
        g.classList.add('nl-d-link');
        g.setAttribute('data-target', b.links[inst]);
        g.setAttribute('tabindex', '0');
        g.setAttribute('role', 'link');
        g.setAttribute('aria-label', inst + '：跳转到 ' + b.links[inst]);
        var t = document.createElementNS('http://www.w3.org/2000/svg', 'title');
        t.textContent = inst + ' · ' + b.links[inst] + '（点击查看）';
        g.insertBefore(t, g.firstChild);
      });
      host.innerHTML = '';
      host.appendChild(document.importNode(svg, true));
      host.setAttribute('data-mode', b.mode);
      return b.mode;
    }).catch(function (e) {
      host.classList.remove('loading');
      host.innerHTML = '<p class="small muted">框图生成失败：' + esc(e && e.message || e) + '</p>';
    });
  }

  /* ---------------- 行为级框图 ---------------- */
  function range(arr) {
    if (!arr || !arr.length) return null;
    return [Math.min.apply(null, arr), Math.max.apply(null, arr)];
  }
  function behavioral(opts) {
    var M = opts.metrics || {}, sw = M.sweeps || {};
    var has = opts.has || function () { return true; };
    var roleOf = opts.roleOf || function () { return null; };
    var vref = M.vref_V != null ? M.vref_V : 1.8, vcm = M.vcm_V != null ? M.vcm_V : 0.9;
    var cu = M.cu_F != null ? fmtNum(M.cu_F * 1e15) + ' fF' : '20 fF';
    var fs = M.fs_Hz ? fmtNum(M.fs_Hz / 1e6) + ' MS/s' : '1 MS/s';
    var clk = M.clock_Hz ? fmtNum(M.clock_Hz / 1e6) + ' MHz' : '10 MHz';
    var cycles = M.fs_Hz && M.clock_Hz ? Math.round(M.clock_Hz / M.fs_Hz) : 10;

    function block(id, x, y, w, h, title, lines, sub, count) {
      var role = sub && roleOf(sub);
      var g = '<g class="bd-block' + (role ? ' r-' + role : '') + '">' +
        '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="9"/>' +
        '<text class="bd-title" x="' + (x + w / 2) + '" y="' + (y + 24) + '">' + esc(title) + '</text>' +
        lines.map(function (l, i) { return '<text class="bd-line' + (l.mono ? ' mono' : '') + '" x="' + (x + w / 2) + '" y="' + (y + 46 + i * 18) + '">' + esc(l.t || l) + '</text>'; }).join('');
      if (sub) g += '<text class="bd-sub" x="' + (x + w / 2) + '" y="' + (y + h - 10) + '">' + esc(sub + (count > 1 ? ' ×' + count : '')) + (has(sub) ? ' →' : '') + '</text>';
      g += '</g>';
      return sub && has(sub) ? '<a href="#sub-' + esc(sub) + '" class="bd-link" aria-label="' + esc(title + '：查看子电路 ' + sub) + '">' + g + '</a>' : g;
    }
    function tag(n, x, y) {
      return '<g class="bd-tag"><circle cx="' + x + '" cy="' + y + '" r="10"/><text x="' + x + '" y="' + (y + 4) + '">' + n + '</text></g>';
    }
    var svg = '<svg class="bd-svg" viewBox="0 0 1000 420" role="img" aria-label="行为级模型信号流框图">' +
      '<defs><marker id="bd-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="bd-arrowhead"/></marker></defs>' +
      // 输入
      '<g class="bd-io"><text x="30" y="186" class="bd-io-t">vip</text><text x="30" y="246" class="bd-io-t">vin</text>' +
      '<path d="M18,205 q8,-14 16,0 t16,0" class="bd-wave"/></g>' +
      '<path class="bd-wire" d="M58,181 H128" marker-end="url(#bd-arrow)"/><path class="bd-wire" d="M58,241 H128" marker-end="url(#bd-arrow)"/>' +
      block('sh', 130, 150, 150, 120, '采样保持', ['理想采样到顶板', { t: '共模 vcm = ' + fmtNum(vcm) + ' V' }], 'bootstrapped_sw', 2) +
      // 采样 → 两侧 CDAC 顶板
      '<path class="bd-wire" d="M280,190 H300 V95 H338" marker-end="url(#bd-arrow)"/>' +
      '<path class="bd-wire" d="M280,230 H300 V325 H338" marker-end="url(#bd-arrow)"/>' +
      '<text class="bd-net" x="306" y="86">vtop_p</text><text class="bd-net" x="306" y="348">vtop_n</text>' +
      block('dacp', 340, 40, 220, 112, 'P 侧 CDAC', [{ t: '64·32·16·8·4·2·1 + 1 Cu', mono: true }, 'Cu = ' + cu + ' · Vref = ' + fmtNum(vref) + ' V'], 'cdac_8b_single', 2) +
      block('dacn', 340, 268, 220, 112, 'N 侧 CDAC', [{ t: '64·32·16·8·4·2·1 + 1 Cu', mono: true }, '与 P 侧对称'], null) +
      // CDAC → 比较器
      '<path class="bd-wire" d="M560,96 H600 V188 H628" marker-end="url(#bd-arrow)"/>' +
      '<path class="bd-wire" d="M560,324 H600 V232 H628" marker-end="url(#bd-arrow)"/>' +
      '<text class="bd-sign" x="640" y="192">+</text><text class="bd-sign" x="640" y="236">−</text>' +
      block('cmp', 630, 150, 150, 120, '比较器', [{ t: 'sign(V⁺ − V⁻', mono: true }, { t: '+ V_os + n)', mono: true }], 'strong_arm_comp', 1) +
      '<path class="bd-wire" d="M780,210 H818" marker-end="url(#bd-arrow)"/>' +
      block('sar', 820, 150, 160, 120, 'SAR 逻辑', ['单调切换', '8 次判决 D7 → D0'], 'sar_logic_8b_sync', 1) +
      // 输出
      '<path class="bd-wire" d="M900,270 V300" marker-end="url(#bd-arrow)"/>' +
      '<text class="bd-io-t mid" x="900" y="318">D7 … D0</text>' +
      // 反馈
      '<path class="bd-wire fb" d="M900,150 V18 H450 V38" marker-end="url(#bd-arrow)"/>' +
      '<path class="bd-wire fb" d="M960,270 V404 H450 V382" marker-end="url(#bd-arrow)"/>' +
      '<text class="bd-fb-t" x="675" y="12">判决为 1：P 侧第 k 位底板 Vref → 0，顶板下降 ΔV_k</text>' +
      '<text class="bd-fb-t" x="705" y="398">判决为 0：N 侧第 k 位同样下拉</text>' +
      // 非理想标记
      tag('①', 556, 56) + tag('②', 318, 128) + tag('③', 744, 162) + tag('④', 768, 258) +
      '</svg>';

    var mm = sw.mismatch || {}, cn = sw.comparator_noise || {}, cp = sw.parasitic || {}, os = sw.comparator_offset || {};
    var r1 = range(mm.sigma_cu), r2 = range(cp.cp_ratio), r3 = range(os.v_os_mV), r4 = range(cn.rms_mV);
    var last = function (a) { return a && a.length ? a[a.length - 1] : null; };
    var first = function (a) { return a && a.length ? a[0] : null; };
    var items = [
      ['①', '电容失配 σ_cu', 'CDAC 每个单位电容独立抽样，两侧阵列各自成为一颗“芯片”',
        r1 ? '扫描 ' + fmtNum(r1[0] * 100) + '–' + fmtNum(r1[1] * 100) + ' %，' + (mm.dies || '') + ' 颗芯片：平均 ENOB ' + fmtNum(first(mm.mean_ENOB)) + ' → ' + fmtNum(last(mm.mean_ENOB)) : ''],
      ['②', '顶板寄生 Cp / ΣC', '寄生电容分走电荷，每一步 ΔV_k 等比例缩小',
        r2 ? '扫描 ' + fmtNum(r2[0] * 100) + '–' + fmtNum(r2[1] * 100) + ' %：满量程缩小 ' + fmtNum(last(cp.dac_span_loss_pct)) + ' %' : ''],
      ['③', '比较器失调 V_os', '加在差分输入上的固定偏置',
        r3 ? '扫描 ' + fmtNum(r3[0]) + '～+' + fmtNum(r3[1]) + ' mV：中点跳变随之平移，不影响 ENOB' : ''],
      ['④', '比较器噪声 σ_n', '每次判决叠加独立的高斯噪声',
        r4 ? '扫描 ' + fmtNum(r4[0]) + '–' + fmtNum(r4[1]) + ' mV rms：ENOB ' + fmtNum(first(cn.ENOB)) + ' → ' + fmtNum(last(cn.ENOB)) : '']
    ];
    var html = '<div class="bd-wrap">' + svg + '</div>' +
      '<div class="bd-legend">' +
      '<p class="bd-eq">每一步的顶板电压变化：<code>ΔV<sub>k</sub> = Vref · C<sub>k</sub> / ΣC / (1 + Cp/ΣC)</code>　·　' +
      '采样率 ' + esc(fs) + '，时钟 ' + esc(clk) + '，每次转换 ' + cycles + ' 拍（' + (cycles - 8) + ' 拍采样 + 8 拍判决）</p>' +
      '<ol class="bd-nonideal">' + items.map(function (it) {
        return '<li><span class="bd-tag-i">' + it[0] + '</span><div><strong>' + esc(it[1]) + '</strong>　<span class="muted">' + esc(it[2]) + '</span>' +
          (it[3] ? '<div class="small">' + esc(it[3]) + '</div>' : '') + '</div></li>';
      }).join('') + '</ol></div>';
    return html;
  }

  window.SarDiagrams = { behavioral: behavioral, cell: cell, load: loadLib };
})();
