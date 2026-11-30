// Slider, number field, switch, checkbox and radio group. Inside HA's frontend each one is
// HA's own element (ha-slider, ha-input, ha-switch, ha-checkbox, ha-radio-group), so themes
// and customisations apply exactly. Call loadHa() once at start-up: HA loads some of these
// lazily. Where they aren't registered (ingress iframe, demo page) the kit draws a copy
// shaped like HA's and reading the same theme variables. Never native input type=range /
// number / checkbox / radio (rule: no browser or OS controls).
import { el, mdi } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';

export const controlsCss = /* css */ `
.hpk-slider{position:relative;flex:1;min-width:100px;height:44px;touch-action:none;cursor:pointer;outline:none}
.hpk-slider::before{content:'';position:absolute;left:0;right:0;top:50%;height:4px;margin-top:-2px;border-radius:2px;background:${v('ha-slider-track-color')}}
.hpk-slider .fill{position:absolute;left:0;top:50%;height:4px;margin-top:-2px;border-radius:2px;background:${v('ha-slider-indicator-color')}}
.hpk-slider .thumb{position:absolute;top:50%;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;background:${v('ha-slider-thumb-color')}}
.hpk-slider:focus-visible .thumb{outline:2px solid ${v('primary-color')};outline-offset:3px}
.hpk-slider[aria-disabled=true]{opacity:.5;cursor:default}
.hpk-range{display:flex;align-items:center;gap:${v('ha-space-3')}}
.hpk-range .val{min-width:3.5em;text-align:right;color:${v('secondary-text-color')};font-variant-numeric:tabular-nums}
.hpk-num{display:flex;align-items:center;gap:${v('ha-space-1')}}
.hpk-num input{flex:1;min-width:0;text-align:center;font:inherit;color:${v('primary-text-color')};background:${v('input-fill-color')};
  border:1px solid ${v('divider-color')};border-radius:${v('ha-border-radius-md')};min-height:44px;padding:0 ${v('ha-space-2')};box-sizing:border-box}
.hpk-num input:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:1px}
.hpk-num .unit{color:${v('secondary-text-color')}}
.hpk-switch{position:relative;flex:none;width:48px;height:24px;padding:0;border-radius:9999px;cursor:pointer;box-sizing:border-box;
  background:${v('ha-switch-background-color')};border:2px solid ${v('ha-switch-border-color')};-webkit-tap-highlight-color:transparent}
.hpk-switch::before{content:'';position:absolute;inset:-10px -2px}
.hpk-switch::after{content:'';position:absolute;top:50%;left:2px;width:14px;height:14px;margin-top:-7px;border-radius:50%;
  background:${v('ha-switch-thumb-background-color')};transition:left .15s,width .15s,height .15s,margin .15s}
.hpk-switch[aria-checked=true]{background:${v('ha-switch-checked-background-color')};border-color:${v('ha-switch-checked-border-color')}}
.hpk-switch[aria-checked=true]::after{left:24px;width:18px;height:18px;margin-top:-9px;background:${v('ha-switch-checked-thumb-background-color')}}
.hpk-switch:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:2px}
.hpk-switch:disabled{opacity:.5;cursor:default}
.hpk-checkbox,.hpk-radio{position:relative;flex:none;display:inline-grid;place-items:center;width:${v('ha-checkbox-size')};height:${v('ha-checkbox-size')};padding:0;margin:0;
  box-sizing:border-box;border:2px solid ${v('ha-color-border-neutral-normal')};background:none;cursor:pointer;color:${v('ha-checkbox-checked-icon-color')};-webkit-tap-highlight-color:transparent}
.hpk-checkbox{border-radius:${v('ha-checkbox-border-radius')}}
.hpk-radio{border-radius:50%}
.hpk-checkbox::before,.hpk-radio::before{content:'';position:absolute;inset:-10px}
.hpk-checkbox svg{width:90%;height:90%;fill:currentColor;display:none}
.hpk-checkbox[aria-checked=true],.hpk-checkbox[aria-checked=mixed]{background:${v('ha-color-fill-primary-loud-resting')};border-color:${v('ha-color-fill-primary-loud-resting')}}
.hpk-checkbox[aria-checked=true] .on,.hpk-checkbox[aria-checked=mixed] .mixed{display:block}
.hpk-radio[aria-checked=true]{border-color:${v('ha-color-fill-primary-loud-resting')}}
.hpk-radio[aria-checked=true]::after{content:'';width:10px;height:10px;border-radius:50%;background:${v('ha-color-fill-primary-loud-resting')}}
.hpk-checkbox:focus-visible,.hpk-radio:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:2px}
.hpk-checkbox:disabled,.hpk-radio:disabled{opacity:.5;cursor:default}
.hpk-radios{display:flex;flex-direction:column}
.hpk-radios>label{display:flex;align-items:flex-start;gap:${v('ha-space-3')};padding:${v('ha-space-2')} 0;cursor:pointer}
.hpk-radios>label>.hpk-radio{margin-top:2px}
.hpk-checkrow{display:flex;align-items:flex-start;gap:${v('ha-space-3')};cursor:pointer}
.hpk-checkrow>.hpk-checkbox{margin-top:2px}
.hpk-radios>label>span{flex:1;min-width:0}
ha-slider.hpk-haslider{flex:1;min-width:100px}
ha-input.hpk-hanum{flex:1;min-width:0}
.hpk-toggles{display:inline-flex;gap:2px;padding:2px;border-radius:${v('ha-border-radius-pill')};background:${v('secondary-background-color')}}
.hpk-toggle{display:inline-grid;place-items:center;min-width:44px;min-height:36px;padding:0 ${v('ha-space-3')};border:0;border-radius:${v('ha-border-radius-pill')};background:none;color:${v('primary-text-color')};font:inherit;cursor:pointer}
.hpk-toggle[aria-pressed=true]{background:${v('primary-color')};color:${v('text-primary-color')}}
.hpk-toggle svg{width:20px;height:20px;fill:currentColor}
.hpk-toggle:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:2px}
`;

