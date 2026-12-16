{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const isReducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const store = {get(k){try{return localStorage.getItem(k)}catch(e){return null}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
const wait = ms => new Promise(r => setTimeout(r, ms));

const root = document.documentElement;
const sysDark = matchMedia('(prefers-color-scheme: dark)');
const getMode = () => root.dataset.theme || (sysDark.matches ? 'dark' : 'light');
const syncMode = () => { root.dataset.mode = getMode(); };
const saved = store.get('jr-theme');
if (saved) root.dataset.theme = saved;
syncMode();
sysDark.addEventListener('change', syncMode);
$('.theme').addEventListener('click', () => { const next = getMode() === 'dark' ? 'light' : 'dark'; root.dataset.theme = next; syncMode(); store.set('jr-theme', next); });

const views = ['overview', 'findings', 'library', 'method'];
const duels = [];
const show = () => {
  const h = location.hash.slice(1);
  let v = views.includes(h) ? h : null;
  const el = !v && h ? document.getElementById(h) : null;
  if (!v) v = el?.closest('.view')?.id.slice(2) || 'overview';
  for (const id of views) $('#v-' + id).hidden = id !== v;
  for (const a of $$('nav a')) a.setAttribute('aria-current', a.hash === '#' + v ? 'page' : 'false');
  if (el) {
    if (el.matches('details')) el.open = true;
    for (let p = el.parentElement; p; p = p.parentElement) if (p.matches('details')) p.open = true;
    requestAnimationFrame(() => el.scrollIntoView());
  } else if (views.includes(h)) scrollTo(0, 0);
  syncAll();
  for (const d of duels) d.check();
};
addEventListener('hashchange', show);

const syncAll = () => { for (const b of $$('.fold-ctl .all')) { const f = $$('details.fold', b.closest('.folds')); b.textContent = f.length && f.every(d => d.open) ? 'Close all' : 'Open all'; } };
document.addEventListener('click', e => {
  const b = e.target.closest('.fold-ctl .all'); if (!b) return;
  const f = $$('details.fold', b.closest('.folds')); const isOpen = !f.every(d => d.open);
  for (const d of f) d.open = isOpen;
  syncAll();
});
document.addEventListener('toggle', e => { if (e.target.matches?.('details.fold')) syncAll(); }, true);

document.addEventListener('click', e => {
  const b = e.target.closest('.copy'); if (!b) return;
  navigator.clipboard?.writeText(b.nextElementSibling.textContent).then(() => { b.textContent = 'Copied'; setTimeout(() => b.textContent = 'Copy', 1400); }, () => { b.textContent = 'Select to copy'; });
});

function renderWall(el, lines, cap) {
  const SLICE = 8;
  el.innerHTML = lines.map(l => `<div class="ln">${esc(l.t)}</div>`).join('');
  const rows = $$('.ln', el);
  const opName = ['GET /v1/refunds', 'POST /v1/refunds', 'POST /v1/refunds/{refund}/cancel'];
  const draw = m => {
    el.dataset.m = m;
    rows.forEach((r, i) => {
      const g = m === 'size' ? Math.floor(i / SLICE) : lines[i].op;
      const isFirst = m === 'size' ? i % SLICE === 0 : (i === 0 || lines[i - 1].op !== g);
      r.className = 'ln ' + (g % 2 ? 'b' : 'a') + (isFirst && i ? ' first' : '');
      r.querySelector('.tag')?.remove();
      if (isFirst) r.insertAdjacentHTML('beforeend', `<span class="tag">${esc(m === 'size' ? 'slice ' + (g + 1) : opName[g])}</span>`);
    });
    cap.textContent = m === 'size'
      ? 'Cut by size, every few lines: slice 2 ends halfway through "create a refund", so its inputs land in slice 3 and neither slice tells the whole story.'
      : 'Cut by operation: each piece is one complete thing the API does, with its inputs and its result.';
  };
  const tg = $('.hero .toggle');
  tg.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; for (const x of $$('button', tg)) x.setAttribute('aria-pressed', x === b); draw(b.dataset.m); });
  draw('size');
}

/* Each arm is a list of recorded steps {t, d, kind, text, prefix?, wait?}. Text streams character by
   character across its recorded duration; a wait (a tool or a search running) shows a quiet
   ellipsis, then its result. One clock drives every arm, slowed by one factor, so the two sides
   keep their true proportions. */
const formatClock = s => s < 60 ? s.toFixed(1) + ' s' : Math.floor(s / 60) + ' m ' + String(Math.round(s % 60)).padStart(2, '0') + ' s';
function toSegments(arm) {
  const out = [];
  arm.steps.forEach((s, i) => {
    const text = (s.prefix || '') + s.text;
    if (s.wait) {
      out.push({w: true, t0: s.t, t1: s.t + s.d});
      const next = arm.steps[i + 1]?.t ?? s.t + s.d + .3;
      const t1 = s.t + s.d + Math.max(.08, Math.min(.3, next - s.t - s.d));
      out.push({t0: s.t + s.d, t1, text, kind: s.kind}, {t0: t1, t1: t1 + .01, text: '\n', kind: 'nl'});
    } else { const t1 = s.t + Math.max(s.d, .15); out.push({t0: s.t, t1, text, kind: s.kind}, {t0: t1, t1: t1 + .01, text: '\n', kind: 'nl'}); }
  });
  return out;
}
function setUpDuel(el, sets) {
  const box = $('.streams', el), note = $('.note', el), q = $('.q b', el), pick = $('.pick', el);
  const target = +el.dataset.target || 22;
  let set, arms, speed, t0, raf, state = 'idle', runs = 0, hasStarted = false, token = 0;
  if (pick) {
    pick.innerHTML = sets.map((s, i) => `<button type="button" aria-pressed="${i === 0}" data-i="${i}">${esc(s.short)}</button>`).join('');
    pick.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; for (const x of $$('button', pick)) x.setAttribute('aria-pressed', x === b); load(+b.dataset.i); runs = 0; cycle(); });
  }
  function load(i) {
    cancelAnimationFrame(raf); token++; state = 'idle';
    set = sets[i];
    arms = set.arms.map(a => { const s = toSegments(a); return {...a, s, end: Math.max(...s.map(x => x.t1))}; });
    const longest = Math.max(...arms.map(a => a.end));
    speed = set.speed || Math.min(1, longest / target);
    q.textContent = set.query;
    box.innerHTML = arms.map(a => `<div class="term"><header><b>${esc(a.label)}</b><span class="clk">${esc(a.clock || '0.0 s')}</span></header><div class="sub">${esc(a.sub || '')}</div><pre aria-hidden="true"></pre><div class="verdict ${a.ok ? 'ok' : 'bad'}">${esc(a.verdict)}</div></div>`).join('');
    $$('.term', box).forEach((t, j) => Object.assign(arms[j], {pre: $('pre', t), clk: $('.clk', t), ver: $('.verdict', t)}));
    const pace = arms.some(a => a.clock) ? '' : speed < .95 ? ` Slowed to ${speed.toFixed(2)}× so it can be read; the clocks show recorded time and both sides keep their true proportions.` : ' Shown in real time.';
    note.textContent = (set.note || '') + pace + ' A recorded run, picked as typical rather than dramatic. Hover or tap to replay.';
    reset();
  }
  function reset() {
    for (const a of arms) { a.pre.textContent = ''; a.k = 0; a.spans = []; a.isDone = false; a.ver.classList.remove('on'); a.cur = document.createElement('span'); a.cur.className = 'cur'; a.pre.append(a.cur); a.y = 0; if (!a.clock) a.clk.textContent = formatClock(0); }
  }
  function drawFrame(now) {
    const c = (now - t0) / 1000 * speed;
    for (const a of arms) {
      if (a.isDone) continue;
      let isWaiting = false;
      for (let i = a.k; i < a.s.length; i++) {
        const g = a.s[i];
        if (g.t0 > c) break;
        if (g.w) { if (c < g.t1) isWaiting = true; else if (i === a.k) a.k++; continue; }
        if (!a.spans[i]) { const sp = document.createElement('span'); sp.className = 'k-' + g.kind; a.cur.before(sp); a.spans[i] = sp; }
        const f = Math.min(1, (c - g.t0) / (g.t1 - g.t0));
        const n = Math.round(g.text.length * f);
        if (a.spans[i].textContent.length !== n) a.spans[i].textContent = g.text.slice(0, n);
        if (f >= 1 && i === a.k) a.k++;
      }
      a.cur.className = isWaiting ? 'cur wait' : 'cur';
      if (!a.clock) a.clk.textContent = formatClock(Math.min(c, a.end));
      const goal = a.pre.scrollHeight - a.pre.clientHeight;
      a.y += (goal - a.y) * .12; a.pre.scrollTop = a.y;
      if (c >= a.end) { a.isDone = true; a.cur.remove(); a.ver.classList.add('on'); a.pre.scrollTop = goal; }
    }
    if (arms.every(a => a.isDone)) { state = 'done'; return; }
    raf = requestAnimationFrame(drawFrame);
  }
  function finish() { for (const a of arms) { a.pre.innerHTML = a.s.filter(g => !g.w).map(g => `<span class="k-${g.kind}">${esc(g.text)}</span>`).join(''); a.ver.classList.add('on'); a.isDone = true; } state = 'done'; }
  async function run() {
    const my = token;
    if (isReducedMotion) return finish();
    if (state !== 'idle') { for (const a of arms) a.pre.classList.add('fade'); await wait(450); if (my !== token) return; reset(); for (const a of arms) a.pre.classList.remove('fade'); }
    state = 'playing'; t0 = performance.now();
    raf = requestAnimationFrame(drawFrame);
    while (state === 'playing') { await wait(200); if (my !== token) return; }
  }
  async function cycle() {
    const my = token;
    while (runs < 3) { await run(); if (my !== token) return; runs++; if (runs < 3) { await wait(3200); if (my !== token) return; } }
  }
  const replay = () => { if (state === 'done' && runs >= 3) { token++; run(); } };
  box.addEventListener('pointerenter', replay);
  box.addEventListener('click', replay);
  load(0);
  const start = () => { if (!hasStarted && !el.closest('.view').hidden) { hasStarted = true; cycle(); } };
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) start(); }, {threshold: .3});
  io.observe(el);
  return {check() { const r = el.getBoundingClientRect(); if (r.top < innerHeight && r.bottom > 0) start(); }};
}

