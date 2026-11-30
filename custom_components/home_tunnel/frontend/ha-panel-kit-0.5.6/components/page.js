// The page frame and small HA pieces: icon, iconButton, menuButton, backButton, tabs, page.
// Inside HA's frontend they are HA's own elements (ha-icon, ha-icon-button, ha-menu-button,
// ha-icon-button-arrow-prev, ha-tab-group, ha-top-app-bar-fixed: the header dashboards use).
// Elsewhere, plain elements styled with HA theme variables.
import { el, mdi } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';
import { button } from './card.js';

export const pageCss = /* css */ `
.hpk-page{display:flex;flex-direction:column;min-height:100%}
.hpk-bar{position:sticky;top:0;z-index:4;display:flex;flex-wrap:wrap;align-items:center;gap:${v('ha-space-1')};min-height:56px;padding:0 ${v('ha-space-1')};
  background:${v('app-header-background-color')};color:${v('app-header-text-color')};border-bottom:1px solid ${v('divider-color')};box-sizing:border-box}
.hpk-bar-title{flex:1;min-width:0;margin:0 ${v('ha-space-3')};font-size:${v('ha-font-size-xl')};font-weight:${v('ha-font-weight-normal')};overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hpk-bar-actions{display:flex;align-items:center}
.hpk-bar>.hpk-tabs{flex-basis:100%}
.hpk-icon{display:inline-block;width:24px;height:24px;fill:currentColor}
.hpk-tabs{display:flex;overflow-x:auto;scrollbar-width:none}
.hpk-tab{position:relative;flex:none;min-height:48px;padding:0 ${v('ha-space-4')};border:0;background:none;color:inherit;font:inherit;font-weight:${v('ha-font-weight-medium')};cursor:pointer;opacity:.75}
.hpk-tab[aria-selected=true]{opacity:1;color:${v('primary-color')};box-shadow:inset 0 -2px 0 ${v('primary-color')}}
.hpk-tab:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:-2px}
.hpk-tabdot{display:inline-block;width:8px;height:8px;margin-left:6px;border-radius:50%;background:${v('primary-color')};vertical-align:middle}
.hpk-tabwrap{display:block}
.hpk-fab{position:fixed;right:calc(16px + ${v('safe-area-inset-right')});bottom:calc(16px + ${v('safe-area-inset-bottom')});z-index:3;display:flex;gap:${v('ha-space-2')}}
.hpk-fab-space{height:calc(64px + ${v('safe-area-inset-bottom')})}
/* Tabs in the header row in place of the title, as HA's dashboards draw their view tabs (hui-root) */
.hpk-titletabs{display:block;height:${v('header-height')};margin-inline-start:calc(-1 * ${v('ha-space-6')});line-height:normal}
ha-top-app-bar-fixed[narrow] .hpk-titletabs{margin-inline-start:calc(-1 * ${v('ha-space-2')})}
.hpk-titletabs>ha-tab-group{height:100%;--ha-tab-indicator-color:${v('app-header-selection-bar-color')};
  --ha-tab-active-text-color:${v('app-header-text-color')};--ha-tab-track-color:transparent}
.hpk-titletabs>ha-tab-group::part(nav){padding:0}
.hpk-titletabs ha-tab-group-tab{--ha-tab-group-tab-height:${v('header-height')};height:${v('header-height')}}
.hpk-titletabs ha-tab-group-tab::part(base){padding-top:calc((${v('header-height')} - 20px) / 2)}
.hpk-titletabs>ha-tab-group::part(scroll-button){background:linear-gradient(90deg,${v('app-header-background-color')},transparent);z-index:1}
.hpk-titletabs>ha-tab-group::part(scroll-button-end){background:linear-gradient(270deg,${v('app-header-background-color')},transparent)}

`;

const BACK = 'M20,11V13H8L13.5,18.5L12.08,19.92L4.16,12L12.08,4.08L13.5,5.5L8,11H20Z';

