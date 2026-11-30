// loadHa(hass): make sure HA has registered every element the kit uses. HA loads most of
// its elements lazily, only when one of its own pages first needs them, so a custom panel
// opened straight from the sidebar may find some missing. Call it once before the first
// render; afterwards every kit function uses HA's real element.
//
//   await loadHa(this.hass); this.render();
//
// Outside HA (ingress page, demo) it returns false at once and the kit draws its copies.
import { loadHaSelector, cardHelpers, loadPanelCode } from './sel.js';

// The HA elements the kit uses, and where HA keeps them.
export const HA_ELEMENTS = [
  'ha-card', 'ha-button', 'ha-icon', 'ha-icon-button', 'ha-selector', 'ha-switch', 'ha-checkbox',
  'ha-radio-group', 'ha-radio-option', 'ha-input', 'ha-textarea', 'ha-slider', 'ha-select',
  'ha-dialog', 'ha-menu-button', 'ha-top-app-bar-fixed', 'ha-chart-base',
  'ha-icon-button-arrow-prev', 'ha-tab-group', 'ha-tab-group-tab', 'ha-button-toggle-group', 'ha-tooltip', 'ha-picture-upload', 'ha-hs-color-picker',
  'ha-control-slider', 'ha-icon-button-toggle', 'ha-dialog-footer', 'ha-tab', 'ha-svg-icon',
];

const wait = (tags, ms) => Promise.race([
  Promise.all(tags.map((t) => customElements.whenDefined(t))),
  new Promise((r) => setTimeout(r, ms)),
]);

let loading;
export function loadHa(hass) {
  loading ??= load(hass);
  return loading;
}

async function load(hass) {
  if (!customElements.get('home-assistant') && !customElements.get('partial-panel-resolver')) return false;
  // ha-selector, plus the dashboard code (menu button, top app bar, icon button).
  await loadHaSelector();
  // Each selector type pulls in its own elements: switch, checkbox, radios, inputs, slider.
  if (customElements.get('ha-selector')) {
    const box = document.createElement('div');
    box.style.display = 'none';
    document.body.append(box);
    for (const selector of [
      { boolean: {} }, { text: {} }, { text: { multiline: true } }, { number: { min: 0, max: 1, mode: 'slider' } },
      { select: { options: ['a', 'b'], mode: 'list' } }, { select: { options: ['a', 'b'], mode: 'list', multiple: true } },
      { select: { options: ['a', 'b'], mode: 'dropdown' } },
      { button_toggle: { options: ['a', 'b'] } }, { media: { image_upload: true } },
    ]) {
      const s = document.createElement('ha-selector');
      Object.assign(s, { hass, selector });
      box.append(s);
    }
    await wait(['ha-switch', 'ha-input', 'ha-textarea', 'ha-slider', 'ha-radio-group', 'ha-checkbox', 'ha-select'], 3000);
    box.remove();
  }
  // Dialogs come with the History panel's code; charts with the history graph card.
  await loadPanelCode('history');
  try {
    const helpers = await cardHelpers();
    helpers?.createCardElement({ type: 'history-graph', entities: [] });
    helpers?.importMoreInfoControl?.('light'); // HA's colour wheel comes with the light controls
  } catch { /* charts fall back */ }
  await wait(['ha-dialog', 'ha-chart-base', 'ha-menu-button', 'ha-top-app-bar-fixed', 'ha-tab-group', 'ha-tooltip',
    'ha-icon-button-arrow-prev', 'ha-button-toggle-group', 'ha-picture-upload', 'ha-hs-color-picker', 'ha-control-slider', 'ha-icon-button-toggle', 'ha-tab'], 3000);
  return true;
}

// Which kit elements are missing (for a panel's diagnostics or a test).
export const missingHa = () => HA_ELEMENTS.filter((t) => !customElements.get(t));
