<p align="center">
  <img src="docs/images/logo.png" alt="Home Tunnel" width="400">
</p>

<p align="center">
  <a href="https://github.com/amartins14/HA-Home-Tunnel/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/amartins14/HA-Home-Tunnel?style=flat-square&color=03A9F4"></a>
  <a href="https://github.com/amartins14/HA-Home-Tunnel/actions/workflows/verify.yml"><img alt="Checks" src="https://img.shields.io/github/actions/workflow/status/amartins14/HA-Home-Tunnel/verify.yml?branch=main&style=flat-square&label=checks"></a>
  <img alt="Home Assistant 2026.9+" src="https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5?style=flat-square&logo=homeassistant&logoColor=white">
  <img alt="Architectures" src="https://img.shields.io/badge/arch-aarch64%20%7C%20amd64-41BDF5?style=flat-square">
  <img alt="Relay: IIS" src="https://img.shields.io/badge/relay-IIS%20%2F%20ASP.NET%204.8-5C2D91?style=flat-square&logo=dotnet&logoColor=white">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/github/license/amartins14/HA-Home-Tunnel?style=flat-square"></a>
  <a href="https://ko-fi.com/amdeploy"><img alt="Support on Ko-fi" src="https://img.shields.io/badge/Ko--fi-support-FF5E5B?style=flat-square&logo=ko-fi&logoColor=white"></a>
</p>

<p align="center">
  Reach your Home Assistant from anywhere through a relay <b>you</b> host.<br>
  No open ports at home, no third-party cloud. Home Assistant still handles every sign-in.
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Famartins14%2FHA-Home-Tunnel"><img src="https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg" alt="Add this repository to your Home Assistant"></a>
</p>

---

## How it works

```mermaid
flowchart LR
    phone["Browser or<br/>HA Companion app"] -- HTTPS --> relay["Your relay<br/>(IIS site)"]
    app["Home Tunnel app<br/>(in Home Assistant)"] -- "outgoing WebSocket<br/>(keyed, TLS)" --> relay
    app -- "HTTP, one fixed origin" --> ha["Home Assistant"]
```

The **Home Tunnel app** runs inside Home Assistant and opens one outgoing, encrypted WebSocket to a **relay** on a web host you control. Visitors reach the relay's HTTPS address; the relay passes their requests down that WebSocket, and the app forwards them to Home Assistant, and nowhere else. Because the connection starts from home, nothing needs to be opened on your router.

The relay is not a login system. Home Assistant's own sign-in, MFA and user permissions apply to every request, exactly as on your home network.

## Screenshots

| Overview | Activity | Security |
| --- | --- | --- |
| <img src="docs/images/overview.jpg" alt="Overview: tunnel status with a 24-hour uptime strip, forwarding switch, latest block, a traffic chart and the timeline" width="280"> | <img src="docs/images/activity.jpg" alt="Activity: callers with their devices and sign-in status, plus requests and blocked lists" width="280"> | <img src="docs/images/security.jpg" alt="Security: blocked addresses, automatic lockdown, automatically blocked addresses and the country rule" width="280"> |

The Home Tunnel integration is required: its panel is the only Home Tunnel dashboard. It opens from the Home Assistant sidebar for administrators, and follows your Home Assistant theme.

## Features

| | |
| --- | --- |
| **Tunnel control** | One switch turns public forwarding on or off. A live health check confirms the public address really reaches your Home Assistant. |
| **Paired, not configured** | The app and relay pair with a one-time setup code using challenge-response; the code itself never leaves Home Assistant. Rotate the connector key or unpair from the dashboard. |
| **Traffic and uptime** | Requests, latency, data sent, denied and failed answers, and sign-ins, kept per minute for 24 hours, plus a 24-hour uptime strip and a timeline of sign-ins, blocks and outages. |
| **Who's calling** | Every caller address for 30 days, with request counts, the kind of device ("Safari · iPhone", "Home Assistant app · Android 14") and whether it ever signed in to Home Assistant. Countries are looked up offline; city names are optional. |
| **App web UIs** | Zigbee2MQTT, Node-RED, ESPHome and other app web UIs work through the tunnel, live updates included. |
| **Blocking** | Block an address or range at the relay, for an hour, a day or for good. Blocked callers never reach Home Assistant. |
| **Automatic lockdown** | Blocks an address after too many denied answers or login attempts. Home Assistant's own IP ban can't do this behind a tunnel, because every request reaches it from the app. |
| **Country rules** | Block listed countries, or allow only the ones you list, using an offline country database: no rate limits, and no caller address leaves your home. The rule applies to everyone, signed in or not; travel mode lets a country through for a while. |
| **Notifications** | Through Home Assistant: tunnel offline, new sign-ins (new logins, not known devices on new networks), attacks, blocks, relay updates and an expiring HTTPS certificate. |
| **CSV export** | Callers, recent requests and traffic history. |
| **Entities** | The Home Tunnel integration also adds status, traffic and security sensors to Home Assistant. |

## Get started

**You need**

- Home Assistant OS or Supervised, version 2026.9 or newer, on `aarch64` or `amd64`.
- A Windows web host with IIS, ASP.NET Framework 4.8, WebSockets and URL Rewrite, where the site can write to its own `App_Data` folder. Shared hosting works if it allows that.
- A hostname for the relay with a valid HTTPS certificate.

