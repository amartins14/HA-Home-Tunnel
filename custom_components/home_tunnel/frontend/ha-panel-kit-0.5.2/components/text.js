// textField(): a text, password or multi-line field. Inside HA's frontend it is HA's own
// ha-input / ha-textarea; elsewhere a plain field styled with the same theme variables.
//
//   textField({label: 'Name', value: d.name, onChange: (v) => d.name = v})
//   textField({label: 'PIN', type: 'password', inputmode: 'numeric', maxlength: 8, …})
//   textField({label: 'Apps', multiline: true, rows: 2, …})
//
// opts: value, label (shown; also the accessible name), ariaLabel (accessible name when the
// label is shown elsewhere), type ('text' | 'password' | 'email' | 'url' | 'search' | 'tel'),
// multiline, rows, placeholder, hint, required, disabled, readonly, autocomplete, inputmode,
// maxlength, class, onInput(value) on every keystroke, onChange(value) when committed.
import { el } from '../core/el.js';
import { hasHa } from '../core/context.js';
import { v } from '../theme/tokens.js';

export const textCss = /* css */ `
ha-input.hpk-hatext,ha-textarea.hpk-hatext{display:block;width:100%}
textarea.hpk-text{resize:vertical;line-height:${v('ha-line-height-normal')}}
`;

const TEXT_TYPES = new Set(['text', 'password', 'email', 'url', 'search', 'tel']);

export function textField(opts = {}) {
  const { value = '', label, ariaLabel, type = 'text', multiline = false, rows, placeholder, hint, required = false,
    disabled = false, readonly = false, autocomplete, inputmode, maxlength, class: cls, onInput, onChange } = opts;
  const kind = TEXT_TYPES.has(type) ? type : 'text';
  const tag = multiline ? 'ha-textarea' : 'ha-input';
  if (hasHa(tag)) {
    const node = el(tag, { class: ['hpk-hatext', cls], 'accessible-label': label ? null : ariaLabel || null,
      autocomplete: autocomplete || null, inputmode: inputmode || null });
    Object.assign(node, { value: value ?? '', disabled, readonly, required });
    if (label) node.label = label;
    if (hint) node.hint = hint;
    if (placeholder) node.placeholder = placeholder;
    if (maxlength) node.maxlength = Number(maxlength);
    if (multiline && rows) node.rows = Number(rows);
    if (!multiline) {
      node.type = kind;
      if (kind === 'password') node.passwordToggle = true;
    }
    node.addEventListener('input', () => onInput?.(node.value ?? ''));
    node.addEventListener('change', (e) => { e.stopPropagation(); onChange?.(node.value ?? ''); });
    return node;
  }
  const field = el(multiline ? 'textarea' : 'input', {
    class: 'hpk-text', type: multiline ? null : kind, rows: multiline ? String(rows || 3) : null,
    'aria-label': label || ariaLabel || null, placeholder: placeholder || null, autocomplete: autocomplete || null,
    inputmode: inputmode || null, maxlength: maxlength ? String(maxlength) : null, required, disabled, readonly,
    '.value': value ?? '',
    oninput: (e) => onInput?.(e.target.value),
    onchange: (e) => onChange?.(e.target.value),
  });
  return el('label', { class: ['hpk-field', cls] },
    label ? el('span', { class: 'hpk-label' }, label) : null, field,
    hint ? el('div', { class: 'hpk-helper' }, hint) : null);
}
