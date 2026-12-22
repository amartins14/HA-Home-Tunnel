<p align="center">
  <img src="docs/images/logo.png" alt="Home Tunnel" width="400">
</p>

<p align="center">
  <b>Reach your Home Assistant from anywhere through a relay you host.</b><br>
  No open ports at home and no third-party cloud, with a <b>Home Tunnel</b> panel in the sidebar,<br>
  while Home Assistant still handles every sign-in.
</p>

<p align="center">
  <a href="https://github.com/amartins14/HA-Home-Tunnel/releases/latest"><img src="https://img.shields.io/github/v/release/amartins14/HA-Home-Tunnel?style=for-the-badge&color=18BCF2" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.9 or newer">
  <img src="https://img.shields.io/badge/arch-aarch64%20%7C%20amd64-41BDF5?style=for-the-badge" alt="Runs on aarch64 and amd64">
  <img src="https://img.shields.io/badge/relay-IIS%20%2F%20ASP.NET%204.8-5C2D91?style=for-the-badge&logo=dotnet&logoColor=white" alt="Relay runs on IIS with ASP.NET 4.8">
  <a href="https://github.com/amartins14/HA-Home-Tunnel/actions/workflows/verify.yml"><img src="https://img.shields.io/github/actions/workflow/status/amartins14/HA-Home-Tunnel/verify.yml?branch=main&style=for-the-badge&label=checks" alt="Checks"></a>
  <a href="https://ko-fi.com/amdeploy"><img src="https://img.shields.io/badge/Ko--fi-Support-FF5E5B?style=for-the-badge&logo=kofi&logoColor=white" alt="Support on Ko-fi"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Famartins14%2FHA-Home-Tunnel"><img src="https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg" alt="Add the Home Tunnel app repository to your Home Assistant"></a>
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=amartins14&repository=HA-Home-Tunnel&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open the Home Tunnel integration repository"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=home_tunnel"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add the Home Tunnel integration"></a>
</p>

<p align="center">
  <img src="docs/images/overview.jpg" alt="Overview tab: Online, a 24-hour uptime strip, the forwarding switch, public URL, versions, latest block, a requests chart and the timeline" width="32%">
  <img src="docs/images/activity.jpg" alt="Activity tab: a search box, the All, Signed in and Unknown filters, and six callers with their devices and sign-in or blocked status" width="32%">
  <img src="docs/images/security.jpg" alt="Security tab: a blocked range, automatic lockdown, an automatically blocked address and the top of the country rule" width="32%">
</p>

<sub>Screenshots use made-up sample data and HA's dark theme; the panel follows whatever theme you use.</sub>

---

## Contents

