{
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const store = {get(k){try{return localStorage.getItem(k)}catch(e){return null}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
const wait = ms => new Promise(r => setTimeout(r, ms));

/* theme: the viewer's data-theme stands until the reader picks one here */
const root = document.documentElement;
const sysDark = matchMedia('(prefers-color-scheme: dark)');
const mode = () => root.dataset.theme || (sysDark.matches ? 'dark' : 'light');
const syncMode = () => { root.dataset.mode = mode(); };
const saved = store.get('jr-theme');
if (saved) root.dataset.theme = saved;
syncMode();
sysDark.addEventListener('change', syncMode);
new MutationObserver(syncMode).observe(root, {attributes: true, attributeFilter: ['data-theme']});
$('.theme').addEventListener('click', () => { const n = mode() === 'dark' ? 'light' : 'dark'; root.dataset.theme = n; store.set('jr-theme', n); });

/* tabs on the hash; old #retriever and #guide links land in Solution */
const views = ['findings', 'solution', 'method'];
const duels = [];
const show = () => {
  let h = location.hash.slice(1);
  if (h === 'retriever') h = 'solution';
  let v = views.includes(h) ? h : null;
  const el = !v && h && document.getElementById(h);
  if (!v) v = el?.closest('.view')?.id.slice(2) || 'findings';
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

/* open all / close all, per view */
const syncAll = () => { for (const b of $$('.fold-ctl .all')) { const f = $$('details.fold', b.closest('.folds')); b.textContent = f.length && f.every(d => d.open) ? 'Close all' : 'Open all'; } };
document.addEventListener('click', e => {
  const b = e.target.closest('.fold-ctl .all'); if (!b) return;
  const f = $$('details.fold', b.closest('.folds')); const open = !f.every(d => d.open);
  for (const d of f) d.open = open;
  syncAll();
});
document.addEventListener('toggle', e => { if (e.target.matches?.('details.fold')) syncAll(); }, true);

document.addEventListener('click', e => {
  const b = e.target.closest('.copy'); if (!b) return;
  navigator.clipboard?.writeText(b.nextElementSibling.textContent).then(() => { b.textContent = 'Copied'; setTimeout(() => b.textContent = 'Copy', 1400); }, () => { b.textContent = 'Select to copy'; });
});

/* ---------- the marked-up spec ---------- */
function Wall(el, lines, cap) {
  const SLICE = 8;
  el.innerHTML = lines.map(l => `<div class="ln">${esc(l.t)}</div>`).join('');
  const rows = $$('.ln', el);
  const opName = ['GET /v1/refunds', 'POST /v1/refunds', 'POST /v1/refunds/{refund}/cancel'];
  const draw = m => {
    el.dataset.m = m;
    rows.forEach((r, i) => {
      const g = m === 'size' ? Math.floor(i / SLICE) : lines[i].op;
      const first = m === 'size' ? i % SLICE === 0 : (i === 0 || lines[i - 1].op !== g);
      r.className = 'ln ' + (g % 2 ? 'b' : 'a') + (first && i ? ' first' : '');
      r.querySelector('.tag')?.remove();
      if (first) r.insertAdjacentHTML('beforeend', `<span class="tag">${esc(m === 'size' ? 'slice ' + (g + 1) : opName[g])}</span>`);
    });
    cap.textContent = m === 'size'
      ? 'Cut by size, every few lines: slice 2 ends halfway through "create a refund", so its inputs land in slice 3 and neither slice tells the whole story.'
      : 'Cut by operation: each piece is one complete thing the API does, with its inputs and its result.';
  };
  const tg = $('.hero .toggle');
  tg.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; for (const x of $$('button', tg)) x.setAttribute('aria-pressed', x === b); draw(b.dataset.m); });
  draw('size');
}

/* ---------- token streams ----------
   Each arm is a list of recorded steps {t, d, kind, text, wait?}. Text streams character by
   character across its recorded duration; a wait (a tool or a search running) shows a quiet
   ellipsis, then its result. One clock drives every arm, slowed by one factor, so the two sides
   keep their true proportions. */
const fmt = s => s < 60 ? s.toFixed(1) + ' s' : Math.floor(s / 60) + ' m ' + String(Math.round(s % 60)).padStart(2, '0') + ' s';
function segs(arm) {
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
function Duel(el, sets) {
  const box = $('.streams', el), note = $('.note', el), q = $('.q b', el), pick = $('.pick', el);
  const target = +el.dataset.target || 22;
  let set, arms, speed, t0, raf, state = 'idle', runs = 0, seen = false, token = 0;
  if (pick) {
    pick.innerHTML = sets.map((s, i) => `<button type="button" aria-pressed="${i === 0}" data-i="${i}">${esc(s.short)}</button>`).join('');
    pick.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; for (const x of $$('button', pick)) x.setAttribute('aria-pressed', x === b); load(+b.dataset.i); runs = 0; cycle(); });
  }
  function load(i) {
    cancelAnimationFrame(raf); token++; state = 'idle';
    set = sets[i];
    arms = set.arms.map(a => { const s = segs(a); return {...a, s, end: Math.max(...s.map(x => x.t1))}; });
    const longest = Math.max(...arms.map(a => a.end));
    speed = set.speed || Math.min(1, longest / target);
    q.textContent = set.query;
    box.innerHTML = arms.map(a => `<div class="term"><header><b>${esc(a.label)}</b><span class="clk">${esc(a.clock || '0.0 s')}</span></header><div class="sub">${esc(a.sub || '')}</div><pre aria-hidden="true"></pre><div class="verdict ${a.ok ? 'ok' : 'bad'}">${esc(a.verdict)}</div></div>`).join('');
    $$('.term', box).forEach((t, j) => Object.assign(arms[j], {pre: $('pre', t), clk: $('.clk', t), ver: $('.verdict', t)}));
    const pace = arms.some(a => a.clock) ? '' : speed < .95 ? ` Slowed to ${speed.toFixed(2)}× so it can be read; the clocks show recorded time and both sides keep their true proportions.` : ' Shown in real time.';
    note.textContent = (set.note || '') + pace + ' Hover or tap to replay.';
    reset();
  }
  function reset() {
    for (const a of arms) { a.pre.textContent = ''; a.k = 0; a.spans = []; a.done = false; a.ver.classList.remove('on'); a.cur = document.createElement('span'); a.cur.className = 'cur'; a.pre.append(a.cur); a.y = 0; if (!a.clock) a.clk.textContent = fmt(0); }
  }
  function frame(now) {
    const c = (now - t0) / 1000 * speed;
    for (const a of arms) {
      if (a.done) continue;
      let waiting = false;
      for (let i = a.k; i < a.s.length; i++) {
        const g = a.s[i];
        if (g.t0 > c) break;
        if (g.w) { if (c < g.t1) waiting = true; else if (i === a.k) a.k++; continue; }
        if (!a.spans[i]) { const sp = document.createElement('span'); sp.className = 'k-' + g.kind; a.cur.before(sp); a.spans[i] = sp; }
        const f = Math.min(1, (c - g.t0) / (g.t1 - g.t0));
        const n = Math.round(g.text.length * f);
        if (a.spans[i].textContent.length !== n) a.spans[i].textContent = g.text.slice(0, n);
        if (f >= 1 && i === a.k) a.k++;
      }
      a.cur.className = waiting ? 'cur wait' : 'cur';
      if (!a.clock) a.clk.textContent = fmt(Math.min(c, a.end));
      const goal = a.pre.scrollHeight - a.pre.clientHeight;
      a.y += (goal - a.y) * .12; a.pre.scrollTop = a.y;
      if (c >= a.end) { a.done = true; a.cur.remove(); a.ver.classList.add('on'); a.pre.scrollTop = goal; }
    }
    if (arms.every(a => a.done)) { state = 'done'; return; }
    raf = requestAnimationFrame(frame);
  }
  function finish() { for (const a of arms) { a.pre.innerHTML = a.s.filter(g => !g.w).map(g => `<span class="k-${g.kind}">${esc(g.text)}</span>`).join(''); a.ver.classList.add('on'); a.done = true; } state = 'done'; }
  async function run() {
    const my = token;
    if (reduce) return finish();
    if (state !== 'idle') { for (const a of arms) a.pre.classList.add('fade'); await wait(450); if (my !== token) return; reset(); for (const a of arms) a.pre.classList.remove('fade'); }
    state = 'playing'; t0 = performance.now();
    raf = requestAnimationFrame(frame);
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
  const start = () => { if (!seen && !el.closest('.view').hidden) { seen = true; cycle(); } };
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) start(); }, {threshold: .3});
  io.observe(el);
  return {check() { const r = el.getBoundingClientRect(); if (r.top < innerHeight && r.bottom > 0) start(); }};
}