const MINUS = 'M19,13H5V11H19V13Z';
const PLUS = 'M19,13H13V19H11V13H5V11H11V5H13V11H19V13Z';

const decimals = (step) => (String(step).split('.')[1] || '').length;
const snap = (n, min, max, step) => {
  const s = Math.round((n - min) / step) * step + min;
  return Number(Math.min(max, Math.max(min, s)).toFixed(decimals(step)));
};

// slider({value, min, max, step, onChange, label, unit, disabled})
export function slider({ value = 0, min = 0, max = 100, step = 1, onChange, label = '', unit = '', disabled = false } = {}) {
  if (hasHa('ha-slider')) {
    const s = el('ha-slider', { class: 'hpk-haslider', labeled: true, 'aria-label': label || null });
    Object.assign(s, { min, max, step, value: snap(value, min, max, step), disabled });
    const shown = el('span', { class: 'val' }, `${s.value}${unit}`);
    s.addEventListener('input', () => { shown.textContent = `${s.value}${unit}`; });
    s.addEventListener('change', (e) => { e.stopPropagation(); shown.textContent = `${s.value}${unit}`; onChange?.(Number(s.value)); });
    return el('div', { class: 'hpk-range' }, s, shown);
  }
  let current = snap(value, min, max, step);
  const fill = el('div', { class: 'fill' });
  const thumb = el('div', { class: 'thumb' });
  const track = el('div', { class: 'hpk-slider', role: 'slider', tabindex: disabled ? '-1' : '0', 'aria-label': label,
    'aria-valuemin': String(min), 'aria-valuemax': String(max), 'aria-disabled': String(disabled) }, fill, thumb);
  const shown = el('span', { class: 'val' });
  const draw = () => {
    const p = ((current - min) / (max - min)) * 100;
    fill.style.width = `${p}%`;
    thumb.style.left = `${p}%`;
    track.setAttribute('aria-valuenow', String(current));
    track.setAttribute('aria-valuetext', `${current}${unit ? ' ' + unit : ''}`);
    shown.textContent = `${current}${unit}`;
  };
  const set = (n) => { const next = snap(n, min, max, step); if (next === current) return; current = next; draw(); onChange?.(current); };
  const at = (e) => { const r = track.getBoundingClientRect(); set(min + ((e.clientX - r.left) / r.width) * (max - min)); };
  if (!disabled) {
    track.addEventListener('pointerdown', (e) => { track.setPointerCapture(e.pointerId); track.focus({ preventScroll: true }); at(e); });
    track.addEventListener('pointermove', (e) => { if (track.hasPointerCapture(e.pointerId)) at(e); });
    track.addEventListener('keydown', (e) => {
      const big = Math.max(step, (max - min) / 10);
      const d = { ArrowRight: step, ArrowUp: step, ArrowLeft: -step, ArrowDown: -step, PageUp: big, PageDown: -big }[e.key];
      if (d != null) { e.preventDefault(); set(current + d); } else if (e.key === 'Home') { e.preventDefault(); set(min); } else if (e.key === 'End') { e.preventDefault(); set(max); }
    });
  }
  draw();
  return el('div', { class: 'hpk-range' }, track, shown);
}

