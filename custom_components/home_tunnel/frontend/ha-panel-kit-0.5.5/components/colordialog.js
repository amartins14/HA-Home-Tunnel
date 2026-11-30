// colorDialog(anchor, opts): HA's light colour popup, for a value rather than a light.
// The same view as a light's more-info colour button: a Colour / White mode switch, HA's
// colour wheel (ha-hs-color-picker) and HA's white temperature slider (ha-control-slider,
// as light-color-temp-picker draws it). HA's own popup is bound to a real light and turns
// it on with every change; this one only returns the value.
//
//   const c = await colorDialog(swatch, {mode: 'hs', hs: [30, 0.8], minKelvin: 2200, maxKelvin: 6500});
//   if (c) step.color = c; // {mode: 'hs' | 'color_temp', hs: [h, s], kelvin, rgb: [r, g, b]}
//
// opts: mode ('hs' or 'color_temp'; the first of `modes` when left out), hs ([hue 0-360,
//   saturation 0-1]), kelvin, minKelvin (2700), maxKelvin (6500), modes (['hs', 'color_temp']),
//   title ('Colour'), confirm ('Done'), cancel ('Cancel').
// Resolves the picked value on Done; null on Cancel, Escape or a tap outside. Both hs and
// kelvin are always returned (the last value of each), with rgb for the chosen mode at full
// brightness. Outside HA the kit's own colour field and slider are shown instead.
import { el } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';
import { openOverlay, closeOverlay } from './overlay.js';
import { button } from './card.js';
import { slider, toggleGroup } from './controls.js';
import { colorWheel, hs2rgb } from './wheel.js';

export const colorDialogCss = /* css */ `
.hpk-cdialog{--ha-dialog-width-md:420px}
.hpk-cmodes{display:flex;justify-content:flex-end;gap:${v('ha-space-1')}}
.hpk-cmode{display:block;width:30px;height:30px;border-radius:${v('ha-border-radius-xl')}}
.hpk-cmode.hs{background:conic-gradient(from 90deg,red,yellow,lime,cyan,blue,magenta,red)}
.hpk-hadialog .hpk-cmode.hs{background:url(/static/images/color_wheel.png) center/cover}
.hpk-cmode.color_temp{background:linear-gradient(0deg,rgb(255,160,0) 0%,white 50%,rgb(166,209,255) 100%)}
.hpk-cbody{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:${v('ha-space-6')} 0}
.hpk-cbody ha-hs-color-picker{height:45vh;max-height:320px;min-height:200px;aspect-ratio:1}
.hpk-cbody ha-control-slider{height:45vh;max-height:320px;min-height:200px;
  --control-slider-thickness:130px;--control-slider-border-radius:${v('ha-border-radius-6xl')};
  --control-slider-background-opacity:1;
  --control-slider-tooltip-font-size:${v('ha-font-size-xl')}}
.hpk-dialog .hpk-cbody{padding:${v('ha-space-3')} 0;align-items:stretch}
`;

const LABELS = { hs: 'Colour', color_temp: 'White' };

// HA's own conversion (common/color/convert-light-color.ts).
const clamp = (x) => Math.min(255, Math.max(0, x));
export const kelvin2rgb = (k) => {
  const t = k / 100;
  const r = t <= 66 ? 255 : clamp(329.698727446 * (t - 60) ** -0.1332047592);
  const g = clamp(t <= 66 ? 99.4708025861 * Math.log(t) - 161.1195681661 : 288.1221695283 * (t - 60) ** -0.0755148492);
  const b = t >= 66 ? 255 : t <= 19 ? 0 : clamp(138.5177312231 * Math.log(t - 10) - 305.0447927307);
  return [Math.round(r), Math.round(g), Math.round(b)];
};
const hex = (c) => '#' + c.map((x) => x.toString(16).padStart(2, '0')).join('');
// The slider's background, warm at the bottom, as HA draws it (11 stops, max kelvin on top).
const gradient = (min, max) => Array.from({ length: 11 }, (_, i) => `${hex(kelvin2rgb(min + ((max - min) * i) / 10))} ${i * 10}%`).join(', ');

export function colorDialog(anchor, opts = {}) {
  const { minKelvin = 2700, maxKelvin = 6500, title = 'Colour', confirm = 'Done', cancel = 'Cancel' } = opts;
  const modes = (opts.modes?.length ? opts.modes : ['hs', 'color_temp']).filter((m) => m in LABELS);
  const value = {
    mode: modes.includes(opts.mode) ? opts.mode : modes[0],
    hs: opts.hs ? [...opts.hs] : [0, 0],
    kelvin: Math.round(Math.min(maxKelvin, Math.max(minKelvin, opts.kelvin ?? (minKelvin + maxKelvin) / 2))),
  };
  const result = () => ({ ...value, hs: [...value.hs], rgb: value.mode === 'hs' ? hs2rgb(value.hs) : kelvin2rgb(value.kelvin) });
  return hasHa('ha-dialog') && hasHa('ha-hs-color-picker') && hasHa('ha-control-slider')
    ? haColorDialog(anchor, { modes, value, result, minKelvin, maxKelvin, title, confirm, cancel })
    : kitColorDialog(anchor, { modes, value, result, minKelvin, maxKelvin, title, confirm, cancel });
}

