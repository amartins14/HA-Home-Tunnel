// "?" help icon + tooltip, exactly per the shared help-icon spec:
// 18px mdi:help-circle-outline, 40px tap area, label+icon inline-flex wrapper,
// one tooltip at a time, mouse/keyboard/touch behaviour, no title attributes.
// Only explanations go behind "?"; state (errors, counts, dates) stays visible as text.
import { el, mdi } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';

const HELP_PATH = 'M11,18H13V16H11V18M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,6A4,4 0 0,0 8,10H10A2,2 0 0,1 12,8A2,2 0 0,1 14,10C14,12 11,11.75 11,15H13C13,12.75 16,12.5 16,10A4,4 0 0,0 12,6Z';

export const helpCss = /* css */ `
.hl{display:inline-flex;align-items:center;gap:6px;max-width:100%;vertical-align:top}
.hl>span{min-width:0}
.help{position:relative;flex:none;display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;padding:0;margin:0;border:0;border-radius:50%;background:none;color:${v('secondary-text-color')};cursor:pointer;-webkit-tap-highlight-color:transparent}
.help svg{display:block;width:18px;height:18px;fill:currentColor}
.help::after{content:'';position:absolute;inset:-11px}
.help:hover{color:${v('primary-color')}}
.help:focus-visible{color:${v('primary-color')};outline:2px solid ${v('primary-color')};outline-offset:2px}
.tip{position:fixed;z-index:1000;pointer-events:none;width:min(300px,calc(100vw - 16px));box-sizing:border-box;padding:12px 14px;background:${v('card-background-color')};color:${v('primary-text-color')};border:1px solid ${v('divider-color')};border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.3);font-size:14px;line-height:1.45}
.hpk-tipwrap{display:contents}
`;

let tip = null;
let touch = false;
let onHide = null;

// Whether a tooltip is showing (apps defer live re-renders while one is open).
export const tipShown = () => !!tip;
// Run fn after a tooltip closes (e.g. to do a deferred re-render). One handler per page.
export function onTipHide(fn) { onHide = fn; }

// Hide the open tooltip. Call at the start of every render.
export function hideTip() {
  if (!tip) return;
  tip.off?.();
  tip.node.remove();
  tip = null;
  onHide?.();
}

function showTip(btn, text, root) {
  hideTip();
  const r = btn.getBoundingClientRect();
  const w = Math.min(300, innerWidth - 16);
  const n = el('div', { class: 'tip', role: 'tooltip' }, text);
  n.style.left = Math.max(8, Math.min(r.left - 12, innerWidth - w - 8)) + 'px';
  if (r.bottom < innerHeight * 0.6) n.style.top = (r.bottom + 8) + 'px';
  else n.style.bottom = (innerHeight - r.top + 8) + 'px';
  // Into the app's shadow root; on a plain page (no shadow DOM), into <body>.
  const target = root || btn.getRootNode();
  (target instanceof ShadowRoot ? target : document.body).append(n);
  tip = { btn, node: n };
}

function wireHelp(btn, text, root) {
  btn.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') showTip(btn, text, root); });
  btn.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') hideTip(); });
  btn.addEventListener('focus', () => { if (!touch) showTip(btn, text, root); });
  btn.addEventListener('blur', () => { if (!touch) hideTip(); });
  btn.addEventListener('pointerdown', (e) => { touch = e.pointerType !== 'mouse'; });
  btn.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!touch) return;
    if (tip?.btn === btn) { hideTip(); return; }
    showTip(btn, text, root);
    const close = (ev) => { if (!ev.composedPath().includes(btn)) hideTip(); };
    // A scroll inside a shadow root never reaches window, so also close on the finger or
    // wheel movement that starts a scroll (those do), and on scrolls in the app's own root.
    const moved = () => hideTip();
    const rootNode = btn.getRootNode();
    const events = [['pointerdown', close], ['scroll', moved], ['touchmove', moved], ['wheel', moved]];
    tip.off = () => {
      for (const [n, f] of events) removeEventListener(n, f, true);
      if (rootNode !== document) rootNode.removeEventListener('scroll', moved, true);
    };
    setTimeout(() => {
      if (tip?.btn !== btn) return;
      for (const [n, f] of events) addEventListener(n, f, { capture: true, passive: true });
      if (rootNode !== document) rootNode.addEventListener('scroll', moved, { capture: true, passive: true });
    }, 0);
  });
}

// tooltip(target, text, {placement}): a hover/focus tooltip on any element, in place of a
// `title` attribute (a browser tooltip). Inside HA it is HA's own ha-tooltip. Returns a
// wrapper holding the target and its tooltip; put the wrapper where the target would go.
let tipIds = 0;
export function tooltip(target, text, { placement = 'top' } = {}) {
  if (hasHa('ha-tooltip')) {
    if (!target.id) target.id = `hpk-tip-${++tipIds}`;
    const t = el('ha-tooltip', { for: target.id, placement }, text);
    return el('span', { class: 'hpk-tipwrap' }, target, t);
  }
  target.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') showTip(target, text); });
  target.addEventListener('pointerleave', () => { if (tip?.btn === target) hideTip(); });
  target.addEventListener('focus', () => showTip(target, text));
  target.addEventListener('blur', () => { if (tip?.btn === target) hideTip(); });
  if (!target.getAttribute('aria-label') && !target.textContent.trim()) target.setAttribute('aria-label', text);
  return el('span', { class: 'hpk-tipwrap' }, target);
}

// Just the "?" button, for places without a visible label (about: what it explains).
export function helpIcon(text, about = 'this', root) {
  const btn = el('button', { type: 'button', class: 'help', 'aria-label': `About ${about}`, 'aria-description': text }, mdi(HELP_PATH));
  wireHelp(btn, text, root);
  return btn;
}

// Label followed by a "?" button. `label` may be a string or a node.
// `root`: where the tooltip is appended; defaults to the button's shadow root.
export function helpLabel(label, text, root) {
  const name = typeof label === 'string' ? label : label.textContent;
  const btn = el('button', { type: 'button', class: 'help', 'aria-label': `About ${name}`, 'aria-description': text },
    mdi(HELP_PATH));
  wireHelp(btn, text, root);
  return el('span', { class: 'hl' }, el('span', null, label), btn);
}
