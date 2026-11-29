// colorWheel({hs, rgb, onChange, onMove, label, disabled}): HA's own colour wheel
// (ha-hs-color-picker, the one in a light's more-info dialog). Give the colour as
// hs: [hue 0-360, saturation 0-1] or rgb: [r, g, b]; onChange(hs, rgb) runs when a colour is
// picked, onMove(hs, rgb) while dragging. rgb is at full brightness, as HA's light picker
// does. Outside HA the kit's colour field is used instead.
import { el } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { colorField } from './color.js';

export const wheelCss = /* css */ `
ha-hs-color-picker.hpk-wheel{display:block;width:100%;max-width:320px;aspect-ratio:1;margin:0 auto}
`;

// HA's own conversions (common/color/convert-color.ts).
export const rgb2hs = ([r, g, b]) => {
  const v = Math.max(r, g, b);
  const c = v - Math.min(r, g, b);
  const h = c && (v === r ? (g - b) / c : v === g ? 2 + (b - r) / c : 4 + (r - g) / c);
  return [60 * (h < 0 ? h + 6 : h), v && c / v];
};
export const hs2rgb = ([h, s]) => {
  const f = (n) => { const k = (n + h / 60) % 6; return Math.round(255 - 255 * s * Math.max(Math.min(k, 4 - k, 1), 0)); };
  return [f(5), f(3), f(1)];
};

export function colorWheel({ hs, rgb, onChange, onMove, label = 'Colour', disabled = false, class: cls } = {}) {
  const start = hs || (rgb ? rgb2hs(rgb) : [0, 0]);
  if (hasHa('ha-hs-color-picker')) {
    const w = el('ha-hs-color-picker', { class: ['hpk-wheel', cls], 'aria-label': label });
    Object.assign(w, { value: start, disabled });
    w.addEventListener('value-changed', (e) => {
      e.stopPropagation();
      const v = e.detail?.value;
      if (v) onChange?.(v, hs2rgb(v));
    });
    w.addEventListener('cursor-moved', (e) => {
      e.stopPropagation();
      const v = e.detail?.value;
      if (v) onMove?.(v, hs2rgb(v));
    });
    return w;
  }
  return colorField({ value: hs2rgb(start), label, disabled, onChange: (c) => onChange?.(rgb2hs(c), c) });
}