function renderDumbbells(el, rows) {
  el.innerHTML = rows.map(r => {
    const lo = Math.min(r.a, r.b), hi = Math.max(r.a, r.b);
    return `<div class="row"><span>${esc(r.l)}</span><div class="track"><span class="seg" style="left:${lo}%;width:${hi - lo}%"></span><span class="pt a" style="left:${r.a}%"></span><span class="pt b" style="left:${r.b}%"></span><span class="lab" style="right:calc(${100 - lo}% + 12px)">${esc(lo)}</span><span class="lab hi" style="left:calc(${hi}% + 12px)">${esc(hi)}</span></div></div>`;
  }).join('');
}
function renderEffects(el, rows) {
  const m = Math.max(...rows.map(r => Math.abs(r.v))) * 1.08;
  el.innerHTML = rows.map(r => {
    const w = Math.abs(r.v) / m * 50;
    return `<div class="row ${r.hi ? 'hi' : ''}"><span class="l"><span>${esc(r.l)}</span></span><span class="t"><i style="left:${r.v < 0 ? 50 - w : 50}%;width:${w}%"></i></span><span class="v">${r.v > 0 ? '+' : ''}${esc(r.v.toFixed(1))}</span></div>`;
  }).join('');
}
function setUpCarousel(el) {
  const tr = $('.cards', el), pos = $('.car-nav span', el);
  const items = $$('.card', tr);
  const getNearest = () => items.reduce((b, c, k) => Math.abs(c.offsetLeft - tr.offsetLeft - tr.scrollLeft) < Math.abs(items[b].offsetLeft - tr.offsetLeft - tr.scrollLeft) ? k : b, 0);
  const scrollToItem = n => { n = Math.max(0, Math.min(items.length - 1, n)); tr.scrollTo({left: items[n].offsetLeft - tr.offsetLeft, behavior: isReducedMotion ? 'auto' : 'smooth'}); };
  const updatePosition = () => { pos.textContent = `${getNearest() + 1} of ${items.length}`; };
  $('[data-act=prev]', el).addEventListener('click', () => scrollToItem(getNearest() - 1));
  $('[data-act=next]', el).addEventListener('click', () => scrollToItem(getNearest() + 1));
  tr.addEventListener('scroll', () => requestAnimationFrame(updatePosition), {passive: true});
  tr.tabIndex = 0;
  tr.addEventListener('keydown', e => { if (e.key === 'ArrowRight') { e.preventDefault(); scrollToItem(getNearest() + 1); } if (e.key === 'ArrowLeft') { e.preventDefault(); scrollToItem(getNearest() - 1); } });
  updatePosition();
}
function renderPhases(el, P) {
  const getMarkClass = k => k === true ? ' class="kept"' : k === false ? ' class="dropped"' : '';
  el.innerHTML = P.map(p => `<details class="fold" id="phase-${esc(p.n)}"><summary><h2><span class="pn">${esc(p.n)}</span>${esc(p.title)}</h2></summary><div class="fold-body phase">
    <div><h3>The question</h3><p>${esc(p.question)}</p><h3>Why it comes here</h3><p>${esc(p.why)}</p></div>
    <div><h3>What varied</h3>${p.dims.map(d => `<div class="dim"><b>${esc(d.name)}</b><ul class="lv">${d.levels.map(l => `<li${getMarkClass(l.k)}>${esc(l.l)}</li>`).join('')}</ul></div>`).join('')}
      <div class="outcome"><p>${esc(p.result)}</p></div><p class="src">${esc(p.source)}</p></div>
  </div></details>`).join('');
}
const REPO = 'https://github.com/EpichilFire3/jsonrag/';
const REPO_PATH = /\b(?:(?:docs|experiments|src|scripts|tests)\/[\w.\/-]*[\w\/]|README\.md)/g;
const linkPaths = scope => {
  const w = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, {acceptNode: n => n.parentElement.closest('a, pre, code, button, script') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
  const hits = [];
  for (let n; (n = w.nextNode());) if (n.textContent.search(REPO_PATH) >= 0) hits.push(n);
  for (const n of hits) {
    const frag = document.createDocumentFragment();
    let last = 0;
    n.textContent.replace(REPO_PATH, (m, i) => {
      frag.append(n.textContent.slice(last, i));
      const a = Object.assign(document.createElement('a'), {href: REPO + (m.endsWith('/') ? 'tree' : 'blob') + '/main/' + m, target: '_blank', rel: 'noopener', textContent: m});
      frag.append(a); last = i + m.length; return m;
    });
    frag.append(n.textContent.slice(last));
    n.replaceWith(frag);
  }
};
const fill = F => { for (const el of $$('[data-f]')) { const v = el.dataset.f.split('.').reduce((o, k) => o?.[k], F); if (v !== undefined) el.textContent = v; } };

const loadJson = url => fetch(url).then(r => { if (!r.ok) throw new Error(url + ' ' + r.status); return r.json(); });
const render = ([F, X, W]) => {
  fill(F);
  renderWall($('#wall'), W, $('#wall-cap'));
  renderDumbbells($('#final-db'), F.final.rows);
  renderDumbbells($('#units-db'), F.units.pairs);
  renderEffects($('#units-eff'), F.units.effects);
  renderDumbbells($('#agent-db'), F.agent.rows);
  $('#myths .cards').innerHTML = F.myths.map(c => `<article class="card"><h3>${esc(c.practice)}</h3><p class="was">Expected: ${esc(c.expected)}</p><p>Found: ${esc(c.observed)}</p><p class="fig"><mark>${esc(c.big)}</mark><small>${esc(c.bigl)} (${esc(c.f)})</small></p></article>`).join('');
  $('#limits .cards').innerHTML = F.limits.map(l => `<article class="card"><h3>${esc(l.title)}</h3><p>${esc(l.body)}</p><p class="src">${esc(l.f)}, ${esc(l.source)}</p></article>`).join('');
  for (const el of $$('.carousel')) setUpCarousel(el);
  renderPhases($('#phases'), F.phases);
  for (const k of ['do', 'meh', 'dont']) $('#g-' + k).innerHTML = F.guide[k].map(g => `<li>${esc(g.t)}<small>${esc(g.f)}</small></li>`).join('');
  for (const el of $$('.duel')) if (X[el.dataset.set]) duels.push(setUpDuel(el, X[el.dataset.set]));
  linkPaths($('main'));
  show();
};
const showLoadError = err => $('main').insertAdjacentHTML('afterbegin', `<p class="wrap quiet" style="padding-top:16px">The figures did not load (${esc(err.message)}). Open the page through a web server rather than as a file.</p>`);
Promise.all(['figures.json', 'examples.json', 'wall.json'].map(loadJson)).then(render, showLoadError);
show();
}