/* ---------- charts and lists ---------- */
function dumbbells(el, rows) {
  el.innerHTML = rows.map(r => {
    const lo = Math.min(r.a, r.b), hi = Math.max(r.a, r.b);
    return `<div class="row"><span>${esc(r.l)}</span><div class="track"><span class="seg" style="left:${lo}%;width:${hi - lo}%"></span><span class="pt a" style="left:${r.a}%"></span><span class="pt b" style="left:${r.b}%"></span><span class="lab" style="right:calc(${100 - lo}% + 12px)">${esc(lo)}</span><span class="lab hi" style="left:calc(${hi}% + 12px)">${esc(hi)}</span></div></div>`;
  }).join('');
}
function effects(el, rows) {
  const m = Math.max(...rows.map(r => Math.abs(r.v))) * 1.08;
  el.innerHTML = rows.map(r => {
    const w = Math.abs(r.v) / m * 50;
    return `<div class="row ${r.hi ? 'hi' : ''}"><span class="l"><span>${esc(r.l)}</span></span><span class="t"><i style="left:${r.v < 0 ? 50 - w : 50}%;width:${w}%"></i></span><span class="v">${r.v > 0 ? '+' : ''}${esc(r.v.toFixed(1))}</span></div>`;
  }).join('');
}
function myths(el, cards) {
  const tr = $('.myths', el), pos = $('.car-nav span', el);
  tr.innerHTML = cards.map(c => `<article class="myth"><h3>${esc(c.practice)}</h3><p><s>${esc(c.expected)}</s></p><p>${esc(c.observed)}</p><p class="fig"><mark>${esc(c.big)}</mark><small>${esc(c.bigl)} (${esc(c.f)})</small></p></article>`).join('');
  const items = $$('.myth', tr);
  const at = () => items.reduce((b, c, k) => Math.abs(c.offsetLeft - tr.offsetLeft - tr.scrollLeft) < Math.abs(items[b].offsetLeft - tr.offsetLeft - tr.scrollLeft) ? k : b, 0);
  const go = n => { n = Math.max(0, Math.min(items.length - 1, n)); tr.scrollTo({left: items[n].offsetLeft - tr.offsetLeft, behavior: reduce ? 'auto' : 'smooth'}); };
  const upd = () => { pos.textContent = `${at() + 1} of ${items.length}`; };
  $('[data-act=prev]', el).addEventListener('click', () => go(at() - 1));
  $('[data-act=next]', el).addEventListener('click', () => go(at() + 1));
  tr.addEventListener('scroll', () => requestAnimationFrame(upd), {passive: true});
  tr.tabIndex = 0;
  tr.addEventListener('keydown', e => { if (e.key === 'ArrowRight') { e.preventDefault(); go(at() + 1); } if (e.key === 'ArrowLeft') { e.preventDefault(); go(at() - 1); } });
  upd();
}
function phases(el, P, after, src) {
  const cls = k => k === true ? ' class="kept"' : k === false ? ' class="dropped"' : '';
  el.innerHTML = P.map(p => `<details class="fold" id="phase-${esc(p.n)}"><summary><h2><span class="pn">${esc(p.n)}</span>${esc(p.title)}</h2></summary><div class="fold-body phase">
    <div><h3>The question</h3><p>${esc(p.question)}</p><h3>Why it comes here</h3><p>${esc(p.why)}</p></div>
    <div><h3>What varied</h3>${p.dims.map(d => `<div class="dim"><b>${esc(d.name)}</b><ul class="lv">${d.levels.map(l => `<li${cls(l.k)}>${esc(l.l)}</li>`).join('')}</ul></div>`).join('')}
      <div class="outcome"><p>${esc(p.result)}</p></div><p class="src">${esc(p.source)}</p></div>
  </div></details>`).join('') + `<details class="fold" id="phase-after"><summary><h2>Planned for last, never run</h2></summary><div class="fold-body"><p>${esc(after)}</p><p class="src">${esc(src)}</p></div></details>`;
}
const fill = F => { for (const el of $$('[data-f]')) { const v = el.dataset.f.split('.').reduce((o, k) => o?.[k], F); if (v !== undefined) el.textContent = v; } };