**Set it up**

Home Tunnel has two parts inside Home Assistant, and you need both: the **app** runs the tunnel, and the **integration** provides the only dashboard (the app has no web page of its own).

1. **Install the app.** Use the button above, or in Home Assistant go to **Settings → Apps → Install app → ⋮ → Repositories** and add `https://github.com/amartins14/HA-Home-Tunnel`. Install **Home Tunnel**.
2. **Give the app a token.** On the app's **Configuration** tab, set `metrics_token` to 64 lowercase hexadecimal characters (for example the output of `openssl rand -hex 32`), save, and start the app. The integration uses this token to reach the app; treat it like a password. If you leave it empty, the app generates one in `/data/state`, which you then have to [copy from the app's container](home-assistant/DOCS.md#using-the-generated-token).
3. **Install the integration.** Use the HACS button below to add this repository as a custom repository (category *Integration*), install **Home Tunnel** and restart Home Assistant. Then go to **Settings → Devices & services → Add integration → Home Tunnel** and enter the app's hostname (shown on the app's **Info** tab), port `8100` and the same token (yours, or the copied generated one). **Home Tunnel** now appears in the sidebar.

   [![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=amartins14&repository=HA-Home-Tunnel&category=integration)
   [![Open your Home Assistant instance and start setting up Home Tunnel.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=home_tunnel)
4. **Deploy the relay.** Download `home-tunnel-relay-<version>.zip` from the [latest release](https://github.com/amartins14/HA-Home-Tunnel/releases/latest) and copy its contents to your IIS site's root, then copy `web.config.example` to `web.config` (the ZIP never contains a `web.config`, so an update can't overwrite yours). See the [relay deployment guide](docs/RELAY-DEPLOYMENT.md).
5. **Pair.** Open **Home Tunnel** from the sidebar and follow the three setup steps: create a setup code, paste the `HaTunnelBootstrapCodeHash` line it gives you into the relay's `web.config`, then enter the relay's address.
6. **Turn on forwarding** once the connector shows as connected, then sign in to Home Assistant from outside your network to check it works.

The app's **Documentation** tab in Home Assistant walks through every screen.

## Updating

- **App and integration:** Home Assistant offers app updates under **Settings → Updates**, and HACS offers integration updates. Update them together.
- **Relay:** updated by hand. The dashboard tells you when a new relay is out and links to the release. Follow [Updating the IIS relay](docs/RELAY-DEPLOYMENT.md#updating-the-iis-relay): it replaces the code and static files and keeps your `web.config` and `App_Data`.

## Optional: sensors in Home Assistant

The integration itself is required for the dashboard. It also creates status, traffic, latency and security-review sensors; using those in automations and cards is optional. Only one Home Tunnel integration entry can be added.

## Security at a glance

- Only outgoing connections leave your network. The relay can reach exactly one Home Assistant address, chosen in the app, never by a request.
- The connector runs unprivileged, with no Home Assistant API access, and checks that before it connects.
- The setup service has Home Assistant API access only to send notifications; it keeps that token away from the connector.
- WebSockets reach only Home Assistant's own socket and sockets inside app web UIs; the dashboard shows these rules and lists anything the relay refused.
- Forwarding starts off after pairing, and the relay refuses anything once forwarding is off or the connector is gone.
- The relay host can see traffic after TLS ends there, so run it somewhere you trust.

Read [SECURITY.md](docs/SECURITY.md) before you expose Home Assistant.

## Documentation

| | |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | How the app, connector and relay fit together |
| [Configuration](docs/CONFIGURATION.md) | App options, dashboard settings and key files |
| [Relay deployment](docs/RELAY-DEPLOYMENT.md) | Installing and updating the IIS relay |
| [Security](docs/SECURITY.md) | What is protected, what is stored, and the limits |
| [Changelog](CHANGELOG.md) | Release notes for the app and relay |
| [Contributing](CONTRIBUTING.md) | Checks and the release process |

## Repository layout

| Path | What it is |
| --- | --- |
| `home-assistant/` | The Home Assistant app: management API and connector (no web page) |
| `relay/` | The IIS relay: ASP.NET handlers and `web.config` |
| `custom_components/home_tunnel/` | Required integration: the dashboard panel (the only UI). Also provides sensors, which are optional to use |
| `tests/` | Python checks for the app and C# checks for the relay |
| `docs/` | Guides and images |
| `tools/rotate_key.py` | Legacy manual key tool; the dashboard rotates keys now |

## Development

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m unittest discover -s tests -v
```

The relay checks compile with the .NET Framework 4.8 compiler on Windows; [CONTRIBUTING.md](CONTRIBUTING.md) has the command and the release process. GitHub Actions runs both on every push.

## Support

If Home Tunnel is useful to you, you can support its development on [Ko-fi](https://ko-fi.com/amdeploy). Thank you.

## License

[MIT](LICENSE). Country data: [IP geolocation by DB-IP](https://db-ip.com), CC BY 4.0, downloaded by the app at run time. Home Assistant is a trademark of the Open Home Foundation; this project is not affiliated with it.
