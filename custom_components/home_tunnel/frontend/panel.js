// Home Tunnel admin panel. Renders with real Home Assistant elements through
// ha-panel-kit; all data goes through the admin-only `home_tunnel/api` websocket
// proxy, never to the add-on directly. This is the pipeline skeleton; the full
// setup UI (ported from the add-on's ingress page) builds on top of it.
import { adopt, kitCss, loadHa, page, card, button, el } from './ha-panel-kit-0.5.2/index.js';

class HomeTunnelPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._ready = false;
    this._booting = false;
    this._status = null;
    this._error = null;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._ready && !this._booting) this._boot();
    else if (this._ready) this._render();
  }
  set narrow(value) { this._narrow = value; if (this._ready) this._render(); }
  set route(value) { this._route = value; }
  set panel(value) { this._panel = value; }

  async _boot() {
    this._booting = true;
    adopt(this.shadowRoot, kitCss);          // constructable stylesheet; survives re-renders
    try { await loadHa(this._hass); } catch (err) { /* elements may already be registered */ }
    this._ready = true;
    this._render();
    this._refresh();
  }

  async _api(method, path, body) {
    const message = { type: 'home_tunnel/api', method, path };
    if (body !== undefined) message.body = body;
    const result = await this._hass.connection.sendMessagePromise(message);
    return result.data;
  }

  async _refresh() {
    try {
      this._status = await this._api('GET', 'status');
      this._error = null;
    } catch (err) {
      this._error = (err && err.message) || 'Could not reach Home Tunnel';
    }
    this._render();
  }

  _render() {
    if (!this._ready) return;
    const s = this._status;
    const rows = this._error
      ? [el('div', {}, this._error)]
      : !s
      ? [el('div', {}, 'Loading…')]
      : [
          el('div', {}, `Tunnel: ${s.connected ? 'connected' : 'not connected'}`),
          el('div', {}, `Forwarding: ${s.forwarding_enabled ? 'on' : 'off'}`),
          el('div', {}, `Public URL: ${s.relay_url || '—'}`),
          el('div', {}, `App version: ${s.home_tunnel_version || '—'}`),
        ];
    const body = card(
      { title: 'Status' },
      el('div', { style: 'display:grid;gap:8px' }, ...rows),
      el('div', { style: 'margin-top:12px' },
        button('Refresh', { onClick: () => this._refresh(), appearance: 'filled' })),
    );
    const root = page({ title: 'Home Tunnel', hass: this._hass, narrow: this._narrow },
      el('div', { style: 'max-width:980px;margin:0 auto;padding:16px' }, body));
    this.shadowRoot.replaceChildren(root);
  }
}

customElements.define('home-tunnel-panel', HomeTunnelPanel);
