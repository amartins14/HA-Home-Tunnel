// el() / svg(): the DOM helpers all four apps already use, unified.
// el('div', {class: 'card', onclick: fn, style: {gap: '8px'}}, child, 'text', [more])
// - attrs starting with "on" become listeners; `class` (string or array), `style`
//   (object or string), `dataset` (object) and `.prop` (sets a property, e.g.
//   '.hass': hass) are special.
// - null / false / undefined children are skipped; arrays are flattened.

const SVG_NS = 'http://www.w3.org/2000/svg';

function apply(node, attrs) {
  if (!attrs) return node;
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') node.setAttribute('class', Array.isArray(v) ? v.filter(Boolean).join(' ') : v);
    else if (k === 'style' && typeof v === 'object') Object.assign(node.style, v);
    else if (k === 'dataset') Object.assign(node.dataset, v);
    else if (k.startsWith('.')) node[k.slice(1)] = v;
    else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2).toLowerCase(), v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  return node;
}

function append(node, children) {
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

export function el(tag, attrs, ...children) {
  return append(apply(document.createElement(tag), attrs), children);
}

export function svg(tag, attrs, ...children) {
  return append(apply(document.createElementNS(SVG_NS, tag), attrs), children);
}

// Inline an MDI path (HA's icon set) as an <svg>. Use when ha-icon is unavailable
// (ingress iframe) or when a spec requires a fixed inline icon.
export function mdi(path, attrs = {}) {
  return svg('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true', ...attrs }, svg('path', { d: path }));
}