- [Why](#why) · [Features](#features) · [Install](#install) · [Using it](#using-it)
- [How it works](#how-it-works) · [Security](#security) · [Home Assistant versions](#home-assistant-versions)
- [Limits](#limits) · [Lifecycle](#lifecycle) · [Files and data](#files-and-data) · [Development](#development) · [Support](#support)

## Why

Reaching Home Assistant away from home usually means opening a port on your router or relying on
someone else's cloud. Home Tunnel does neither. The connection starts from your home and goes to a
relay on a web host you control.

It has three parts, and you need all of them:

| Part | Where it runs | What it does |
|---|---|---|
| **Home Assistant app** | Home Assistant (Supervisor) | Runs the tunnel. It has options and a log, and no web page of its own. |
| **Home Tunnel integration** | Home Assistant Core | Provides the panel, which is the only dashboard, and the sensors. |
| **Relay** | Your IIS web host | The public HTTPS address visitors open. |

## Features

**Home Assistant app**

The app does this work. You set up blocking, lockdown, country rules and notifications in the
integration's panel.

| | |
|---|---|
| 🔌 **Outgoing only** | One outgoing, encrypted WebSocket to your relay, forwarding to one fixed Home Assistant address. |
| 🔑 **Paired, not configured** | The app and relay pair with a one-time setup code using challenge-response; the code itself is never sent. |
| 🚫 **Blocking** | Block an address or range at the relay, for a set time or until you unblock it. |
| 🛡️ **Automatic lockdown** | Blocks an address after too many denied answers or login attempts. Home Assistant's own IP ban can't do this behind a tunnel. |
| 🌍 **Country rules** | Block listed countries, or allow only the ones you list, using an offline country database. Travel mode lets a country through for a while. |
| 🔔 **Notifications** | Through Home Assistant: tunnel offline, new sign-ins, attacks, blocked addresses, relay updates and an expiring HTTPS certificate. |
| 🧩 **App web UIs** | Zigbee2MQTT, Node-RED, ESPHome and other app web UIs work through the tunnel, live updates included. |

**Home Tunnel integration**

| | |
|---|---|
| 🎚️ **Tunnel control** | One switch turns public forwarding on or off, next to a health check of the public address. Pair, rotate the connector key and unpair here too. |
| 📈 **Traffic and uptime** | Requests, latency, denied and failed requests, and data out for up to 24 hours, a 24-hour uptime strip and a timeline of sign-ins, blocks and outages. |
| 👥 **Who's calling** | Caller addresses for 30 days, with request counts, the kind of device and whether it signed in to Home Assistant. |
| 📄 **CSV export** | Callers, recent requests and traffic history. |
| 📟 **Entities** | Status, traffic, latency and security sensors for automations and cards. |
| 🎨 **Native feel** | An admin-only sidebar panel that follows your Home Assistant theme. |

## Install

**You need**

- Home Assistant OS or Supervised, 2026.9 or newer, on `aarch64` or `amd64`.
- A Windows web host with IIS, ASP.NET Framework 4.8, WebSockets and URL Rewrite, where the site can
  write to its own `App_Data` folder. Shared hosting works if it allows that.
- A hostname for the relay with a valid HTTPS certificate.

Do the four parts below in order.

### 1. Home Assistant app

1. Use the **Add repository** button above, or go to **Settings → Apps → Install app → ⋮ →
   Repositories** and add `https://github.com/amartins14/HA-Home-Tunnel`.
2. Install **Home Tunnel**.
3. On the app's **Configuration** tab, set `metrics_token` to 64 lowercase hexadecimal characters
   (for example the output of `openssl rand -hex 32`), save, and start the app. The integration uses
   this token to reach the app; treat it like a password. If you leave it empty, the app generates one
   in `/data/state`, which you then have to
   [copy from the app's container](home-assistant/DOCS.md#using-the-generated-token).

### 2. Home Tunnel integration

**Marketplace** (Home Assistant 2026.11 and newer)

1. Use the **Open repository** button above, or in the Marketplace open ⋮ → **Custom repositories**
   and add `https://github.com/amartins14/HA-Home-Tunnel` as type *Integration*.
2. Open **Home Tunnel**, select **Download**, and restart Home Assistant.
3. Use the **Add integration** button above, or go to **Settings → Devices & services → Add
   integration → Home Tunnel**.
4. Enter the app's hostname (on the app's **Info** tab), port `8100` and the same token. **Home
   Tunnel** appears in the sidebar for administrators.

On 2026.9 and 2026.10, which have no Marketplace, the same steps work in
[HACS](https://hacs.xyz).

**Manual:** copy `custom_components/home_tunnel/` from the source of a
[release](https://github.com/amartins14/HA-Home-Tunnel/releases) into
`/config/custom_components/home_tunnel/`, restart, then continue from step 3.

### 3. Relay

Download `home-tunnel-relay-<version>.zip` from the
[latest release](https://github.com/amartins14/HA-Home-Tunnel/releases/latest), extract it into your
IIS site's root, then copy `web.config.example` to `web.config`. The ZIP never contains a
`web.config`, so an update can't overwrite yours. The
[relay deployment guide](docs/RELAY-DEPLOYMENT.md) has the IIS settings.

### 4. Pair and turn on, in the integration's panel

1. Open **Home Tunnel** from the sidebar and **Create setup code**.
2. Paste the `HaTunnelBootstrapCodeHash` line it gives you into the relay's `web.config`.
3. Enter the relay's public address, such as `https://tunnel.example.com`, and choose **Pair**.
4. Once **Connection details** shows the connector as **Connected**,
   [clear the bootstrap hash](docs/RELAY-DEPLOYMENT.md#clear-the-bootstrap-hash-after-pairing).
5. Turn on **Forwarding**, then sign in from outside your network to check it works.

## Using it

### In the Home Assistant app

Under **Settings → Apps → Home Tunnel**:

- **Configuration:** the metrics token, the Home Assistant address the tunnel forwards to, size
  limits, forwarding visitors' real addresses and city lookups. See
  [App options](home-assistant/DOCS.md#app-options).
- **Log:** why the connector can't reach the relay.
- **Info:** start, stop and update the app, and find its hostname.

### In the integration (the Home Tunnel panel)

Open **Home Tunnel** in the sidebar.

- **Overview:** status, uptime, the forwarding switch, the public URL, traffic and the timeline.
  Until the app is paired it shows the setup steps.
- **Activity:** **Callers**, **Requests** and, when there is something to show, **Blocked** (requests
  denied by the country rule and refused WebSockets). Search by address, device or path, and filter
  by **All**, **Signed in** or **Unknown**.
- **Security:** blocked addresses, automatic lockdown, automatically blocked addresses and the
  country rule with travel mode.
- **Settings:** the relay and its versions, notifications, locations and maintenance.

The integration's sensors are on its device under **Settings → Devices & services**. Using them in
automations is optional. Only one Home Tunnel entry can be added.

The app's **Documentation** tab, [home-assistant/DOCS.md](home-assistant/DOCS.md), describes every
screen.

## How it works

```mermaid
flowchart LR
    phone["Browser or<br/>HA Companion app"] -- HTTPS --> relay["Your relay<br/>(IIS site)"]
    app["Home Tunnel app<br/>(in Home Assistant)"] -- "outgoing WebSocket<br/>(keyed, TLS)" --> relay
    app -- "HTTP, one fixed origin" --> ha["Home Assistant"]
    panel["Home Tunnel integration<br/>(panel and sensors)"] -- "token, internal network" --> app
```

The app opens one outgoing, encrypted WebSocket to the relay. Visitors reach the relay's HTTPS
address; the relay passes their requests down that WebSocket, and the app forwards them to Home
Assistant, and nowhere else. The relay is not a login system: Home Assistant's own sign-in, MFA and
user permissions apply to every request. [Architecture](docs/ARCHITECTURE.md) has the details.

## Security

- Only outgoing connections leave your network. The relay can reach exactly one Home Assistant
  address, chosen in the app, never by a request.
- The connector runs unprivileged, with no Home Assistant API access, and checks that before it
  connects.
- The setup service has Home Assistant API access only for notifications; it keeps that token away
  from the connector.
- WebSockets reach only Home Assistant's own socket and sockets inside app web UIs. The panel lists
  the ones the relay refused.
- Forwarding starts off after pairing, and the relay refuses visitors once forwarding is off or the
  connector is gone.
- The relay host can see traffic after TLS ends there, so run it somewhere you trust.

Read [SECURITY.md](docs/SECURITY.md) before you expose Home Assistant.

## Home Assistant versions

The app and the integration need Home Assistant 2026.9.0 or newer. The app needs a Supervisor
installation (Home Assistant OS or Supervised).

## Limits

- The relay runs on IIS with classic ASP.NET Framework 4.8 only.
- Caller addresses are what IIS sees. A proxy in front of IIS makes every caller look like the proxy.
- By default Home Assistant sees every visitor as the app's internal address, so a *Local network
  only* user can sign in through the tunnel.
  [Forward visitors' real addresses](home-assistant/DOCS.md#visitors-real-address) to stop that.
- Country rules are not a perimeter: VPNs change the apparent country, and callers get through while
  the country database is not loaded or when their address has no known country.
- Ports 8099 and 8100 are private to the app network. Never publish them.

## Lifecycle

- **Update:** Home Assistant offers app updates under **Settings → Updates**, and the Marketplace (or
  HACS) offers integration updates. The relay is updated by hand: the panel tells you when a new one
  is out. Follow [Updating the IIS relay](docs/RELAY-DEPLOYMENT.md#updating-the-iis-relay), which
  keeps your `web.config` and `App_Data`.
- **Pause:** turn **Forwarding** off, or stop the app, to end public access.
- **Disable or remove the integration:** the panel and sensors go away. The app keeps running and
  the tunnel stays as it was, so turn forwarding off or stop the app first if that isn't what you
  want.
- **Uninstall:** **Unpair** under the panel's **Settings**, delete the integration entry and its
  download, uninstall the app, then remove the IIS site. To pair again or recover a lost side, see
  [Re-pairing and manual recovery](docs/RELAY-DEPLOYMENT.md#re-pairing-and-manual-recovery).
- **Diagnostics:** the integration's **Download diagnostics** leaves out the token, hostnames, caller
  addresses and device labels. It keeps totals and recent request paths, so read it before sharing.

## Files and data

| What | Where |
|---|---|
| Connector key, pairing state, settings, block list, caller history, traffic, timeline | The app's private data (`/data/state`) |
| Request audit log (10 MiB, four backups) | The app's private data (`/data/logs`) |
| App hostname, port and metrics token | The integration's config entry |
| Key verifier, forwarding state, block list | The relay's `App_Data` |
| Setup-code hash (until you clear it after pairing) | The relay's `web.config` |

| Path in this repository | What it is |
|---|---|
| `home-assistant/` | The Home Assistant app: management API and connector |
| `custom_components/home_tunnel/` | The integration: panel and sensors |
| `relay/` | The IIS relay |
| `tests/` | Python checks for the app and integration, C# checks for the relay |
| `docs/` | Guides and images |
| `tools/rotate_key.py` | Legacy manual key tool; the panel rotates keys now |

More: [Architecture](docs/ARCHITECTURE.md) · [Configuration](docs/CONFIGURATION.md) ·
[Relay deployment](docs/RELAY-DEPLOYMENT.md) · [Security](docs/SECURITY.md) ·
[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## Development

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m unittest discover -s tests -v
```

The relay checks compile with the .NET Framework 4.8 compiler on Windows; [CONTRIBUTING.md](CONTRIBUTING.md) has the command and the release process. GitHub Actions runs both on every push.

## Support

Home Tunnel is free and open source. If it's useful to you, you can buy me a coffee on
[Ko-fi](https://ko-fi.com/amdeploy). Bugs and ideas go in
[issues](https://github.com/amartins14/HA-Home-Tunnel/issues). Report security problems privately to
the maintainer, without keys, cookies or unredacted logs.

## License

[MIT](LICENSE). Country data: [IP geolocation by DB-IP](https://db-ip.com), CC BY 4.0, downloaded by the app at run time. Home Assistant is a trademark of the Open Home Foundation; this project is not affiliated with it.
