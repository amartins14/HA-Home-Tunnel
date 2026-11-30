// Themed date / time / date-and-time picker. Replaces native
// input type=date/time/datetime-local (rule: no browser or OS pop-ups).
//   dateTimeField({mode: 'datetime'|'date'|'time', value, onChange, label, placeholder, disabled})
// Values use HA's selector formats: date 'YYYY-MM-DD', time 'HH:MM:SS',
// datetime 'YYYY-MM-DD HH:MM:SS'. '' means empty.
import { el, mdi } from '../core/el.js';
import { openOverlay, closeOverlay } from './overlay.js';
import { button } from './card.js';
import { v, rgb } from '../theme/tokens.js';

const ICON = {
  calendar: 'M19,19H5V8H19M16,1V3H8V1H6V3H5C3.89,3 3,3.89 3,5V19A2,2 0 0,0 5,21H19A2,2 0 0,0 21,19V5C21,3.89 20.1,3 19,3H18V1M17,12H12V17H17V12Z',
  clock: 'M12,20A8,8 0 0,0 20,12A8,8 0 0,0 12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20M12,2A10,10 0 0,1 22,12A10,10 0 0,1 12,22C6.47,22 2,17.5 2,12A10,10 0 0,1 12,2M12.5,7V12.25L17,14.92L16.25,16.15L11,13V7H12.5Z',
  left: 'M15.41,16.58L10.83,12L15.41,7.41L14,6L8,12L14,18L15.41,16.58Z',
  right: 'M8.59,16.58L13.17,12L8.59,7.41L10,6L16,12L10,18L8.59,16.58Z',
  up: 'M7.41,15.41L12,10.83L16.59,15.41L18,14L12,8L6,14L7.41,15.41Z',
  down: 'M7.41,8.58L12,13.17L16.59,8.58L18,10L12,16L6,10L7.41,8.58Z',
};

export const dateTimeCss = /* css */ `
.hpk-month{display:flex;align-items:center;justify-content:space-between;gap:${v('ha-space-2')}}
.hpk-month strong{font-weight:${v('ha-font-weight-medium')}}
.hpk-cal{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;margin:${v('ha-space-2')} 0}
.hpk-cal span{font-size:${v('ha-font-size-s')};text-align:center;color:${v('secondary-text-color')};padding:${v('ha-space-1')} 0}
.hpk-cal button{font:inherit;border:0;background:none;color:inherit;border-radius:50%;aspect-ratio:1;cursor:pointer;min-height:36px;padding:0}
.hpk-cal button:hover{background:${v('secondary-background-color')}}
.hpk-cal button.today{box-shadow:inset 0 0 0 1px ${v('primary-color')}}
.hpk-cal button.picked{background:${v('primary-color')};color:${v('text-primary-color')}}
.hpk-cal button:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:1px}
.hpk-time{display:flex;align-items:center;justify-content:center;gap:${v('ha-space-2')};margin-top:${v('ha-space-2')}}
.hpk-spin{display:flex;flex-direction:column;align-items:center}
.hpk-spin input{width:56px;text-align:center;font:inherit;font-size:${v('ha-font-size-2xl')};color:${v('primary-text-color')};background:${v('input-fill-color')};border:1px solid ${v('divider-color')};border-radius:${v('ha-border-radius-md')};padding:6px 0;box-sizing:border-box}
.hpk-spin input:focus-visible{outline:2px solid ${v('primary-color')};outline-offset:1px}
.hpk-time>strong{font-size:${v('ha-font-size-2xl')}}
`;

const pad = (n) => String(n).padStart(2, '0');

function parse(mode, value) {
  if (!value) return null;
  if (mode === 'time') {
    const [h = 0, m = 0] = value.split(':').map(Number);
    const d = new Date(); d.setHours(h, m, 0, 0); return d;
  }
  const [date, time = '00:00'] = value.replace('T', ' ').split(' ');
  const [y, mo, da] = date.split('-').map(Number);
  const [h, mi] = time.split(':').map(Number);
  return new Date(y, mo - 1, da, h || 0, mi || 0);
}