// numberField({value, min, max, step, onChange, label, unit, disabled}): typed value plus −/+.
export function numberField({ value = 0, min = -Infinity, max = Infinity, step = 1, onChange, label = '', unit = '', disabled = false } = {}) {
  let current = value;
  const clamp = (n) => Number(Math.min(max, Math.max(min, n)).toFixed(decimals(step)));
  if (hasHa('ha-input')) {
    // HA's own number box (what its number selector uses in box mode).
    const n = el('ha-input', { class: 'hpk-hanum', 'accessible-label': label || null },
      unit ? el('span', { slot: 'end', class: 'unit' }, unit) : null);
    n.type = 'num' + 'ber'; // HA's ha-input, not a browser number box
    Object.assign(n, { value: String(current), step, disabled });
    if (Number.isFinite(min)) n.min = min;
    if (Number.isFinite(max)) n.max = max;
    n.addEventListener('change', (e) => {
      e.stopPropagation();
      const x = parseFloat(String(n.value ?? '').replace(',', '.'));
      const next = Number.isFinite(x) ? clamp(x) : current;
      n.value = String(next);
      if (next !== current) { current = next; onChange?.(current); }
    });
    return el('div', { class: 'hpk-num' }, n);
  }
  const input = el('input', { type: 'text', inputmode: step % 1 ? 'decimal' : 'numeric', 'aria-label': label, disabled, '.value': String(current),
    onchange: (e) => { const n = parseFloat(e.target.value.replace(',', '.')); set(Number.isFinite(n) ? n : current); },
    onkeydown: (e) => { if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); set(current + (e.key === 'ArrowUp' ? step : -step)); } } });
  const minus = el('button', { type: 'button', class: 'hpk-ibtn', 'aria-label': `Decrease ${label}`, disabled, onclick: () => set(current - step) }, mdi(MINUS));
  const plus = el('button', { type: 'button', class: 'hpk-ibtn', 'aria-label': `Increase ${label}`, disabled, onclick: () => set(current + step) }, mdi(PLUS));
  const set = (n) => {
    const next = clamp(n);
    input.value = String(next);
    minus.disabled = disabled || next <= min;
    plus.disabled = disabled || next >= max;
    if (next !== current) { current = next; onChange?.(current); }
  };
  set(current);
  return el('div', { class: 'hpk-num' }, minus, input, unit ? el('span', { class: 'unit' }, unit) : null, plus);
}

// switchToggle({checked, onChange, label, disabled}): HA-style on/off switch.
export function switchToggle({ checked = false, onChange, label = '', disabled = false } = {}) {
  if (hasHa('ha-switch')) {
    const sw = el('ha-switch', { 'aria-label': label || null });
    Object.assign(sw, { checked: !!checked, disabled });
    sw.addEventListener('change', (e) => { e.stopPropagation(); onChange?.(!!sw.checked); });
    return sw;
  }
  const btn = el('button', { type: 'button', class: 'hpk-switch', role: 'switch', 'aria-checked': String(!!checked), 'aria-label': label || null, disabled,
    onclick: () => {
      const next = btn.getAttribute('aria-checked') !== 'true';
      btn.setAttribute('aria-checked', String(next));
      onChange?.(next);
    } });
  return btn;
}

const CHECK = 'M9,20.42L2.79,14.21L5.62,11.38L9,14.77L18.88,4.88L21.71,7.71L9,20.42Z';
const DASH = 'M4,10H20V14H4V10Z';

