// Home Tunnel admin panel, built with real Home Assistant elements via ha-panel-kit.
// All data flows through the admin-only `home_tunnel/api` websocket proxy; the panel
// never contacts the add-on directly. Ported from the add-on's ingress dashboard,
// tab by tab — Overview is live; the others are being moved over.
import {
  adopt, kitCss, loadHa, el, page, tabs, card, button, switchToggle, icon,
  dropdown, numberField, textField, ask, helpLabel, toggleGroup, checkbox, iconButton,
} from './ha-panel-kit-0.5.5/index.js';

// [id, label, icon]: the icon (an MDI path) is shown in HA's bottom tab bar on phones.
const TABS = [
  ['overview', 'Overview', 'M13,3V9H21V3M13,21H21V11H13M3,21H11V15H3M3,13H11V3H3V13Z'],
  ['activity', 'Activity', 'M13.5,8H12V13L16.28,15.54L17,14.33L13.5,12.25V8M13,3A9,9 0 0,0 4,12H1L4.96,16.03L9,12H6A7,7 0 0,1 13,5A7,7 0 0,1 20,12A7,7 0 0,1 13,19C11.07,19 9.32,18.21 8.06,16.94L6.64,18.36C8.27,20 10.5,21 13,21A9,9 0 0,0 22,12A9,9 0 0,0 13,3Z'],
  ['security', 'Security', 'M12,1L3,5V11C3,16.55 6.84,21.74 12,23C17.16,21.74 21,16.55 21,11V5L12,1M10,17L6,13L7.41,11.59L10,14.17L16.59,7.58L18,9L10,17Z'],
  ['settings', 'Settings', 'M12,15.5A3.5,3.5 0 0,1 8.5,12A3.5,3.5 0 0,1 12,8.5A3.5,3.5 0 0,1 15.5,12A3.5,3.5 0 0,1 12,15.5M19.43,12.98C19.47,12.66 19.5,12.33 19.5,12C19.5,11.67 19.47,11.34 19.43,11L21.54,9.37C21.73,9.22 21.78,8.95 21.66,8.73L19.66,5.27C19.54,5.05 19.27,4.96 19.05,5.05L16.56,6.05C16.04,5.66 15.5,5.32 14.87,5.07L14.5,2.42C14.46,2.18 14.25,2 14,2H10C9.75,2 9.54,2.18 9.5,2.42L9.13,5.07C8.5,5.32 7.96,5.66 7.44,6.05L4.95,5.05C4.73,4.96 4.46,5.05 4.34,5.27L2.34,8.73C2.21,8.95 2.27,9.22 2.46,9.37L4.57,11C4.53,11.34 4.5,11.67 4.5,12C4.5,12.33 4.53,12.66 4.57,12.98L2.46,14.63C2.27,14.78 2.21,15.05 2.34,15.27L4.34,18.73C4.46,18.95 4.73,19.03 4.95,18.95L7.44,17.94C7.96,18.34 8.5,18.68 9.13,18.93L9.5,21.58C9.54,21.82 9.75,22 10,22H14C14.25,22 14.46,21.82 14.5,21.58L14.87,18.93C15.5,18.68 16.04,18.34 16.56,17.94L19.05,18.95C19.27,19.03 19.54,18.95 19.66,18.73L21.66,15.27C21.78,15.05 21.73,14.78 21.54,14.63L19.43,12.98Z'],
];

const SUPPORT_CSS = `
  .ht-wrap { max-width: 1100px; margin: 0 auto; padding: 16px; }
  .ht-cols2 { display: grid; gap: 12px; }
  @media (min-width: 1000px) { .ht-cols2 { grid-template-columns: 1fr 1fr; align-items: start; } }
  .ht-row { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); flex-wrap: wrap; }
  .ht-row:first-child { border-top: 0; }
  .ht-grow { flex: 1; min-width: 140px; }
  .ht-sub { font-size: 13px; color: var(--secondary-text-color); margin-top: 2px; line-height: 1.4; overflow-wrap: anywhere; }
  .ht-sub.warn { color: var(--warning-color); }
  .ht-sub.bad { color: var(--error-color); }
  .ht-value { font-weight: 500; text-align: right; overflow-wrap: anywhere; }
  .ht-mono { font-family: var(--code-font-family, monospace); }
  .ht-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 12px; }
  .ht-tile .ht-sub { margin: 0 0 4px; }
  .ht-tile b { font-size: 22px; font-weight: 500; }
  .ht-pill { display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px; border-radius: 999px; font-size: 13px; font-weight: 500; background: var(--secondary-background-color); }
  .ht-dot { width: 9px; height: 9px; border-radius: 50%; background: var(--disabled-color); flex: none; }
  .ht-dot.ok { background: var(--success-color); }
  .ht-dot.warn { background: var(--warning-color); }
  .ht-dot.bad { background: var(--error-color); }
  .ht-banner { margin: 0 0 12px; padding: 12px 16px; border-radius: 8px; font-size: 14px; }
  .ht-banner.ok { background: rgba(var(--rgb-success-color), .15); }
  .ht-banner.error { background: rgba(var(--rgb-error-color), .15); color: var(--error-color); }
  .ht-muted { color: var(--secondary-text-color); padding: 8px 0; }
  .ht-title { font-weight: 500; }
  .ht-cols2 > .ht-span2 { grid-column: 1 / -1; }
  .ht-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; align-items: center; }
  .ht-chip { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; padding: 2px 8px; border-radius: 999px; background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .ht-chip.ok { background: rgba(var(--rgb-success-color), .15); color: var(--success-color); }
  .ht-chip.bad { background: rgba(var(--rgb-error-color), .15); color: var(--error-color); }
  .ht-chip.info { background: rgba(var(--rgb-primary-color), .15); color: var(--primary-color); }
  .ht-chipx { border: 0; background: none; color: inherit; font: inherit; font-size: 14px; line-height: 1; padding: 0 0 0 4px; cursor: pointer; }
  .ht-cc { display: inline-block; min-width: 22px; padding: 0 3px; border-radius: 4px; border: 1px solid currentColor; font-family: var(--code-font-family, monospace); font-size: 11px; font-weight: 600; text-align: center; }
  .ht-count { font-weight: 600; margin-left: 2px; }
  .ht-more { border-top: 1px solid var(--divider-color); }
  .ht-morehead { display: flex; align-items: center; gap: 12px; width: 100%; background: none; border: 0; color: inherit; font: inherit; text-align: left; padding: 10px 0; cursor: pointer; }
  .ht-caret { color: var(--secondary-text-color); }
  .ht-morebody { padding: 0 0 10px; }
  .ht-link { color: var(--primary-color); text-decoration: none; }
  .ht-toolbar { display: flex; flex-direction: column; gap: 10px; margin-bottom: 12px; }
  .ht-toolbar-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  .ht-rownowrap { flex-wrap: nowrap; }
  .ht-side { display: flex; align-items: center; gap: 8px; flex: none; }
  .ht-path { overflow-wrap: anywhere; }
  .ht-method { font-family: var(--code-font-family, monospace); font-size: 11px; font-weight: 600; min-width: 48px; text-align: center; }
  .ht-foot { padding: 12px 0 0; color: var(--secondary-text-color); font-size: 13px; }
  .ht-clickable { cursor: pointer; }
  .ht-clickable:hover { background: var(--secondary-background-color); border-radius: 8px; }
  .ht-overlay { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; justify-content: flex-end; z-index: 10; }
  .ht-slide { background: var(--card-background-color); width: min(460px, 100%); height: 100%; overflow-y: auto; box-shadow: -2px 0 12px rgba(0,0,0,.2); }
  .ht-slide-head { display: flex; align-items: center; gap: 8px; padding: 12px 16px; border-bottom: 1px solid var(--divider-color); position: sticky; top: 0; background: var(--card-background-color); }
  .ht-slide-body { padding: 8px 16px 24px; }
  .ht-kv { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 16px; padding: 12px 0; }
  .ht-kv .ht-title.bad { color: var(--error-color); }
  .ht-kv .ht-title.warn { color: var(--warning-color); }
  .ht-group { padding: 14px 0 4px; font-size: 13px; font-weight: 500; text-transform: uppercase; letter-spacing: .05em; color: var(--secondary-text-color); border-top: 1px solid var(--divider-color); margin-top: 8px; }
  .ht-code { display: block; margin: 8px 0; padding: 12px; border-radius: 8px; background: var(--secondary-background-color); font-family: var(--code-font-family, monospace); font-size: 13px; overflow-wrap: anywhere; user-select: all; }
  .ht-notice { display: flex; gap: 10px; align-items: flex-start; padding: 10px 0; border-top: 1px solid var(--divider-color); }
  .ht-notice:first-child { border-top: 0; }
`;

