const q = (s, r = document) => r.querySelector(s), all = (s, r = document) => [...r.querySelectorAll(s)];
const node = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const changes = form => all('[name=change]:checked', form).map(c => c.value);
const names = t => [...new Set([...t.matchAll(/\{(\w+)\}/g)].map(m => m[1]))];

async function launch(body, form) {
  const error = q('.error'), button = q('.go', form);
  error.hidden = true; button.disabled = true;
  try {
    const r = await fetch('/api/runs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const data = await r.json();
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the form and try again');
    location.href = '/app/runs/' + data.id;
  } catch (e) { error.textContent = e.message; error.hidden = false; button.disabled = false; }
}
function fields(box, list, values) {
  const old = Object.fromEntries(all('input', box).map(i => [i.name, i.value]));
  box.replaceChildren(...list.map(n => {
    const wrap = node('div'), label = node('label', '', n[0].toUpperCase() + n.slice(1)), input = node('input');
    label.htmlFor = input.id = 'f-' + box.parentElement.id + '-' + n; input.name = n; input.required = true; input.value = values ? values[n] ?? '' : old[n] ?? '';
    wrap.append(label, input); return wrap;
  }));
}
const read = box => Object.fromEntries(all('.inputs input', box).map(i => [i.name, i.value]));

function home() {
  const form = q('#builtin'), own = q('#own'), pick = q('#task');
  const show = () => {
    const t = TASKS.find(t => t.id === pick.value);
    fields(q('.inputs', form), names(t.template), t.script ? t.other : t.inputs);
    q('.go', form).textContent = t.script ? 'Replay it' : 'Learn it';
    q('.hint', form).textContent = t.script ? 'A script is saved, so this will not need the LLM unless a step breaks.' : 'First run: the agent works it out and saves a script.';
  };
  pick.onchange = show; show();
  form.onsubmit = e => { e.preventDefault(); launch({ task_id: pick.value, inputs: read(form), changes: changes(form) }, form); };
  if (!own) return; // public mode has built-in tasks only
  q('#text').oninput = () => fields(q('.inputs', own), names(q('#text').value));
  own.onsubmit = e => { e.preventDefault(); launch({ template: q('#text').value, url: q('#url').value, inputs: read(own) }, own); };
  const tabs = all('[role=tab]');
  tabs.forEach((tab, i) => {
    tab.tabIndex = i ? -1 : 0;
    tab.onclick = () => tabs.forEach(t => { const on = t === tab; t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1; q('#' + t.getAttribute('aria-controls')).hidden = !on; q('.error').hidden = true; });
    tab.onkeydown = e => { if (['ArrowLeft', 'ArrowRight'].includes(e.key)) { const t = tabs[1 - i]; t.click(); t.focus(); } };
  });
}

const FIX = { replace: 'Repaired', extra_step: 'New step added', accept: 'New outcome accepted' };
function runPage() {
  const list = q('#steps'), img = q('#shot');
  let shown = 0, run = RUN, follow = true, frame = 0;
  const look = (n, li) => {
    if (n) { img.src = `/files/${RUN.id}/${n}.jpg`; img.hidden = false; q('#noshot').hidden = true; }
    all('li', list).forEach(x => x.classList.toggle('on', x === li && !x.matches('.repaired,.broke,.failed')));
  };
  const add = s => {
    const li = node('li', s.kind), b = node('button');
    b.append(node('b', '', (s.kind === 'repaired' ? FIX[s.fix] + ': ' : s.kind === 'broke' ? 'Broke: ' : '') + s.intent));
    const note = (s.now ? `Now “${s.now}”. ` : '') + (s.note || '') || (s.kind === 'learned' ? 'Chosen by the ' + (run.provider === 'stub' ? 'stub' : 'LLM') : s.found_by ? 'Found by ' + s.found_by : '');
    if (note) b.append(node('small', '', note));
    b.onclick = () => { follow = false; look(s.shot, li); };
    li.append(b); list.append(li); if (follow) look(s.shot, li);
  };
  const finish = () => {
    if (follow && run.shots) look(run.shots, null);
    const failed = run.status === 'failed', stub = run.provider === 'stub' && run.llm_calls;
    q('#sub').textContent = failed ? run.error : run.kind === 'learn' ? 'Learned and saved as a script' : run.repairs ? 'Replayed, and the script was patched' : 'Replayed from the saved script';
    if (run.output || run.downloads.length) {
      const a = q('#answer'); a.hidden = false; a.textContent = run.output ? 'Answer: ' + run.output : 'Downloaded ';
      run.downloads.forEach(f => { const l = node('a', '', f); l.href = `/files/${RUN.id}/files/${encodeURIComponent(f)}`; l.download = f; a.append(' ', l); });
    }
    const good = !failed && run.verdict !== 'wrong';
    const stat = (k, v, c) => { const d = node('div'); d.append(node('dt', '', k), node('dd', c, v)); return d; };
    const stats = [stat(run.verdict && !failed ? 'Checked against the site' : 'Result', failed ? 'Stopped' : run.verdict === 'wrong' ? 'Wrong result' : run.verdict ? 'Correct' : 'Finished', good ? 'ok' : 'bad'),
      stat('Time', (run.seconds ?? 0).toFixed(2) + ' s'), stat(stub ? 'Stub calls' : 'LLM calls', run.llm_calls), stat('Repairs', run.repairs),
      stat('Cost', stub ? 'Not measured' : '$' + run.cost.toFixed(run.cost ? 4 : 0))];
    q('#stats').replaceChildren(...stats); q('#stats').hidden = false;
    if (run.script_id) { const a = node('a', '', ' View the script'); a.href = '/app/scripts/' + run.script_id; q('#sub').append('. ', a); }
    if (!run.script_id && TASK_ID) q('#again .go').textContent = 'Try again';
  };
  // Replays finish faster than anyone can follow, so steps are revealed at a readable pace.
  const tick = async () => {
    if (run.status === 'running' && frame++ % 2 === 0) { try { run = await (await fetch('/api/runs/' + RUN.id)).json(); } catch { /* try again on the next tick */ } }
    const steps = run.steps || [];
    if (shown < steps.length) { add(steps[shown++]); q('#sub').textContent = run.kind === 'learn' ? 'Learning' : 'Replaying'; return setTimeout(tick, 420); }
    if (run.status !== 'running') return finish();
    setTimeout(tick, 200);
  };
  fetch('/api/runs/' + RUN.id).then(r => r.json()).then(r => {
    run = r;
    if (r.status !== 'running' && Date.now() / 1000 - r.started > 15) { r.steps.forEach(add); finish(); } else tick();
  });
  const form = q('#again'), again = mode => launch({ task_id: TASK_ID, template: RUN.template, url: RUN.start_url, inputs: RUN.inputs, changes: changes(form), mode }, form);
  form.onsubmit = e => { e.preventDefault(); again(q('#repair').checked ? 'auto' : 'replay'); };
  q('#relearn').onclick = () => again('learn');
}

function scriptPage() {
  const form = q('#replay');
  form.onsubmit = e => {
    e.preventDefault();
    const inputs = Object.fromEntries(all('input:not([type=checkbox])', form).map(i => [i.name, i.value]));
    launch({ task_id: TASK_ID, template: SCRIPT.template, url: SCRIPT.url, inputs, changes: changes(form), mode: q('#repair').checked ? 'auto' : 'replay' }, form);
  };
  q('#delete').onclick = async () => { if (confirm('Delete this script and its versions?')) { await fetch('/api/scripts/' + SCRIPT.id, { method: 'DELETE' }); location.href = '/app'; } };
}
