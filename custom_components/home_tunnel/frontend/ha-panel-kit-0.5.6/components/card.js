// Cards and buttons. Inside HA's frontend they are HA's own <ha-card> and <ha-button>,
// so the user's theme (including --ha-card-* variables) applies. Where those aren't
// registered (ingress iframe, demo page) they fall back to plain elements styled with
// the same HA variables, so both look alike under any theme.
import { el, mdi } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { helpLabel } from './help.js';
import { v, rgb } from '../theme/tokens.js';

export const cardCss = /* css */ `
.hpk-card{display:block;background:${v('ha-card-background')};color:${v('primary-text-color')};
  border:${v('ha-card-border-width')} solid ${v('ha-card-border-color')};
  border-radius:${v('ha-card-border-radius')};box-shadow:${v('ha-card-box-shadow')};box-sizing:border-box}
ha-card.hpk-card{border:revert-layer}
.hpk-card-head{display:flex;align-items:center;gap:${v('ha-space-3')};padding:${v('ha-space-5')} ${v('ha-space-4')} 0;min-height:24px}
.hpk-card-title{margin:0;flex:1;min-width:0;font-size:${v('ha-card-header-font-size')};font-weight:${v('ha-font-weight-normal')};line-height:${v('ha-line-height-condensed')};color:${v('ha-card-header-color')}}
.hpk-card-body{padding:${v('ha-space-4')}}
.hpk-card-body>:first-child{margin-top:0}
.hpk-card-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:${v('ha-space-2')};padding:${v('ha-space-2')};border-top:1px solid ${v('divider-color')}}
.hpk-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:40px;min-width:64px;padding:0 ${v('ha-space-4')};box-sizing:border-box;
  border-radius:${v('ha-button-border-radius')};border:1px solid transparent;font:inherit;font-size:${v('ha-font-size-m')};font-weight:${v('ha-font-weight-medium')};cursor:pointer;-webkit-tap-highlight-color:transparent}
.hpk-btn[data-appearance=accent]{background:${v('primary-color')};color:${v('text-primary-color')}}
.hpk-btn[data-appearance=filled]{background:${rgb('primary', .15)};color:${v('primary-color')}}
.hpk-btn[data-appearance=outlined]{background:none;border-color:${v('divider-color')};color:${v('primary-color')}}
.hpk-btn[data-appearance=plain]{background:none;color:${v('primary-color')}}
.hpk-btn[data-variant=danger][data-appearance=accent]{background:${v('error-color')};color:${v('text-primary-color')}}
.hpk-btn[data-variant=danger]:not([data-appearance=accent]){color:${v('error-color')}}
.hpk-btn[data-variant=danger][data-appearance=filled]{background:${rgb('error', .15)}}
.hpk-btn:hover{filter:brightness(1.08)}
.hpk-btn:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:2px}
.hpk-btn[data-size=small]{min-height:32px;padding:0 ${v('ha-space-3')};font-size:${v('ha-font-size-s')}}
.hpk-btn svg{width:18px;height:18px;fill:currentColor;flex:none}
.hpk-btn:disabled{opacity:.45;cursor:default;filter:none}
`;

// card({title, help, header, actions, class}, ...children)
// title: string; help: "?" text shown after the title; header: extra node(s) for the
// title row (e.g. a chip); actions: button nodes shown bottom-right.
export function card(opts = {}, ...children) {
  const { title, help, header, actions, class: cls } = opts;
  const tag = hasHa('ha-card') ? 'ha-card' : 'div';
  return el(tag, { class: ['hpk-card', cls] },
    title || header ? el('div', { class: 'hpk-card-head' },
      title ? el('h2', { class: 'hpk-card-title' }, help ? helpLabel(title, help) : title) : null, header) : null,
    el('div', { class: 'hpk-card-body' }, children),
    actions?.length ? el('div', { class: 'hpk-card-actions' }, actions) : null);
}

// button(label, {onClick, appearance, variant, size, icon, disabled, type})
// size: 'small' | 'medium' (default); icon: an MDI path shown before the label.
// appearance: 'accent' (main action) | 'filled' | 'outlined' | 'plain'
// variant: 'brand' (default) | 'danger'
// Uses HA's <ha-button> when registered (HA 2025.8+ API: appearance/variant).
export function button(label, opts = {}) {
  const { onClick, appearance = 'accent', variant = 'brand', size, icon, disabled = false, type = 'button' } = opts;
  if (hasHa('ha-button')) {
    const b = el('ha-button', { appearance, variant, size, onclick: onClick, type },
      icon ? mdi(icon, { slot: 'start', style: 'width:18px;height:18px;fill:currentColor' }) : null, label);
    b.disabled = disabled;
    return b;
  }
  return el('button', { class: 'hpk-btn', type, disabled, onclick: onClick,
    dataset: size ? { appearance, variant, size } : { appearance, variant } }, icon ? mdi(icon) : null, label);
}
