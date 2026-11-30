// sel(): one-line native HA field. Inside HA's frontend it is
// HA's own <ha-selector>, the same pickers as automations and blueprints, so any
// selector (text, number, boolean, select, entity, time, color_rgb, ...) just works and
// follows the theme. Where ha-selector isn't available (ingress iframe) it falls back to
// the kit's own themed components (dropdown, date/time and colour pickers), never
// native browser pickers.
//
//   sel(hass, {number: {min: 0, max: 100, mode: 'slider'}}, 40, (v) => state.level = v, {label: 'Level'})
import { el } from '../core/el.js';
import { dropdown } from '../components/menu.js';
import { dateTimeField } from '../components/datetime.js';
import { colorField } from '../components/color.js';
import { slider, numberField, switchToggle } from '../components/controls.js';
import { v, rgb } from '../theme/tokens.js';

export const selCss = /* css */ `
ha-selector{display:block}
.hpk-field{display:flex;flex-direction:column;gap:${v('ha-space-1')};min-width:0}
.hpk-field>.hpk-label{font-size:${v('ha-font-size-s')};color:${v('secondary-text-color')}}
.hpk-text{font:inherit;color:${v('primary-text-color')};background:${v('input-fill-color')};border:1px solid ${v('divider-color')};border-radius:${v('ha-border-radius-md')};min-height:44px;box-sizing:border-box;width:100%}
.hpk-text{padding:${v('ha-space-2')} ${v('ha-space-3')}}
.hpk-text:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:1px}
.hpk-field .hpk-helper{font-size:${v('ha-font-size-s')};color:${v('secondary-text-color')}}
.hpk-check{flex-direction:row;align-items:center;justify-content:space-between;min-height:44px}
`;

// Make sure HA has registered ha-selector. HA lazy-loads it; a dashboard or panel that
// hasn't opened an editor yet may not have it. Loading a card editor pulls it in.
export async function loadHaSelector() {
  if (customElements.get('ha-selector')) return true;
  try {
    const helpers = await cardHelpers();
    if (helpers) {
      for (const type of ['tile', 'entities']) {
        const c = await helpers.createCardElement({ type, entity: 'sun.sun', entities: [] }); // scan:allow (HA built-in)
        await c?.constructor?.getConfigElement?.();
        if (customElements.get('ha-selector')) break;
      }
    }
  } catch { /* fall through to fallback inputs */ }
  if (!customElements.get('ha-selector')) {
    await Promise.race([customElements.whenDefined('ha-selector'), new Promise((r) => setTimeout(r, 2000))]);
  }
  return !!customElements.get('ha-selector');
}

// HA's card helpers. HA defines window.loadCardHelpers once its
// dashboard code has loaded, which a custom panel opened directly hasn't done yet: load
// that code the way HA's panel router does. Null outside HA.
export async function cardHelpers() {
  if (typeof window.loadCardHelpers !== 'function') await loadPanelCode('lovelace');
  return typeof window.loadCardHelpers === 'function' ? window.loadCardHelpers() : null;
}

// Load the code of one of HA's built-in panels ('lovelace', 'history', …) the way HA's
// panel router does, without opening it. This registers the HA elements that panel uses.
export async function loadPanelCode(component) {
  if (!customElements.get('partial-panel-resolver')) return;
  try {
    const resolver = document.createElement('partial-panel-resolver');
    const getRoutes = resolver._getRoutes || resolver.getRoutes;
    const key = `hpk-${component}`;
    await getRoutes?.call(resolver, [{ component_name: component, url_path: key }])?.routes?.[key]?.load?.();
  } catch { /* not available in this HA version */ }
}

// One-line HA field. opts: {label, helper, required, class, ariaLabel}. ariaLabel names the
// fallback control when the label is shown elsewhere (outside the field). `null` values from HA
// (a cleared field) are passed to onChange as-is; callers decide whether to keep the old value.
export function sel(hass, selector, value, onChange, opts = {}) {
  // HA's color_rgb selector is a native <input type=color>, which opens the OS colour
  // picker (rule: no browser or OS pop-ups), so colours always use the kit's colour field.
  // For HA's own colour wheel use colorWheel().
  if (hass && customElements.get('ha-selector') && !('color_rgb' in selector)) {
    const node = el('ha-selector', { class: opts.class });
    // Select and text fields default to required: otherwise HA shows a clear (x) button whose
    // empty value most apps ignore, so it would do nothing.
    const type = Object.keys(selector)[0];
    Object.assign(node, { hass, selector, value, required: opts.required ?? (type === 'select' || type === 'text') });
    if (opts.label) node.label = opts.label;
    if (opts.helper) node.helper = opts.helper;
    node.addEventListener('value-changed', (e) => {
      e.stopPropagation();
      node.value = e.detail.value;
      onChange(e.detail.value);
    });
    return node;
  }
  return fallback(selector, value, onChange, opts);
}

function fallback(selector, value, onChange, opts) {
  const [type, cfg = {}] = Object.entries(selector)[0] || ['text', {}];
  // The kit's own controls only: no native pickers, <select>, range, number or checkbox
  // inputs (rule: no browser or OS controls).
  const name = opts.label || opts.ariaLabel || type;
  const helper = opts.helper ? el('div', { class: 'hpk-helper' }, opts.helper) : null;
  const unit = cfg.unit_of_measurement || '';
  if (type === 'boolean') {
    return el('div', { class: ['hpk-field', 'hpk-check', opts.class] },
      opts.label ? el('span', null, opts.label) : null, switchToggle({ checked: !!value, onChange, label: name }));
  }
  let input;
  if (type === 'select') {
    input = dropdown({ options: cfg.options || [], value, onChange, label: name });
  } else if (type === 'time' || type === 'date' || type === 'datetime') {
    input = dateTimeField({ mode: type, value: value ?? '', onChange, label: name });
  } else if (type === 'color_rgb') {
    input = colorField({ value: Array.isArray(value) ? value : [255, 255, 255], onChange, label: name });
  } else if (type === 'number') {
    const o = { value: Number(value ?? cfg.min ?? 0), min: cfg.min ?? 0, max: cfg.max ?? 100, step: cfg.step ?? 1, onChange, label: name, unit };
    input = cfg.mode === 'box' ? numberField(o) : slider(o);
  } else {
    input = el('input', { type: 'text', class: 'hpk-text', 'aria-label': name, '.value': value ?? '',
      placeholder: type === 'entity' ? 'domain.object_id' : null,
      oninput: (e) => onChange(e.target.value) });
  }
  return el('div', { class: ['hpk-field', opts.class] }, opts.label ? el('span', { class: 'hpk-label' }, opts.label) : null, input, helper);
}
