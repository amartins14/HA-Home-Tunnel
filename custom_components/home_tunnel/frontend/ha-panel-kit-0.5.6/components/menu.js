// Themed dropdown: a button that opens the kit's own menu, which becomes a
// bottom sheet on phones. Replaces native <select> everywhere (rule: no browser pop-ups).
//   dropdown({options: [{value, label, sub?}], value, onChange, label, placeholder, disabled, class})
// A value that isn't among the options shows the placeholder (e.g. '+ Add a country').
import { el, mdi } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { openOverlay, closeOverlay, placeNear } from './overlay.js';

const DOWN = 'M7,10L12,15L17,10H7Z';

// Open a menu of options at `anchor`. onPick(value) runs when one is chosen.
export function openMenu(anchor, options, value, onPick, label = '') {
  const move = (e, step) => {
    const items = [...menu.querySelectorAll('button')];
    const at = items.indexOf(anchor.getRootNode().activeElement);
    items[(at + step + items.length) % items.length]?.focus();
    e.preventDefault();
  };
  const menu = el('div', { class: 'hpk-menu sheet', role: 'listbox', 'aria-label': label,
    onkeydown: (e) => (e.key === 'ArrowDown' ? move(e, 1) : e.key === 'ArrowUp' ? move(e, -1) : null) },
  options.map((o) => el('button', { type: 'button', role: 'option', 'aria-selected': String(o.value === value),
    onclick: () => { closeOverlay(); onPick(o.value); } }, o.label, o.sub ? el('small', null, o.sub) : null)));
  placeNear(menu, anchor);
  openOverlay(anchor, menu);
  (menu.querySelector('[aria-selected=true]') || menu.querySelector('button'))?.focus({ preventScroll: true });
}

export function dropdown({ options = [], value, onChange, label = '', placeholder = 'Choose…', disabled = false, class: cls } = {}) {
  const norm = options.map((o) => (typeof o === 'string' ? { value: o, label: o } : o));
  let current = value;
  // Inside HA: HA's own ha-select (labels must be text there).
  if (hasHa('ha-select') && norm.every((o) => typeof o.label === 'string')) {
    const s = el('ha-select', { class: cls, 'aria-label': label || null });
    Object.assign(s, {
      options: norm.map((o) => ({ value: String(o.value), label: o.label, secondary: o.sub })),
      value: current == null ? undefined : String(current), disabled, required: true,
    });
    if (placeholder && !norm.some((o) => o.value === current)) s.label = placeholder; // ha-select has no placeholder
    s.addEventListener('selected', (e) => {
      e.stopPropagation();
      const o = norm.find((x) => String(x.value) === String(e.detail?.value));
      if (!o) return;
      current = o.value;
      s.value = String(o.value);
      onChange?.(o.value);
    });
    return s;
  }
  const text = el('span');
  const show = () => {
    const o = norm.find((x) => x.value === current);
    text.textContent = o ? o.label : placeholder;
    text.className = o ? '' : 'ph';
  };
  show();
  const btn = el('button', { type: 'button', class: ['hpk-dd', cls], 'aria-haspopup': 'listbox', 'aria-label': label || null, disabled,
    onclick: () => openMenu(btn, norm, current, (v) => { current = v; show(); onChange?.(v); }, label) },
  text, mdi(DOWN));
  return btn;
}
