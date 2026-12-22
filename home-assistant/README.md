# Home Tunnel

Reach your Home Assistant from anywhere through a relay you host. No open ports at home and no third-party cloud; Home Assistant still handles every sign-in.

![Supports aarch64](https://img.shields.io/badge/aarch64-yes-41BDF5?style=flat-square) ![Supports amd64](https://img.shields.io/badge/amd64-yes-41BDF5?style=flat-square) ![Home Assistant 2026.9+](https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5?style=flat-square&logo=homeassistant&logoColor=white)

Home Tunnel has two parts inside Home Assistant, and you need both:

- **This app** runs the tunnel. You use its **Configuration**, **Info** and **Log** tabs. It has no web page of its own.
- **The Home Tunnel integration**, installed from the same repository through the Marketplace or HACS, provides the panel in the sidebar (the only dashboard) and the sensors.

## Before you install

You also need a relay: a Windows IIS site with ASP.NET Framework 4.8, WebSockets and URL Rewrite, on a hostname with a valid HTTPS certificate. The relay package is attached to each [GitHub release](https://github.com/amartins14/HA-Home-Tunnel/releases/latest).

## What you get

**In the app**

The app does this work. You set up blocking, country rules and notifications in the integration's panel.

- One outgoing connection to your relay, forwarding to Home Assistant only.
- Blocking at the relay by address or range, automatically after repeated failures, or by country.
- App web UIs through the tunnel: Zigbee2MQTT, Node-RED, ESPHome and others.
- Notifications through Home Assistant when the tunnel goes down, someone new signs in, or the relay needs attention.
- Options for the metrics token, size limits, visitors' real addresses and city lookups.

**In the integration and its panel**

- One switch to turn public access on or off, with a live check that your public address reaches Home Assistant.
- Pairing with a one-time code, plus key rotation and unpairing.
- Up to 24 hours of traffic charts: requests, latency, denied and failed requests, and data out.
- Callers for 30 days, with device type and sign-in status, and CSV export.
- Status, traffic and security sensors, and a panel that follows your Home Assistant theme.

## Install

**The app**

1. Install **Home Tunnel** and set `metrics_token` on its **Configuration** tab to 64 lowercase hexadecimal characters.
2. Start the app. If you left the token empty, the app generates one in `/data/state` that you have to copy out yourself (see the **Documentation** tab).

**The integration**

1. Add `https://github.com/amartins14/HA-Home-Tunnel` to the Marketplace (or HACS) as a custom repository of type *Integration*, download **Home Tunnel** and restart Home Assistant.
2. Add **Home Tunnel** under **Settings → Devices & services** and enter the app's hostname, port `8100` and the token.

Then open **Home Tunnel** in the sidebar to pair with your relay.

## Permissions

- **Home Assistant API:** used only to list notify services and send notifications. The connector, which handles the public traffic, never receives this access and refuses to start if it finds it.
- **Country data:** a free database downloaded from db-ip.com once a month; addresses are looked up inside the app. City lookups are optional and use ipapi.co.
- **No web page:** the app's management API on the internal app network accepts only the metrics token, which the integration's admin-only panel uses.
- No host network, Docker socket, privileged mode or Home Assistant configuration folder.

Open the **Documentation** tab for setup and a tour of every screen.

## Support

If Home Tunnel is useful to you, you can support its development on [Ko-fi](https://ko-fi.com/amdeploy). Thank you.
