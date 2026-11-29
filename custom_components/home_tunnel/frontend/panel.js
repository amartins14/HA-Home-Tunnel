// Home Tunnel admin panel, built with real Home Assistant elements via ha-panel-kit.
// All data flows through the admin-only `home_tunnel/api` websocket proxy; the panel
// never contacts the add-on directly. Ported from the add-on's ingress dashboard,
// tab by tab — Overview is live; the others are being moved over.
import {
  adopt, kitCss, loadHa, el, page, tabs, card, button, switchToggle, icon,
  dropdown, numberField, textField, ask, helpLabel,
} from './ha-panel-kit-0.5.3/index.js';

const TABS = [
  ['overview', 'Overview'],
  ['activity', 'Activity'],
  ['security', 'Security'],
  ['settings', 'Settings'],
];

const SUPPORT_CSS = `
  .ht-wrap { max-width: 1100px; margin: 0 auto; padding: 16px; }
  .ht-cols2 { display: grid; gap: 12px; }
  @media (min-width: 1000px) { .ht-cols2 { grid-template-columns: 1fr 1fr; align-items: start; } }
  .ht-row { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-top: 1px solid var(--divider-color); flex-wrap: wrap; }
  .ht-row:first-child { border-top: 0; }
  .ht-grow { flex: 1; min-width: 140px; }
  .ht-sub { font-size: 13px; color: var(--secondary-text-color); margin-top: 2px; line-height: 1.4; overflow-wrap: anywhere; }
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
`;

const BLOCK_DURATIONS = [
  ['60', '1 hour'], ['1440', '1 day'], ['10080', '1 week'], ['43200', '30 days'], ['', 'Until I unblock it'],
];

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
    const body = [];

    if (st.message) {
      body.push(el('div', { class: `ht-banner ${st.message.error ? 'error' : 'ok'}` }, st.message.text));
    }
    if (!st.status) {
      body.push(card({ title: 'Home Tunnel' },
        el('div', { class: 'ht-muted' }, st.error ? `Couldn't load Home Tunnel: ${st.error}` : 'Loading…')));
    } else if (st.tab === 'overview') {
      body.push(...this._overview());
    } else if (st.tab === 'security') {
      body.push(...this._security());
    } else {
      body.push(card({ title: TABS.find(([id]) => id === st.tab)[1] },
        el('div', { class: 'ht-muted' }, 'This section is being moved to the new panel.')));
    }

    const tabRow = tabs({
      tabs: TABS.map(([id, label]) => ({ id, label })),
      value: st.tab,
      onChange: (id) => this._setTab(id),
      label: 'Home Tunnel sections',
    });
    const root = page(
      { title: 'Home Tunnel', hass: this._hass, narrow: this._narrow, tabs: tabRow },
      el('div', { class: 'ht-wrap' }, ...body),
    );
    this.shadowRoot.replaceChildren(root);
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

    const statusCard = card({ title: 'Status' },
      el('div', { class: 'ht-row' },
        el('span', { class: 'ht-pill' }, el('span', { class: `ht-dot ${tunnel.tone}` }), tunnel.title)),
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, 'Forwarding',
          el('div', { class: 'ht-sub' }, s.forwarding_enabled ? 'On: the public URL reaches Home Assistant.' : 'Off: the public URL does not reach Home Assistant.')),
        switchToggle({
          checked: !!s.forwarding_enabled,
          label: 'Forwarding',
          onChange: (on) => this._act(() => this._api('POST', on ? 'enable' : 'disable'), on ? 'Forwarding on.' : 'Forwarding off.'),
        })),
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, 'Public URL',
          el('div', { class: 'ht-sub ht-mono' }, s.relay_url || '—'))),
      el('div', { class: 'ht-row' },
        el('div', { class: 'ht-grow' }, 'Versions',
          el('div', { class: 'ht-sub' }, `Relay ${s.relay_version || '—'} · app ${s.home_tunnel_version || '—'}`))),
    );

    const cards = [statusCard];
    if (m) {
      cards.push(card({ title: 'Traffic' },
        el('div', { class: 'ht-tiles' },
          this._tile('Requests', `${fmt(m.requests_per_minute, 1)}/min`),
          this._tile('Latency', `${fmt(m.recent_latency_ms)} ms`),
          this._tile('Denied and errors', `${fmt((m.denied_5m || 0) + (m.failures_5m || 0))}/5 min`),
          this._tile('Data out', `${fmt(m.http_kib_per_second, 1)} KiB/s`),
        )));
    }
    const blocks = this._state.blocks?.blocks || [];
    if (blocks.length) {
      const newest = blocks.reduce((a, b) => (b.created > a.created ? b : a));
      cards.push(card({ title: blocks.length > 1 ? `Blocked addresses · ${blocks.length}` : 'Blocked addresses' },
        el('div', { class: 'ht-row' },
          el('div', { class: 'ht-grow' }, el('span', { class: 'ht-mono' }, newest.cidr),
            el('div', { class: 'ht-sub' }, [newest.reason, newest.created ? ago(new Date(newest.created * 1000).toISOString()) : ''].filter(Boolean).join(' · '))))));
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

  // ----- Security (blocks, automatic lockdown; country rule + travel next) -----
  _security() {
    const cards = [this._blocks(), this._lockdown()];
    const auto = this._automatic();
    if (auto) cards.push(auto);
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
}

customElements.define('home-tunnel-panel', HomeTunnelPanel);
