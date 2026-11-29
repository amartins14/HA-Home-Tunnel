// ask(): a confirm dialog drawn with HA's dialog look and theme variables. Replaces
// window.confirm()/alert() (rule: no browser or OS pop-ups). Works inside HA's frontend
// and on an ingress page alike.
//
//   if (await ask(button, {title: 'Remove tablet?', text: '…', confirm: 'Remove', danger: true})) …
//
// anchor: any element in the app's shadow root (the clicked button is ideal), or the
//   shadow root itself. The dialog is appended there; focus returns to it afterwards.
// opts:
//   title (required), text, items (list of strings or nodes, e.g. the changes to apply),
//   confirm ('OK'), cancel ('Cancel'; null for a notice with one button), danger (red confirm,
//   and Cancel gets focus first), check ({label, sub, checked}: an extra checkbox; its
//   `checked` is updated in place, so read it after the promise resolves).
// Resolves true when confirmed; false on Cancel, Escape or a tap outside.
import { el } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';
import { openOverlay, closeOverlay } from './overlay.js';
import { button } from './card.js';
import { checkbox } from './controls.js';

export const dialogCss = /* css */ `
.hpk-dialog p{margin:0 0 ${v('ha-space-2')};line-height:${v('ha-line-height-normal')};color:${v('secondary-text-color')}}
.hpk-dialog ul{margin:${v('ha-space-2')} 0 0;padding-left:${v('ha-space-5')};line-height:${v('ha-line-height-normal')}}
.hpk-dialog .hpk-dcheck{display:flex;gap:${v('ha-space-3')};align-items:flex-start;margin-top:${v('ha-space-4')};padding:${v('ha-space-3')};
  border-radius:${v('ha-border-radius-lg')};background:${v('secondary-background-color')};cursor:pointer}
.hpk-dialog .hpk-dcheck>.hpk-checkbox{margin-top:2px}
.hpk-dialog .hpk-dcheck small{display:block;color:${v('secondary-text-color')};font-size:${v('ha-font-size-s')}}
.hpk-hadialog p{margin:0 0 ${v('ha-space-2')};line-height:${v('ha-line-height-normal')};color:${v('secondary-text-color')}}
.hpk-hadialog ul{margin:${v('ha-space-2')} 0 0;padding-left:${v('ha-space-5')};line-height:${v('ha-line-height-normal')}}
.hpk-hadialog .hpk-dcheck{margin-top:${v('ha-space-4')};padding:${v('ha-space-3')};border-radius:${v('ha-border-radius-lg')};background:${v('secondary-background-color')}}
.hpk-hadialog .hpk-dcheck small{display:block;color:${v('secondary-text-color')};font-size:${v('ha-font-size-s')}}
`;

export function ask(anchor, opts = {}) {
  if (hasHa('ha-dialog')) return haAsk(anchor, opts);
  const { title, text, items, confirm = 'OK', cancel = 'Cancel', danger = false, check } = opts;
  return new Promise((resolve) => {
    let result = false;
    const done = (ok) => { result = ok; closeOverlay(); };
    const box = check ? checkbox({ checked: !!check.checked, label: check.label, onChange: (on) => { check.checked = on; } }) : null;
    const cancelBtn = cancel ? button(cancel, { appearance: 'plain', onClick: () => done(false) }) : null;
    const okBtn = button(confirm, { appearance: 'accent', variant: danger ? 'danger' : 'brand', onClick: () => done(true) });
    const dialog = el('div', { class: 'hpk-dialog', role: 'alertdialog', 'aria-modal': 'true', 'aria-label': title },
      el('h2', null, title),
      text ? el('p', null, text) : null,
      items?.length ? el('ul', null, items.map((i) => el('li', null, i))) : null,
      check ? el('div', { class: 'hpk-dcheck', onclick: () => box.click() }, box,
        el('span', null, check.label, check.sub ? el('small', null, check.sub) : null)) : null,
      el('div', { class: 'hpk-actions' }, cancelBtn, okBtn));
    openOverlay(anchor, dialog, { dim: true, modal: true, onClose: () => resolve(result) });
    setTimeout(() => ((danger && cancelBtn) || okBtn).focus?.({ preventScroll: true }), 0);
  });
}

// Inside HA's frontend: HA's own ha-dialog, with its header, footer and buttons.
function haAsk(anchor, opts) {
  const { title, text, items, confirm = 'OK', cancel = 'Cancel', danger = false, check } = opts;
  return new Promise((resolve) => {
    let result = false;
    const root = anchor instanceof ShadowRoot ? anchor
      : anchor instanceof Document ? anchor.body
      : anchor?.getRootNode?.() instanceof ShadowRoot ? anchor.getRootNode() : document.body;
    const returnTo = anchor instanceof Element ? anchor : null;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      dialog.remove();
      returnTo?.focus?.({ preventScroll: true });
      resolve(result);
    };
    // HA's dialog reports 'closed' after its closing animation; a hidden browser tab may
    // never run that animation, so finish anyway shortly after.
    const close = (ok) => { result = ok; dialog.open = false; setTimeout(finish, 1000); };
    const cancelBtn = cancel ? button(cancel, { appearance: 'plain', onClick: () => close(false) }) : null;
    const okBtn = button(confirm, { appearance: 'accent', variant: danger ? 'danger' : 'brand', onClick: () => close(true) });
    ((danger && cancelBtn) || okBtn).setAttribute('autofocus', '');
    const footer = hasHa('ha-dialog-footer')
      ? el('ha-dialog-footer', { slot: 'footer' },
        cancelBtn ? el('span', { slot: 'secondaryAction' }, cancelBtn) : null, el('span', { slot: 'primaryAction' }, okBtn))
      : el('div', { slot: 'footer', class: 'hpk-actions' }, cancelBtn, okBtn);
    const dialog = el('ha-dialog', { class: 'hpk-hadialog', 'header-title': title, type: 'alert', width: 'small' },
      text ? el('p', null, text) : null,
      items?.length ? el('ul', null, items.map((i) => el('li', null, i))) : null,
      check ? el('div', { class: 'hpk-dcheck' }, checkbox({ checked: !!check.checked, label: check.label,
        text: el('span', null, check.label, check.sub ? el('small', null, check.sub) : null),
        onChange: (on) => { check.checked = on; } })) : null,
      footer);
    dialog.addEventListener('closed', finish);
    root.append(dialog);
    dialog.open = true;
  });
}