Promise.all(['figures.json', 'examples.json'].map(u => fetch(u).then(r => { if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); }))).then(([F, X]) => {
  fill(F);
  Wall($('#wall'), X.wall, $('#wall-cap'));
  dumbbells($('#units-db'), F.units.pairs);
  effects($('#units-eff'), F.units.effects);
  dumbbells($('#agent-db'), F.agent.rows);
  myths($('#myths'), F.myths);
  $('#limits').innerHTML = F.limits.map(l => `<details><summary>${esc(l.title)}</summary><div class="body"><p>${esc(l.body)}</p><p class="src">${esc(l.f)}, ${esc(l.source)}</p></div></details>`).join('');
  phases($('#phases'), F.phases, F.phases_after, F.phases_source);
  for (const k of ['do', 'meh', 'dont']) $('#g-' + k).innerHTML = F.guide[k].map(g => `<li>${esc(g.t)}<small>${esc(g.f)}</small></li>`).join('');
  $('#wl').innerHTML = F.workloads.map(w => `<tr><td data-l="Workload">${esc(w.id)}</td><td data-l="What it is">${esc(w.plain)}</td><td class="r" data-l="Operations">${esc(w.ops)}</td><td class="r" data-l="Questions">${esc(w.q)}</td></tr>`).join('');
  for (const el of $$('.duel')) if (X[el.dataset.set]) duels.push(Duel(el, X[el.dataset.set]));
  show();
}).catch(err => { $('main').insertAdjacentHTML('afterbegin', `<p class="wrap quiet" style="padding-top:16px">The figures did not load (${esc(err.message)}). Open the page through a web server rather than as a file.</p>`); show(); });
show();
}
