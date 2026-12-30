// Installed before any page script. It only listens; it never changes the page.
(() => {
  if (window.__tp) return;
  const ids = new WeakMap(), byId = new Map(); let next = 1;
  const id = e => { if (!ids.has(e)) { byId.set(next, e); ids.set(e, next++); } return ids.get(e); };
  const clean = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  const name = e => {
    const by = e.getAttribute('aria-labelledby');
    const ref = by && clean(by.split(/\s+/).map(i => document.getElementById(i)?.textContent || '').join(' '));
    const label = e.labels && e.labels.length ? clean(e.labels[0].innerText) : '';
    const img = e.querySelector && e.querySelector('img');
    return ref || clean(e.getAttribute('aria-label')) || label ||
      clean(/^(INPUT)$/.test(e.tagName) && /^(submit|button|reset)$/.test(e.type) ? e.value : '') ||
      (/^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName) ? '' : clean(e.innerText)) || clean(e.title) ||
      clean(img && (img.alt || (img.getAttribute('src') || '').split('/').pop())) || clean(e.name);
  };
  const describe = e => ({ id: id(e), tag: e.tagName.toLowerCase(), name: name(e), type: e.type || '',
    group: e.type === 'radio' ? e.name : '' });
  const deepest = () => {
    let e = document.activeElement;
    while (e) {
      if (e.shadowRoot && e.shadowRoot.activeElement) { e = e.shadowRoot.activeElement; continue; }
      let inner = null;
      try { inner = e.tagName === 'IFRAME' && e.contentDocument && e.contentDocument.activeElement; } catch (_) {}
      if (inner && inner !== e.contentDocument.body) { e = inner; continue; }
      break;
    }
    return e && e !== document.body && e !== document.documentElement ? e : null;
  };
  let got = [], left = false;
  // 'focusin' comes too late: a page that blurs in onfocus cancels it.
  addEventListener('focus', e => { if (e.target.tagName) got.push(e.target); }, true);
  addEventListener('blur', e => { if (e.target === window) left = true; });
  const token = Math.random().toString(36).slice(2);
  window.__tp = {
    token,
    // What happened since the last look.
    look() {
      const now = deepest();
      const out = { token, now: now && describe(now), got: got.map(describe), left, url: location.href };
      got = []; left = false;
      return out;
    },
    find(sel) { const e = document.querySelector(sel); return e && describe(e); },
    // Takes a selector, or an id from describe().
    box(sel, pad) {
      const e = typeof sel === 'number' ? byId.get(sel) : document.querySelector(sel);
      if (!e || e.ownerDocument !== document) return null;
      let r = e.getBoundingClientRect();
      if (e.children.length && !r.height) r = e.children[0].getBoundingClientRect();
      const x = Math.max(0, r.left + scrollX - pad), y = Math.max(0, r.top + scrollY - pad);
      return [x, y, r.right + scrollX + pad - x, r.bottom + scrollY + pad - y];
    },
    point(sel) {
      const e = document.querySelector(sel); if (!e) return null;
      e.scrollIntoView({ block: 'center', behavior: 'instant' });
      const r = [...e.getClientRects()].find(r => r.width && r.height) || (e.children[0] || e).getBoundingClientRect();
      return r.width && r.height ? [r.left + r.width / 2, r.top + r.height / 2] : null;
    },
    focus(id) { byId.get(id).focus(); },
    options(sel) {
      const e = document.querySelector(sel);
      return { index: e.selectedIndex, labels: [...e.options].map(o => clean(o.label || o.text)), open: e.matches(':open') };
    },
    set(sel, index) {
      const e = document.querySelector(sel); e.selectedIndex = index;
      e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true }));
    },
  };
})();
