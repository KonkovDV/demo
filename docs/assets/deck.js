/* Презентация: листание слайдов на широком экране.
   Клавиши ← → и пробел, колесо, свайп, точки справа, F — весь экран,
   G — все слайды. Адрес вида #market или #9 открывает нужный слайд.
   Без скрипта и на узком экране слайды идут лентой; печать — по слайду на страницу. */
(function () {
  'use strict';
  var root = document.documentElement;
  var deck = document.getElementById('deck');
  if (!deck || !window.matchMedia) return;
  var slides = [].slice.call(deck.querySelectorAll('.slide'));
  var n = slides.length;
  if (!n) return;

  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return [].slice.call(document.querySelectorAll(s)); };
  var ui = $('.deck-ui');
  var live = $('[data-deck-live]');
  var countEl = $('[data-deck-n]');
  var bar = $('.deck-pg i');
  var aura = $('.deck-aura');
  var rail = $$('.deck-rail [data-go]');
  var prevBtn = $('.deck-keys [data-deck="prev"]');
  var nextBtn = $('.deck-keys [data-deck="next"]');
  var fullBtn = $('.deck-keys [data-deck="full"]');
  var fullLabel = $('[data-deck-full-label]');
  var gridBtn = $('[data-deck="grid"]');
  var mq = matchMedia('(min-width: 1024px) and (min-height: 640px)');
  /* слайд меряет себя единицами контейнера; старый браузер без них показывает ленту */
  var cq = false;
  try { cq = CSS.supports('width', '1cqw'); } catch (e) {}
  var wide = function () { return cq && mq.matches; };
  var still = matchMedia('(prefers-reduced-motion: reduce)');
  var heads = slides.map(function (s) { return s.querySelector('h1, h2'); });
  var plain = heads.map(function (h) { return h ? h.innerHTML : ''; });
  var cur = 0, stage = false, grid = false, split = false;

  root.classList.add('deck-js');
  deck.tabIndex = -1;

  /* заголовок собирается по словам; неразрывные пробелы держат слова вместе */
  function splitWords() {
    if (split) return;
    split = true;
    heads.forEach(function (h) {
      if (!h) return;
      var i = 0;
      (function walk(node) {
        [].slice.call(node.childNodes).forEach(function (c) {
          if (c.nodeType === 1) { walk(c); return; }
          if (c.nodeType !== 3) return;
          var f = document.createDocumentFragment();
          c.textContent.split(/( +)/).forEach(function (p) {
            if (!p) return;
            if (/^ +$/.test(p)) { f.appendChild(document.createTextNode(' ')); return; }
            var w = document.createElement('span'), s = document.createElement('span');
            w.className = 'w';
            s.textContent = p;
            s.style.setProperty('--i', i++);
            w.appendChild(s);
            f.appendChild(w);
          });
          node.replaceChild(f, c);
        });
      })(h);
    });
  }
  function kinetic(on) {
    if (on) splitWords();
    heads.forEach(function (h) { if (h) h.classList.toggle('kin', on); });
  }
  /* в печать и PDF заголовки идут целиком: из слов-блоков PDF склеивает текст без пробелов */
  function unsplit() {
    if (!split) return;
    split = false;
    heads.forEach(function (h, k) { if (h) { h.classList.remove('kin'); h.innerHTML = plain[k]; } });
  }
  /* рисунки слайдов грузятся лениво; на сцене соседние и все перед печатью — заранее */
  function warm(k) {
    var im = slides[k] && slides[k].querySelector('.s-hart');
    if (im && im.loading === 'lazy') im.loading = 'eager';
  }
  addEventListener('beforeprint', function () { slides.forEach(function (s, k) { warm(k); }); unsplit(); });
  addEventListener('afterprint', function () { if (stage && !still.matches) kinetic(true); });

  function setOff(b, off) { if (b) b.setAttribute('aria-disabled', off ? 'true' : 'false'); }

  /* показать текущий слайд и обновить всё вокруг */
  function paint(dir) {
    slides.forEach(function (s, k) {
      var on = k === cur;
      s.classList.toggle('is-current', on);
      if (on && dir) s.setAttribute('data-dir', dir); else s.removeAttribute('data-dir');
      if (!on && heads[k]) heads[k].classList.remove('in');
    });
    var h = heads[cur];
    if (h) {
      h.classList.remove('in');
      if (dir && stage && !grid) {
        requestAnimationFrame(function () { requestAnimationFrame(function () { h.classList.add('in'); }); });
      } else {
        h.classList.add('in');
      }
    }
    if (stage) { warm(cur); warm(cur + 1); warm(cur - 1); }  // в ленте на узком экране рисунков нет
    if (countEl) countEl.textContent = String(cur + 1);
    if (bar) bar.style.width = ((cur + 1) / n * 100) + '%';
    rail.forEach(function (b, k) {
      b.classList.toggle('on', k === cur);
      b.classList.toggle('past', k < cur);
      if (k === cur) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
    setOff(prevBtn, cur === 0);
    setOff(nextBtn, cur === n - 1);
    if (stage && (cur || location.hash)) {
      try { history.replaceState(null, '', '#' + slides[cur].id); } catch (e) { /* адрес не меняем */ }
    }
  }

  function go(i) {
    i = Math.max(0, Math.min(n - 1, i));
    if (i === cur) return;
    var dir = i > cur ? 'next' : 'prev';
    cur = i;
    paint(dir);
    if (live) live.textContent = slides[cur].getAttribute('aria-label') || '';
  }

  function fromHash() {
    var id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { return -1; }
    if (!id) return -1;
    if (/^\d+$/.test(id)) { var k = +id - 1; return k >= 0 && k < n ? k : -1; }
    for (var j = 0; j < n; j++) if (slides[j].id === id) return j;
    return -1;
  }

  /* слайд, который сейчас виден в ленте: с него сцена и начнётся */
  function inView() {
    var line = window.innerHeight * 0.4;
    for (var k = 0; k < n; k++) if (slides[k].getBoundingClientRect().bottom > line) return k;
    return n - 1;
  }

  function setStage(on) {
    if (on === stage) return;
    if (on) cur = inView();
    if (!on && grid) setGrid(false);
    stage = on;
    root.classList.toggle('deck-stage', on);
    if (ui) ui.hidden = !on;
    if (on) {
      kinetic(!still.matches);
      paint('next');
    } else {
      kinetic(false);
      slides.forEach(function (s) { s.classList.remove('is-current'); s.removeAttribute('data-dir'); });
      root.classList.remove('deck-idle');
      try { slides[cur].scrollIntoView({ block: 'start', behavior: 'instant' }); } catch (e) { slides[cur].scrollIntoView(true); }
    }
  }

  /* все слайды: обзор, выбор щелчком или клавишами */
  var picks = slides.map(function (s, i) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'slide-pick';
    b.setAttribute('aria-label', 'Открыть слайд ' + (i + 1) + ': ' + (s.getAttribute('data-title') || ''));
    b.addEventListener('click', function () {
      setGrid(false);
      go(i);
      deck.focus({ preventScroll: true });
    });
    s.appendChild(b);
    return b;
  });

  function setGrid(on) {
    if (on === grid || !stage) return;
    grid = on;
    root.classList.toggle('deck-grid', on);
    if (gridBtn) gridBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
    slides.forEach(function (s) {
      var inner = s.querySelector('.slide-in');
      if (!inner) return;
      if (on) { inner.setAttribute('inert', ''); inner.setAttribute('aria-hidden', 'true'); }
      else { inner.removeAttribute('inert'); inner.removeAttribute('aria-hidden'); }
    });
    if (on) {
      heads.forEach(function (h) { if (h) h.classList.add('in'); });
      deck.scrollTop = 0;
      picks[cur].focus();
    } else {
      deck.scrollTop = 0;
      paint('next');
    }
  }

  function moveInGrid(key) {
    var i = picks.indexOf(document.activeElement);
    if (i < 0) i = cur;
    var cols = getComputedStyle(deck).gridTemplateColumns.split(' ').filter(Boolean).length || 1;
    var d = key === 'ArrowRight' ? 1 : key === 'ArrowLeft' ? -1 : key === 'ArrowDown' ? cols : -cols;
    picks[Math.max(0, Math.min(n - 1, i + d))].focus();
  }

  /* весь экран; интерфейс прячется, пока мышь не двигается */
  var canFull = !!(root.requestFullscreen || root.webkitRequestFullscreen);
  var idleT = 0;
  function fsEl() { return document.fullscreenElement || document.webkitFullscreenElement || null; }
  function toggleFull() {
    if (!canFull) return;
    try {
      if (fsEl()) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
      else {
        var p = (root.requestFullscreen || root.webkitRequestFullscreen).call(root);
        if (p && p.catch) p.catch(function () { /* браузер отказал */ });
      }
    } catch (e) { /* без полноэкранного режима */ }
  }
  function wake() {
    root.classList.remove('deck-idle');
    clearTimeout(idleT);
    if (root.classList.contains('deck-full') && !grid) {
      idleT = setTimeout(function () { root.classList.add('deck-idle'); }, 2500);
    }
  }
  function onFull() {
    var on = !!fsEl();
    root.classList.toggle('deck-full', on);
    if (fullLabel) fullLabel.textContent = on ? 'выйти' : 'весь экран';
    if (fullBtn) fullBtn.setAttribute('aria-label', on ? 'Выйти из полноэкранного режима' : 'Во весь экран');
    wake();
  }
  document.addEventListener('fullscreenchange', onFull);
  document.addEventListener('webkitfullscreenchange', onFull);
  if (!canFull) {
    [fullBtn, fullLabel, $('.deck-keys .deck-dot')].forEach(function (el) { if (el) el.hidden = true; });
  }
  document.addEventListener('pointermove', wake, { passive: true });
  document.addEventListener('pointerdown', wake, { passive: true });

  /* кнопки шапки, точки и клавиши-подсказки */
  document.addEventListener('click', function (e) {
    var b = e.target && e.target.closest ? e.target.closest('[data-deck], [data-go]') : null;
    if (!b) return;
    if (b.hasAttribute('data-go')) { if (grid) setGrid(false); go(+b.getAttribute('data-go')); return; }
    var a = b.getAttribute('data-deck');
    if (a === 'prev') go(cur - 1);
    else if (a === 'next') go(cur + 1);
    else if (a === 'full') toggleFull();
    else if (a === 'grid') setGrid(!grid);
  });

  /* клавиатура; буквы читаем по месту клавиши, чтобы работала и русская раскладка */
  document.addEventListener('keydown', function (e) {
    if (!stage || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    var a = document.activeElement, tag = a ? a.tagName : '', k = e.key, c = e.code || '';
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(tag)) return;
    var isF = c === 'KeyF' || /^[fа]$/i.test(k);
    var isG = c === 'KeyG' || c === 'KeyO' || /^[goпщ]$/i.test(k);
    if (grid) {
      if (k === 'Escape' || isG) { setGrid(false); deck.focus({ preventScroll: true }); e.preventDefault(); }
      else if (/^Arrow/.test(k)) { moveInGrid(k); e.preventDefault(); }
      return;
    }
    if ((k === ' ' || k === 'Enter') && /^(BUTTON|A|SUMMARY)$/.test(tag)) return;
    if (k === 'ArrowRight' || k === 'ArrowDown' || k === 'PageDown' || (k === ' ' && !e.shiftKey) || c === 'KeyN') go(cur + 1);
    else if (k === 'ArrowLeft' || k === 'ArrowUp' || k === 'PageUp' || (k === ' ' && e.shiftKey) || c === 'KeyP') go(cur - 1);
    else if (k === 'Home') go(0);
    else if (k === 'End') go(n - 1);
    else if (isF) toggleFull();
    else if (isG) setGrid(true);
    else return;
    e.preventDefault();
  });

  /* колесо и тачпад: один жест — один слайд, хвост инерции не листает дальше */
  var acc = 0, lockUntil = 0, lastT = 0, prevMag = 0;
  window.addEventListener('wheel', function (e) {
    if (!stage || grid || e.ctrlKey) return;
    e.preventDefault();
    var d = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
    if (e.deltaMode === 1) d *= 33; else if (e.deltaMode === 2) d *= window.innerHeight;
    var now = Date.now(), mag = Math.abs(d);
    var fresh = now - lastT > 200 || mag > prevMag + 2;
    lastT = now;
    prevMag = mag;
    if (now < lockUntil) return;
    if (!fresh && acc === 0) return;
    acc += d;
    if (Math.abs(acc) >= 50) {
      go(cur + (acc > 0 ? 1 : -1));
      acc = 0;
      lockUntil = now + 650;
    }
  }, { passive: false });

  /* свайп на планшете */
  var sx = 0, sy = 0, st = 0, tracking = false;
  document.addEventListener('touchstart', function (e) {
    tracking = stage && !grid && e.touches.length === 1;
    if (!tracking) return;
    sx = e.touches[0].clientX;
    sy = e.touches[0].clientY;
    st = Date.now();
  }, { passive: true });
  document.addEventListener('touchend', function (e) {
    if (!tracking) return;
    tracking = false;
    var t = e.changedTouches[0], dx = t.clientX - sx, dy = t.clientY - sy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 40 || Date.now() - st > 900) return;
    if (Math.abs(dx) > Math.abs(dy)) go(cur + (dx < 0 ? 1 : -1));
    else go(cur + (dy < 0 ? 1 : -1));
  }, { passive: true });

  /* свет за курсором */
  if (aura && matchMedia('(hover: hover)').matches) {
    var q = 0, px = 0, py = 0;
    document.addEventListener('pointermove', function (e) {
      if (!stage || still.matches) return;
      px = e.clientX;
      py = e.clientY;
      if (q) return;
      q = requestAnimationFrame(function () {
        q = 0;
        aura.style.setProperty('--cx', px + 'px');
        aura.style.setProperty('--cy', py + 'px');
        var im = slides[cur].querySelector('.s-hart');
        if (im) {
          im.style.setProperty('--ax', (px / innerWidth * 2 - 1).toFixed(3));
          im.style.setProperty('--ay', (py / innerHeight * 2 - 1).toFixed(3));
        }
      });
    }, { passive: true });
  }

  window.addEventListener('hashchange', function () {
    var k = fromHash();
    if (stage && k >= 0 && k !== cur) { if (grid) setGrid(false); go(k); }
  });

  function onMq() { setStage(wide()); }
  if (mq.addEventListener) mq.addEventListener('change', onMq);
  else if (mq.addListener) mq.addListener(onMq);

  /* старт: слайд из адреса или обложка */
  var h0 = fromHash();
  cur = h0 >= 0 ? h0 : 0;
  stage = wide();
  root.classList.toggle('deck-stage', stage);
  if (ui) ui.hidden = !stage;
  if (stage) {
    kinetic(!still.matches);
    paint('next');
  } else {
    paint('');
    slides.forEach(function (s) { s.classList.remove('is-current'); });
  }
})();