function haColorDialog(anchor, { modes, value, result, minKelvin, maxKelvin, title, confirm, cancel }) {
  return new Promise((resolve) => {
    const root = anchor instanceof ShadowRoot ? anchor
      : anchor instanceof Document ? anchor.body
      : anchor?.getRootNode?.() instanceof ShadowRoot ? anchor.getRootNode() : document.body;
    const returnTo = anchor instanceof Element ? anchor : null;
    let picked = null;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      dialog.remove();
      returnTo?.focus?.({ preventScroll: true });
      resolve(picked);
    };
    const close = (ok) => { picked = ok ? result() : null; dialog.open = false; setTimeout(finish, 1000); };

    const body = el('div', { class: 'hpk-cbody' });
    const draw = () => {
      if (value.mode === 'color_temp') {
        const s = el('ha-control-slider', { vertical: '', inverted: '', mode: 'cursor', 'touch-action': 'none',
          style: `--control-slider-background:linear-gradient(to bottom, ${gradient(minKelvin, maxKelvin)});--control-slider-color:${hex(kelvin2rgb(value.kelvin))}` });
        Object.assign(s, { min: minKelvin, max: maxKelvin, step: 1, value: value.kelvin, unit: 'K', label: LABELS.color_temp });
        const take = (e) => {
          e.stopPropagation();
          const k = e.detail?.value;
          if (k == null || isNaN(k)) return;
          value.kelvin = Math.round(k);
          s.style.setProperty('--control-slider-color', hex(kelvin2rgb(value.kelvin)));
        };
        s.addEventListener('value-changed', take);
        s.addEventListener('slider-moved', take);
        body.replaceChildren(s);
      } else {
        const w = el('ha-hs-color-picker', { 'aria-label': LABELS.hs });
        w.value = [...value.hs];
        const take = (e) => { e.stopPropagation(); if (e.detail?.value) value.hs = [...e.detail.value]; };
        w.addEventListener('value-changed', take);
        w.addEventListener('cursor-moved', take);
        body.replaceChildren(w);
      }
    };
    const toggles = modes.length > 1 ? modes.map((m) => {
      const t = el('ha-icon-button-toggle', { 'border-only': '', onclick: () => {
        if (value.mode === m) return;
        value.mode = m;
        for (const x of toggles) x.selected = x === t;
        draw();
      } }, el('span', { class: ['hpk-cmode', m] }));
      Object.assign(t, { label: LABELS[m], selected: m === value.mode });
      return t;
    }) : [];
    draw();

    const cancelBtn = button(cancel, { appearance: 'plain', onClick: () => close(false) });
    const okBtn = button(confirm, { onClick: () => close(true) });
    okBtn.setAttribute('autofocus', '');
    const footer = hasHa('ha-dialog-footer')
      ? el('ha-dialog-footer', { slot: 'footer' }, el('span', { slot: 'secondaryAction' }, cancelBtn), el('span', { slot: 'primaryAction' }, okBtn))
      : el('div', { slot: 'footer', class: 'hpk-actions' }, cancelBtn, okBtn);
    // ha-adaptive-dialog is a bottom sheet on phones, as HA's more-info is; same API as ha-dialog.
    const tag = hasHa('ha-adaptive-dialog') ? 'ha-adaptive-dialog' : 'ha-dialog';
    const dialog = el(tag, { class: 'hpk-hadialog hpk-cdialog', 'header-title': title, width: 'medium' },
      toggles.length && hasHa('ha-icon-button-toggle') ? el('div', { class: 'hpk-cmodes' }, toggles) : null,
      body, footer);
    dialog.addEventListener('closed', (e) => { if (e.target === dialog) finish(); });
    root.append(dialog);
    dialog.open = true;
  });
}

function kitColorDialog(anchor, { modes, value, result, minKelvin, maxKelvin, title, confirm, cancel }) {
  return new Promise((resolve) => {
    let picked = null;
    const done = (ok) => { picked = ok ? result() : null; closeOverlay(); };
    const body = el('div', { class: 'hpk-cbody' });
    const draw = () => body.replaceChildren(value.mode === 'color_temp'
      ? slider({ value: value.kelvin, min: minKelvin, max: maxKelvin, step: 50, unit: 'K', label: LABELS.color_temp, onChange: (k) => { value.kelvin = k; } })
      : colorWheel({ hs: value.hs, label: LABELS.hs, onChange: (hs) => { value.hs = hs; } }));
    draw();
    const dialog = el('div', { class: 'hpk-dialog', role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
      el('h2', null, title),
      modes.length > 1 ? toggleGroup({ options: modes.map((m) => ({ value: m, label: LABELS[m] })), value: value.mode, label: title,
        onChange: (m) => { value.mode = m; draw(); } }) : null,
      body,
      el('div', { class: 'hpk-actions' }, button(cancel, { appearance: 'plain', onClick: () => done(false) }),
        button(confirm, { appearance: 'accent', onClick: () => done(true) })));
    openOverlay(anchor, dialog, { dim: true, modal: true, onClose: () => resolve(picked) });
  });
}
