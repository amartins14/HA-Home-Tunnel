// Responsive two-column layout. A container query (not a media query) decides, so it
// works the same in a full-width panel, beside HA's sidebar, and in an ingress iframe.
// Under 600px of available width it becomes one column.
// cols({side: 'sticky'|'plain'|false, ratio: '2fr 1fr'}, main, aside)
//   side 'sticky': the second column sticks to the top while the first scrolls
//   (an editor with a side summary). Without `side`, both columns are equal.
import { el } from '../core/el.js';
import { v, BREAKPOINT } from '../theme/tokens.js';

export const layoutCss = /* css */ `
.hpk-cols-wrap{container-type:inline-size;min-width:0}
.hpk-cols{display:grid;grid-template-columns:minmax(0,1fr);gap:${v('ha-space-4')};align-items:start}
.hpk-col{display:flex;flex-direction:column;gap:${v('ha-space-4')};min-width:0}
@container (min-width: ${BREAKPOINT}px){
  .hpk-cols{grid-template-columns:var(--cols-template)}
  .hpk-cols[data-side=sticky]>.hpk-col:last-child{position:sticky;top:${v('ha-space-4')}}
}
`;

export function cols(opts, ...columns) {
  if (opts instanceof Node || Array.isArray(opts)) { columns.unshift(opts); opts = {}; }
  const { side = false, ratio } = opts || {};
  const grid = el('div', { class: 'hpk-cols', dataset: side ? { side } : undefined },
    columns.map((c) => el('div', { class: 'hpk-col' }, c)));
  grid.style.setProperty('--cols-template', ratio || (side ? 'minmax(0,3fr) minmax(0,2fr)' : 'minmax(0,1fr) minmax(0,1fr)'));
  return el('div', { class: 'hpk-cols-wrap' }, grid);
}
