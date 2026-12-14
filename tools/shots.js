/* Снимки сайта: PDF презентации и обложки для ссылок в мессенджерах.

     node tools/shots.js           # PDF снимается, только если слайды изменились
     node tools/shots.js --force   # снять PDF заново в любом случае
     node tools/shots.js --readme  # только картинки для README в .github/readme

   Нужны Node.js, Python 3 и Playwright с Chromium:
     npm install -g playwright && npx playwright install chromium

   Скрипт собирает сайт, открывает его на локальном адресе, печатает
   presentation.html в PDF так же, как это сделает браузер, и снимает
   обложки 1200 × 630 со слайдов и страниц проектов. Тексты, цифры и
   рисунки берутся со страниц, поэтому обложки не расходятся с сайтом.
   В конце скрипт записывает отпечаток слайдов в data/shots.json
   и запускает обычную сборку: она сверяет этот отпечаток. */
'use strict';

const fs = require('fs');
const http = require('http');
const path = require('path');
const { execFileSync } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const DOCS = path.join(ROOT, 'docs');
const ASSETS = path.join(DOCS, 'assets');
const PDF = 'kod-budushchego.pdf'; // то же имя, что PDF_FILE в build.py
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.avif': 'image/avif', '.jpg': 'image/jpeg',
  '.woff2': 'font/woff2', '.pdf': 'application/pdf', '.xml': 'application/xml',
};

const FORCE = process.argv.includes('--force'); // снять PDF заново, даже если слайды не менялись
const README = process.argv.includes('--readme');
const STAMP = path.join(ROOT, 'data', 'shots.json');

function stamp() {
  try { return JSON.parse(fs.readFileSync(STAMP, 'utf8')).slides; } catch (e) { return null; }
}

function build(...args) {
  execFileSync('python3', [path.join(ROOT, 'tools', 'build.py'), ...args], { stdio: 'inherit' });
}

