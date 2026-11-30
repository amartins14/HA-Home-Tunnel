// Shared overlay plumbing for the kit's own pop-ups (menus, pickers, dialogs).
// Rule: never use browser/OS pop-ups. Everything here is drawn by the kit inside the
// app's shadow root and styled with HA theme variables.
import { el } from '../core/el.js';
import { v, rgb } from '../theme/tokens.js';

export const overlayCss = /* css */ `
.hpk-scrim{position:fixed;inset:0;z-index:999;background:transparent}
.hpk-scrim.dim{background:rgba(0,0,0,.32);backdrop-filter:var(--ha-dialog-scrim-backdrop-filter, brightness(68%))}
.hpk-menu{position:fixed;z-index:1000;background:${v('card-background-color')};color:${v('primary-text-color')};border:1px solid ${v('divider-color')};border-radius:${v('ha-border-radius-md')};box-shadow:0 8px 24px rgba(0,0,0,.3);padding:${v('ha-space-1')} 0;max-height:min(360px,60vh);overflow:auto;min-width:180px;box-sizing:border-box}
.hpk-menu button{display:flex;flex-direction:column;align-items:flex-start;justify-content:center;width:100%;border:0;background:none;color:inherit;font:inherit;text-align:left;padding:${v('ha-space-2')} ${v('ha-space-4')};cursor:pointer;min-height:44px}
.hpk-menu button:hover,.hpk-menu button:focus{background:${v('secondary-background-color')};outline:none}
.hpk-menu button[aria-selected=true]{color:${v('primary-color')};font-weight:${v('ha-font-weight-medium')}}
.hpk-menu button small{color:${v('secondary-text-color')};font-size:${v('ha-font-size-s')};font-weight:${v('ha-font-weight-normal')}}
@media (max-width:600px){.hpk-menu.sheet{left:0!important;right:0!important;bottom:0!important;top:auto!important;width:100%!important;max-width:none!important;border-radius:${v('ha-dialog-border-radius')} ${v('ha-dialog-border-radius')} 0 0;max-height:70vh;padding-bottom:${v('ha-space-4')}}}
.hpk-dialog{position:fixed;z-index:1000;left:50%;top:50%;transform:translate(-50%,-50%);width:min(380px,calc(100vw - 32px));max-height:calc(100vh - 32px);overflow:auto;box-sizing:border-box;background:${v('ha-dialog-surface-background')};color:${v('primary-text-color')};border-radius:${v('ha-dialog-border-radius')};box-shadow:0 12px 40px rgba(0,0,0,.4);padding:${v('ha-space-5')} ${v('ha-space-6')}}
.hpk-dialog h2{margin:0 0 ${v('ha-space-3')};font-size:${v('ha-font-size-xl')};font-weight:${v('ha-font-weight-normal')}}
.hpk-dialog .hpk-actions{display:flex;justify-content:flex-end;gap:${v('ha-space-2')};margin-top:${v('ha-space-4')};flex-wrap:wrap}
.hpk-dd{font:inherit;color:${v('primary-text-color')};background:${v('input-fill-color')};border:1px solid ${v('divider-color')};border-radius:${v('ha-border-radius-md')};min-height:44px;box-sizing:border-box;width:100%}
.hpk-dd{padding:${v('ha-space-2')} ${v('ha-space-2')} ${v('ha-space-2')} ${v('ha-space-3')};display:inline-flex;align-items:center;gap:${v('ha-space-2')};cursor:pointer;max-width:100%;text-align:left}
.hpk-dd>span:not(.hpk-swatch){flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hpk-dd>span.ph{color:${v('secondary-text-color')}}
.hpk-dd svg{width:20px;height:20px;fill:${v('secondary-text-color')};flex:none}
.hpk-dd:disabled{opacity:.5;cursor:default}
.hpk-dd:focus-visible,.hpk-menu button:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:1px}
.hpk-ibtn{display:inline-grid;place-items:center;width:40px;height:40px;border:0;border-radius:50%;background:none;color:inherit;cursor:pointer;padding:0}
.hpk-ibtn:hover{background:${v('secondary-background-color')}}
.hpk-ibtn:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:1px}
.hpk-ibtn svg{width:22px;height:22px;fill:currentColor}
.hpk-ibtn:disabled{opacity:.4;cursor:default;background:none}
`;

let open = null;

// Close whatever kit overlay is open.
export function closeOverlay() {
  if (!open) return;
  const { nodes, back, onClose, keydown } = open;
  open = null;
  removeEventListener('keydown', keydown, true);
  nodes.forEach((n) => n.remove());
  onClose?.();
  back?.focus?.({ preventScroll: true });
}

// Show `panel` above a scrim. `anchor` is an element in the app's shadow root (or the
// shadow root itself, or the document); the overlay is appended there so the app's kit
// CSS applies. Escape or a scrim tap closes it; focus returns to the anchor or to what
// had focus before. `modal` keeps Tab inside the panel.
export function openOverlay(anchor, panel, { dim = false, onClose, modal = false } = {}) {
  closeOverlay();
  const root = anchor instanceof ShadowRoot || anchor instanceof Document ? anchor : anchor.getRootNode();
  const back = anchor.focus ? anchor : (root.activeElement || document.activeElement);
  const scrim = el('div', { class: ['hpk-scrim', dim && 'dim'], onclick: closeOverlay });
  const keydown = (e) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeOverlay(); return; }
    if (modal && e.key === 'Tab') {
      const items = [...panel.querySelectorAll('button:not([disabled]),[tabindex="0"],input,textarea,ha-button')];
      if (!items.length) return;
      const at = items.indexOf(root.activeElement);
      const next = e.shiftKey ? (at <= 0 ? items.length - 1 : at - 1) : (at === items.length - 1 ? 0 : at + 1);
      e.preventDefault();
      items[next].focus();
    }
  };
  addEventListener('keydown', keydown, true);
  (root instanceof ShadowRoot ? root : document.body).append(scrim, panel);
  open = { nodes: [scrim, panel], back, onClose, keydown };
  return closeOverlay;
}

// Position a floating panel under (or above) its anchor, kept on screen.
export function placeNear(panel, anchor, minWidth = 180) {
  const r = anchor.getBoundingClientRect();
  const width = Math.max(minWidth, r.width);
  const left = r.left + width > innerWidth - 8 ? Math.max(8, r.left + r.width - width) : Math.max(8, r.left);
  Object.assign(panel.style, { left: `${left}px`, minWidth: `${width}px`, maxWidth: 'calc(100vw - 16px)' });
  if (r.bottom < innerHeight * 0.6) panel.style.top = `${r.bottom + 4}px`;
  else panel.style.bottom = `${innerHeight - r.top + 4}px`;
}
