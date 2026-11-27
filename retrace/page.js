// Injected into the page. One implementation of "what is this element called" is
// shared by the snapshot, the recorder and the replay resolver, so they always agree.
(() => {
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const low = s => norm(s).toLowerCase();
  const INTERACTIVE = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=checkbox],[role=tab],[role=menuitem],[contenteditable=true]';
  const FIELDS = ['textbox', 'combobox', 'checkbox', 'radio'];
  const visible = el => {
    if (!el.checkVisibility({ checkVisibilityCSS: true })) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const modal = () => document.querySelector('dialog:modal') ||
    [...document.querySelectorAll('[aria-modal=true]')].find(visible) || null;

  const role = el => {
    const given = el.getAttribute('role');
    if (given && el.matches(INTERACTIVE)) return given;
    const tag = el.tagName;
    if (tag === 'A') return el.hasAttribute('href') ? 'link' : 'text';
    if (tag === 'BUTTON' || tag === 'SUMMARY') return 'button';
    if (tag === 'SELECT') return 'combobox';
    if (tag === 'TEXTAREA' || el.isContentEditable) return 'textbox';
    if (tag === 'INPUT') {
      if (['button', 'submit', 'reset', 'image'].includes(el.type)) return 'button';
      return ['checkbox', 'radio'].includes(el.type) ? el.type : 'textbox';
    }
    return 'text';
  };
  const name = el => {
    const by = el.getAttribute('aria-labelledby');
    const ref = by && by.split(/\s+/).map(i => document.getElementById(i)?.innerText).join(' ');
    let n = el.getAttribute('aria-label') || ref;
    if (!n && el.labels && el.labels.length) n = [...el.labels].map(l => l.innerText).join(' ');
    if (!n && ['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName))
      n = role(el) === 'button' ? el.value : el.placeholder || el.title || el.name;
    if (!n) n = el.innerText || el.title || el.querySelector('img[alt]')?.alt;
    return norm(n).slice(0, 120);
  };
  // For plain text we want the label beside the value ("Price"), not the value itself.
  const textLabel = el => {
    const dd = el.closest('dd');
    if (dd) {
      let p = dd.previousElementSibling;
      while (p && p.tagName !== 'DT') p = p.previousElementSibling;
      return p ? norm(p.innerText) : '';
    }
    const td = el.closest('td');
    if (td) return norm(td.closest('table')?.tHead?.rows[0]?.cells[td.cellIndex]?.innerText);
    if (/^H[1-6]$/.test(el.tagName)) return 'heading ' + el.tagName;
    return '';
  };
  const context = el => {
    const item = el.closest('tr,li,article,[role=row],[role=listitem]');
    if (item) return { kind: 'item', text: norm(item.innerText).slice(0, 300), head: norm((item.innerText || '').split(/[\n\t]/).find(t => t.trim())).slice(0, 60) };
    let box = el.parentElement;
    while (box && box !== document.body) {
      if (box.matches('section,fieldset,dialog,[role=dialog]')) {
        const h = box.querySelector('h1,h2,h3,h4,legend');
        if (h) return { kind: 'section', text: norm(h.innerText).slice(0, 80), head: norm(h.innerText).slice(0, 80) };
      }
      box = box.parentElement;
    }
    return null;
  };
  const css = el => {
    const parts = [];
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      const same = [...e.parentElement.children].filter(c => c.tagName === e.tagName);
      parts.unshift(e.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(e) + 1})` : ''));
    }
    return 'body > ' + parts.join(' > ');
  };
  const ownText = el => norm([...el.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join(' '));
  const pool = () => {
    const root = modal() || document.body, out = [];
    for (const el of root.querySelectorAll('*')) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION', 'LABEL'].includes(el.tagName)) continue;
      if (el.matches(INTERACTIVE)) { if (visible(el)) out.push(el); }
      else if (ownText(el) && !el.parentElement.closest(INTERACTIVE + ',label') && visible(el)) out.push(el);
    }
    return out;
  };

  const describe = el => {
    const r = role(el);
    return {
      role: r, name: r === 'text' ? textLabel(el) : name(el), tag: el.tagName.toLowerCase(),
      test_id: el.dataset.testid || '', id: el.id || '', field: el.getAttribute('name') || '',
      css: css(el), context: context(el),
    };
  };
  const snapshot = limit => {
    const refs = window.__retrace = { refs: [] };
    const all = pool();
    const items = all.slice(0, limit).map((el, i) => {
      refs.refs.push(el);
      const d = describe(el);
      const out = { ref: 'e' + i, role: d.role, name: d.name, context: d.context };
      if (d.role === 'text') out.text = norm(el.innerText).slice(0, 300);
      if (d.role === 'textbox') out.value = el.type === 'password' ? (el.value ? '(filled)' : '') : (el.value ?? '').slice(0, 120);
      if (d.role === 'combobox' && el.options) { out.value = norm(el.selectedOptions[0]?.text); out.options = [...el.options].slice(0, 40).map(o => norm(o.text)); }
      if (d.role === 'checkbox' || d.role === 'radio') out.checked = !!el.checked;
      if (el.disabled) out.disabled = true;
      return out;
    });
    return { items, dropped: all.length - items.length };
  };
  const state = () => {
    const box = [...document.querySelectorAll('[role=alert],[role=status]')].find(e => visible(e) && norm(e.innerText));
    return {
      url: location.href, title: document.title, heading: norm([...document.querySelectorAll('h1')].find(visible)?.innerText),
      status: box ? { kind: box.getAttribute('role'), text: norm(box.innerText).slice(0, 200) } : null, dialog: !!modal(),
    };
  };

  // Returns an element only when exactly one candidate fits. Guessing between two
  // "Add to cart" buttons is how replays finish with the wrong result.
  const resolve = d => {
    const same = pool().filter(el => role(el) === d.role);
    const nameOf = d.role === 'text' ? textLabel : name;
    const named = el => low(nameOf(el)) === low(d.name);
    const item = d.context && d.context.kind === 'item';
    const fits = el => !item || low(context(el)?.text).includes(low(d.context.key));
    const inContext = el => d.context ? (item ? fits(el) : low(context(el)?.text) === low(d.context.key)) : true;
    const field = FIELDS.includes(d.role);
    const steps = [
      ['name in context', el => d.name && named(el) && inContext(el)],
      ['name', el => d.name && named(el) && fits(el)],
      ['test id', el => d.test_id && el.dataset.testid === d.test_id && fits(el)],
      // A relabelled field is still the same field. A relabelled button may not be.
      ['id', el => d.id && el.id === d.id && fits(el) && (field || named(el))],
      ['field name', el => field && d.field && el.getAttribute('name') === d.field && fits(el)],
      ['position', el => css(el) === d.css && named(el) && fits(el)],
    ];
    for (const [strategy, test] of steps) {
      const hits = same.filter(test);
      if (hits.length === 1) return { el: hits[0], strategy };
    }
    return { el: null, strategy: null };
  };
  const mark = el => {
    const r = el.getBoundingClientRect(), box = document.createElement('div');
    box.id = '__retrace_mark';
    box.style.cssText = `position:fixed;left:${r.x - 5}px;top:${r.y - 5}px;width:${r.width + 10}px;height:${r.height + 10}px;border:4px solid #ff4b33;border-radius:8px;z-index:2147483647;pointer-events:none;box-shadow:0 0 0 4px #ffffffcc`;
    (modal() || document.body).appendChild(box);
  };
  const unmark = () => document.getElementById('__retrace_mark')?.remove();
  window.__rt = { snapshot, describe, state, resolve, mark, unmark, modal };
})();
