// chart({data, options, height}): HA's own chart (ha-chart-base, the ECharts chart behind
// its History page and graph cards), so charts follow the theme the way HA's do.
//   data: ECharts series, e.g. [{type: 'line', name: 'Requests', data: [[time, value], …]}]
//   options: ECharts options (axes, legend, tooltip…); leave colours to HA.
//   height: CSS height, e.g. '240px'.
// For values HA already records as entities a real graph card is better:
//   (await cardHelpers()).createCardElement({type: 'history-graph', entities: [...]})
// Outside HA there is no chart; a short note is shown instead.
import { el } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';

export const chartCss = /* css */ `
ha-chart-base.hpk-chart{display:block}
.hpk-nochart{display:grid;place-items:center;min-height:120px;color:${v('secondary-text-color')};font-size:${v('ha-font-size-s')};
  border:1px dashed ${v('divider-color')};border-radius:${v('ha-border-radius-md')}}
`;

export function chart({ data = [], options, height = '240px', class: cls } = {}) {
  if (hasHa('ha-chart-base')) {
    const c = el('ha-chart-base', { class: ['hpk-chart', cls] });
    Object.assign(c, { data, options, height });
    return c;
  }
  return el('div', { class: ['hpk-nochart', cls], style: { height } }, 'Chart available inside Home Assistant');
}
