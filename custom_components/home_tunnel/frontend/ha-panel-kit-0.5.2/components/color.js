// Themed colour picker. Replaces native input type=color (rule: no browser/OS pop-ups).
// Inside HA prefer sel(hass, {color_rgb: {}}) (HA's own picker); this is the fallback.
//   colorField({value: [r, g, b], onChange, label, disabled})
// The dialog has preset swatches, a saturation/brightness square and a hue strip,
// all drawn by the kit and usable by mouse, touch and keyboard.
import { el } from '../core/el.js';
import { openOverlay, closeOverlay } from './overlay.js';
import { button } from './card.js';
import { v, rgb } from '../theme/tokens.js';

export const colorCss = /* css */ `
.hpk-swatch{flex:none;width:24px;height:24px;border-radius:50%;border:1px solid ${v('divider-color')}}
.hpk-presets{display:grid;grid-template-columns:repeat(8,1fr);gap:${v('ha-space-2')};margin-bottom:${v('ha-space-4')}}
.hpk-presets button{aspect-ratio:1;border-radius:50%;border:1px solid ${v('divider-color')};cursor:pointer;padding:0;min-width:0}
.hpk-presets button[aria-pressed=true]{box-shadow:0 0 0 2px ${v('card-background-color')},0 0 0 4px ${v('primary-color')}}
.hpk-sv{position:relative;height:160px;border-radius:${v('ha-border-radius-lg')};touch-action:none;cursor:crosshair;background:linear-gradient(to top,#000,transparent),linear-gradient(to right,#fff,transparent)}
.hpk-hue{position:relative;height:24px;margin-top:${v('ha-space-3')};border-radius:${v('ha-border-radius-pill')};touch-action:none;cursor:pointer;background:linear-gradient(to right,#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00)}
.hpk-knob{position:absolute;width:20px;height:20px;margin:-10px 0 0 -10px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.4),0 1px 4px rgba(0,0,0,.4);pointer-events:none}
.hpk-hue .hpk-knob{top:50%}
.hpk-sv:focus-visible,.hpk-hue:focus-visible,.hpk-presets button:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:2px}
.hpk-colorrow{display:flex;align-items:center;gap:${v('ha-space-3')};margin-top:${v('ha-space-3')};color:${v('secondary-text-color')};font-size:${v('ha-font-size-s')}}
.hpk-colorrow .hpk-swatch{width:32px;height:32px}
`;

const PRESETS = [[255, 255, 255], [255, 214, 170], [255, 160, 60], [255, 87, 34], [244, 67, 54], [233, 30, 99], [156, 39, 176], [103, 58, 183],
  [63, 81, 181], [33, 150, 243], [3, 169, 244], [0, 188, 212], [0, 150, 136], [76, 175, 80], [139, 195, 74], [255, 235, 59]];

function rgbToHsv([r, g, b]) {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b); const d = max - Math.min(r, g, b);
  let h = 0;
  if (d) h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [(h * 60 + 360) % 360, max ? d / max : 0, max];
}
function hsvToRgb([h, s, v]) {
  const f = (n) => { const k = (n + h / 60) % 6; return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))); };
  return [f(5), f(3), f(1)];
}
const css = (rgb) => `rgb(${rgb.join(',')})`;

function drag(area, onMove) {
  const at = (e) => { const r = area.getBoundingClientRect();
    onMove(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))); };
  area.addEventListener('pointerdown', (e) => { area.setPointerCapture(e.pointerId); at(e); });
  area.addEventListener('pointermove', (e) => { if (area.hasPointerCapture(e.pointerId)) at(e); });
}

function openPicker(anchor, value, label, onPick) {
  let hsv = rgbToHsv(value || [255, 255, 255]);
  const svKnob = el('div', { class: 'hpk-knob' });
  const hueKnob = el('div', { class: 'hpk-knob' });
  const sv = el('div', { class: 'hpk-sv', tabindex: '0', role: 'slider', 'aria-label': 'Saturation and brightness' }, svKnob);
  const hue = el('div', { class: 'hpk-hue', tabindex: '0', role: 'slider', 'aria-label': 'Hue', 'aria-valuemin': '0', 'aria-valuemax': '360' }, hueKnob);
  const swatch = el('span', { class: 'hpk-swatch' });
  const code = el('span');
  const presets = el('div', { class: 'hpk-presets', role: 'group', 'aria-label': 'Presets' });
  const update = () => {
    const rgb = hsvToRgb(hsv);
    sv.style.backgroundColor = `hsl(${hsv[0]},100%,50%)`;
    Object.assign(svKnob.style, { left: `${hsv[1] * 100}%`, top: `${(1 - hsv[2]) * 100}%`, background: css(rgb) });
    Object.assign(hueKnob.style, { left: `${(hsv[0] / 360) * 100}%`, background: `hsl(${hsv[0]},100%,50%)` });
    hue.setAttribute('aria-valuenow', String(Math.round(hsv[0])));
    sv.setAttribute('aria-valuetext', `${Math.round(hsv[1] * 100)}% saturation, ${Math.round(hsv[2] * 100)}% brightness`);
    swatch.style.background = css(rgb);
    code.textContent = rgb.join(', ');
    presets.replaceChildren(...PRESETS.map((p) => el('button', { type: 'button', style: { background: css(p) }, 'aria-label': `Colour ${p.join(', ')}`,
      'aria-pressed': String(p.join() === rgb.join()), onclick: () => { hsv = rgbToHsv(p); update(); } })));
  };
  drag(sv, (x, y) => { hsv = [hsv[0], x, 1 - y]; update(); });
  drag(hue, (x) => { hsv = [x * 360, hsv[1], hsv[2]]; update(); });
  sv.addEventListener('keydown', (e) => {
    const d = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, 0.05], ArrowDown: [0, -0.05] }[e.key];
    if (!d) return; e.preventDefault();
    hsv = [hsv[0], Math.min(1, Math.max(0, hsv[1] + d[0])), Math.min(1, Math.max(0, hsv[2] + d[1]))]; update();
  });
  hue.addEventListener('keydown', (e) => {
    const d = { ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5 }[e.key];
    if (!d) return; e.preventDefault(); hsv = [(hsv[0] + d + 360) % 360, hsv[1], hsv[2]]; update();
  });
  update();
  const dialog = el('div', { class: 'hpk-dialog', role: 'dialog', 'aria-modal': 'true', 'aria-label': label },
    el('h2', null, label), presets, sv, hue, el('div', { class: 'hpk-colorrow' }, swatch, code),
    el('div', { class: 'hpk-actions' },
      button('Cancel', { appearance: 'plain', onClick: closeOverlay }),
      button('Done', { onClick: () => { closeOverlay(); onPick(hsvToRgb(hsv)); } })));
  openOverlay(anchor, dialog, { dim: true });
  (presets.querySelector('[aria-pressed=true]') || sv).focus({ preventScroll: true });
}

export function colorField({ value = [255, 255, 255], onChange, label = 'Colour', disabled = false } = {}) {
  let current = value;
  const swatch = el('span', { class: 'hpk-swatch' });
  const text = el('span');
  const show = () => { swatch.style.background = css(current); text.textContent = current.join(', '); };
  show();
  const btn = el('button', { type: 'button', class: 'hpk-dd', 'aria-haspopup': 'dialog', 'aria-label': label, disabled,
    onclick: () => openPicker(btn, current, label, (v) => { current = v; show(); onChange?.(v); }) }, swatch, text);
  return btn;
}
