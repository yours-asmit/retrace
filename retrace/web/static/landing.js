// The hero is a tape player. Learning punches the tape, replaying runs it under the head,
// a renamed button jams it, and one LLM call patches the jammed step.
const $ = id => document.getElementById(id), player = $('player'), segs = [...document.querySelectorAll('.seg')];
const spots = [$('d-title'), $('d-qty'), $('d-add'), $('d-go')], LABELS = segs.map(s => s.firstElementChild.textContent);
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
let renamed = false, patched = false, turn = 0;  // a new turn cancels whatever is playing

const say = t => { $('readout').textContent = t; };
const feed = i => { $('track').style.transform = `translateX(calc(var(--w) * ${-(i + .5)}))`; };
const busy = on => ['b-play', 'b-break'].forEach(b => { $(b).disabled = on; });
const wait = (ms, mine) => new Promise((ok, stop) => setTimeout(() => mine === turn ? ok() : stop('cancelled'), still ? 40 : ms));
function record(name, calls) {
  const li = document.createElement('li'), b = document.createElement('b');
  li.append(name, b); b.textContent = calls; li.className = calls ? '' : 'zero';
  $('log').append(li); if ($('log').children.length > 4) $('log').firstElementChild.remove();
  return n => { b.textContent = n; li.className = n ? '' : 'zero'; };
}
function reset() {
  $('d-qty').textContent = '1'; $('d-flash').classList.remove('on'); player.classList.remove('jam', 'llm', 'punch');
  segs.forEach(s => s.classList.remove('stuck')); spots.forEach(s => s.classList.remove('hit'));
}
function relabel(on) {
  renamed = on; $('d-add').textContent = on ? 'Put in basket' : 'Add to cart'; $('d-add').classList.toggle('new', on && !patched);
  $('b-break').textContent = on ? 'Change it back' : 'Rename the button';
}
function point(el) {
  const site = $('cursor').parentElement.getBoundingClientRect(), r = el.getBoundingClientRect();
  $('cursor').style.left = r.left - site.left + Math.min(r.width * .6, 90) + 'px';
  $('cursor').style.top = r.top - site.top + r.height * .55 + 'px';
}
async function act(i, pace, mine) {
  point(spots[i]); await wait(pace, mine);
  spots[i].classList.add('hit'); await wait(pace * .6, mine); spots[i].classList.remove('hit');
  if (i === 1) $('d-qty').textContent = '2';
  if (i === 3) $('d-flash').classList.add('on');
}
async function punch(i, mine) {
  player.classList.add('punch'); segs[i].classList.add('cut');
  if (!still) for (let n = 0; n < 6; n++) {
    const c = document.createElement('i'); c.className = 'chad';
    c.style.cssText = `margin-left:${(n - 3) * 34}px;--dx:${(n % 2 ? 1 : -1) * (14 + n * 5)}px;animation-delay:${n * 25}ms`;
    c.onanimationend = () => c.remove(); $('head').parentElement.append(c);
  }
  await wait(130, mine); player.classList.remove('punch');
}
async function learn(mine) {
  reset(); patched = false; relabel(false); player.classList.remove('fast'); $('log').replaceChildren();
  segs.forEach((s, i) => { s.classList.remove('cut', 'fixed'); s.firstElementChild.textContent = LABELS[i]; });
  const count = record('First run, learning', 0); feed(0);
  for (let i = 0; i < 4; i++) {
    feed(i); player.classList.add('llm'); count(i + 1); say(`Asking the LLM for step ${i + 1}`); await wait(560, mine);
    player.classList.remove('llm'); await act(i, 330, mine); await punch(i, mine); await wait(200, mine);
  }
  feed(4); say('Learned. The task is on tape now');
}
async function play(mine) {
  reset(); player.classList.add('fast'); feed(0);
  const count = record(renamed && !patched ? 'Replay, button renamed' : 'Replay', 0); let calls = 0;
  say('Playing the tape'); await wait(260, mine);
  for (let i = 0; i < 4; i++) {
    feed(i); await wait(180, mine);
    if (i === 2 && renamed && !patched) {
      segs[i].classList.add('stuck'); player.classList.add('jam'); say('Jammed. There is no “Add to cart” here'); await wait(1300, mine);
      player.classList.add('llm'); calls = 1; count(1); say('Asking the LLM about this one step'); await wait(1300, mine);
      player.classList.remove('llm', 'jam'); segs[i].classList.remove('stuck'); segs[i].classList.add('fixed');
      segs[i].firstElementChild.textContent = 'Click Put in basket'; patched = true; $('d-add').classList.remove('new'); await wait(520, mine);
    }
    await act(i, 150, mine);
  }
  feed(4); say(calls ? 'Done. The patch stays on the tape' : 'Done, without the LLM');
}
async function go(...acts) {
  const mine = ++turn; busy(true);
  try { for (const a of acts) { await a(mine); await wait(a === play || a === learn ? 1100 : 900, mine); } busy(false); } catch (e) { if (e !== 'cancelled') throw e; }
}
const rename = async () => { reset(); relabel(true); say('Then the site renames a button'); };
$('b-play').onclick = () => go(play);
$('b-learn').onclick = () => go(learn);
$('b-break').onclick = () => { reset(); relabel(!renamed); say(renamed && !patched ? 'The page changed. Replay it' : 'The tape knows both names now. Replay it'); };
const story = () => go(learn, play, rename, play, play);
if (still) { busy(true); go(learn); } else document.fonts.ready.then(() => setTimeout(story, 500));

// Before and after
const REST = { rename: 48, move: 18, add: 48 }, slide = (r, v) => { r.value = v; r.parentElement.style.setProperty('--x', v + '%'); };
document.querySelectorAll('.compare input').forEach(r => { r.oninput = () => { r.dataset.held = 1; slide(r, r.value); }; });
function sweep(panel) {
  const r = panel.querySelector('input'), to = REST[panel.id.slice(2)], t0 = performance.now();
  if (still) return slide(r, to);
  delete r.dataset.held;
  const step = t => { const k = Math.min((t - t0) / 1100, 1); if (r.dataset.held) return; slide(r, 96 - (96 - to) * (1 - (1 - k) ** 3)); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
new IntersectionObserver((seen, o) => { if (seen[0].isIntersecting) { o.disconnect(); sweep($('p-rename')); } }, { threshold: .4 }).observe($('p-rename'));
const tabs = [...document.querySelectorAll('.picks button')];
tabs.forEach((tab, i) => {
  tab.onclick = () => { tabs.forEach(t => { const on = t === tab; t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1; $(t.getAttribute('aria-controls')).hidden = !on; }); sweep($(tab.getAttribute('aria-controls'))); };
  tab.onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { const t = tabs[(i + d + 3) % 3]; t.click(); t.focus(); } };
});

const fills = [...document.querySelectorAll('.fills button')];
fills.forEach(b => { b.onclick = () => {
  const on = b.getAttribute('aria-pressed') !== 'true';
  fills.forEach(x => x.setAttribute('aria-pressed', x === b && on));
  document.querySelectorAll('.blank').forEach(s => { s.textContent = on ? b.dataset.name : '{product}'; s.classList.toggle('filled', on); });
}; });
