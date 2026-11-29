// Ingress iframe theme sync: copy HA's computed theme variables from
// the parent frame (same origin under ingress) onto this document, so an ingress page
// follows the active HA theme, including custom themes and dark mode. Re-checks every
// 2s so theme switches apply live. No-op when not embedded or cross-origin.
// Returns a stop() function.
import { HA_DEFAULTS } from './tokens.js';

// Exactly the variables the kit reads, plus the HA core tokens their defaults refer to
// (so a theme that only overrides, say, --ha-color-primary-40 still comes through).
export const THEME_VARS = [...new Set([
  ...Object.keys(HA_DEFAULTS),
  ...Object.values(HA_DEFAULTS).flatMap((d) => [...d.matchAll(/var\(--([\w-]+)/g)].map((m) => m[1])),
  'ha-dialog-scrim-backdrop-filter',
])];

export function syncThemeFromParent(target = document.documentElement, { interval = 2000 } = {}) {
  let key = '';
  const sync = () => {
    let parentDoc;
    try { parentDoc = window.parent !== window && window.parent.document; } catch { return false; }
    if (!parentDoc) return false;
    const computed = getComputedStyle(parentDoc.documentElement);
    const values = THEME_VARS.map((n) => [n, computed.getPropertyValue(`--${n}`).trim()]).filter(([, v]) => v);
    const next = JSON.stringify(values);
    if (next === key || !values.length) return true;
    key = next;
    for (const [n, v] of values) target.style.setProperty(`--${n}`, v);
    target.setAttribute('data-themed', '');
    target.style.colorScheme = isDark(target) ? 'dark' : 'light';
    target.dispatchEvent(new CustomEvent('hpk-theme-changed', { bubbles: true }));
    return true;
  };
  if (!sync()) return () => {};
  const timer = setInterval(sync, interval);
  return () => clearInterval(timer);
}

// Pick the form-control colour scheme from the theme's background brightness.
function isDark(root) {
  const bg = getComputedStyle(root).getPropertyValue('--primary-background-color').trim();
  const probe = document.createElement('span');
  probe.style.color = bg;
  document.body.append(probe);
  const rgb = (getComputedStyle(probe).color.match(/\d+(\.\d+)?/g) || [255, 255, 255]).map(Number);
  probe.remove();
  return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2] < 128;
}
