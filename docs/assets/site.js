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

/* Полоса прогресса, точки разделов, мягкое появление блоков, заголовок героя
   по словам и блик под курсором. Без скрипта всё видно сразу,
   при «уменьшить движение» блоки не анимируются. */
(function () {
  'use strict';
  var root = document.documentElement;
  if (root.classList.contains('deck-page')) return;  // у презентации своя навигация
  var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---------- полоса прогресса ----------
  var pg = document.createElement('div');
  pg.className = 'pg';
  pg.setAttribute('aria-hidden', 'true');
  document.body.appendChild(pg);
  var queued = false;
  function progress() {
    queued = false;
    var max = document.documentElement.scrollHeight - window.innerHeight;
    pg.style.width = (max > 0 ? Math.min(100, window.scrollY / max * 100) : 0) + '%';
  }
  function onScroll() { if (!queued) { queued = true; requestAnimationFrame(progress); } }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  progress();

  // ---------- точки разделов на главной ----------
  var secs = Array.prototype.slice.call(document.querySelectorAll('section[data-rail]'));
  if (secs.length > 2 && 'IntersectionObserver' in window) {
    var rail = document.createElement('nav');
    rail.className = 'rail';
    rail.setAttribute('aria-hidden', 'true');
    var dots = secs.map(function (s) {
      var b = document.createElement('button');
      b.type = 'button';
      b.tabIndex = -1;
      b.innerHTML = '<i></i><span></span>';
      b.lastChild.textContent = s.getAttribute('data-rail');
      b.addEventListener('click', function () { s.scrollIntoView({ behavior: still ? 'auto' : 'smooth' }); });
      rail.appendChild(b);
      return b;
    });
    document.body.appendChild(rail);
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        var k = secs.indexOf(e.target);
        dots.forEach(function (d, i) { d.classList.toggle('on', i === k); d.classList.toggle('past', i < k); });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    secs.forEach(function (s) { io.observe(s); });
  }

  if (still || !('IntersectionObserver' in window)) return;

  // ---------- заголовок героя по словам ----------
  var kin = document.querySelector('.hero h1');
  if (kin) {
    var n = 0, plain = kin.innerHTML;
    (function split(el) {
      Array.prototype.slice.call(el.childNodes).forEach(function (node) {
        if (node.nodeType === 1) { split(node); return; }
        if (node.nodeType !== 3) return;
        var frag = document.createDocumentFragment();
        node.textContent.split(/( +)/).forEach(function (part) {
          if (!part) return;
          if (/^ +$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
          var w = document.createElement('span'), s = document.createElement('span');
          w.className = 'w';
          s.textContent = part;
          s.style.setProperty('--i', n++);
          w.appendChild(s);
          frag.appendChild(w);
        });
        node.parentNode.replaceChild(frag, node);
      });
    })(kin);
    kin.classList.add('kin');
    requestAnimationFrame(function () { requestAnimationFrame(function () { kin.classList.add('in'); }); });
    // после появления заголовок снова обычный текст: так он чисто копируется и печатается
    setTimeout(function () { kin.classList.remove('kin', 'in'); kin.innerHTML = plain; }, 1300 + n * 45);
  }

  // ---------- мягкое появление блоков ----------
  var SEL = '.section-head, .st, .line, .rung, .pledge, .faq > details, .asks > li, .prod, .chain, .theses > div, .method > li, .offer > li, .team > div, ' +
            '.vert-head, .cards > .card, .figs.big > li, .eff-list > li, .p-flow';
  var items = Array.prototype.slice.call(document.querySelectorAll(SEL));
  if (items.length) {
    root.classList.add('js-rv');
    var vh = window.innerHeight;
    items.forEach(function (el) {
      var r = el.getBoundingClientRect();
      if (r.top < vh * .92 && r.bottom > 0 && el.closest('.hero')) return;  // первый экран героя уже виден
      var sib = el.parentNode ? Array.prototype.indexOf.call(el.parentNode.children, el) : 0;
      el.style.setProperty('--d', Math.min(sib, 6) * 70 + 'ms');
      el.classList.add('rv');
    });
    var shown = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        var el = e.target;
        shown.unobserve(el);
        el.classList.add('in');
        setTimeout(function () { el.classList.remove('rv', 'in'); el.style.removeProperty('--d'); }, 1400);
      });
    }, { rootMargin: '0px 0px -6% 0px' });
    items.forEach(function (el) { if (el.classList.contains('rv')) shown.observe(el); });
    // резкая прокрутка или переход по якорю: всё, что уже выше экрана, показываем сразу
    window.addEventListener('scroll', function () {
      items.forEach(function (el) {
        if (el.classList.contains('rv') && !el.classList.contains('in') && el.getBoundingClientRect().bottom < 0) {
          el.classList.add('in');
        }
      });
    }, { passive: true });
  }

  // ---------- блик под курсором; башня в герое чуть смещается навстречу ----------
  var heroArt = document.querySelector('.hero-art');
  var spotRaf = 0, spotEv = null;
  document.addEventListener('pointermove', function (ev) {
    if (ev.pointerType !== 'mouse') return;
    spotEv = ev;
    if (spotRaf) return;
    spotRaf = requestAnimationFrame(function () {
      spotRaf = 0;
      if (heroArt && window.scrollY < window.innerHeight) {
        heroArt.style.setProperty('--hx', ((spotEv.clientX / window.innerWidth - .5) * -16).toFixed(1) + 'px');
        heroArt.style.setProperty('--hy', ((spotEv.clientY / window.innerHeight - .5) * -10).toFixed(1) + 'px');
      }
      var t = spotEv.target && spotEv.target.closest ? spotEv.target.closest('.card, .prod') : null;
      if (!t) return;
      var r = t.getBoundingClientRect();
      t.style.setProperty('--mx', (spotEv.clientX - r.left) + 'px');
      t.style.setProperty('--my', (spotEv.clientY - r.top) + 'px');
    });
  }, { passive: true });
})();