// icon('mdi:lightbulb') -> ha-icon. Outside HA only an icon given as an MDI path can be
// drawn: icon('mdi:lightbulb', {path: LIGHTBULB_PATH}).
export function icon(name, { path, class: cls } = {}) {
  if (hasHa('ha-icon')) return el('ha-icon', { class: cls, icon: name });
  return path ? mdi(path, { class: ['hpk-icon', cls].filter(Boolean).join(' ') }) : el('span', { class: ['hpk-icon', cls] });
}

// iconButton({path, label, onClick, disabled, class}): path is an MDI path; label is the
// accessible name and tooltip.
export function iconButton({ path, label = '', onClick, disabled = false, class: cls } = {}) {
  if (hasHa('ha-icon-button')) {
    const b = el('ha-icon-button', { class: cls, onclick: onClick });
    Object.assign(b, { path, label, disabled });
    return b;
  }
  return el('button', { type: 'button', class: ['hpk-ibtn', cls], 'aria-label': label || null, disabled, onclick: onClick },
    path ? mdi(path) : null);
}

// menuButton(hass, narrow): HA's sidebar button for a panel's header. Null outside HA.
export function menuButton(hass, narrow) {
  if (!hasHa('ha-menu-button')) return null;
  const m = el('ha-menu-button');
  Object.assign(m, { hass, narrow }); // older HA versions read these; newer ones ignore them
  return m;
}

// backButton(onClick, label): HA's back arrow, as on HA's own sub-pages.
export function backButton(onClick, label = 'Back') {
  if (hasHa('ha-icon-button-arrow-prev')) {
    const b = el('ha-icon-button-arrow-prev', { onclick: (e) => { e.stopPropagation(); onClick?.(e); } });
    b.label = label;
    return b;
  }
  return iconButton({ path: BACK, label, onClick });
}

// tabs({tabs: [{id, label, badge}], value, onChange}): a row of tabs, HA's ha-tab-group.
// badge: true shows a dot (e.g. unsaved changes). Put it in page({tabs}): inside HA the tabs
// then sit in the header row in place of the title, as on HA's dashboards.
export function tabs({ tabs: list = [], value, onChange, label = '' } = {}) {
  let current = value;
  const content = (t) => [t.label, t.badge ? el('span', { class: 'hpk-tabdot', 'aria-label': typeof t.badge === 'string' ? t.badge : 'Changed' }) : null];
  if (hasHa('ha-tab-group') && hasHa('ha-tab-group-tab')) {
    const g = el('ha-tab-group', { 'aria-label': label || null },
      list.map((t) => {
        const tab = el('ha-tab-group-tab', { slot: 'nav', panel: String(t.id) }, content(t));
        tab.active = String(t.id) === String(current);
        return tab;
      }));
    g.active = current == null ? '' : String(current);
    g.addEventListener('wa-tab-show', (e) => {
      e.stopPropagation();
      const t = list.find((x) => String(x.id) === String(e.detail?.name));
      if (!t || String(t.id) === String(current)) return;
      current = t.id;
      onChange?.(t.id);
    });
    return g;
  }
  const row = el('div', { class: 'hpk-tabs', role: 'tablist', 'aria-label': label || null,
    onkeydown: (e) => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!d) return;
      const btns = [...row.children];
      btns[(btns.indexOf(e.target) + d + btns.length) % btns.length]?.focus();
      e.preventDefault();
    } },
  list.map((t) => el('button', { type: 'button', class: 'hpk-tab', role: 'tab', 'aria-selected': String(String(t.id) === String(current)),
    tabindex: String(t.id) === String(current) ? '0' : '-1',
    onclick: (e) => {
      if (String(t.id) === String(current)) return;
      current = t.id;
      for (const b of row.children) { const on = b === e.currentTarget; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; }
      onChange?.(t.id);
    } }, content(t))));
  return row;
}

// HA's custom-panel wrapper (ha-panel-custom) pads the panel by the screen insets (the
// notch and home bar), unless the panel was registered with handle_safe_area. HA's header
// (ha-top-app-bar-fixed) pads by them too, so the gap was doubled on phones. HA's own panels
// have no wrapper padding, so remove it and let the header handle the insets, as there.
function unpadPanel(node) {
  for (let n = node; n; n = n.parentNode || n.host) {
    if (n.localName !== 'ha-panel-custom') continue;
    for (const side of ['paddingTop', 'paddingBottom', 'paddingLeft', 'paddingRight']) {
      if (n.style[side].includes('safe-area')) n.style[side] = '0px';
    }
    return;
  }
}