function format(mode, d) {
  const date = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const time = `${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
  return mode === 'date' ? date : mode === 'time' ? time : `${date} ${time}`;
}

function display(mode, d) {
  if (!d) return '';
  const t = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const day = d.toLocaleDateString([], { dateStyle: 'medium' });
  return mode === 'date' ? day : mode === 'time' ? t : `${day}, ${t}`;
}

// Monday-first weekday initials in the user's locale.
const WEEKDAYS = Array.from({ length: 7 }, (_, i) => new Date(2024, 0, 1 + i).toLocaleDateString([], { weekday: 'narrow' }));

function spinner(label, get, set, max) {
  const input = el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', 'aria-label': label, '.value': pad(get()),
    onchange: (e) => { set(Math.min(max, Math.max(0, parseInt(e.target.value, 10) || 0))); e.target.value = pad(get()); },
    onkeydown: (e) => { if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); step(e.key === 'ArrowUp' ? 1 : -1); } } });
  const step = (s) => { set((get() + s + max + 1) % (max + 1)); input.value = pad(get()); };
  return el('div', { class: 'hpk-spin' },
    el('button', { type: 'button', class: 'hpk-ibtn', 'aria-label': `${label} up`, onclick: () => step(1) }, mdi(ICON.up)),
    input,
    el('button', { type: 'button', class: 'hpk-ibtn', 'aria-label': `${label} down`, onclick: () => step(-1) }, mdi(ICON.down)));
}

function openPicker(anchor, mode, value, label, onPick) {
  const base = parse(mode, value) || (() => { const d = new Date(); d.setMinutes(0, 0, 0); return d; })();
  const o = { picked: value ? new Date(base) : null, view: new Date(base.getFullYear(), base.getMonth(), 1),
    hour: base.getHours(), minute: base.getMinutes() };
  const body = el('div');
  const drawCalendar = () => {
    const v = o.view;
    const first = (new Date(v.getFullYear(), v.getMonth(), 1).getDay() + 6) % 7;
    const days = new Date(v.getFullYear(), v.getMonth() + 1, 0).getDate();
    const same = (a, b) => a && b && a.toDateString() === b.toDateString();
    const shift = (n) => { o.view = new Date(v.getFullYear(), v.getMonth() + n, 1); drawCalendar(); };
    body.replaceChildren(
      el('div', { class: 'hpk-month' },
        el('button', { type: 'button', class: 'hpk-ibtn', 'aria-label': 'Previous month', onclick: () => shift(-1) }, mdi(ICON.left)),
        el('strong', null, v.toLocaleDateString([], { month: 'long', year: 'numeric' })),
        el('button', { type: 'button', class: 'hpk-ibtn', 'aria-label': 'Next month', onclick: () => shift(1) }, mdi(ICON.right))),
      el('div', { class: 'hpk-cal' },
        WEEKDAYS.map((d) => el('span', null, d)),
        Array.from({ length: first }, () => el('span')),
        Array.from({ length: days }, (_, i) => {
          const date = new Date(v.getFullYear(), v.getMonth(), i + 1);
          return el('button', { type: 'button', class: [same(date, new Date()) && 'today', same(date, o.picked) && 'picked'],
            'aria-pressed': String(!!same(date, o.picked)), 'aria-label': date.toLocaleDateString([], { dateStyle: 'full' }),
            onclick: () => { o.picked = date; drawCalendar(); } }, String(i + 1));
        })));
  };
  if (mode !== 'time') drawCalendar();
  const time = mode === 'date' ? null : el('div', { class: 'hpk-time' },
    spinner('Hour', () => o.hour, (n) => { o.hour = n; }, 23), el('strong', null, ':'),
    spinner('Minute', () => o.minute, (n) => { o.minute = n; }, 59));
  const finish = () => {
    const d = o.picked || base;
    closeOverlay();
    onPick(format(mode, new Date(d.getFullYear(), d.getMonth(), d.getDate(), o.hour, o.minute)));
  };
  const dialog = el('div', { class: 'hpk-dialog', role: 'dialog', 'aria-modal': 'true', 'aria-label': label },
    el('h2', null, label), body, time,
    el('div', { class: 'hpk-actions' },
      button('Clear', { appearance: 'plain', onClick: () => { closeOverlay(); onPick(''); } }),
      button('Cancel', { appearance: 'plain', onClick: closeOverlay }),
      button('Done', { onClick: finish })));
  openOverlay(anchor, dialog, { dim: true });
  dialog.querySelector('.picked, input, button')?.focus({ preventScroll: true });
}

export function dateTimeField({ mode = 'datetime', value = '', onChange, label = 'Date', placeholder, disabled = false } = {}) {
  let current = value;
  const text = el('span');
  const show = () => {
    const d = parse(mode, current);
    text.textContent = d ? display(mode, d) : (placeholder || (mode === 'time' ? 'Pick a time' : 'Pick a date'));
    text.className = d ? '' : 'ph';
  };
  show();
  const btn = el('button', { type: 'button', class: 'hpk-dd', 'aria-haspopup': 'dialog', 'aria-label': label, disabled,
    onclick: () => openPicker(btn, mode, current, label, (v) => { current = v; show(); onChange?.(v); }) },
  text, mdi(mode === 'time' ? ICON.clock : ICON.calendar));
  return btn;
}
