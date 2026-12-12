// Карточки разработок: вкладки, фильтр по отраслям, поиск и копирование ссылки.
// Без скрипта страница остаётся полной: все разделы карточек видны сразу.
(function () {
  'use strict';
  var root = document.documentElement;
  root.classList.add('cx-js');

  // ---- вкладки внутри карточки
  Array.prototype.forEach.call(document.querySelectorAll('.cx'), function (card) {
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

  // ---- фильтр по отраслям и поиск
  var cards = Array.prototype.slice.call(document.querySelectorAll('.cx'));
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
})();
