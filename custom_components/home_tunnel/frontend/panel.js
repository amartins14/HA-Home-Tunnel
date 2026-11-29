// Home Tunnel admin panel, built with real Home Assistant elements via ha-panel-kit.
// All data flows through the admin-only `home_tunnel/api` websocket proxy; the panel
// never contacts the add-on directly. Ported from the add-on's ingress dashboard,
// tab by tab — Overview is live; the others are being moved over.
import {
  adopt, kitCss, loadHa, el, page, tabs, card, button, switchToggle, icon,
} from './ha-panel-kit-0.5.2/index.js';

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

const fmt = (value, digits = 0) => {
  const n = Number(value);
  return (Number.isFinite(n) ? n : 0).toLocaleString([], { maximumFractionDigits: digits });
};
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
}

customElements.define('home-tunnel-panel', HomeTunnelPanel);