// checkbox({checked, mixed, onChange, label, text, disabled}): ha-checkbox inside HA.
// `mixed` shows the indeterminate state (e.g. a "select all" over a partial selection).
// label: accessible name; text: visible text (string or node) next to the box.
export function checkbox({ checked = false, mixed = false, onChange, label = '', text, disabled = false } = {}) {
  if (hasHa('ha-checkbox')) {
    const c = el('ha-checkbox', { 'aria-label': text ? null : label || null, onclick: (e) => e.stopPropagation() }, text ?? null);
    Object.assign(c, { checked: !!checked && !mixed, indeterminate: !!mixed, disabled });
    c.addEventListener('change', (e) => { e.stopPropagation(); onChange?.(!!c.checked); });
    return c;
  }
  if (text != null) {
    const box = checkbox({ checked, mixed, onChange, label: label || (typeof text === 'string' ? text : ''), disabled });
    return el('label', { class: 'hpk-checkrow', onclick: (e) => { if (e.target !== box && !disabled) { e.preventDefault(); box.click(); } } }, box, el('span', null, text));
  }
  const btn = el('button', { type: 'button', class: 'hpk-checkbox', role: 'checkbox', 'aria-label': label || null, disabled,
    'aria-checked': mixed ? 'mixed' : String(!!checked),
    onclick: (e) => {
      e.stopPropagation();
      const next = btn.getAttribute('aria-checked') !== 'true';
      btn.setAttribute('aria-checked', String(next));
      onChange?.(next);
    } },
  mdi(CHECK, { class: 'on' }), mdi(DASH, { class: 'mixed' }));
  return btn;
}

// radioGroup({options: [{value, label: string|Node}], value, onChange, label, disabled}):
// a vertical list of HA-style radios with arrow-key movement, like HA's radio lists.
export function radioGroup({ options = [], value, onChange, label = '', disabled = false } = {}) {
  if (hasHa('ha-radio-group')) {
    const g = el('ha-radio-group', { 'aria-label': label || null },
      options.map((o) => el('ha-radio-option', { '.value': String(o.value) }, o.label)));
    Object.assign(g, { value: value == null ? '' : String(value), disabled });
    g.addEventListener('change', (e) => {
      e.stopPropagation();
      const o = options.find((x) => String(x.value) === String(g.value));
      if (o) onChange?.(o.value);
    });
    return g;
  }
  let current = value;
  const radios = [];
  const pick = (v, focus) => {
    current = v;
    radios.forEach((r) => { const on = r.dataset.value === String(v); r.setAttribute('aria-checked', String(on)); r.tabIndex = on ? 0 : -1; if (on && focus) r.focus(); });
    onChange?.(v);
  };
  const group = el('div', { class: 'hpk-radios', role: 'radiogroup', 'aria-label': label || null,
    onkeydown: (e) => {
      const d = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
      if (!d || disabled) return;
      e.preventDefault();
      const i = options.findIndex((o) => o.value === current);
      pick(options[(i + d + options.length) % options.length].value, true);
    } },
  options.map((o) => {
    const r = el('button', { type: 'button', class: 'hpk-radio', role: 'radio', disabled, tabindex: o.value === current ? '0' : '-1',
      'aria-checked': String(o.value === current), dataset: { value: String(o.value) },
      'aria-label': typeof o.label === 'string' ? o.label : (o.name || null) });
    radios.push(r);
    return el('label', { onclick: (e) => { if (!disabled && !e.target.closest?.('.help')) { e.preventDefault(); if (current !== o.value) pick(o.value); } } }, r, el('span', null, o.label));
  }));
  if (!radios.some((r) => r.tabIndex === 0) && radios[0]) radios[0].tabIndex = 0;
  return group;
}

// toggleGroup({options: [{value, label, icon}], value, onChange, disabled, label}): a row of
// two or three exclusive buttons (a segmented control), HA's ha-button-toggle-group.
// icon: an MDI path. With an icon, the label becomes the button's accessible name.
export function toggleGroup({ options = [], value, onChange, disabled = false, label = '' } = {}) {
  let current = value;
  if (hasHa('ha-button-toggle-group')) {
    const g = el('ha-button-toggle-group', { 'aria-label': label || null });
    Object.assign(g, {
      buttons: options.map((o) => ({ label: o.label, value: String(o.value), iconPath: o.icon })),
      active: current == null ? undefined : String(current), disabled,
    });
    g.addEventListener('value-changed', (e) => {
      e.stopPropagation();
      const o = options.find((x) => String(x.value) === String(e.detail?.value));
      if (!o || o.value === current) return;
      current = o.value;
      onChange?.(o.value);
    });
    return g;
  }
  const row = el('div', { class: 'hpk-toggles', role: 'group', 'aria-label': label || null },
    options.map((o) => el('button', { type: 'button', class: 'hpk-toggle', disabled, 'aria-pressed': String(o.value === current),
      'aria-label': o.icon ? o.label : null,
      onclick: (e) => {
        if (o.value === current) return;
        current = o.value;
        for (const b of row.children) b.setAttribute('aria-pressed', String(b === e.currentTarget));
        onChange?.(o.value);
      } }, o.icon ? mdi(o.icon) : null, o.icon ? null : o.label)));
  return row;
}
