/* =====================================================================
   文档中心：在线渲染仓库里的 Markdown 文档（单一数据源，改 .md 即更新网页）
   文档清单来自 data/project_status.json 的 documents 字段。
   依赖（已随仓库打包）：marked（Markdown → HTML）、KaTeX（$…$ / $$…$$ 公式）。
   ===================================================================== */
(function () {
  'use strict';

  var DATA_URL = 'data/project_status.json';
  // 这些目录会随 GitHub Pages 一起发布，可以直接链接；其余路径跳转到 GitHub
  var SERVED_DIRS = ['site', 'sim', 'docs', 'netlist'];

  var ICONS = {
    moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    ext: '<path d="M14 4h6v6M20 4l-9 9M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    edit: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
    print: '<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M7 14h10v7H7z"/>',
    code: '<path d="M9 8l-5 4 5 4M15 8l5 4-5 4"/>',
    doc: '<path d="M6 2.5h8l5 5V21a.5.5 0 0 1-.5.5h-12A.5.5 0 0 1 6 21z"/><path d="M14 2.5V8h5M9 13h7M9 17h7"/>'
  };
  function icon(n) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[n] || '') + '</svg>';
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function $(s, r) { return (r || document).querySelector(s); }
  function $all(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }

  var D = null, DOCS = [], current = null, tocObserver = null;

  function base() { return D.project && D.project.assetBase != null ? D.project.assetBase : '../'; }
  function asset(p) { return base() + p; }
  function repo() { return (D.project.repoUrl || '').replace(/\/+$/, ''); }
  function branch() { return D.project.defaultBranch || 'main'; }
  function blob(p) { return repo() + '/blob/' + branch() + '/' + p; }
  function tree(p) { return repo() + '/tree/' + branch() + '/' + p.replace(/\/$/, ''); }
  function docByPath(p) { return DOCS.filter(function (d) { return d.path === p; })[0]; }
  function docUrl(d, hash) { return 'docs.html?doc=' + encodeURIComponent(d.id) + (hash ? '#' + hash : ''); }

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

  /* ---------------- 路径解析 ---------------- */
  // 把文档中的相对链接解析成“相对仓库根目录”的路径
  function resolveRel(docPath, href) {
    var parts = docPath.split('/');
    parts.pop();
    href.split('/').forEach(function (seg) {
      if (seg === '..') parts.pop();
      else if (seg !== '.' && seg !== '') parts.push(seg);
    });
    return parts.join('/') + (/\/$/.test(href) ? '/' : '');
  }
  function linkTarget(docPath, href) {
    var hash = '';
    var i = href.indexOf('#');
    if (i >= 0) { hash = href.slice(i + 1); href = href.slice(0, i); }
    var p = resolveRel(docPath, href);
    var d = docByPath(p);
    if (d) return { url: docUrl(d, hash), internal: true };
    var last = p.replace(/\/$/, '').split('/').pop();
    var isDir = /\/$/.test(p) || last.indexOf('.') < 0;
    if (isDir) return { url: tree(p) };
    if (/\.md$/i.test(p) || SERVED_DIRS.indexOf(p.split('/')[0]) < 0) return { url: blob(p) + (hash ? '#' + hash : '') };
    return { url: asset(p) };
  }

  /* ---------------- Markdown + 公式 ---------------- */
  // 先把公式替换成占位符（跳过代码块与行内代码），避免 Markdown 解析器改动 LaTeX 中的 _ * \ 等字符
  function protectMath(src, store) {
    var out = '', i = 0, n = src.length, lineStart = true;
    function put(tex, display) {
      var html;
      try {
        html = katex.renderToString(tex, { displayMode: display, throwOnError: false, output: 'html', strict: 'ignore' });
      } catch (e) { html = '<code>' + esc(tex) + '</code>'; }
      store.push(html);
      return 'KXMATH' + (store.length - 1) + 'Z';
    }
    while (i < n) {
      var c = src[i];
      // 围栏代码块
      if (lineStart) {
        var m = /^( {0,3})(`{3,}|~{3,})[^\n]*\n?/.exec(src.slice(i));
        if (m) {
          var fence = m[2];
          var rest = src.slice(i + m[0].length);
          var close = new RegExp('^ {0,3}' + fence[0] + '{' + fence.length + ',}[ \\t]*$', 'm').exec(rest);
          var end = close ? i + m[0].length + close.index + close[0].length : n;
          out += src.slice(i, end);
          i = end;
          lineStart = false;
          continue;
        }
      }
      if (c === '\\' && src[i + 1] === '$') { out += '\\$'; i += 2; lineStart = false; continue; }
      if (c === '`') {
        var run = /^`+/.exec(src.slice(i))[0];
        var j = src.indexOf(run, i + run.length);
        if (j < 0) { out += run; i += run.length; continue; }
        out += src.slice(i, j + run.length);
        i = j + run.length;
        lineStart = false;
        continue;
      }
      if (c === '$' && src[i + 1] === '$') {
        var e2 = src.indexOf('$$', i + 2);
        if (e2 > i + 2) { out += put(src.slice(i + 2, e2).trim(), true); i = e2 + 2; lineStart = false; continue; }
      }
      if (c === '$' && src[i + 1] && !/\s/.test(src[i + 1])) {
        var k = i + 1;
        while (k < n && src[k] !== '\n') {
          if (src[k] === '\\') { k += 2; continue; }
          if (src[k] === '$') break;
          k++;
        }
        if (k < n && src[k] === '$' && !/\s/.test(src[k - 1])) {
          out += put(src.slice(i + 1, k), false);
          i = k + 1;
          lineStart = false;
          continue;
        }
      }
      out += c;
      lineStart = c === '\n';
      i++;
    }
    return out;
  }
  function renderMarkdown(src) {
    var store = [];
    var html = marked.parse(protectMath(src, store), { gfm: true, breaks: false });
    return html.replace(/KXMATH(\d+)Z/g, function (_, k) { return store[+k]; });
  }

  /* ---------------- 渲染后的 DOM 加工 ---------------- */
  function slug(text, used) {
    var s = text.trim().toLowerCase().replace(/\s+/g, '-').replace(/[^\w㐀-鿿\-.]/g, '').replace(/^-+|-+$/g, '') || 'section';
    var base = s, n = 1;
    while (used[s]) s = base + '-' + (++n);
    used[s] = 1;
    return s;
  }
  function enhance(article, doc) {
    var used = {};
    var toc = [];
    $all('h1, h2, h3, h4', article).forEach(function (h) {
      h.id = slug(h.textContent, used);
      var a = document.createElement('a');
      a.className = 'h-anchor';
      a.href = '#' + h.id;
      a.setAttribute('aria-label', '链接到本节');
      a.textContent = '#';
      h.appendChild(a);
      if (h.tagName === 'H2' || h.tagName === 'H3') toc.push({ id: h.id, text: h.textContent.replace(/#$/, '').trim(), level: h.tagName === 'H2' ? 2 : 3 });
    });
    $all('table', article).forEach(function (t) {
      var w = document.createElement('div');
      w.className = 'table-scroll md-table';
      t.parentNode.insertBefore(w, t);
      w.appendChild(t);
    });
    $all('img', article).forEach(function (img) {
      var src = img.getAttribute('src') || '';
      if (!/^(https?:|data:|\/\/)/.test(src)) img.src = asset(resolveRel(doc.path, src));
      img.loading = 'lazy';
      img.classList.add('zoomable');
      img.tabIndex = 0;
      img.setAttribute('role', 'button');
      img.setAttribute('aria-label', '放大查看：' + (img.alt || '图片'));
    });
    $all('a[href]', article).forEach(function (a) {
      var href = a.getAttribute('href');
      if (a.classList.contains('h-anchor') || /^#/.test(href) || /^mailto:/.test(href)) return;
      if (/^(https?:)?\/\//.test(href)) { a.target = '_blank'; a.rel = 'noopener'; return; }
      var t = linkTarget(doc.path, href);
      a.href = t.url;
      if (t.internal) a.setAttribute('data-internal', '1');
      else { a.target = '_blank'; a.rel = 'noopener'; }
    });
    // [待填入] 等占位标记高亮成“待补充”
    $all('code', article).forEach(function (c) {
      if (/^\[?\s*待填入/.test(c.textContent)) c.classList.add('todo-fill');
    });
    return toc;
  }

  function renderToc(toc) {
    var nav = $('#doc-toc');
    if (tocObserver) tocObserver.disconnect();
    if (!toc.length) { nav.innerHTML = '<p class="small muted">本文无小节</p>'; return; }
    nav.innerHTML = toc.map(function (t) {
      return '<a class="lv' + t.level + '" href="#' + esc(t.id) + '">' + esc(t.text) + '</a>';
    }).join('');
    if (!('IntersectionObserver' in window)) return;
    var links = $all('a', nav);
    tocObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) {
          var on = a.getAttribute('href') === '#' + en.target.id;
          a.classList.toggle('active', on);
          if (on && a.scrollIntoView && nav.parentNode.scrollHeight > nav.parentNode.clientHeight) a.scrollIntoView({ block: 'nearest' });
        });
      });
    }, { rootMargin: '-70px 0px -70% 0px' });
    toc.forEach(function (t) { var el = document.getElementById(t.id); if (el) tocObserver.observe(el); });
  }

  /* ---------------- 文档列表与切换 ---------------- */
  function renderList() {
    var groups = [];
    DOCS.forEach(function (d) { if (groups.indexOf(d.group) < 0) groups.push(d.group); });
    $('#doc-list').innerHTML = groups.map(function (g) {
      return '<div class="doc-group"><p class="doc-group-title">' + esc(g || '文档') + '</p>' +
        DOCS.filter(function (d) { return d.group === g; }).map(function (d) {
          return '<a class="doc-link" data-doc="' + esc(d.id) + '" href="' + esc(docUrl(d)) + '">' + icon('doc') +
            '<span><span class="t">' + esc(d.title) + '</span>' + (d.desc ? '<span class="d">' + esc(d.desc) + '</span>' : '') + '</span></a>';
        }).join('') + '</div>';
    }).join('') +
      '<div class="doc-group"><p class="doc-group-title">导出</p>' +
      (D.project.reportPdf ? '<a class="doc-link" href="' + esc(asset(D.project.reportPdf)) + '" target="_blank" rel="noopener">' + icon('print') + '<span><span class="t">设计报告 PDF（v1）</span><span class="d">定稿快照，可下载打印</span></span></a>' : '') +
      '<a class="doc-link" href="index.html">' + icon('ext') + '<span><span class="t">返回工程看板</span></span></a></div>';
    $('#doc-select').innerHTML = DOCS.map(function (d) {
      return '<option value="' + esc(d.id) + '">' + esc((d.group ? d.group + ' · ' : '') + d.title) + '</option>';
    }).join('');
  }

  function markActive(id) {
    $all('.doc-link[data-doc]').forEach(function (a) {
      var on = a.getAttribute('data-doc') === id;
      a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    $('#doc-select').value = id;
  }

  function load(id, opts) {
    opts = opts || {};
    var d = DOCS.filter(function (x) { return x.id === id; })[0] || DOCS[0];
    if (!d) return;
    current = d;
    markActive(d.id);
    document.title = d.title + ' · 文档中心 · 8-bit SAR ADC';
    $('#doc-head').innerHTML = '' +
      '<div class="doc-path mono">' + esc(d.path) + '</div>' +
      '<div class="doc-actions">' +
      '<a class="btn-ghost" href="' + esc(blob(d.path)) + '" target="_blank" rel="noopener">' + icon('ext') + 'GitHub 查看</a>' +
      '<a class="btn-ghost" href="' + esc(repo() + '/edit/' + branch() + '/' + d.path) + '" target="_blank" rel="noopener">' + icon('edit') + '在线编辑</a>' +
      '<a class="btn-ghost" href="' + esc(asset(d.path)) + '" target="_blank" rel="noopener">' + icon('code') + '原始 Markdown</a>' +
      '<button class="btn-ghost" type="button" id="btn-print">' + icon('print') + '打印 / 存为 PDF</button>' +
      '</div>';
    $('#btn-print').addEventListener('click', function () { window.print(); });
    var article = $('#doc-article');
    article.innerHTML = '<div class="boot">正在加载 <code>' + esc(d.path) + '</code> …</div>';
    fetch(asset(d.path), { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.text();
    }).then(function (src) {
      if (current !== d) return;
      article.innerHTML = renderMarkdown(src);
      renderToc(enhance(article, d));
      var h = decodeURIComponent(location.hash.slice(1));
      var target = h && document.getElementById(h);
      if (target) target.scrollIntoView();
      else if (!opts.keepScroll) window.scrollTo(0, 0);
    }).catch(function (e) {
      article.innerHTML = '<div class="boot error"><h2>文档加载失败</h2><p>无法读取 <code>' + esc(d.path) + '</code>：' + esc(e.message) +
        '</p><p>本地预览请在仓库根目录运行 <code>python3 -m http.server 8000</code>，或直接 <a href="' + esc(blob(d.path)) + '" target="_blank" rel="noopener">在 GitHub 查看</a>。</p></div>';
      renderToc([]);
    });
  }

  function currentId() {
    var m = /[?&]doc=([^&#]+)/.exec(location.search);
    return m ? decodeURIComponent(m[1]) : (DOCS[0] && DOCS[0].id);
  }

  function bindNav() {
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[data-doc], a[data-internal]');
      if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
      e.preventDefault();
      var url = a.getAttribute('href');
      history.pushState(null, '', url);
      var id = currentId();
      if (current && id === current.id && location.hash) {
        var el = document.getElementById(decodeURIComponent(location.hash.slice(1)));
        if (el) el.scrollIntoView();
      } else load(id);
    });
    window.addEventListener('popstate', function () {
      var id = currentId();
      if (!current || id !== current.id) load(id, { keepScroll: true });
    });
    $('#doc-select').addEventListener('change', function () {
      var d = DOCS.filter(function (x) { return x.id === this.value; }, this)[0];
      history.pushState(null, '', docUrl(d));
      load(d.id);
    });
  }

  /* ---------------- 图片放大 ---------------- */
  function bindLightbox() {
    var lb = $('#lightbox'), last = null;
    function open(img) {
      last = img;
      $('#lb-img').src = img.src;
      $('#lb-title').textContent = img.alt || '';
      $('#lb-caption').textContent = img.title || '';
      $('#lb-open').href = img.src;
      lb.classList.add('open');
      document.body.style.overflow = 'hidden';
      $('#lb-close').focus();
    }
    function close() {
      lb.classList.remove('open');
      document.body.style.overflow = '';
      if (last) last.focus();
    }
    document.addEventListener('click', function (e) {
      if (e.target.matches && e.target.matches('.md img.zoomable')) open(e.target);
    });
    document.addEventListener('keydown', function (e) {
      if (lb.classList.contains('open') && e.key === 'Escape') close();
      else if ((e.key === 'Enter' || e.key === ' ') && e.target.matches && e.target.matches('.md img.zoomable')) { e.preventDefault(); open(e.target); }
    });
    $('#lb-close').addEventListener('click', close);
    $('#lb-stage').addEventListener('click', function (e) { if (e.target.id === 'lb-stage') close(); });
  }

  document.addEventListener('DOMContentLoaded', function () {
    bindTheme();
    bindLightbox();
    fetch(DATA_URL, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (data) {
      D = data;
      D.project = D.project || {};
      DOCS = D.documents || [];
      var rl = $('#repo-link');
      if (repo()) rl.href = repo(); else rl.style.display = 'none';
      if (typeof marked === 'undefined' || typeof katex === 'undefined') throw new Error('未能加载 assets/vendor 中的 marked / KaTeX');
      renderList();
      bindNav();
      load(currentId(), { keepScroll: true });
    }).catch(function (e) {
      $('#doc-article').innerHTML = '<div class="boot error"><h2>文档中心加载失败</h2><p>' + esc(e.message) +
        '</p><p>本地预览请在仓库根目录运行 <code>python3 -m http.server 8000</code>，然后访问 <code>http://localhost:8000/site/docs.html</code>。</p></div>';
    });
  });
})();