/* docs/ на локальном адресе, как на GitHub Pages: /demo/… */
function serve() {
  return new Promise(resolve => {
    const srv = http.createServer((req, res) => {
      const rel = decodeURIComponent(new URL(req.url, 'http://localhost').pathname).replace(/^\/demo\//, '/');
      const file = path.join(DOCS, path.normalize(rel));
      if (!file.startsWith(DOCS) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
        res.writeHead(404); res.end(); return;
      }
      res.writeHead(200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' });
      fs.createReadStream(file).pipe(res);
    });
    srv.listen(0, '127.0.0.1', () => resolve(srv));
  });
}

/* PDF: печать страницы с размером листа из CSS, по слайду на лист */
async function printDeck(browser, base) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(base + 'presentation.html', { waitUntil: 'networkidle' });
  await page.evaluate(() => dispatchEvent(new Event('beforeprint'))); // заголовки целиком, без деления на слова
  await page.emulateMedia({ media: 'print' });
  await page.evaluate(() => document.fonts.ready);
  // рисунки слайдов грузятся лениво: в PDF они должны попасть все, уже раскодированные
  await page.evaluate(() => Promise.all([...document.images].map(im => {
    im.loading = 'eager';
    return (im.complete ? Promise.resolve() : new Promise(r => { im.onload = im.onerror = r; }))
      .then(() => im.decode()).catch(() => {});
  })));
  await page.waitForTimeout(400);
  const fp = await page.evaluate(() =>
    new URL(document.querySelector('[data-deck-pdf]').href).searchParams.get('v'));
  // PDF с тех же слайдов уже есть: не переписываем его, иначе в git попадёт тот же файл с новой датой
  if (!FORCE && fp === stamp() && fs.existsSync(path.join(ASSETS, PDF))) {
    console.log('PDF уже снят с этих слайдов');
    await ctx.close();
    return fp;
  }
  await page.pdf({ path: path.join(ASSETS, PDF), preferCSSPageSize: true, printBackground: true, tagged: true });
  await ctx.close();
  return fp;
}

/* Обложки собираются из разметки слайдов: те же классы, палитра и шрифты,
   только кегль крупнее — превью в мессенджере в два-три раза меньше слайда. */
const POSTER_CSS = `
  html, body { margin: 0 !important; background: #0d0b09 !important; overflow: hidden !important; }
  body > :not(.og) { display: none !important; }
  .og { position: fixed; inset: 0; z-index: 10; }
  .og .slide {
    --t-hero: 60px; --t-xl: 44px; --t-num: 46px; --t-l: 26px; --t-m: 22px; --t-s: 20px; --t-xs: 17px;
    --pad-x: 64px; --pad-t: 52px; --pad-b: 44px; --g1: 10px; --g2: 18px; --g3: 30px; --rad: 22px;
    width: 1200px; height: 630px; aspect-ratio: auto; border-radius: 0; box-shadow: none;
  }
  .og h1 { max-width: none !important; overflow-wrap: normal; hyphens: manual; }
  .og .s-mark { margin-bottom: 0 !important; font-size: 19px; }
  .og .s-eyebrow { margin-bottom: 18px; font-size: 16px; }
  .og .s-eyebrow::before { width: 28px; }
  .og .s-cover .s-body { grid-template-columns: minmax(0, 1fr) 360px; gap: 40px; }
  .og .s-tiles { width: 100%; gap: 14px; }
  .og .s-hm { margin-top: 36px !important; gap: 36px; }
  .og .s-hm b { font-size: 42px; }
  .og .s-hm span { font-size: 14px; }
  .og .s-foot { margin-top: 0; font-size: 19px; color: var(--ink-2); }
  .og .s-foot b { color: var(--ink); font-weight: 700; }
  .og .ill svg { display: block; width: 100%; height: auto; }
  .og .og-pair { display: grid; gap: 14px; }
  .og-pair figure { margin: 0; padding: 12px 14px 6px; border-radius: 18px; background: var(--glass); box-shadow: var(--glass-edge); }
  .og-pair figcaption { font-size: 17px; font-weight: 700; color: var(--ink); }
  .og-split { display: grid; grid-template-columns: minmax(0, 1fr) 500px; gap: 44px; align-items: center; }
  .og .og-name { font-size: 96px; font-weight: 800; line-height: .95; letter-spacing: -.05em; }
  .og-lead { margin-top: 20px !important; font-size: 24px; line-height: 1.34; color: var(--ink-2); }
  .og .s-chip { margin-top: 24px !important; padding: 12px 16px; border-radius: 14px; font-size: 17px; }
  .og .s-chip b { font-size: 26px; }
  .og-art { margin: 0; padding: 16px; border-radius: var(--rad); background: var(--glass); box-shadow: var(--glass-edge), 0 40px 70px -50px #000; }
  .og-glow { padding: 0; background: none; box-shadow: none; display: grid; place-items: center; height: 440px; }
  .og-glow img { display: block; max-width: 100%; max-height: 440px; object-fit: contain; }
`;

/* всё содержимое внутри кадра: ничего не обрезано, слова не разорваны,
   текст не наезжает на подвал */
function fits() {
  const q = s => document.querySelector(s);
  const frame = q('.og .slide').getBoundingClientRect();
  const body = q('.og .s-body');
  const foot = q('.og .s-foot').getBoundingClientRect();
  const inside = e => {
    const r = e.getBoundingClientRect();
    return r.left >= frame.left + 20 && r.right <= frame.right - 20 && r.top >= frame.top + 20 && r.bottom <= foot.top + 1;
  };
  const wide = [...document.querySelectorAll('.og h1, .og p, .og li')].filter(e => e.scrollWidth > e.clientWidth + 1);
  const out = [...body.querySelectorAll('h1, p, li, figure')].filter(e => !inside(e));
  return { ok: !wide.length && !out.length && body.scrollHeight <= body.clientHeight + 1,
           why: [...wide, ...out].map(e => e.textContent.trim().slice(0, 40)) };
}

async function posters(browser, base, slugs) {
  const ctx = await browser.newContext({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  await page.goto(base + 'presentation.html', { waitUntil: 'networkidle' });
  await page.addStyleTag({ content: POSTER_CSS });
  const shoot = async (file, kind) => {
    await page.evaluate(make, { kind, base, label: KIND_LABEL[kind] || '' });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(250);
    const fit = await page.evaluate(fits);
    if (!fit.ok) {
      const bad = path.join(require('os').tmpdir(), file);
      await page.screenshot({ path: bad });
      throw new Error(`обложка ${file} не помещается в 1200 × 630 (${fit.why.join(' | ')}), снимок: ${bad}`);
    }
    // JPEG в пять раз легче PNG, а на глаз от него не отличается
    await page.screenshot({ path: path.join(ASSETS, file), type: 'jpeg', quality: 90 });
    console.log('обложка', file);
  };
  await shoot('og-presentation.jpg', 'deck');
  await shoot('og.jpg', 'site');
  await shoot('og-aerobim.jpg', 'aerobim');
  await shoot('og-openrebar.jpg', 'openrebar');
  // остальные проекты: список даёт сборка, рисунок берётся из шапки страницы
  for (const slug of slugs) await shoot(`og-${slug}.jpg`, slug);
  await ctx.close();
}

/* подпись над названием продукта на обложке; у остальных — отрасль из навигации,
   а вместо раздела «Другое» — то, чем проект занят */
const KIND_LABEL = {
  aerobim: 'Стройка · проверка проекта', openrebar: 'Стройка · армирование плит',
  rightrack: 'Консалтинг · образование', snow: 'Игровые боты',
};

/* выполняется в странице презентации */
async function make({ kind, base, label }) {
  document.querySelector('.og')?.remove();
  const box = document.createElement('div');
  box.className = 'og';
  document.body.append(box);
  const cover = document.getElementById('cover').cloneNode(true);
  cover.removeAttribute('id');
  const slides = document.querySelectorAll('.deck .slide').length;
  const foot = (text) => {
    cover.querySelector('.s-foot').innerHTML = `<p class="s-src">${text}</p>`;
  };

  if (kind === 'deck' || kind === 'site') {
    cover.querySelector('.s-lead')?.remove();
    const eb = cover.querySelector('.s-eyebrow span');
    if (kind === 'deck') {
      eb.textContent = `Презентация для инвесторов · ${slides} слайдов`;
      foot('<b>konkovdv.github.io/demo</b> · продукты, эффект для заказчика, условия пилотов');
    } else {
      eb.textContent = 'Портфель разработок';
      foot('<b>konkovdv.github.io/demo</b> · у каждой цифры есть источник');
      const pair = document.createElement('div');
      pair.className = 'og-pair';
      for (const slug of ['aerobim', 'openrebar']) {
        const doc = new DOMParser().parseFromString(await (await fetch(`${base}projects/${slug}.html`)).text(), 'text/html');
        const fig = document.createElement('figure');
        fig.className = 'ill';
        fig.innerHTML = `<figcaption>${doc.querySelector('.p-head h1').textContent}</figcaption>`;
        const svg = doc.querySelector('.p-hero .ill-m svg');
        svg.setAttribute('aria-hidden', 'true');
        fig.append(svg);
        pair.append(fig);
      }
      cover.querySelector('.s-tiles').replaceWith(pair);
      cover.querySelector('.s-body').style.gridTemplateColumns = 'minmax(0, 1fr) 330px';
    }
    box.append(cover);
    return;
  }

  /* страница продукта: название, суть из шапки страницы, рисунок; у AeroBIM и OpenRebar
     ещё цифра со слайда. Подпись — отрасль из навигации страницы. */
  const doc = new DOMParser().parseFromString(await (await fetch(`${base}projects/${kind}.html`)).text(), 'text/html');
  const name = doc.querySelector('.p-head h1').textContent;
  const chain = [...document.querySelectorAll('#construction .s-chain li')]
    .find(li => li.querySelector('h3')?.textContent.trim() === name);
  const chip = chain?.querySelector('.s-chip')?.cloneNode(true);
  const svg = doc.querySelector('.p-hero .ill-m svg');
  const glow = doc.querySelector('.p-art img.art-d');
  const slide = document.createElement('section');
  slide.className = 'slide og-product';
  slide.dataset.v = doc.querySelector('.p-flow')?.dataset.v || 'construction';
  const eyebrow = label || doc.querySelectorAll('.crumbs a')[1]?.textContent || '';
  slide.innerHTML = `<div class="slide-in"><p class="s-mark">${cover.querySelector('.s-mark').textContent}</p>
    <div class="s-body og-split"><div>
      <p class="s-eyebrow"><span>${eyebrow}</span></p>
      <h1 class="og-name">${name}</h1>
      <p class="og-lead">${doc.querySelector('.p-head .lead').innerHTML}</p>
    </div><figure class="og-art${svg ? ' ill' : ' og-glow'}"></figure></div>
    <div class="s-foot"><p class="s-src"><b>konkovdv.github.io/demo</b> · продукт команды «${cover.querySelector('.s-mark').textContent}»</p></div></div>`;
  if (chip) slide.querySelector('.og-lead').after(chip);
  if (svg) {
    svg.setAttribute('aria-hidden', 'true');
    slide.querySelector('.og-art').append(svg);
  } else {
    slide.querySelector('.og-split').style.gridTemplateColumns = 'minmax(0, 1fr) 420px';
    const img = new Image();
    img.alt = '';
    img.src = new URL(glow.getAttribute('src'), `${base}projects/`).href;
    slide.querySelector('.og-art').append(img);
    await img.decode();
  }
  box.append(slide);
  // длинное название уменьшаем, пока оно не встанет в две строки без переносов внутри слов
  const h1 = slide.querySelector('.og-name');
  for (let px = 96; px > 52; px -= 4) {
    h1.style.fontSize = px + 'px';
    const lh = parseFloat(getComputedStyle(h1).lineHeight) || px;
    if (h1.scrollWidth <= h1.clientWidth + 1 && h1.getBoundingClientRect().height <= lh * 2 + 2) break;
  }
}

/* README: баннер из первого экрана главной для светлой и тёмной темы GitHub
   и четыре экрана сайта 1440 × 900 */
const README_DIR = path.join(ROOT, '.github', 'readme');
const README_SHOTS = [
  // файл, страница, что поставить под шапку, тема
  ['evidence', 'index.html', '#evidence', 'light'],
  ['presentation', 'presentation.html#construction', null, 'dark'],
  ['aerobim', 'projects/aerobim.html', '.p-hero', 'dark'],
  ['cards', 'cards.html', '#aerobim', 'light'],
];

/* шрифты и картинки в кадре загружены: ленивые ниже экрана не грузятся, их не ждём */
async function settle(page) {
  await page.waitForLoadState('networkidle');
  await page.evaluate(() => Promise.all([document.fonts.ready, ...[...document.images].filter(im => {
    const r = im.getBoundingClientRect();
    return r.height > 0 && r.bottom > 0 && r.top < innerHeight;
  }).map(im => im.decode().catch(() => {}))]));
  await page.waitForTimeout(300);
}

async function readme(browser, base) {
  fs.mkdirSync(README_DIR, { recursive: true });
  for (const scheme of ['light', 'dark']) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2,
                                           colorScheme: scheme, reducedMotion: 'reduce' });
    const page = await ctx.newPage();
    await page.goto(base + 'index.html', { waitUntil: 'networkidle' });
    await page.addStyleTag({ content: '.skip, .top, .pg, .hero .lead, .hero .actions { display: none !important; }' });
    await page.evaluate(() => {
      document.querySelector('.hero .eyebrow').textContent = 'Код будущего · портфель разработок';
    });
    await settle(page);
    const box = await page.evaluate(() => {
      const rs = [...document.querySelectorAll('.hero .eyebrow, .hero h1, .hero .figs, .hero-img')]
        .map(e => e.getBoundingClientRect()).filter(r => r.height > 0);
      return { top: Math.min(...rs.map(r => r.top)), bottom: Math.max(...rs.map(r => r.bottom)) };
    });
    const y = Math.max(0, Math.floor(box.top) - 56);
    await page.screenshot({ path: path.join(README_DIR, `banner-${scheme}.jpg`), type: 'jpeg', quality: 85,
                            clip: { x: 0, y, width: 1280, height: Math.ceil(box.bottom) + 56 - y } });
    await ctx.close();
    console.log('README', `banner-${scheme}.jpg`);
  }
  for (const [name, url, target, scheme] of README_SHOTS) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: scheme, reducedMotion: 'reduce' });
    const page = await ctx.newPage();
    await page.goto(base + url, { waitUntil: 'networkidle' });
    await page.addStyleTag({ content: '.pg { display: none !important; }' });
    if (target) {
      await page.evaluate(sel => {
        const top = document.querySelector(sel).getBoundingClientRect().top + scrollY;
        scrollTo(0, top - document.querySelector('.top').offsetHeight - 24);
      }, target);
    }
    await settle(page);
    await page.screenshot({ path: path.join(README_DIR, `${name}.jpg`), type: 'jpeg', quality: 85 });
    await ctx.close();
    console.log('README', `${name}.jpg`);
  }
}

(async () => {
  build('--for-shots');
  const srv = await serve();
  const base = `http://127.0.0.1:${srv.address().port}/demo/`;
  const browser = await chromium.launch();
  try {
    if (README) return await readme(browser, base);
    const fp = await printDeck(browser, base);
    const covers = JSON.parse(execFileSync('python3', [path.join(ROOT, 'tools', 'build.py'), '--covers']));
    await posters(browser, base, covers.slugs);
    fs.writeFileSync(STAMP, JSON.stringify({ slides: fp, covers: covers.fp }, null, 2) + '\n');
    console.log(`PDF ${PDF}, отпечаток слайдов ${fp}`);
  } finally {
    await browser.close();
    srv.close();
  }
  build(); // размер PDF в ссылке и сверка отпечатка
})().catch(e => { console.error(e); process.exit(1); });
