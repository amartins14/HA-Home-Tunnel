// pictureUpload({value, label, secondary, crop, size, onChange}): HA's own picture upload
// (ha-picture-upload, the one HA's person and area dialogs use). The picture is stored by
// HA's image integration; `value` is its URL (e.g. '/api/image/serve/<id>/512x512') and
// onChange receives the new URL, or null when the picture is removed.
// It only exists inside HA; elsewhere a short note is shown.
import { el } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';

export const uploadCss = /* css */ `
.hpk-noupload{padding:${v('ha-space-3')};color:${v('secondary-text-color')};font-size:${v('ha-font-size-s')};border:1px dashed ${v('divider-color')};border-radius:${v('ha-border-radius-md')}}
`;

export function pictureUpload({ value = null, label, secondary, crop = true, size = 512, hass, onChange, class: cls } = {}) {
  if (hasHa('ha-picture-upload')) {
    const p = el('ha-picture-upload', { class: cls });
    Object.assign(p, { value, crop, size });
    if (hass) p.hass = hass; // older HA versions read it; newer ones use HA's context
    if (crop) p.cropOptions = { round: true, quality: 0.75, aspectRatio: 1 }; // as HA's person dialog
    if (label) p.label = label;
    if (secondary) p.secondary = secondary;
    p.addEventListener('change', (e) => { e.stopPropagation(); onChange?.(p.value ?? null); });
    return p;
  }
  return el('div', { class: ['hpk-noupload', cls] }, 'Picture upload available inside Home Assistant');
}
