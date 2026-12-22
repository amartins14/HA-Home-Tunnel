# Home Tunnel

Home Tunnel lets you reach this Home Assistant from anywhere through a relay you host on an IIS web server. This app opens an outgoing, encrypted connection to the relay; the relay sends visitors' requests down it, and the app forwards them to Home Assistant only. Nothing on your router needs to be opened, and Home Assistant's own sign-in, MFA and user permissions apply to every request.

Home Tunnel has two parts inside Home Assistant, and you need both. This page keeps them apart:

- [In the app](#in-the-app): what you do on this app's own tabs (options, token, log).
- [In the integration and its panel](#in-the-integration-and-its-panel): everything you do on the **Home Tunnel** page in the sidebar. This app has no web page of its own.

## Install

1. **App:** on the **Configuration** tab, set `metrics_token` to 64 lowercase hexadecimal characters, for example the output of `openssl rand -hex 32`. Save and start (or restart) the app. Treat the token like a password. (Or leave it empty and [use the generated token](#using-the-generated-token).)
2. **Integration:** in the Marketplace (Home Assistant 2026.11 and newer) or HACS, add `https://github.com/amartins14/HA-Home-Tunnel` as a custom repository of type *Integration*, download **Home Tunnel**, and restart Home Assistant.
3. **Integration:** go to **Settings → Devices & services → Add integration → Home Tunnel**. Enter this app's hostname (on the **Info** tab), port `8100`, and the same token. **Home Tunnel** then appears in the sidebar for administrators.
4. **Relay:** download `home-tunnel-relay-<version>.zip` from the [latest release](https://github.com/amartins14/HA-Home-Tunnel/releases/latest), extract it into your IIS site root, then copy `web.config.example` to `web.config`. The [relay deployment guide](https://github.com/amartins14/HA-Home-Tunnel/blob/main/docs/RELAY-DEPLOYMENT.md) covers the IIS settings.
5. **Panel:** [pair with the relay](#first-time-setup).

# In the app

## Metrics token

The token on the **Configuration** tab is what lets the integration reach this app. If you change it, restart the app; Home Assistant then asks you to reauthenticate the Home Tunnel entry.

### Using the generated token

If `metrics_token` is empty, the app generates a token on first start and keeps it in its private data, in `/data/state/metrics-token.txt`. Home Assistant doesn't show this file, so setting your own token is easier. To copy the generated one, you need access to Docker on the Home Assistant host (for example the **Advanced SSH & Web Terminal** app with **Protection mode** off). With the app running:

```sh
docker exec "$(docker ps -qf name=home_tunnel)" cat /data/state/metrics-token.txt
```

Enter the 64 characters it prints in the integration, and turn Protection mode back on. If you have a `metrics-token.txt` in this app's configuration folder (older installs), the app uses that token instead, so enter that one.

## App options

Set these on the app's **Configuration** tab. Apart from `metrics_token`, most installs never need to change them.

| Option | Default | What it does |
| --- | --- | --- |
| `homeassistant_url` | `http://homeassistant:8123` | The only Home Assistant address the connector may reach. Origin only: no path or credentials. Changing it restarts the connector. |
| `metrics_token` | empty | A 64-character lowercase hex key that the Home Tunnel integration presents to reach this app. **The dashboard needs it.** If it is empty the app generates one, which you have to [copy out yourself](#using-the-generated-token). |
| `forward_client_ip` | `false` | Tell Home Assistant each visitor's real address (see below). Turn on only after Home Assistant trusts this add-on network as a proxy (see below). |
| `geolocation_lookup` | `false` | The starting value of *Show city names* (ipapi.co lookups). Countries don't depend on it. Changing this option later overrides the dashboard setting. |
| `websocket_limit_mb` | `8` | Largest single WebSocket message the tunnel passes (1–8 MB). Big frontend replies, such as the add-on store catalogue, need headroom here; lower it only to cap memory use. |
| `request_limit_mb` | `4` | Largest request body the tunnel passes (1–4 MB). |
| `response_limit_mb` | `64` | Largest response the tunnel passes (1–64 MB). |

### Visitors' real address

Without this, Home Assistant sees every visitor through the tunnel as this app's internal address
(for example `172.30.33.2`). That address is inside your network, so **a user set to *Local network
only* can still sign in through the tunnel**, Home Assistant's own login ban would block the app
(and so everyone outside), and HA's logs and sessions show the app instead of the visitor.

1. **Tell Home Assistant to trust the add-on network as a proxy.** On recent Home Assistant this
   lives in the UI, under *Settings → System → Network → HTTP server → Reverse proxy* (the `http:`
   block in `configuration.yaml` is migrated and then ignored there, and a repair reminds you to
   remove it):

   - Turn on **Trust X-Forwarded-For**.
   - Add the add-on network **`172.30.32.0/23`** as a trusted proxy. Use this whole range, not the
     app's single address: depending on how the connector reaches Home Assistant (for example a
     `homeassistant_url` pointing at your host's own LAN address rather than the internal
     `homeassistant` name), the request can arrive from another address in that range, and a
     single-host entry then rejects every forwarded request with HTTP 400.
   - Save. Home Assistant restarts and then asks you to **confirm** the change — it reverts
     automatically after a few minutes if you don't, so make sure you confirm it. (An unconfirmed,
     silently-reverted change is the usual reason forwarding "stops working".)

   On older Home Assistant without that UI, put the same thing in `configuration.yaml` and restart:

   ```yaml
   http:
     use_x_forwarded_for: true
     trusted_proxies:
       - 172.30.32.0/23   # the add-on network
   ```

2. Update this app to 0.7.11 or later **first**, then install relay 0.5.5 or later. Relay 0.5.5
   sends the visitor's address on every request, not only on WebSockets — the HTTP login flow is
   where a *Local network only* user is checked, so WebSocket-only forwarding isn't enough. It also
   sends a field that apps before 0.7.10 refuse, so in the other order every request fails until the
   app catches up. (0.7.10 accepts the field but doesn't apply the option; use 0.7.11.)
3. Turn on `forward_client_ip` on the **Configuration** tab. The app restarts its connection.

Check: sign in from outside your network; the new session's address should be your phone's, and a
*Local network only* user should be refused. The relay takes the address from the connection,
never from a header, so it can't be faked by a visitor. Trusting the whole add-on network also
trusts the other add-ons on it to claim an address, so run only add-ons you trust.

## Log

The **Log** tab names why the connector can't reach the relay (see [Troubleshooting](#troubleshooting)). It doesn't include addresses, host names or keys for these failures.

## What is stored

Everything stays in the app's private data:

- The connector key, pairing state and settings.
- The relay's last known address, used when its name can't be looked up or leads to another server, and for the certificate check while the tunnel is connected. Unpairing removes it.
- Caller addresses for 30 days (up to 2,048), with request counts, sign-in times and up to four device labels each.
- Per-minute traffic for 24 hours.
- The block list, which is also sent to the relay.
- The last 100 timeline events and 24 hours of per-minute tunnel uptime.
- A rotating audit log of requests (10 MiB, four backups).

Uninstalling the app or removing its data deletes all of this and unpairs it on this side.

# In the integration and its panel

Open **Home Tunnel** in the sidebar. It has four tabs: **Overview**, **Activity**, **Security** and **Settings**. On a wide screen the Overview, Security and Settings tabs lay their cards out in two columns; a phone keeps a single column. A small **?** next to a setting reveals the longer explanation (hover on a computer, tap on a phone).

## First-time setup

Open the panel. Until it is paired, **Overview** shows three steps:

1. **Create a setup code.** The app makes a one-time code and keeps it. The relay only ever gets its hash.
2. **Add its hash to the relay.** Copy the `web.config` line shown and set the empty `HaTunnelBootstrapCodeHash` line in the relay's `web.config` (the copy of `web.config.example`), using your host's file manager or FTP. Treat that line as a password.
3. **Connect to the relay.** Enter the relay's public address, such as `https://tunnel.example.com`, with no path, and choose **Pair**.

The app and relay prove to each other that they know the code, without sending it, and agree a permanent connector key. Pairing retries until it works or the code expires after 24 hours. If the relay rejects the hash, check the `web.config` line and the address.

Once pairing has finished and the connector shows **Connected**, blank the `HaTunnelBootstrapCodeHash` value in the relay's `web.config` again. The relay restarts and the connector reconnects on its own. From relay 0.5.7 a used hash can never pair again, so pairing again later needs a new setup code.

Then turn on **Forwarding** and sign in from a phone on mobile data to check it works.

## Overview

- **Status:** the title of the status card: *Online*, *Online, needs attention*, *Forwarding off*, *Connector offline* or *Public check failing*.
- **Uptime strip:** the last 24 hours in 15-minute slices: green when online, amber when forwarding was off, red when the connector was offline, grey when the app wasn't running. Each slice shows its worst minute; hover one for its time.
- **Forwarding:** the switch that lets the public address reach Home Assistant. It changes at once: if you're using the panel through the tunnel, turning it off disconnects you, and you have to turn it on again from your local network.
- **Public URL and versions:** the address to open (with **Copy** and **Open**) and the relay and app versions.
- **Latest block:** the newest blocked address and why. Select it to open the Security tab.
- **Connection details** (expand it): the connector, the public health check, uptime, reconnects, callers in the last 15 minutes, signed-in sessions, denied requests, server errors and the audit log. Every 30 seconds the app requests its own public address and confirms the request comes back through this tunnel; two failures in a row make it reconnect. If the relay's name leads to another server for a while, the check uses the last address that worked instead. A check that can't look up the relay's name, with no earlier address to fall back on, is skipped and doesn't count.
- **Traffic:** requests per minute, latency, denied and failed requests, and data out. Select a number to chart it over the last 1, 6 or 24 hours. History survives restarts. **CSV** saves the per-minute history in the range you're charting.
- **Timeline:** what happened lately: new sign-ins (someone completing Home Assistant's sign-in through the tunnel, not a signed-in app or browser connecting from a new address), blocks and unblocks, the tunnel going offline (with the reason) and coming back, forwarding changes, country rule and travel mode changes, relay updates and certificate warnings. Anything that needs you now (a burst of denied requests, an HTTPS certificate close to expiring, blocks the relay isn't enforcing) is listed in a **Notices** card above. The app keeps the last 100 events, whether or not notifications are on.

## Activity

One list with three views: **Callers**, **Requests** and **Blocked**. **Blocked** appears only when the country rule has denied a request or the relay has refused a WebSocket.

- **Callers:** addresses that reached the relay in the last 30 days, up to 2,048, with devices (such as *Safari · iPhone*), request count and when each was last seen. Each shows one status: *Signed in* (Home Assistant confirmed a sign-in from it), *Not signed in*, a count of recent denied answers and login attempts, or *Blocked*. Select an address for its details: status, requests, first and last seen, last sign-in, devices, its recent requests, and a block button with a duration. The block button on a row uses the duration last picked (1 day unless you changed it).
- **Requests:** the last 20 requests, with method, path, status, duration, time and address. **Problems only** shows just the denied and failed ones (4xx and 5xx). Query strings, ingress tokens and login-flow IDs are never shown.
- **Blocked:** requests the country rule denied, with the country, and WebSockets the relay refused, with path, address and reason (*Path not allowed* or *From another website*). If an app's web UI doesn't load through the tunnel, look here first.
- The search box filters **Callers** by address or device, and **Requests** by address or path. **All**, **Signed in** and **Unknown** narrow both by sign-in status. Neither applies to **Blocked**.
- **CSV** exports all callers or the recent requests, not only the filtered rows.

## Security

### Blocked addresses

The addresses **you** blocked by hand, each with its reason and how long is left. Add an address or range (like `203.0.113.0/24`) at the bottom with a duration, or **Unblock** one. Up to 256 entries; ranges no wider than /8 for IPv4 or /16 for IPv6. Blocking needs relay 0.5.0 or newer.

### Automatically blocked

A separate list, shown only when there's something in it: the addresses automatic lockdown blocked for a burst of denied requests or login attempts, each with why and how long is left. **Unblock** one early if you need to.

### Country rule

- **Off:** nothing is blocked by country.
- **Block these:** callers from the listed countries are blocked; every other country gets through.
- **Only allow these:** callers from the listed countries get through; every other country is blocked.

The rule is enforced **as each request arrives**: the app looks the caller's address up in the offline country database and, if the rule blocks that country, turns the request away at once. It never adds entries to your blocked addresses. The card shows how many requests the rule has blocked since the app started, and in **Block these** mode each country shows its own count. Add countries with the picker.

**A change is saved as soon as you make it, with no warning if it blocks you** (the only question asked is before removing the last allowed country). **The rule applies to every address, including ones that have signed in to Home Assistant.** Before you choose *Only allow these* from outside your network, check that your own country is in the list. If you'll be travelling, add the countries you'll visit first, or you'll be locked out until you change the rule from your home network.

**Travel mode** (shown while a rule is on) lets a country through for a while: pick it and how long (1 day to 90 days), then **Let through**. It turns itself off afterwards. Set it up before you leave.

### Automatic lockdown

On by default. An address is blocked for 60 minutes after **20 denied answers** (401 or 403) or **15 login attempts** within 10 minutes. A normal sign-in takes 2 or 3 attempts, so 15 is about five failed passwords. Addresses that have signed in to Home Assistant are never blocked automatically. **Change thresholds** sets the limits and the block time.

Don't use Home Assistant's own `ip_ban_enabled` for this: behind the tunnel every request reaches Home Assistant from this app, so an IP ban there would block the tunnel itself.

## Settings

### Relay

The paired address, the relay's response time, its HTTPS certificate (checked every 6 hours, on the server the tunnel is connected to), the relay and app versions, and whether a newer relay is out, with links to the release notes and update guide. Home Assistant updates the app; you update the relay by hand, following the update guide (it keeps your `web.config`).

### Notifications

Alerts always appear in the Overview timeline. Here you choose where else they go, and you can add more than one place: the Home Assistant notification bell, your phone, or any `notify` service. **Add a place** lists what's available. Each place has its own on/off switch and chooses which alerts it gets, so your phone can get everything while the bell only gets the important ones. **Send test** checks a place, and **Remove** drops it. (An earlier single choice is carried over as your first place.) The alerts are:

| Alert | When |
| --- | --- |
| Tunnel offline | The connector can't reach the relay for 3 minutes, and again when it's back |
| New sign-in | Someone completes Home Assistant's sign-in through the tunnel (a new login). Apps and browsers that are already signed in don't trigger it when they connect from a new network |
| Needs attention | Bursts of denied requests or server errors, or dropped audit events |
| Address blocked | Automatic lockdown blocks an address |
| Relay update | A new relay release is published |
| Certificate expiring | The relay's HTTPS certificate has less than 14 days left |

### Locations

**Country data** comes from DB-IP's free *IP to Country Lite* database ([IP geolocation by DB-IP](https://db-ip.com), CC BY 4.0). The app downloads it (about 5 MB) when it first starts and then once a month, and looks addresses up itself: no caller address is sent anywhere. If a download fails, it keeps using the last good copy. The card shows which edition is in use.

**Show city names** is optional and off by default. It allows the app to send public caller addresses to [ipapi.co](https://ipapi.co) for an approximate city. The current panel neither requests nor displays cities, so turning it on has no visible effect there. Countries don't use it. Results are cached for a day, at most 200 new addresses are looked up per day, and the card says when ipapi.co is limiting lookups.

### Maintenance

- **Rotate the connector key** replaces the connector key. The old key keeps working until the relay confirms the new one, so the tunnel only drops for a few seconds.
- **Clear caller history** forgets the caller list. Blocked addresses stay blocked.
- **Unpair** makes the app and the relay forget each other and stops the tunnel. To pair again you need a new setup code and `web.config` line. The relay must be reachable: the panel has no way to unpair only the Home Assistant side. If the relay is gone for good, follow [Re-pairing and manual recovery](https://github.com/amartins14/HA-Home-Tunnel/blob/main/docs/RELAY-DEPLOYMENT.md#re-pairing-and-manual-recovery).

Rotation, unpairing and blocking need relay 0.5.0 or newer. The panel says so if the relay is older.

## Sensors

The integration also adds sensors for status, traffic, latency, reconnects and the security review, for use in automations and cards.

Only one Home Tunnel integration entry can be added. **Reconfigure** on that entry changes the token; to change the hostname or port, delete the entry and add the integration again.

# Troubleshooting and limits

## Troubleshooting

- **Connector offline:** check the relay address opens in a browser, the IIS site has WebSockets on, and its app pool can write to `App_Data`. The app keeps retrying, and reconnects within about 10 seconds of the relay being back. The Overview timeline and the app log give the reason: *name lookup* (Home Assistant's DNS didn't answer), *connect* (the server didn't accept the connection or cut it off), *TLS* (the certificate wasn't accepted), or an HTTP status from the relay's web server, such as 503 while IIS restarts or 403 when the relay doesn't accept the connector key.
- **The app log says "Relay name lookup failed":** Home Assistant's DNS didn't answer for the relay's name. The app keeps using the last known address and tries a fresh lookup on every new connection, so the tunnel stays up. If it happens often, check the DNS servers under **Settings → System → Network**.
- **The app log says "The relay's name leads to another server":** Home Assistant's DNS gives an outdated address for the relay. The tunnel stays up on the last address that worked, but devices at home that use the same DNS can't open the public address meanwhile. Restart your DNS server or use another one, and check the relay's DNS records.
- **Pairing stuck with "rejected the setup code hash":** the `web.config` line doesn't match the current code, the relay is still paired, or (relay 0.5.7 and newer) that hash already completed an earlier pairing. Paste the line again, or make a new code.
- **Public check failing:** the relay answers, but requests aren't coming back through this tunnel. Usually a proxy or CDN in front of IIS, or a second relay worker. The app reconnects on its own.
- **An app's web UI doesn't load through the tunnel:** check **Activity → Blocked**. Home Assistant's own WebSocket and any WebSocket inside an app web UI are allowed (relay 0.5.1 or newer; older relays only allow Zigbee2MQTT's). Everything else is refused; these rules are fixed in the relay and app.
- **A data-heavy page (like the add-on store) shows "Connection lost":** update to app 0.7.9 and relay 0.5.4. Older versions cut off WebSocket messages over 1 MB, and the catalogue reply is several MB.
- **A country rule didn't block my test:** make sure the country database is ready in **Settings → Locations** — the rule can't act on a country until it can look the address up.
- **An iPhone offers to download a file called "authorize":** update the relay to 0.5.2. Older relays sent an empty error while Home Assistant reconnected, which Safari treats as a download.
- **The panel says notifications have no API access:** restart the app; if that doesn't help, reinstall it so Home Assistant grants the permission again.

## Limits

- The relay runs on IIS with ASP.NET Framework 4.8 only.
- The relay host sees traffic after TLS ends there; run it somewhere you trust.
- Caller addresses are what IIS sees. A proxy in front of IIS makes every caller look like the proxy.
- Ports 8099 (management API) and 8100 (metrics) are private to the app network. Never publish them.
