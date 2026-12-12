// Карточки разработок: вкладки, пошаговый разбор, вид «Кратко», фильтр по отраслям, поиск
// и копирование ссылки. Без скрипта страница остаётся полной: все разделы карточек видны сразу.
(function () {
  'use strict';
  var root = document.documentElement;
  root.classList.add('cx-js');
  var each = function (list, fn) { Array.prototype.forEach.call(list, fn); };
  var cards = Array.prototype.slice.call(document.querySelectorAll('.cx'));

  // ---- пошаговый разбор «Как работает»: шаги по одному, в конце — результат
  var walkers = [];
  each(document.querySelectorAll('.cx-walk'), function (bar) {
    var panel = bar.parentNode;
    var items = Array.prototype.slice.call(panel.querySelectorAll('.cx-steps > li, .cx-res'));
    var play = bar.querySelector('.cx-play');
    var label = play.querySelector('span');
    var prev = bar.querySelector('[data-dir="-1"]');
    var next = bar.querySelector('[data-dir="1"]');
    var out = bar.querySelector('.cx-walk-n');
    var last = items.length - 1;            // последний элемент — результат
    var i = -1;                             // -1 — разбор не начат, last + 1 — пройден
    var timer = null;
    var TEXT = { idle: 'Пройти по шагам', playing: 'Пауза', paused: 'Продолжить', done: 'Ещё раз' };

    function state(s) { play.setAttribute('data-state', s); label.textContent = TEXT[s]; }
    function stopTimer() { if (timer) { clearInterval(timer); timer = null; } }
    function show(k) {
      i = k;
      panel.setAttribute('data-walk', '');
      items.forEach(function (el, j) {
        el.classList.toggle('is-on', j === k);
        el.classList.toggle('is-done', j < k);
        if (j === k) el.setAttribute('aria-current', 'step'); else el.removeAttribute('aria-current');
      });
      out.textContent = k < last ? 'Шаг ' + (k + 1) + ' из ' + last : 'Результат';
      prev.disabled = k <= 0;
      next.disabled = false;
    }
    function finish() {
      stopTimer();
      i = last + 1;
      panel.removeAttribute('data-walk');
      items.forEach(function (el) {
        el.classList.remove('is-on');
        el.classList.add('is-done');
        el.removeAttribute('aria-current');
      });
      out.textContent = 'Все шаги пройдены';
      prev.disabled = false;
      next.disabled = true;
      state('done');
    }
    function tick() {
      if (panel.hidden || !panel.offsetParent) { pause(); return; }
      if (i >= last) finish(); else show(i + 1);
    }
    function pause() { if (timer) { stopTimer(); state('paused'); } }
    function start() {
      if (i < 0 || i >= last) show(0);
      state('playing');
      timer = setInterval(tick, 2800);
    }
    play.addEventListener('click', function () { if (timer) pause(); else start(); });
    prev.addEventListener('click', function () {
      stopTimer();
      show(Math.max(0, Math.min(i, last + 1) - 1));
      state('paused');
    });
    next.addEventListener('click', function () {
      stopTimer();
      if (i >= last) { finish(); return; }
      show(i + 1);
      state('paused');
    });
    walkers.push(pause);
  });
  function pauseAll() { walkers.forEach(function (fn) { fn(); }); }

  // ---- вкладки внутри карточки
  cards.forEach(function (card) {
    var tabs = Array.prototype.slice.call(card.querySelectorAll('[role="tab"]'));
    var panels = tabs.map(function (t) { return document.getElementById(t.getAttribute('aria-controls')); });
    function select(i, focus) {
      tabs.forEach(function (t, j) {
        var on = i === j;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.tabIndex = on ? 0 : -1;
        panels[j].hidden = !on;
      });
      if (focus) tabs[i].focus();
    }
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { select(i); });
      t.addEventListener('keydown', function (e) {
        var n = null;
        if (e.key === 'ArrowRight') n = (i + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') n = (i - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') n = 0;
        else if (e.key === 'End') n = tabs.length - 1;
        if (n !== null) { e.preventDefault(); select(n, true); }
      });
    });
    select(0);
  });

  // ---- схема сути появляется, когда карточка доходит до экрана
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add('is-seen'); io.unobserve(e.target); }
      });
    }, { rootMargin: '0px 0px -6% 0px' });
    cards.forEach(function (c) { io.observe(c); });
  } else {
    cards.forEach(function (c) { c.classList.add('is-seen'); });
  }

  // ---- вид: подробно или кратко (только шапка и схема)
  var views = Array.prototype.slice.call(document.querySelectorAll('[data-cx-view]'));
  views.forEach(function (b) {
    b.addEventListener('click', function () {
      var brief = b.getAttribute('data-cx-view') === 'brief';
      root.classList.toggle('cx-brief', brief);
      views.forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      if (brief) pauseAll();
    });
  });

  // ---- фильтр по отраслям и поиск
  var groups = Array.prototype.slice.call(document.querySelectorAll('.cx-group'));
  var chips = Array.prototype.slice.call(document.querySelectorAll('[data-cx-filter]'));
  var input = document.querySelector('[data-cx-search]');
  var count = document.querySelector('.cx-count');
  var empty = document.querySelector('.cx-empty');
  var vert = 'all';

  function norm(s) {
    return s.toLowerCase().replace(/ё/g, 'е').replace(/\s+/g, ' ').trim();
  }
  function apply() {
    var q = input ? norm(input.value) : '';
    var n = 0;
    cards.forEach(function (c) {
      var ok = (vert === 'all' || c.dataset.v === vert) && (!q || c.dataset.q.indexOf(q) !== -1);
      c.hidden = !ok;
      if (ok) n++;
    });
    groups.forEach(function (g) { g.hidden = !g.querySelector('.cx:not([hidden])'); });
    if (count) count.textContent = 'Показано ' + n + ' из ' + cards.length;
    if (empty) empty.hidden = n > 0;
  }
  chips.forEach(function (ch) {
    ch.addEventListener('click', function () {
      vert = ch.getAttribute('data-cx-filter');
      chips.forEach(function (x) { x.setAttribute('aria-pressed', x === ch ? 'true' : 'false'); });
      apply();
    });
  });
  if (input) input.addEventListener('input', apply);

  // ---- ссылка на карточку
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('[data-cx-copy]') : null;
    if (!b) return;
    var id = b.getAttribute('data-cx-copy');
    var url = location.href.split('#')[0] + '#' + id;
    var label = b.textContent;
    function done(text) {
      b.textContent = text;
      setTimeout(function () { b.textContent = label; }, 2000);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { done('Ссылка скопирована'); },
        function () { history.replaceState(null, '', '#' + id); done('Ссылка в адресной строке'); });
    } else {
      history.replaceState(null, '', '#' + id);
      done('Ссылка в адресной строке');
    }
  });

  // ---- карточка из адреса. Карточки за краем экрана браузер верстает по мере прокрутки,
  // а до того считает их высоту примерной (content-visibility в site.css). Поэтому после
  // загрузки встаём на карточку ещё раз, пока соседние не перестанут её сдвигать.
  function toHash() {
    var el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (!el || !el.classList.contains('cx')) return;
    var tries = 0;
    (function fix() {
      root.style.scrollBehavior = 'auto';
      el.scrollIntoView(true);
      root.style.scrollBehavior = '';
      var want = el.getBoundingClientRect().top;
      requestAnimationFrame(function () {
        requestAnimationFrame(function () {
          if (++tries < 5 && Math.abs(el.getBoundingClientRect().top - want) > 1) fix();
        });
      });
    })();
  }
  if (document.readyState === 'complete') toHash(); else addEventListener('load', toHash);
  addEventListener('hashchange', toHash);
})();
