/* Переключатель темы и шкала времени портфеля на главной. Без зависимостей. */
(function () {
  'use strict';
  var root = document.documentElement;

  // ---------- тема ----------
  var btn = document.querySelector('[data-theme-toggle]');
  var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function current() {
    var t = root.getAttribute('data-theme');
    if (t === 'dark' || t === 'light') return t;
    return mq && mq.matches ? 'dark' : 'light';
  }
  function syncButton() {
    if (!btn) return;
    var dark = current() === 'dark';
    btn.textContent = dark ? 'Светлая тема' : 'Тёмная тема';
    btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
  }
  if (btn) {
    btn.addEventListener('click', function () {
      var next = current() === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('theme', next); } catch (e) { /* без хранилища */ }
      syncButton();
    });
    if (mq && mq.addEventListener) mq.addEventListener('change', syncButton);
    syncButton();
  }

  // ---------- шкала времени ----------
  var host = document.getElementById('timeline');
  var dataEl = document.getElementById('timeline-data');
  if (!host || !dataEl) return;
  var data = JSON.parse(dataEl.textContent);
  var NS = 'http://www.w3.org/2000/svg';
  var DAY = 86400000;
  var MONTHS = ['янв', 'фев', 'мар', 'апр', 'май', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'];
  var MONTHS_G = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа',
    'сентября', 'октября', 'ноября', 'декабря'];

  function t(iso) { return Date.parse(iso + 'T00:00:00Z'); }
  function fmt(iso) {
    var d = new Date(t(iso));
    return d.getUTCDate() + ' ' + MONTHS_G[d.getUTCMonth()];
  }
  function plural(n, one, few, many) {
    var m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
    return many;
  }
  function group(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' '); }
  function el(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  var maxDay = 1;
  data.groups.forEach(function (g) {
    g.rows.forEach(function (r) {
      for (var d in r.days) if (r.days[d] > maxDay) maxDay = r.days[d];
    });
  });

  var tip = document.createElement('div');
  tip.className = 'tip';
  tip.hidden = true;
  tip.setAttribute('role', 'status');
  host.appendChild(tip);

  function showTip(r, x, y) {
    var nd = Object.keys(r.days).length;
    var per = r.first === r.last ? fmt(r.first) + ' 2026' : fmt(r.first) + ' — ' + fmt(r.last) + ' 2026';
    tip.innerHTML = '';
    var b = document.createElement('b');
    b.textContent = r.name;
    tip.appendChild(b);
    var lines = [per,
      group(r.commits) + ' ' + plural(r.commits, 'коммит', 'коммита', 'коммитов') + ', ' +
      nd + ' ' + plural(nd, 'день', 'дня', 'дней') + ' с коммитами',
      'Открыть страницу проекта'];
    lines.forEach(function (s, i) {
      var p = document.createElement('div');
      p.textContent = s;
      if (i === 2) p.style.color = 'var(--link)';
      tip.appendChild(p);
    });
    tip.hidden = false;
    var w = host.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
    var left = Math.min(Math.max(0, x + 14), w - tw);
    var top = y - th - 10;
    if (top < 0) top = y + 18;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }
  function hideTip() { tip.hidden = true; }

  var lastW = 0;
  function render() {
    var W = Math.round(host.clientWidth);
    if (!W || W === lastW) return;
    lastW = W;
    var old = host.querySelector('svg');
    if (old) host.removeChild(old);

    var narrow = W < 600;
    var labelW = narrow ? 112 : 196;
    var padR = 6, axisH = 24, rowH = narrow ? 17 : 19, grpH = 24;
    var x0 = labelW, x1 = W - padR;
    var t0 = t(data.start), t1 = t(data.end) + DAY;
    function X(iso) { return x0 + (t(iso) - t0) / (t1 - t0) * (x1 - x0); }
    var dayW = (x1 - x0) * DAY / (t1 - t0);
    var tickW = Math.max(1.6, Math.min(dayW * 0.75, 4));

    var H = axisH;
    data.groups.forEach(function (g) { H += grpH + g.rows.length * rowH; });
    H += 4;

    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, width: W, height: H, role: 'group',
      'aria-label': 'Шкала времени: по строке на репозиторий, с апреля по декабрь 2026 года' });

    // месяцы
    var d0 = new Date(t0);
    var m = d0.getUTCMonth(), y = d0.getUTCFullYear();
    for (;;) {
      var ms = Date.UTC(y, m, 1);
      if (ms >= t1) break;
      if (ms >= t0) {
        var xm = x0 + (ms - t0) / (t1 - t0) * (x1 - x0);
        el('line', { x1: xm, x2: xm, y1: axisH - 6, y2: H, class: 'grid' }, svg);
        // подпись месяца не должна выходить за правый край
        if (xm + 4 + 26 <= W) {
          var lab = el('text', { x: xm + 4, y: axisH - 10, class: 'axis' }, svg);
          lab.textContent = MONTHS[m];
        }
      }
      m += 1;
      if (m > 11) { m = 0; y += 1; }
    }

    var yCur = axisH;
    data.groups.forEach(function (g) {
      var gt = el('text', { x: 0, y: yCur + grpH - 7, class: 'grp' }, svg);
      gt.textContent = g.label;
      yCur += grpH;
      g.rows.forEach(function (r) {
        var href = 'projects/' + r.slug + '.html';
        var row = el('g', { class: 'row', tabindex: '0', role: 'link',
          'aria-label': r.name + ': ' + r.commits + ' ' + plural(r.commits, 'коммит', 'коммита', 'коммитов') +
            ', ' + fmt(r.first) + ' — ' + fmt(r.last) }, svg);
        el('rect', { x: 0, y: yCur, width: W, height: rowH, class: 'row-hit' }, row);
        var lt = el('text', { x: 10, y: yCur + rowH - 5, class: 'lbl' }, row);
        lt.textContent = r.name;
        var base = yCur + rowH - 3;
        el('line', { x1: X(r.first), x2: Math.max(X(r.last) + tickW, X(r.first) + 2), y1: base, y2: base, class: 'span' }, row);
        Object.keys(r.days).forEach(function (d) {
          var n = r.days[d];
          var h = 3 + (rowH - 8) * Math.sqrt(n / maxDay);
          el('rect', { x: X(d), y: base - h, width: tickW, height: h, class: 'tick' }, row);
        });
        var cy = yCur;
        row.addEventListener('mousemove', function (ev) {
          var b = host.getBoundingClientRect();
          showTip(r, ev.clientX - b.left, ev.clientY - b.top);
        });
        row.addEventListener('mouseleave', hideTip);
        row.addEventListener('focus', function () { showTip(r, X(r.last), cy); });
        row.addEventListener('blur', hideTip);
        row.addEventListener('click', function () { window.location.href = href; });
        row.addEventListener('keydown', function (ev) {
          if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); window.location.href = href; }
        });
        yCur += rowH;
      });
    });
    host.insertBefore(svg, tip);
  }

  var raf = 0;
  function schedule() { cancelAnimationFrame(raf); raf = requestAnimationFrame(render); }
  if (window.ResizeObserver) new ResizeObserver(schedule).observe(host);
  else window.addEventListener('resize', schedule);
  render();
})();