const BLOCK_DURATIONS = [
  ['60', '1 hour'], ['1440', '1 day'], ['10080', '1 week'], ['43200', '30 days'], ['', 'Until I unblock it'],
];
const COUNTRY_MODES = [['off', 'Off'], ['block', 'Block these'], ['allow', 'Only allow these']];
const TRAVEL_DAYS = [['1', '1 day'], ['3', '3 days'], ['7', '1 week'], ['14', '2 weeks'], ['30', '30 days'], ['90', '90 days']];
const COUNTRY_CODES = ('AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ ' +
  'CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF ' +
  'GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW ' +
  'KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL ' +
  'NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST ' +
  'SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW').split(' ');
let _regionNames = null;
try { _regionNames = new Intl.DisplayNames([navigator.language || 'en', 'en'], { type: 'region' }); } catch (err) { /* older browser */ }
const countryName = (code) => { try { return _regionNames?.of(code) || code; } catch (err) { return code; } };
const countryTag = (code) => (/^[A-Z]{2}$/.test(code || '') ? el('span', { class: 'ht-cc' }, code) : null);
const countriesReady = (s) => !!(s?.country_db?.available || s?.geolocation_enabled);
const NOTIFY_EVENTS = [
  ['offline', 'Tunnel offline', 'When the connector can’t reach the relay for 3 minutes, and when it’s back'],
  ['signin', 'New sign-in', 'When someone signs in from an address that never signed in before'],
  ['attention', 'Needs attention', 'Bursts of denied requests, server errors or dropped audit events'],
  ['blocked', 'Address blocked', 'When automatic lockdown blocks an address'],
  ['relay_update', 'Relay update', 'When a new relay release is published'],
  ['certificate', 'Certificate expiring', 'When the relay’s HTTPS certificate has less than 14 days left'],
];
const notifyLabel = (target) => (target === 'persistent_notification' ? 'Home Assistant bell' : target.replace(/^notify\./, 'Notify: '));
const CALLER_FILTERS = [['all', 'All'], ['authenticated', 'Signed in'], ['unknown', 'Unknown']];
const isIp = (value) => typeof value === 'string' && value && value !== 'unknown';
const statusTone = (code) => (code >= 500 ? 'bad' : code >= 400 ? 'warn' : code >= 300 ? 'info' : 'ok');
function cidrContains(cidr, ip) {
  if (!isIp(ip) || !cidr) return false;
  const [net, bits] = cidr.split('/');
  const parse = (value) => {
    if (value.includes(':')) {
      const [head, tail] = value.split('::');
      const h = head ? head.split(':') : [], t = tail != null ? (tail ? tail.split(':') : []) : [];
      if (tail == null && h.length !== 8) return null;
      const groups = tail == null ? h : [...h, ...Array(8 - h.length - t.length).fill('0'), ...t];
      return groups.map((g) => parseInt(g || '0', 16)).flatMap((g) => [g >> 8, g & 255]);
    }
    const parts = value.split('.').map(Number);
    return parts.length === 4 ? parts : null;
  };
  const a = parse(net), b = parse(ip.replace(/^::ffff:(?=\d+\.)/i, ''));
  if (!a || !b || a.length !== b.length) return false;
  const prefix = bits == null ? a.length * 8 : Number(bits);
  for (let bit = 0; bit < prefix; bit++) {
    const mask = 0x80 >> (bit % 8);
    if ((a[bit >> 3] & mask) !== (b[bit >> 3] & mask)) return false;
  }
  return true;
}
function downloadCsv(name, header, rows) {
  const cell = (value) => {
    let text = value == null ? '' : String(value);
    if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
    return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const text = [header, ...rows].map((row) => row.map(cell).join(',')).join('\r\n') + '\r\n';
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }));
  const stamp = new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-');
  const link = el('a', { href: url, download: `home-tunnel-${name}-${stamp}.csv` });
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const nameList = (codes) => {
  const names = codes.map(countryName);
  return names.length <= 1 ? (names[0] || '') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
};

const num = (value) => (Number.isFinite(Number(value)) ? Number(value) : 0);
const plural = (n, word, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;
const fmt = (value, digits = 0) => num(value).toLocaleString([], { maximumFractionDigits: digits });
function ago(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const s = Math.round((Date.now() - date.getTime()) / 1000);
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  if (s < 7 * 86400) return `${Math.round(s / 86400)} d ago`;
  return date.toLocaleDateString([], { dateStyle: 'medium' });
}
const exact = (iso) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString([], { dateStyle: 'medium', timeStyle: 'medium' }); };
function duration(seconds) {
  seconds = Math.max(0, Math.round(num(seconds)));
  const d = Math.floor(seconds / 86400), h = Math.floor((seconds % 86400) / 3600), m = Math.floor((seconds % 3600) / 60);
  if (d) return h ? `${d} d ${h} h` : `${d} d`;
  if (h) return m ? `${h} h ${m} min` : `${h} h`;
  if (m) return `${m} min`;
  return `${seconds} s`;
}
function until(epoch) {
  if (!epoch) return 'until you unblock it';
  const left = epoch * 1000 - Date.now();
  if (left <= 0) return 'expiring';
  return `for ${duration(left / 1000)} more`;
}

class HomeTunnelPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._ready = false;
    this._booting = false;
    this._timer = null;
    this._state = {
      tab: (location.hash.slice(1) || 'overview'),
      status: null, telemetry: null, blocks: null, error: null, message: null, busy: false,
      blockCidr: '', blockMinutes: '1440', lockdownDraft: null, open: {},
      travelPick: '', travelDays: '7', targets: null, geoSaving: false,
      query: '', filter: 'all', callerShown: 25, view: 'callers', problems: false, caller: null,
      publicUrl: '', setupMessage: '',
    };
    if (!TABS.some(([id]) => id === this._state.tab)) this._state.tab = 'overview';
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._ready && !this._booting) this._boot();
  }
  set narrow(value) { this._narrow = value; if (this._ready) this._render(); }
  set route(value) { this._route = value; }
  set panel(value) { this._panel = value; }

  connectedCallback() { if (this._ready) this._startPolling(); }
  disconnectedCallback() { this._stopPolling(); }

  async _boot() {
    this._booting = true;
    adopt(this.shadowRoot, kitCss + SUPPORT_CSS);
    try { await loadHa(this._hass); } catch (err) { /* elements may already be registered */ }
    this._ready = true;
    this._render();
    await this._refresh();
    this._startPolling();
  }

  _startPolling() {
    this._stopPolling();
    this._timer = setInterval(() => this._refresh(), 10000);
  }
  _stopPolling() { if (this._timer) { clearInterval(this._timer); this._timer = null; } }

  async _api(method, path, body) {
    const message = { type: 'home_tunnel/api', method, path };
    if (body !== undefined) message.body = body;
    const result = await this._hass.connection.sendMessagePromise(message);
    return result.data;
  }

  async _refresh() {
    try {
      const [status, telemetry, blocks] = await Promise.all([
        this._api('GET', 'status'),
        this._api('GET', 'telemetry').catch(() => null),
        this._api('GET', 'blocks').catch(() => null),
      ]);
      this._state.status = status;
      this._state.telemetry = telemetry;
      this._state.blocks = blocks;
      this._state.error = null;
    } catch (err) {
      this._state.error = (err && err.message) || 'Could not reach Home Tunnel';
    }
    this._render();
  }

  _setTab(id) {
    this._state.tab = id;
    history.replaceState(null, '', `#${id}`);
    this._state.message = null;
    this._render();
  }

  _say(text, error = false) {
    this._state.message = text ? { text, error } : null;
    this._render();
    if (text && !error) setTimeout(() => { this._state.message = null; this._render(); }, 4000);
  }

  async _act(work, done) {
    this._state.busy = true; this._render();
    try {
      await work();
      if (done) this._say(done);
      await this._refresh();
    } catch (err) {
      this._say((err && err.message) || 'Something went wrong', true);
    } finally {
      this._state.busy = false; this._render();
    }
  }

  _render() {
    if (!this._ready) return;
    const st = this._state;
    // Preserve focus + caret across the full re-render (e.g. the Activity search box).
    const active = this.shadowRoot.activeElement;
    const focusKey = active?.closest?.('[data-focus]')?.getAttribute('data-focus');
    let caret = null;
    try { caret = active?.selectionStart; } catch (err) { /* not a text input */ }
    const body = [];

    if (st.message) {
      body.push(el('div', { class: `ht-banner ${st.message.error ? 'error' : 'ok'}` }, st.message.text));
    }
    if (!st.status) {
      body.push(card({ title: 'Home Tunnel' },
        el('div', { class: 'ht-muted' }, st.error ? `Couldn't load Home Tunnel: ${st.error}` : 'Loading…')));
    } else if (st.tab === 'overview') {
      body.push(...(st.status.paired ? this._overview() : this._setup()));
    } else if (st.tab === 'security') {
      body.push(...this._security());
    } else if (st.tab === 'settings') {
      body.push(...this._settings());
    } else if (st.tab === 'activity') {
      body.push(...this._activity());
    } else {
      body.push(card({ title: TABS.find(([id]) => id === st.tab)[1] },
        el('div', { class: 'ht-muted' }, 'This section is being moved to the new panel.')));
    }

    const tabRow = tabs({
      tabs: TABS.map(([id, label, icon]) => ({ id, label, icon })),
      value: st.tab,
      onChange: (id) => this._setTab(id),
      label: 'Home Tunnel sections',
    });
    const root = page(
      { title: 'Home Tunnel', hass: this._hass, narrow: this._narrow, tabs: tabRow },
      el('div', { class: 'ht-wrap' }, ...body),
    );
    const overlay = st.caller && st.status?.paired ? this._callerPanel() : null;
    this.shadowRoot.replaceChildren(...[root, overlay].filter(Boolean));
    if (focusKey) {
      const input = this.shadowRoot.querySelector(`[data-focus="${focusKey}"]`)?.querySelector('input, textarea, ha-input, ha-textfield');
      if (input) { input.focus?.(); try { if (caret != null) input.setSelectionRange?.(caret, caret); } catch (err) { /* ignore */ } }
    }
  }

  // ----- Overview -----
  _tunnelState() {
    const s = this._state.status;
    const m = this._state.telemetry?.available ? this._state.telemetry.metrics : null;
    if (!s) return { tone: '', title: 'Checking…' };
    if (!s.paired) return { tone: '', title: 'Not set up' };
    if (!s.connected) return { tone: 'bad', title: 'Connector offline' };
    if (!s.forwarding_enabled) return { tone: 'warn', title: 'Forwarding off' };
    if (m && m.public_reachable === false) return { tone: 'warn', title: 'Public check failing' };
    if (m && m.risk_status === 'attention') return { tone: 'warn', title: 'Online, needs attention' };
    return { tone: 'ok', title: 'Online' };
  }

  _overview() {
    const s = this._state.status;
    const m = this._state.telemetry?.available ? this._state.telemetry.metrics : null;
    const tunnel = this._tunnelState();

    const health = s.relay_health || {};
    const sync = this._state.blocks?.sync;
    const latestDev = /-dev(?:\.|$)/i.test(s.latest_relay_version || '');
    const forwardingSub = !s.connected && !s.forwarding_enabled ? 'Available once the connector is connected.'
      : s.forwarding_enabled && !s.connected ? 'On, but the connector is offline, so outside requests fail.'
      : s.forwarding_enabled ? 'On: the public URL reaches Home Assistant.'
      : 'Off: the relay answers, but nothing reaches Home Assistant.';
    const kv = (label, value, tone) => (value != null ? el('div', {}, el('div', { class: 'ht-sub', style: 'margin:0' }, label),
      el('div', { class: `ht-title ${tone || ''}` }, value)) : null);

    const statusCard = card({ title: tunnel.title },
      this._toggleRow(helpLabel('Forwarding', 'Lets the relay’s public URL reach Home Assistant. With it off, the relay still answers but nothing reaches Home Assistant.'),
        forwardingSub, !!s.forwarding_enabled,
        (on) => this._act(() => this._api('POST', on ? 'enable' : 'disable'), on ? 'Forwarding on.' : 'Forwarding off.'),
        this._state.busy || (!s.connected && !s.forwarding_enabled)),
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, 'Public URL'), el('div', { class: 'ht-sub ht-mono' }, s.relay_url || '—')),
        s.relay_url ? el('div', { class: 'ht-side' },
          button('Copy', { appearance: 'plain', onClick: () => this._copy(s.relay_url, 'Public URL') }),
          el('a', { class: 'ht-link', href: s.relay_url, target: '_blank', rel: 'noopener noreferrer' }, 'Open')) : null),
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, 'Versions'), el('div', { class: 'ht-sub' }, `Relay ${s.relay_version || '—'} · app ${s.home_tunnel_version || '—'}`))),
      m ? this._more('details', el('div', { class: 'ht-title' }, 'Connection details'),
        el('div', { class: 'ht-kv' },
          kv('Connector', s.connected ? 'Connected' : (s.error || 'Reconnecting…'), s.connected ? '' : 'bad'),
          kv('Public health check', m.public_reachable ? 'Passing' : s.forwarding_enabled ? 'Failing' : 'Paused', m.public_reachable || !s.forwarding_enabled ? '' : 'warn'),
          m.uptime_seconds != null ? kv('Uptime', duration(m.uptime_seconds)) : null,
          kv('Automatic reconnects', fmt(m.automatic_reconnects)),
          kv('Callers, last 15 min', fmt(m.unique_ips_15m)),
          kv('Signed-in sessions', fmt(m.authenticated_connections)),
          kv('Denied, last 5 min', fmt(m.denied_5m), num(m.denied_5m) >= 10 ? 'warn' : ''),
          kv('Server errors, last 5 min', fmt(m.failures_5m), num(m.failures_5m) >= 5 ? 'warn' : ''),
          kv('Audit log', m.audit_healthy === false ? 'Not writing' : 'OK', m.audit_healthy === false ? 'warn' : ''))) : null);

    const issues = Array.isArray(m?.risk_issues) ? m.risk_issues : [];
    const notices = [
      issues.length ? { title: 'Needs attention', sub: issues.join(' '), tone: 'warn', go: 'activity' } : null,
      health.certificate_error ? { title: health.certificate_error === 'not_trusted' ? 'The relay’s HTTPS certificate isn’t trusted' : 'Couldn’t check the relay’s HTTPS certificate',
        sub: health.certificate_error === 'not_trusted' ? 'Browsers will warn visitors. Renew or fix the certificate on the IIS host.' : 'The relay didn’t answer the last certificate check.', tone: 'bad' } : null,
      typeof health.certificate_days_left === 'number' && health.certificate_days_left < 14
        ? { title: health.certificate_days_left < 0 ? 'The relay’s HTTPS certificate has expired' : `The relay’s HTTPS certificate expires in ${plural(health.certificate_days_left, 'day')}`, sub: 'Renew it on the IIS host before it runs out.', tone: 'warn' } : null,
      sync && sync.ok === false && (this._state.blocks?.blocks || []).length ? { title: 'Blocked addresses aren’t enforced',
        sub: sync.error === 'relay_too_old' ? 'The relay is too old to enforce blocks. Update it to 0.5.0 or newer.' : 'The relay couldn’t be reached to update its block list. Retrying.', tone: 'warn' } : null,
      s.rotation_pending ? { title: 'Key rotation is finishing', sub: 'The relay hasn’t confirmed the new connector key yet. Both keys work until it does.', tone: 'warn' } : null,
      s.relay_update_available && !latestDev ? { title: `Relay ${s.latest_relay_version} is available`, sub: `Your relay runs ${s.relay_version}. It’s updated by hand on the IIS host.`, tone: 'info', go: 'settings' } : null,
    ].filter(Boolean);
    const noticeCard = notices.length ? card({ title: 'Notices' }, ...notices.map((n) => el('div', { class: 'ht-notice' },
      el('span', { class: `ht-dot ${n.tone === 'info' ? '' : n.tone}` }),
      el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, n.title), n.sub ? el('div', { class: 'ht-sub' }, n.sub) : null),
      n.go ? button(n.go === 'activity' ? 'Activity' : 'Details', { appearance: 'plain', onClick: () => this._setTab(n.go) }) : null))) : null;

    const cards = [];
    if (noticeCard) cards.push(noticeCard);
    cards.push(statusCard);
    if (m) {
      cards.push(card({ title: 'Traffic' },
        el('div', { class: 'ht-tiles' },
          this._tile('Requests', `${fmt(m.requests_per_minute, 1)}/min`),
          this._tile('Latency', `${fmt(m.recent_latency_ms)} ms`),
          this._tile('Denied and errors', `${fmt((m.denied_5m || 0) + (m.failures_5m || 0))}/5 min`),
          this._tile('Data out', `${fmt(m.http_kib_per_second, 1)} KiB/s`))));
    }
    return [el('div', { class: 'ht-cols2' }, ...cards)];
  }

  _tile(label, value) {
    return el('div', { class: 'ht-tile' },
      el('div', { class: 'ht-sub' }, label),
      el('b', {}, value));
  }

  _ask(text, opts = {}) {
    return ask(this.shadowRoot, {
      title: opts.title || 'Are you sure?', text, items: opts.items,
      confirm: opts.confirm || 'Continue', danger: opts.danger !== false,
    });
  }

  // ----- Security (blocks, automatic lockdown, country rule, travel) -----
  _security() {
    const cards = [this._blocks(), this._lockdown()];
    const auto = this._automatic();
    if (auto) cards.push(auto);
    const country = this._countryRule();
    country.classList?.add('ht-span2');
    cards.push(country);
    return [el('div', { class: 'ht-cols2' }, ...cards.filter(Boolean))];
  }

  _blockRow(row) {
    return el('div', { class: 'ht-row' },
      el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-mono' }, row.cidr),
        el('div', { class: 'ht-sub' }, [row.reason, until(row.until)].filter(Boolean).join(' · '))),
      button('Unblock', { appearance: 'plain', disabled: this._state.busy, onClick: () => this._unblock(row.cidr) }));
  }

  _blocks() {
    const rows = (this._state.blocks?.blocks || []).filter((r) => r.source === 'manual');
    const form = el('div', { class: 'ht-row', style: 'gap:8px;align-items:flex-end;flex-wrap:wrap' },
      el('div', { class: 'ht-grow', style: 'min-width:220px' }, textField({
        value: this._state.blockCidr, label: 'Address or range',
        placeholder: 'Block an address or range, e.g. 203.0.113.0/24',
        onInput: (v) => { this._state.blockCidr = v; },
      })),
      dropdown({ options: BLOCK_DURATIONS.map(([value, label]) => ({ value, label })), value: this._state.blockMinutes,
        label: 'Block for', onChange: (v) => { this._state.blockMinutes = v; } }),
      button('Block', { appearance: 'filled', disabled: this._state.busy,
        onClick: () => this._blockAddress(this._state.blockCidr.trim(), Number(this._state.blockMinutes) || null) }));
    return card({ title: rows.length ? `Blocked addresses · ${rows.length}` : 'Blocked addresses' },
      rows.length ? rows.map((r) => this._blockRow(r)) : el('div', { class: 'ht-muted' }, 'You haven’t blocked any addresses.'),
      form);
  }

  _automatic() {
    const rows = (this._state.blocks?.blocks || []).filter((r) => r.source === 'auto');
    if (!rows.length) return null;
    return card({ title: `Automatically blocked · ${rows.length}`,
      help: 'Automatic lockdown blocked these for a burst of denied requests or login attempts. Each clears when its time runs out; unblock one early here.' },
      rows.map((r) => this._blockRow(r)));
  }

  _lockdown() {
    const saved = this._state.status.lockdown || { enabled: false, denied: 20, logins: 15, minutes: 60 };
    const draft = this._state.lockdownDraft || (this._state.lockdownDraft = { ...saved });
    const rows = [
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' },
          helpLabel('Automatic lockdown', 'Signed-in addresses are never blocked automatically. This stands in for Home Assistant’s own IP ban, which can’t see real visitor addresses behind the tunnel.'),
          el('div', { class: 'ht-sub' }, saved.enabled
            ? `Blocks an address for ${duration(num(saved.minutes) * 60)} after ${saved.denied} denied answers or ${saved.logins} logins in 10 minutes.`
            : 'Off: noisy addresses are only reported.')),
        switchToggle({ checked: !!saved.enabled, label: 'Automatic lockdown', disabled: this._state.busy,
          onChange: (on) => this._saveLockdown({ ...saved, enabled: on }) })),
    ];
    if (saved.enabled) {
      const open = !!this._state.open.lockdown;
      rows.push(el('div', { class: 'ht-row' },
        button(open ? 'Hide thresholds' : 'Change thresholds', { appearance: 'plain',
          onClick: () => { this._state.open.lockdown = !open; this._render(); } })));
      if (open) {
        const field = (key, label, min, max) => el('div', { style: 'min-width:150px' },
          el('div', { class: 'ht-sub', style: 'margin:0 0 4px' }, label),
          numberField({ value: num(draft[key]), min, max, step: 1, label, onChange: (v) => { draft[key] = v; } }));
        rows.push(el('div', { class: 'ht-row', style: 'gap:12px;flex-wrap:wrap' },
          field('denied', 'Denied answers in 10 min', 5, 1000),
          field('logins', 'Login attempts in 10 min', 5, 1000),
          field('minutes', 'Block for (minutes)', 5, 10080),
          button('Save', { appearance: 'filled', disabled: this._state.busy,
            onClick: () => this._saveLockdown({ ...saved, denied: num(draft.denied), logins: num(draft.logins), minutes: num(draft.minutes) }) })));
        rows.push(el('div', { class: 'ht-sub' }, 'A login takes 2 to 3 attempts, so 15 attempts is about 5 failed logins.'));
      }
    }
    return card({}, ...rows);
  }

  async _blockAddress(cidr, minutes) {
    if (!cidr) { this._say('Enter an address or range to block.', true); return; }
    await this._act(async () => {
      this._state.blocks = await this._api('POST', 'blocks', { cidr, minutes });
      this._state.blockCidr = '';
    }, `Blocked ${cidr}.`);
  }

  async _unblock(cidr) {
    await this._act(async () => { this._state.blocks = await this._api('POST', 'blocks/remove', { cidr }); }, `Unblocked ${cidr}.`);
  }

  async _saveLockdown(value) {
    await this._act(async () => { await this._api('POST', 'settings', { lockdown: value }); this._state.lockdownDraft = null; }, 'Lockdown settings saved.');
  }

  // ----- Country rule + travel -----
  _countryRule() {
    const s = this._state.status;
    const c = s.countries || { mode: 'off', codes: [], minutes: 43200 };
    const help = 'Checks each request’s country as it arrives and denies it right away. It never adds per-address blocks, and uses the offline country database.';
    if (!countriesReady(s)) {
      return card({ title: 'Country rule', help },
        el('div', { class: 'ht-muted' }, 'Starts working once the country database has downloaded. Its status is in Settings.'));
    }
    const allow = c.mode === 'allow';
    const m = this._state.telemetry?.available ? this._state.telemetry.metrics : null;
    const counts = m?.country_denial_counts || {};
    const totalDenied = num(m?.country_denied_total);
    const summary = c.mode === 'off' ? 'Off. Nothing is blocked by country.'
      : !c.codes.length ? 'Add the countries to block.'
      : c.mode === 'block' ? `Blocking ${nameList(c.codes)}. Every other country gets through.`
      : `Only ${nameList(c.codes)} ${c.codes.length === 1 ? 'gets' : 'get'} through. Every other country is blocked.`;
    const listLabel = allow ? 'Allowed countries' : c.mode === 'block' ? 'Blocked countries' : 'Saved countries, not applied while the rule is off';
    const effectText = c.mode === 'off' ? null
      : totalDenied ? `${fmt(totalDenied)} ${totalDenied === 1 ? 'request' : 'requests'} blocked by this rule since the app started.`
      : 'No requests have been blocked by this rule yet.';
    const add = (code) => { if (code) this._saveCountries({ ...c, codes: [...c.codes, code] }); };
    const available = COUNTRY_CODES.filter((code) => !c.codes.includes(code))
      .map((code) => ({ value: code, label: `${countryName(code)} (${code})` }))
      .sort((a, b) => a.label.localeCompare(b.label));
    const chips = c.codes.map((code) => el('span', { class: `ht-chip ${allow ? 'ok' : c.mode === 'block' ? 'bad' : ''}` },
      countryTag(code), countryName(code),
      (!allow && counts[code]) ? el('span', { class: 'ht-count' }, fmt(counts[code])) : null,
      el('button', { class: 'ht-chipx', type: 'button', 'aria-label': `Remove ${countryName(code)}`, disabled: this._state.busy, onClick: () => this._removeCountry(c, code) }, '×')));
    return card({ title: 'Country rule', help },
      el('div', { class: 'ht-sub', style: 'padding:0 0 8px' }, summary),
      el('div', { class: 'ht-row' }, toggleGroup({
        options: COUNTRY_MODES.map(([value, label]) => ({ value, label })),
        value: c.mode, disabled: this._state.busy, label: 'Country rule', onChange: (mode) => this._switchMode(c, mode),
      })),
      el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-sub', style: 'margin:0 0 6px' }, listLabel),
        el('div', { class: 'ht-chips' }, ...chips,
          dropdown({ options: available, value: '', disabled: this._state.busy,
            placeholder: allow ? '+ Allow a country' : c.mode === 'block' ? '+ Block a country' : '+ Add a country', onChange: add })),
        effectText ? el('div', { class: 'ht-sub', style: 'margin-top:8px' }, effectText) : null)),
      c.mode !== 'off' ? this._travel() : null);
  }

  async _switchMode(c, mode) {
    if (mode === c.mode) return;
    if (mode === 'allow' && !c.codes.length) { this._say('Add the countries to allow first, then pick Only allow these.', true); return; }
    await this._saveCountries({ ...c, mode });
  }

  async _removeCountry(c, code) {
    const codes = c.codes.filter((x) => x !== code);
    if (c.mode === 'allow' && !codes.length) {
      if (!await this._ask(`${countryName(code)} is the only allowed country. Removing it turns the country rule off.`,
        { title: 'Turn the country rule off?', confirm: 'Remove' })) return;
      await this._saveCountries({ ...c, codes, mode: 'off' });
      return;
    }
    await this._saveCountries({ ...c, codes });
  }

  async _saveCountries(value) {
    // Note: the ingress dashboard also warned here when a change would block your own
    // country or signed-in callers; that needs the client geolocation cache, ported with Locations.
    await this._act(async () => { await this._api('POST', 'settings', { countries: value }); }, 'Country rule saved.');
  }

  _travel() {
    const travel = (this._state.status.travel || []).filter((t) => t.until * 1000 > Date.now());
    const options = COUNTRY_CODES.filter((code) => !travel.some((t) => t.code === code))
      .map((code) => ({ value: code, label: `${countryName(code)} (${code})` }))
      .sort((a, b) => a.label.localeCompare(b.label));
    const left = (t) => `${duration(t.until - Date.now() / 1000)} left`;
    return el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' },
      el('div', { class: 'ht-title' }, 'Travel mode'),
      el('div', { class: 'ht-sub' }, travel.length
        ? 'The rule doesn’t block these countries until their time runs out.'
        : 'Going away? Let a country through for a while; it turns itself off.'),
      travel.length ? el('div', { class: 'ht-chips' }, ...travel.map((t) => el('span', { class: 'ht-chip info' },
        countryTag(t.code), `${countryName(t.code)} · ${left(t)}`,
        el('button', { class: 'ht-chipx', type: 'button', 'aria-label': `End travel mode for ${countryName(t.code)}`, disabled: this._state.busy,
          onClick: () => this._saveTravel(travel.filter((x) => x.code !== t.code), `Travel mode for ${countryName(t.code)} ended.`) }, '×')))) : null,
      el('div', { class: 'ht-row', style: 'gap:8px;flex-wrap:wrap;border:0;padding:8px 0 0' },
        dropdown({ options, value: this._state.travelPick || '', placeholder: 'Pick a country…', disabled: this._state.busy, onChange: (v) => { this._state.travelPick = v; } }),
        dropdown({ options: TRAVEL_DAYS.map(([value, label]) => ({ value, label })), value: this._state.travelDays, label: 'For how long', disabled: this._state.busy, onChange: (v) => { this._state.travelDays = v; } }),
        button('Let through', { disabled: this._state.busy, onClick: () => this._letThrough(travel) }))));
  }

  _letThrough(travel) {
    const code = this._state.travelPick;
    if (!code) { this._say('Pick the country you’re going to.', true); return; }
    const until = Math.floor(Date.now() / 1000) + Number(this._state.travelDays) * 86400;
    this._state.travelPick = '';
    this._saveTravel([...travel.filter((t) => t.code !== code), { code, until }], `${countryName(code)} is let through.`);
  }

  async _saveTravel(travel, done) {
    await this._act(async () => { await this._api('POST', 'settings', { travel }); }, done);
  }

  // ----- shared row/collapsible helpers -----
  _more(key, heading, ...body) {
    const open = !!this._state.open[key];
    return el('div', { class: 'ht-more' },
      el('button', { class: 'ht-morehead', type: 'button', 'aria-expanded': String(open),
        onClick: () => { this._state.open[key] = !open; this._render(); } },
        el('div', { class: 'ht-grow' }, heading), el('span', { class: 'ht-caret' }, open ? '▾' : '▸')),
      ...(open ? [el('div', { class: 'ht-morebody' }, ...body.filter(Boolean))] : []));
  }

  _toggleRow(label, sub, checked, onChange, disabled) {
    return el('div', { class: 'ht-row' },
      el('div', { class: 'ht-grow' }, label, sub ? el('div', { class: 'ht-sub' }, sub) : null),
      switchToggle({ checked: !!checked, disabled, onChange }));
  }

  _factRow(title, value, sub, tone) {
    return el('div', { class: 'ht-row' },
      el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, title), sub ? el('div', { class: `ht-sub ${tone || ''}` }, sub) : null),
      el('div', { class: 'ht-value' }, value));
  }

  _chip(text, tone = '') { return el('span', { class: `ht-chip ${tone}` }, text); }

  // ----- Settings -----
  _settings() {
    return [el('div', { class: 'ht-cols2' }, this._relayCard(), this._notifications(), this._locations(), this._maintenance())];
  }

  _relayCard() {
    const s = this._state.status;
    const latestDev = /-dev(?:\.|$)/i.test(s.latest_relay_version || '');
    let status, tone;
    if (!s.relay_version) { status = s.paired ? 'Waiting for the relay to report its version' : 'Not paired'; tone = ''; }
    else if (!s.latest_relay_version) { status = 'Release information isn’t available yet'; tone = ''; }
    else if (latestDev) { status = `Development build ${s.latest_relay_version} is the latest`; tone = 'info'; }
    else if (s.relay_update_available) { status = `Update available: ${s.latest_relay_version}`; tone = 'warn'; }
    else { status = 'Up to date'; tone = 'ok'; }
    const health = s.relay_health || {};
    const cert = health.certificate_error === 'not_trusted' ? ['Not trusted by this system', 'bad']
      : health.certificate_error ? ['Couldn’t be checked', 'warn']
      : typeof health.certificate_days_left === 'number'
        ? [`Expires in ${plural(health.certificate_days_left, 'day')}`, health.certificate_days_left < 14 ? 'warn' : '']
        : ['Checked after pairing', ''];
    const link = (href, text) => (href ? el('a', { class: 'ht-link', href, target: '_blank', rel: 'noopener noreferrer' }, text) : null);
    return card({ title: 'Relay' },
      el('div', { class: 'ht-sub', style: 'padding:0 0 8px' }, s.paired ? s.relay_url : 'Not paired'),
      s.paired ? this._factRow('Connection', s.relay_latency_ms != null ? `${fmt(s.relay_latency_ms)} ms` : '—',
        `HTTPS certificate: ${cert[0].charAt(0).toLowerCase()}${cert[0].slice(1)}`, cert[1]) : null,
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, 'Versions'),
          el('div', { class: 'ht-sub' }, `Relay ${s.relay_version || '—'} · app ${s.home_tunnel_version || 'unknown'}`),
          s.relay_compatible === false ? el('div', { class: 'ht-sub warn' }, 'Compatibility with this app version isn’t confirmed.') : null),
        this._chip(status, tone)),
      this._more('relay-links', el('div', { class: 'ht-title' }, 'Release notes and update guide'),
        el('div', { class: 'ht-sub' }, `The app updates through Home Assistant; the relay is updated by hand on the IIS host.${s.release_checked_at ? ` Releases checked ${ago(new Date(s.release_checked_at * 1000).toISOString())}.` : ''}`),
        el('div', { class: 'ht-row', style: 'gap:12px;border:0;padding:8px 0 0' }, link(s.release_url, 'Releases'), link(s.changelog_url, 'Changelog'), link(s.manual_update_url, 'Relay update guide'))));
  }

  _notifications() {
    const s = this._state.status;
    if (!s.notifications_available) {
      return card({ title: 'Notifications' }, el('div', { class: 'ht-sub warn', style: 'padding:8px 0' },
        'Home Assistant didn’t give this app API access, so it can’t send notifications. Restart the app after updating it; if this stays, reinstall it.'));
    }
    if (this._state.targets == null) this._loadTargets();
    const places = s.notifications?.targets || [];
    const known = this._state.targets?.targets || ['persistent_notification'];
    const available = known.filter((t) => !places.some((p) => p.target === t));
    const saveAt = (i, changes) => this._saveNotifications(places.map((p, j) => (j === i ? { ...p, ...changes } : p)));
    const place = (p, i) => {
      const on = NOTIFY_EVENTS.filter(([k]) => p.events[k]).length;
      const heading = el('div', {},
        el('div', { class: 'ht-title' }, notifyLabel(p.target)),
        el('div', { class: `ht-sub ${p.enabled ? '' : 'warn'}` }, p.enabled ? `${on} of ${NOTIFY_EVENTS.length} alerts` : 'Paused'));
      return this._more(`notify:${p.target}`, heading,
        this._toggleRow('Send alerts here', null, p.enabled, (v) => saveAt(i, { enabled: v }), this._state.busy),
        ...NOTIFY_EVENTS.map(([k, title, sub]) => this._toggleRow(helpLabel(title, sub), null, !!p.events[k],
          (v) => saveAt(i, { events: { ...p.events, [k]: v } }), this._state.busy || !p.enabled)),
        el('div', { class: 'ht-row', style: 'gap:8px' }, el('div', { class: 'ht-grow' }),
          button('Send test', { disabled: this._state.busy || !p.enabled, onClick: () => this._testNotification(p.target) }),
          button('Remove', { appearance: 'plain', variant: 'danger', disabled: this._state.busy, onClick: () => this._removePlace(i) })));
    };
    return card({ title: 'Notifications', help: 'Alerts always appear in the Overview timeline. Here you pick where else they go — and each place chooses its own alerts.' },
      places.length ? places.map(place) : el('div', { class: 'ht-muted' }, 'No places yet. Alerts stay in the timeline until you add one.'),
      this._state.targets?.error ? el('div', { class: 'ht-sub warn' }, 'Couldn’t list notify services from Home Assistant; only the bell is offered.') : null,
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, 'Add a place'), el('div', { class: 'ht-sub' }, 'Send alerts to more than one place at once.')),
        available.length
          ? dropdown({ options: available.map((t) => ({ value: t, label: notifyLabel(t) })), value: '', placeholder: '+ Add', disabled: this._state.busy, onChange: (t) => this._addPlace(t) })
          : el('div', { class: 'ht-sub' }, 'Every place is already added.')));
  }

  async _loadTargets() {
    this._state.targets = { targets: ['persistent_notification'], error: null, loading: true };
    try { this._state.targets = await this._api('GET', 'notify/targets'); }
    catch (err) { this._state.targets = { targets: ['persistent_notification'], error: 'unreachable' }; }
    this._render();
  }

  async _addPlace(target) {
    if (!target) return;
    const events = Object.fromEntries(NOTIFY_EVENTS.map(([k]) => [k, true]));
    this._state.open[`notify:${target}`] = true;
    await this._saveNotifications([...(this._state.status.notifications?.targets || []), { target, enabled: true, events }]);
  }

  async _removePlace(i) {
    await this._saveNotifications((this._state.status.notifications?.targets || []).filter((_, j) => j !== i));
  }

  async _saveNotifications(targets) {
    await this._act(() => this._api('POST', 'settings', { notifications: { targets } }), targets.length ? 'Notifications saved.' : 'Notifications are off.');
  }

  async _testNotification(target) {
    await this._act(() => this._api('POST', 'notify/test', { target }), 'Test notification sent.');
  }

  _locations() {
    const s = this._state.status;
    const db = s.country_db || {};
    const cities = !!s.geolocation_enabled;
    const edition = db.month ? new Date(`${db.month}-15T00:00:00Z`).toLocaleDateString([], { month: 'long', year: 'numeric' }) : null;
    return card({ title: 'Locations' },
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, helpLabel('Country data', 'Looked up inside this app, so no caller address is sent anywhere.'),
          el('div', { class: `ht-sub ${db.available ? '' : 'warn'}` }, db.available
            ? `${edition} edition, updated ${ago(new Date(db.downloaded_at * 1000).toISOString())}.`
            : db.error === 'download_failed' ? 'Couldn’t download the country database. Retrying every 15 minutes.'
            : 'Downloading the country database (about 5 MB)…'),
          el('div', { class: 'ht-sub' }, el('a', { class: 'ht-link', href: 'https://db-ip.com', target: '_blank', rel: 'noopener noreferrer' }, 'IP geolocation by DB-IP'), ', CC BY 4.0.')),
        this._chip(db.available ? 'Ready' : db.error ? 'Unavailable' : 'Downloading', db.available ? 'ok' : 'warn')),
      this._toggleRow(helpLabel('Show city names', 'Optional — country rules don’t need this.'),
        this._state.geoSaving ? 'Saving…' : 'Sends public caller addresses to ipapi.co for an approximate city.',
        cities, (on) => this._setGeolocation(on), this._state.geoSaving),
      cities ? this._geoProblem(s.geolocation_status) : null);
  }

  async _setGeolocation(on) {
    this._state.geoSaving = true; this._render();
    try { await this._api('POST', 'settings', { geolocation_enabled: on }); await this._refresh(); }
    catch (err) { this._say((err && err.message) || 'Could not save', true); }
    finally { this._state.geoSaving = false; this._render(); }
  }

  _geoProblem(status) {
    if (!status) return null;
    if (status.remaining_today === 0) return el('div', { class: 'ht-sub warn' }, 'Today’s 200 city lookups are used up. New addresses get a city again tomorrow.');
    if (status.error === 'rate_limited') return el('div', { class: 'ht-sub warn' }, 'ipapi.co is limiting city lookups. Cities appear as it allows.');
    if (status.error === 'failed') return el('div', { class: 'ht-sub warn' }, 'The last city lookup failed. Failed addresses are retried after 15 minutes.');
    return null;
  }

  _maintenance() {
    const s = this._state.status;
    const features = s.relay_features || [];
    const needsRelay = (f) => (features.includes(f) ? null : 'Needs relay 0.5.0 or newer.');
    const callers = this._state.telemetry?.metrics?.caller_ips || [];
    return card({ title: 'Maintenance' },
      s.paired ? el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, 'Rotate the connector key'),
          el('div', { class: `ht-sub ${needsRelay('rotate') ? 'warn' : ''}` }, needsRelay('rotate') || (s.rotation_pending ? 'A new key is waiting for the relay to confirm it.' : 'The tunnel reconnects in a few seconds.'))),
        button('Rotate', { disabled: this._state.busy || !!needsRelay('rotate'), onClick: () => this._rotateKey() })) : null,
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, helpLabel('Clear caller history', 'Forgets every stored caller address and sign-in marker. Blocks stay.'),
          el('div', { class: 'ht-sub' }, 'Can’t be undone.')),
        button('Clear', { variant: 'danger', disabled: this._state.busy || !callers.length, onClick: () => this._clearHistory() })),
      s.paired ? el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, helpLabel('Unpair', 'This app and the relay forget each other. Pairing again needs a new setup code and web.config hash.'),
          el('div', { class: 'ht-sub' }, 'Stops the tunnel.')),
        button('Unpair', { variant: 'danger', disabled: this._state.busy, onClick: () => this._unpair() })) : null);
  }

  async _rotateKey() {
    if (!await this._ask('The tunnel drops for a few seconds while the connector reconnects with the new key.', { title: 'Rotate the connector key?', confirm: 'Rotate', danger: false })) return;
    await this._act(async () => {
      const r = await this._api('POST', 'rotate-key');
      if (!r.rotated) throw new Error('The relay hasn’t confirmed the new key yet. Home Tunnel keeps trying; both keys work meanwhile.');
    }, 'Connector key rotated.');
  }

  async _unpair() {
    if (!await this._ask('The tunnel stops, and pairing again needs a new setup code and web.config hash.', { title: `Unpair from ${this._state.status.relay_url}?`, confirm: 'Unpair' })) return;
    await this._act(async () => { await this._api('POST', 'unpair'); this._setTab('overview'); }, 'Unpaired. Create a new setup code to pair again.');
  }

  async _clearHistory() {
    if (!await this._ask('All stored caller addresses are removed. This can’t be undone.', { title: 'Clear caller history?', confirm: 'Clear' })) return;
    await this._act(async () => { await this._api('POST', 'caller-ips/clear'); await this._refresh(); }, 'Caller history cleared.');
  }

  // ----- Activity -----
  _blockedRow(ip) { return (this._state.blocks?.blocks || []).find((row) => cidrContains(row.cidr, ip)); }

  _activity() {
    const m = this._state.telemetry?.available ? this._state.telemetry.metrics : null;
    if (!m) return [card({ title: 'Activity' }, el('div', { class: 'ht-muted' }, 'Telemetry appears once the connector is connected.'))];
    const callers = Array.isArray(m.caller_ips) ? m.caller_ips : [];
    const events = Array.isArray(m.recent_requests) ? m.recent_requests.slice().reverse() : [];
    const refused = this._state.status.relay_refused || [];
    const denials = Array.isArray(m.country_denials) ? m.country_denials.slice().reverse() : [];
    const suspects = new Map((m.lockdown_candidates || []).map((r) => [r.ip, r]));
    const statusByIp = new Map(callers.map((r) => [r.ip, r.status]));
    const q = this._state.query.trim().toLowerCase();
    const rows = callers.filter((row) => (this._state.filter === 'all' || row.status === this._state.filter)
      && (!q || row.ip.toLowerCase().includes(q) || (row.devices || []).some((d) => d.toLowerCase().includes(q))));
    const shown = rows.slice(0, this._state.callerShown);
    const filteredEvents = events.filter((e) => {
      const ip = typeof e.ip === 'string' ? e.ip : '';
      if (this._state.problems && num(e.status) < 400) return false;
      return (!q || ip.toLowerCase().includes(q) || String(e.route || '').toLowerCase().includes(q))
        && (this._state.filter === 'all' || (statusByIp.get(ip) || 'unknown') === this._state.filter);
    });
    const filtered = q || this._state.filter !== 'all';
    const VIEWS = [
      ['callers', `Callers ${filtered ? `${rows.length}/` : ''}${callers.length}`],
      ['requests', `Requests ${filtered || this._state.problems ? `${filteredEvents.length}/` : ''}${events.length}`],
      ...((refused.length || denials.length) ? [['blocked', `Blocked ${refused.length + denials.length}`]] : []),
    ];
    const view = VIEWS.some(([id]) => id === this._state.view) ? this._state.view : 'callers';
    const csv = view === 'callers' && callers.length ? () => this._exportCallers(m)
      : view === 'requests' && events.length ? () => this._exportRequests(m) : null;

    let body;
    if (view === 'callers') {
      body = [shown.length ? shown.map((r) => this._callerRow(r, suspects)) : el('div', { class: 'ht-muted' }, callers.length ? 'No callers match this filter.' : 'No one has called the public URL yet.'),
        rows.length > shown.length ? el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow ht-sub' }, `Showing ${shown.length} of ${rows.length}`),
          button('Show more', { appearance: 'plain', onClick: () => { this._state.callerShown += 25; this._render(); } })) : null,
        el('div', { class: 'ht-foot' }, helpLabel('Tap an address for details.', `Caller addresses are kept privately in Home Assistant for ${m.caller_ip_retention_days || 30} days.`))];
    } else if (view === 'requests') {
      body = filteredEvents.length ? filteredEvents.map((e) => this._requestRow(e))
        : el('div', { class: 'ht-muted' }, !events.length ? 'No requests yet.' : this._state.problems ? 'No denied or failed requests among the last 20.' : 'No requests match this filter.');
    } else {
      body = [...denials.map((r) => this._denialRow(r)), ...refused.map((r) => this._refusedRow(r)),
        (denials.length || refused.length) ? null : el('div', { class: 'ht-muted' }, 'Nothing has been blocked.')];
    }

    return [
      el('div', { class: 'ht-toolbar' },
        el('div', { class: 'ht-toolbar-row' },
          el('div', { class: 'ht-grow', 'data-focus': 'search' }, textField({ type: 'search', value: this._state.query,
            placeholder: 'Filter by address, device or path',
            onInput: (v) => { this._state.query = v; this._state.callerShown = 25; this._render(); } }))),
        el('div', { class: 'ht-toolbar-row' }, toggleGroup({ options: CALLER_FILTERS.map(([value, label]) => ({ value, label })),
          value: this._state.filter, onChange: (v) => { this._state.filter = v; this._state.callerShown = 25; this._render(); }, label: 'Caller filter' }))),
      card({},
        el('div', { class: 'ht-row', style: 'gap:12px' },
          el('div', { class: 'ht-grow' }, toggleGroup({ options: VIEWS.map(([value, label]) => ({ value, label })),
            value: view, onChange: (v) => { this._state.view = v; this._render(); }, label: 'Show' })),
          view === 'requests' ? checkbox({ checked: this._state.problems, text: 'Problems only', onChange: (v) => { this._state.problems = v; this._render(); } }) : null,
          csv ? button('CSV', { appearance: 'plain', onClick: csv }) : null),
        ...(Array.isArray(body) ? body.filter(Boolean) : [body])),
    ];
  }

  _callerRow(row, suspects) {
    const block = this._blockedRow(row.ip);
    const suspect = suspects.get(row.ip);
    const stop = (e) => e.stopPropagation();
    const status = block ? this._chip(block.cidr === row.ip ? 'Blocked' : `Blocked by ${block.cidr}`, 'bad')
      : suspect ? this._chip([suspect.denied_10m ? `${suspect.denied_10m} denied` : null, suspect.logins_10m ? plural(suspect.logins_10m, 'login') : null].filter(Boolean).join(' · '), 'warn')
      : row.status === 'authenticated' ? this._chip('Signed in', 'ok')
      : this._chip('Not signed in', '');
    return el('div', { class: 'ht-row ht-rownowrap ht-clickable', tabindex: '0', role: 'button', 'aria-label': `Details for ${row.ip}`,
      onClick: () => this._openCaller(row.ip),
      onKeydown: (e) => e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), this._openCaller(row.ip)) },
      el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-mono' }, row.ip),
        el('div', { class: 'ht-sub' }, [(row.devices || []).join(', '), plural(num(row.requests), 'request'), `last seen ${ago(row.last_seen)}`].filter(Boolean).join(' · '))),
      el('div', { class: 'ht-side' }, status,
        block
          ? button('Unblock', { appearance: 'plain', disabled: this._state.busy, onClick: (e) => { stop(e); this._unblock(block.cidr); } })
          : button('Block', { appearance: 'plain', variant: 'danger', disabled: this._state.busy, onClick: (e) => { stop(e); this._blockAddress(row.ip, Number(this._state.blockMinutes) || null); } })));
  }

  _requestRow(event, showIp = true) {
    return el('div', { class: 'ht-row' },
      el('span', { class: 'ht-method' }, event.method || '—'),
      el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-mono ht-path' }, event.route || '/'),
        el('div', { class: 'ht-sub' }, [showIp ? (isIp(event.ip) ? event.ip : 'IP unavailable') : null,
          event.duration_ms != null ? `${fmt(event.duration_ms)} ms` : null,
          event.observed_at ? ago(event.observed_at) : null].filter(Boolean).join(' · '))),
      this._chip(String(event.status ?? '—'), statusTone(num(event.status))));
  }

  _denialRow(row) {
    return el('div', { class: 'ht-row' },
      el('div', { class: 'ht-grow' }, el('div', { class: 'ht-mono ht-path' }, row.route || '/'),
        el('div', { class: 'ht-sub' }, [isIp(row.ip) ? row.ip : 'IP unavailable', ago(row.at)].filter(Boolean).join(' · '))),
      this._chip(`Country rule · ${row.country}`, 'bad'));
  }

  _refusedRow(row) {
    const reason = row.reason === 'origin' ? 'From another website' : 'Path not allowed';
    return el('div', { class: 'ht-row' },
      el('div', { class: 'ht-grow' }, el('div', { class: 'ht-mono ht-path' }, row.route),
        el('div', { class: 'ht-sub' }, [isIp(row.ip) ? row.ip : 'IP unavailable', ago(row.at)].filter(Boolean).join(' · '))),
      this._chip(reason, 'warn'));
  }

  _openCaller(ip) { this._state.caller = ip; this._render(); }
  _closeCaller() { this._state.caller = null; this._render(); }

  _callerPanel() {
    const m = this._state.telemetry?.available ? this._state.telemetry.metrics : null;
    const ip = this._state.caller;
    const row = (m?.caller_ips || []).find((r) => r.ip === ip);
    if (!row) { this._state.caller = null; return null; }
    const block = this._blockedRow(ip);
    const suspect = (m.lockdown_candidates || []).find((r) => r.ip === ip);
    const requests = (m.recent_requests || []).filter((e) => e.ip === ip).slice().reverse();
    const signedIn = row.status === 'authenticated';
    const kv = (label, value, tone) => (value ? el('div', {}, el('div', { class: 'ht-sub', style: 'margin:0' }, label),
      el('div', { class: `ht-title ${tone || ''}` }, value)) : null);
    return el('div', { class: 'ht-overlay', onClick: (e) => { if (e.target === e.currentTarget) this._closeCaller(); } },
      el('aside', { class: 'ht-slide', role: 'dialog', 'aria-modal': 'true' },
        el('div', { class: 'ht-slide-head' },
          el('div', { class: 'ht-grow ht-mono' }, ip),
          iconButton({ path: 'M19,6.41L17.59,5L12,10.59L6.41,5L5,6.41L10.59,12L5,17.59L6.41,19L12,13.41L17.59,19L19,17.59L13.41,12L19,6.41Z', label: 'Close', onClick: () => this._closeCaller() })),
        el('div', { class: 'ht-slide-body' },
          el('div', { class: 'ht-kv' },
            kv('Status', block ? 'Blocked' : signedIn ? 'Signed in to Home Assistant' : 'Never signed in', block ? 'bad' : signedIn ? '' : 'warn'),
            kv('Requests', fmt(row.requests)),
            kv('Last sign-in', signedIn ? exact(row.authenticated_at) : null),
            kv('First seen', row.first_seen ? exact(row.first_seen) : null),
            kv('Last seen', row.last_seen ? exact(row.last_seen) : null),
            suspect ? kv('Last 10 minutes', [suspect.denied_10m ? `${suspect.denied_10m} denied` : null, suspect.logins_10m ? plural(suspect.logins_10m, 'login attempt') : null].filter(Boolean).join(', '), 'warn') : null),
          (row.devices || []).length ? el('div', {}, el('div', { class: 'ht-sub' }, 'Devices'),
            el('div', { class: 'ht-chips' }, ...row.devices.map((d) => this._chip(d, 'info')))) : null,
          block
            ? el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title bad' }, block.cidr === ip ? 'Blocked' : `Blocked by the range ${block.cidr}`),
                el('div', { class: 'ht-sub' }, [block.reason, until(block.until)].filter(Boolean).join(' · '))),
              button(block.cidr === ip ? 'Unblock' : 'Unblock range', { disabled: this._state.busy, onClick: () => this._unblock(block.cidr) }))
            : el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' }, el('div', { class: 'ht-title' }, 'Block this address'),
                el('div', { class: 'ht-sub' }, 'The relay turns it away before it reaches Home Assistant.')),
              dropdown({ options: BLOCK_DURATIONS.map(([value, label]) => ({ value, label })), value: this._state.blockMinutes, label: 'Block for', onChange: (v) => { this._state.blockMinutes = v; } }),
              button('Block', { variant: 'danger', disabled: this._state.busy, onClick: () => this._blockAddress(ip, Number(this._state.blockMinutes) || null) })),
          el('div', { class: 'ht-group' }, requests.length ? `Recent requests · ${requests.length}` : 'Recent requests'),
          requests.length ? requests.map((e) => this._requestRow(e, false)) : el('div', { class: 'ht-muted' }, 'None of the last 20 requests came from this address.'))));
  }

  _exportCallers(m) {
    downloadCsv('callers', ['ip', 'status', 'requests', 'first_seen', 'last_seen', 'signed_in_at', 'devices'],
      (m.caller_ips || []).map((r) => [r.ip, r.status, r.requests, r.first_seen, r.last_seen, r.authenticated_at, (r.devices || []).join('; ')]));
  }

  _exportRequests(m) {
    downloadCsv('requests', ['time', 'ip', 'method', 'path', 'status', 'duration_ms'],
      (m.recent_requests || []).slice().reverse().map((e) => [e.observed_at, e.ip, e.method, e.route, e.status, e.duration_ms]));
  }

  async _copy(text, what) {
    try { await navigator.clipboard.writeText(text); this._say(`${what} copied.`); }
    catch (err) { this._say('Couldn’t copy', true); }
  }

  // ----- Setup / pairing (not paired yet) -----
  _setup() {
    const s = this._state.status;
    const stage = s.pairing_pending ? 3 : s.claim_ready ? 2 : 1;
    const expires = s.pairing_expires_in ? `The code expires in ${duration(s.pairing_expires_in)}.` : '';
    const out = [el('div', { class: 'ht-sub', style: 'padding:0 4px 12px' },
      'Home Tunnel opens an outgoing connection from Home Assistant to a relay you host, so you can reach Home Assistant from outside without opening ports. Home Assistant still handles sign-in, MFA and permissions.')];
    if (s.error && !s.pairing_pending) out.push(el('div', { class: 'ht-banner error' }, s.error));
    out.push(card({ title: 'Set up your relay' },
      el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-title' }, '1. Create a setup code'),
        el('div', { class: 'ht-sub' }, 'A one-time code that proves this app and your relay belong together.')),
        stage === 1 ? button('Create setup code', { appearance: 'filled', disabled: this._state.busy, onClick: () => this._generateCode() }) : this._chip('Done', 'ok')),
      stage >= 2 ? el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-title' }, '2. Add its hash to the relay'),
        el('div', { class: 'ht-sub' }, 'In the relay’s web.config, replace the empty HaTunnelBootstrapCodeHash line with this one. Keep it private.'),
        s.bootstrap_snippet ? el('code', { class: 'ht-code' }, s.bootstrap_snippet) : null,
        el('div', { class: 'ht-row', style: 'gap:8px;border:0;padding:8px 0 0' },
          button('Copy line', { onClick: () => this._copy(s.bootstrap_snippet || '', 'web.config line') }),
          button('Copy setup code', { appearance: 'plain', onClick: () => this._copy(s.setup_code || '', 'Setup code') }),
          button('Make a new code', { appearance: 'plain', onClick: () => this._replaceCode() })),
        expires ? el('div', { class: 'ht-sub' }, expires) : null)) : null,
      stage >= 2 ? el('div', { class: 'ht-row' }, el('div', { class: 'ht-grow' },
        el('div', { class: 'ht-title' }, '3. Connect to the relay'),
        stage === 3
          ? el('div', {}, el('div', { class: 'ht-sub' }, s.error ? 'Waiting to retry…' : 'Pairing with the relay. Keep this app running.'),
              s.error ? el('div', { class: 'ht-sub bad' }, s.error) : null,
              el('div', { style: 'padding-top:8px' }, button('Start over with a new code', { appearance: 'plain', onClick: () => this._replaceCode() })))
          : el('div', {}, el('div', { class: 'ht-sub' }, 'Enter the relay’s public HTTPS address, with no path.'),
              el('div', { class: 'ht-row', style: 'gap:8px;border:0;padding:8px 0 0' },
                el('div', { class: 'ht-grow' }, textField({ type: 'url', value: this._state.publicUrl, placeholder: 'https://tunnel.example.com', onInput: (v) => { this._state.publicUrl = v; } })),
                button('Pair', { appearance: 'filled', disabled: this._state.busy, onClick: () => this._pair() }))))) : null));
    if (this._state.setupMessage) out.push(el('div', { class: 'ht-sub', style: 'padding:12px 4px' }, this._state.setupMessage));
    return out;
  }

  async _generateCode() { this._state.setupMessage = ''; await this._act(() => this._api('POST', 'claim-code'), 'Setup code created. Add its hash to web.config next.'); }

  async _replaceCode() {
    if (!await this._ask('The old one stops working, so you’ll need to replace the hash in web.config again.', { title: 'Make a new setup code?', confirm: 'Make a new code', danger: false })) return;
    await this._act(() => this._api('POST', 'claim-code'), 'New setup code created. Replace the hash in web.config.');
  }

  async _pair() {
    const url = this._state.publicUrl.trim();
    if (!url) { this._say('Enter the relay’s public URL.', true); return; }
    await this._act(() => this._api('POST', 'pair', { public_url: url }), 'Pairing started.');
  }
}

customElements.define('home-tunnel-panel', HomeTunnelPanel);