// page({title, hass, narrow, actions, back, tabs, class}, ...content): a panel's whole page
// with HA's header bar: the sidebar button (or a back arrow when `back` is a function),
// the title, action buttons, an optional tab row (from tabs()) that stays under the bar,
// and the content scrolling below. With tabs, the tabs take the title's place in the header
// row, as HA's dashboards do (the title becomes their accessible name). Pass HA's `narrow`.
//
// To re-render without losing the scroll position, keep the element and call
//   pageEl.refresh({title, actions, back, tabs, narrow}, ...content)
// instead of building a new page(). Options left out keep their current value.
// pageEl.scrollToTop() scrolls the content back to the top (e.g. after a tab change).
export function page(opts = {}, ...content) {
  const real = hasHa('ha-top-app-bar-fixed');
  const node = real ? el('ha-top-app-bar-fixed', { class: opts.class }) : el('div', { class: ['hpk-page', opts.class] });
  let state = {};
  let restoring = 0; // the latest pending scroll restore; scrollToTop() cancels it
  node.refresh = (next = {}, ...items) => {
    state = { ...state, ...next };
    const { title = '', hass, narrow = false, actions, back, tabs: tabRow } = state;
    const nav = back ? backButton(back) : menuButton(hass, narrow);
    const nodes = (...xs) => xs.flat(Infinity).filter((x) => x != null && x !== false)
      .map((x) => (x instanceof Node ? x : document.createTextNode(String(x))));
    if (real) {
      node.narrow = !!narrow;
      // HA's elements in the new content draw a moment later, so the content can be briefly
      // too short and the browser clamps the scroll to the top. Put it back once drawn.
      const scroller = node.isConnected && node.scrollTarget !== window ? node.scrollTarget : null;
      const top = scroller?.scrollTop || 0;
      node.replaceChildren(...nodes(
        el('div', { slot: 'navigationIcon' }, nav),
        tabRow ? el('div', { slot: 'title', class: 'hpk-titletabs' }, tabRow) : el('div', { slot: 'title' }, title),
        actions?.length ? el('div', { slot: 'actionItems' }, actions) : null,
        items));
      if (tabRow && title && !tabRow.getAttribute('aria-label')) tabRow.setAttribute('aria-label', title);
      if (node.isConnected) unpadPanel(node);
      if (top) {
        const restore = ++restoring;
        const put = () => { if (restore === restoring && scroller.scrollTop !== top) scroller.scrollTop = top; };
        setTimeout(put, 0); // after HA's elements have drawn (they render in microtasks)
        setTimeout(put, 120); // and once more for slower ones
      }
    } else {
      node.replaceChildren(
        el('header', { class: 'hpk-bar' }, nav, el('h1', { class: 'hpk-bar-title' }, title),
          actions?.length ? el('div', { class: 'hpk-bar-actions' }, actions) : null, tabRow || null),
        el('div', null, items));
    }
    return node;
  };
  node.scrollToTop = () => {
    restoring++;
    // Inside HA the content scrolls in ha-top-app-bar-fixed's own scroller.
    const target = real ? node.scrollTarget : null;
    if (target && target !== window) target.scrollTop = 0;
    else node.scrollIntoView?.({ block: 'start' });
  };
  if (real) setTimeout(() => unpadPanel(node), 0); // once the app has put the page in place
  return node.refresh(opts, ...content);
}

// fab({label, icon, onClick}): the floating "Add" button at the bottom right, as HA's own
// list pages do it (a large ha-button). Put it last in the page content; it also leaves
// room at the bottom so it never covers the last item. icon: an MDI path.
export function fab({ label, icon: path = 'M19,13H13V19H11V13H5V11H11V5H13V11H19V13Z', onClick, disabled = false } = {}) {
  return [el('div', { class: 'hpk-fab-space' }), el('div', { class: 'hpk-fab' }, button(label, { size: 'l', icon: path, onClick, disabled }))];
}
