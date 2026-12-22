# Changelog

Release notes for Home Tunnel. Relay releases are installed manually on IIS; the Home Assistant app is updated through Supervisor.

## 0.11.4

- correct outdated claims and remove installation details from the guides and changelogs.
- restructure the README and app pages to the HACS documentation guideline.

## 0.11.3

Home Tunnel app 0.11.3. The IIS relay (0.5.9) and the integration (0.6.1) are unchanged.

- Fix: the certificate shown for the relay, and its warnings, now describe the server the tunnel is on. When Home Assistant's DNS gave an outdated address, the check could report the expiry date of the server at that address or a "not trusted" warning for up to 6 hours. While the tunnel is connected, the app now checks the address where the relay answered. It checks again within about 30 seconds if the tunnel then connects at a different address. While there is no tunnel, it checks the address the name lookup gives.

## 0.11.2

Home Tunnel app 0.11.2, with integration 0.6.1. The IIS relay is unchanged at 0.5.9. Update the integration in HACS and restart Home Assistant to get this fix; the app itself behaves as before.

- Fix: a new install can add the Home Tunnel integration before the app is paired, so you can pair from its panel. Adding it used to fail with "Cannot reach the Home Tunnel metrics endpoint", and after unpairing, the dashboard would not load again once Home Assistant restarted. Until pairing, the status sensor reads `not_paired` and the other sensors are unknown. This needs the integration's metrics port left at `8100`.

## 0.11.1

Home Tunnel app 0.11.1. The IIS relay (0.5.9) and the integration (0.6.0) are unchanged.

- Fix: **one slow live connection to Home Assistant no longer holds up everyone else.** When Home Assistant, or an app's web UI, was slow to take a message from a browser or to answer a close, the app waited for it for up to 10 seconds. Meanwhile requests and heartbeats from every visitor waited too. Each live connection now has its own queue in the app, and messages still arrive in the order they were sent. A connection that takes nothing for 10 seconds, or has more than 16 MB waiting, is closed on its own. All queues together are limited to 32 MB; if they fill up, the connection with the most waiting is closed.
- Fix: reloading a page no longer runs into the limit of 8 live connections because the old ones are still closing. A connection whose browser has left gets up to 10 seconds to deliver its last messages and close, and is then cut.
- Fix: when a browser leaves while its live connection to Home Assistant is still being set up, that connection is now dropped. It used to stay open and take up one of the 8 places.

## 0.11.0

Home Tunnel app 0.11.0. The IIS relay (0.5.9) and the integration (0.6.0) are unchanged.

- Fix: the tunnel keeps working when the relay's name leads to the wrong server. A DNS server could answer with an outdated address for the relay for a while. The app's public check went there and failed twice, so it closed a tunnel that was working and then couldn't reconnect. The app now remembers the last address where the relay answered on a tunnel. When a fresh lookup leads to a server that doesn't accept the app, it tries the remembered address, for the tunnel, the public check and its other relay requests. If you really move the relay, the tunnel follows as soon as the new one accepts the app's key.
- Fix: the same address is used when the lookup fails or takes longer than 3 seconds, and then for the certificate check too. The relay's HTTPS certificate is always checked against its host name. The address is kept in the app's private data, is still there after a restart, and is removed when you unpair.
- If a lookup fails and no address is remembered yet, the public check is skipped instead of counting towards a reconnect.
- Fix: the tunnel comes back within about 10 seconds of the relay being available again, for example after a relay update. The wait between attempts could grow to 30 seconds, and stayed there after a working connection ended with an error. It is now at most about 9 seconds, and starts again at 2 seconds after any connection the relay answered on. This stays under the relay's limit of 10 connections a minute.
- The app also restarts its connector process quickly again after it has run for a minute. Each restart, such as after changing the Home Assistant address, used to make the next one slower.
- **Outages explain themselves.** When the app can't reach the relay, the Overview timeline now says why: the name lookup failed, the connection failed, the certificate wasn't accepted, or the relay's web server answered with an HTTP error such as 503. One entry appears when the outage starts and one when it ends, with how long it lasted, however many times the app retried. A drop that is fixed by the first retry isn't listed. The app log names the same reason, without addresses, host names or keys.
- Fix: the **Tunnel offline** alert is sent after 3 minutes without the relay. Every retry used to restart those 3 minutes, so the alert might never come. It now also gives the reason.

## 0.10.1

Home Tunnel app 0.10.1, with relay 0.5.9. The integration is unchanged at 0.6.0. Both sides are fixed, and each works with the older version of the other. For the whole fix, also update the relay by hand on the IIS host by following [Updating the IIS relay](https://github.com/amartins14/HA-Home-Tunnel/blob/main/docs/RELAY-DEPLOYMENT.md#updating-the-iis-relay), which keeps your `web.config` and `App_Data`.

- Fix: **one slow visitor no longer holds up everyone else.** When a phone on a weak network, or one that had just changed network, stopped reading, the relay waited for it for up to 10 seconds per message. Meanwhile other visitors got nothing, and the tunnel could drop. From relay 0.5.9, each visitor's live connection has its own queue in the relay. A visitor that takes nothing for 10 seconds, or has more than 16 MB waiting, is disconnected on its own. All queues together are limited to 32 MB; if they fill up, the visitor with the most waiting is disconnected.
- Fix (relay 0.5.9): the relay no longer drops the tunnel when one message to Home Assistant takes more than 10 seconds to send. Only the request or live connection it belongs to fails. A connection that is really gone is still noticed within the same limits as before.
- From relay 0.5.9, when Home Assistant ends a live connection, the visitor gets the last messages and a normal close instead of a cut connection.
- Fix (app): one slow page or live connection no longer drops the tunnel for everyone. When the relay didn't take a message within 10 seconds, the app used to close the whole tunnel. Now only the affected request or browser connection ends, and the tunnel stays up through a short pause (tested with 13 seconds).
- The app's heartbeats go ahead of waiting page data, so a busy tunnel isn't mistaken for a broken one. The tunnel still closes when the connection breaks, when the relay stops answering (after 30 to 45 seconds), when a message is invalid, or when the audit log can't be written.
- Fix: the app no longer cancels a response that hasn't started or has already ended. The relay answers that by dropping the tunnel.

## 0.10.0

Home Tunnel app 0.10.0, with integration 0.6.0. The IIS relay is unchanged at 0.5.8.

- **Integration 0.6.0: Home Assistant asks for a new metrics token when the old one stops working.** If you change `metrics_token`, or the integration has the wrong one, the entities used to just show as unavailable. Now Home Assistant prompts you to reauthenticate the Home Tunnel entry. Enter the new token; it is checked against the app first and saved only if the app accepts it. Other connection problems behave as before, and so does the app itself.

## 0.9.3

Home Tunnel app 0.9.3. The integration stays at 0.5.0 and the IIS relay at 0.5.8.

- Fix: the **signins** column in the traffic CSV export now counts new logins, the same as the "New sign-in" alert. It used to count every signed-in connection, so an app or browser reconnecting added one each time. Minutes recorded before the update keep their old, higher counts until they age out of the 24-hour history.

## 0.9.2

- run integration tests and import all integration entry modules.

## 0.9.1

- check integration version lockstep and app changelog heading.

## 0.9.0

Home Tunnel app 0.9.0, with integration 0.5.0. The IIS relay is unchanged at 0.5.8.

- **Integration 0.5.0: only one Home Tunnel entry can be added.** The dashboard always used just one entry, so a second one was misleading. Adding the integration again now stops with Home Assistant's "Already configured" message and leaves your entry as it is. If you already have more than one, none is removed for you; delete the extra ones under **Settings → Devices & services**. The app itself behaves as before.

## 0.8.6

Home Tunnel app 0.8.6, with relay 0.5.8. The integration is unchanged at 0.4.2. Update the relay by hand on the IIS host to get this fix by following [Updating the IIS relay](https://github.com/amartins14/HA-Home-Tunnel/blob/main/docs/RELAY-DEPLOYMENT.md#updating-the-iis-relay), which keeps your `web.config` and `App_Data`; the app itself behaves as before.

- Fix: a Home Assistant page that opens a live connection (a WebSocket) can no longer break the whole tunnel because of an odd visitor address. The relay used to pass the visitor's address along as-is, and if it was ever not a valid IP address the app rejected the message and dropped the tunnel for everyone. The relay now checks the address the same way it does for normal requests and leaves it out when it isn't valid.

## 0.8.5

Home Tunnel app 0.8.5. The IIS relay (0.5.7) and the integration (0.4.2) are unchanged.

- The relay ZIP now contains `web.config.example` instead of `web.config`, so extracting an update over a working relay no longer overwrites your settings or setup-code hash. On a first install, copy `web.config.example` to `web.config` and then set `HaTunnelBootstrapCodeHash`. To update, follow [Updating the IIS relay](https://github.com/amartins14/HA-Home-Tunnel/blob/main/docs/RELAY-DEPLOYMENT.md#updating-the-iis-relay): replace `App_Code`, the `.ashx` files and `robots.txt`, keep your `web.config` and `App_Data`, and merge any new settings from `web.config.example`.

## 0.8.4

Home Tunnel app 0.8.4, with integration 0.4.2. The IIS relay is unchanged at 0.5.7.

- **Privacy: integration 0.4.2.** Downloaded diagnostics no longer include the app's hostname, caller IP addresses, sign-in details, lockdown candidates, country denial records or device labels. The metrics token stays redacted, and totals such as request counts and denials per country are still included. A diagnostics file downloaded with an earlier version may contain these details, so check it before sharing it.

## 0.8.3

Home Tunnel app 0.8.3, with integration 0.4.1. The IIS relay is unchanged at 0.5.7.

- The documentation and the integration's setup forms now say that the Home Tunnel integration is required and is the only dashboard, and explain how to set `metrics_token` or copy the generated one. No behaviour changes.

## 0.8.2

Home Tunnel app 0.8.2, with relay 0.5.7. The integration is unchanged at 0.4.0. Update the relay by hand on the IIS host to get this fix; the app itself behaves as before.

- **Security: relay 0.5.7.** A setup code can pair the relay only once. A paired relay now refuses every new pairing attempt, whatever hash sits in `web.config`. When pairing finishes, the relay records a fingerprint of the setup hash it used (never the hash itself) and keeps that record across an unpair and IIS restarts. To pair again after unpairing, you need a newly generated setup code. Before this, anyone who could read `web.config` could use the old hash to pair their own connector after an unpair. A relay paired before 0.5.7 keeps working after the update. When you unpair it, it retires whatever setup hash is in `web.config` at that moment. The relay deployment guide now explains how to blank `HaTunnelBootstrapCodeHash` once pairing finishes, and how to update or roll back without bringing back an old hash. The app already generates a fresh code each time.

## 0.8.1

- make the supervisor-token test portable across platforms.

## 0.8.0

Home Tunnel app 0.8.0, with integration 0.4.0. The IIS relay is unchanged at 0.5.6, so there is nothing to update on the relay host.

- **Install both parts.** The app runs the tunnel; the **Home Tunnel integration** (from this repository, through HACS) is the dashboard. Set `metrics_token` in the app's Configuration tab and use the same token when you add the integration. The README and the app's Documentation tab walk through it.
- **Security: the app's management API now accepts only the token.** Port 8099 used to also trust requests from the Supervisor's address; it now refuses anything without the `metrics_token`, and the leftover setup page from before 0.7.20 is removed. If your dashboard stops loading after updating, check that the integration has the same token as the app (use **Reconfigure** on the integration).
- Integration 0.4.0: the dashboard's **Overview** gets back what the old add-on page had: the 24-hour uptime strip, the latest block (select it to open **Security**), traffic charts over 1, 6 or 24 hours with a CSV export (select a number to chart it), and the timeline of sign-ins, blocks and outages.
- Integration 0.4.0, fix: the setup and reconfigure forms show their labels and error messages again (it now ships `translations/en.json`).

## 0.7.24

- "New sign-in" alerts now mean a new login, not a new network. They used to fire whenever a signed-in connection came from an address that had never signed in before, so a phone moving between Wi-Fi and mobile data, or to another Wi-Fi, set it off every time. The connector now notices Home Assistant's own login screen completing through the tunnel and alerts only then. An app or browser that is already signed in just renews its session from wherever it is and never triggers it. The alert says what signed in (a Home Assistant app for iOS, Android or macOS, or a web browser), which kind of device, and from which address. Only HA's public app identifier and the outcome of each login step are read; usernames, passwords, MFA codes and the code HA hands back are never looked at or stored. The first run after updating starts fresh, so there's no burst of old alerts. Matching Home Tunnel integration 0.3.2 updates the alert's description in the panel.

## 0.7.23

- Fix: live camera views now play through the tunnel. A camera's live stream (MJPEG) has no set length and never ends, so the tunnel used to try to buffer the whole thing and gave up — away from home the camera pop-up showed a broken image, even though still snapshots came through. The connector now passes a live stream straight through, frame by frame, with no size cap, so it plays for as long as you keep it open. To stop long streams being cut off after about a minute, also install the matching IIS relay update (relay 0.5.6) from the relay deployment guide; until then live views work but stop after roughly a minute.

## 0.7.22

- Fully removes the add-on's web UI and sidebar entry (0.7.21 kept ingress on, which still shows a panel). The add-on now has no ingress; the Home Tunnel integration panel reaches its API directly on the internal network. If you have the integration, you'll see a single Home Tunnel entry in the sidebar.

## 0.7.21

- The add-on no longer shows its own sidebar page. Home Tunnel is managed from the **Home Tunnel** integration panel; the add-on keeps a hidden ingress endpoint only so that panel can reach its API. (If you installed the integration, you'll now have a single Home Tunnel entry in the sidebar instead of two.)

## 0.7.20

- The setup screen moves into a real Home Assistant panel. Add the **Home Tunnel** integration (Settings › Devices & services) and manage everything — status, forwarding, blocks, country rules, notifications and pairing — from the **Home Tunnel** page in the sidebar, built with Home Assistant's own controls so it follows your theme exactly. The add-on's own setup page is now a short pointer to that panel.
- The add-on's management API accepts the existing metrics token (in addition to the unchanged ingress-only check), so the integration's admin-only panel can drive it over the connection it already uses. Nothing about the ingress path changes.

## 0.7.19

- The setup page now uses ha-panel-kit 0.4.1 (MIT), bundled inline in the page, so it still needs no extra files and keeps its strict Content-Security-Policy.
  - No browser pop-ups or native controls: the browser's confirm dialogs are Home Assistant-style dialogs that list what will happen; dropdowns, the lockdown number boxes and the switches are the kit's Home Assistant-style controls.
  - Base Home Assistant look: the page reads Home Assistant's theme variables only, with Home Assistant's current defaults when it can't read the theme. Cards use Home Assistant's card variables and buttons are pill-shaped. Charts stay as they are, in theme colours.
  - The "?" help and the live theme sync come from the kit (same behaviour; the theme sync now also copies Home Assistant's card, font and header variables).

## 0.7.18

- Fix: 0.7.17 wouldn't connect. Its new country-enforcement module was left out of the add-on image, so the connector crash-looped and the tunnel never came up. The module is now included (and a build check makes sure none is missed again).

## 0.7.17

- Country rules no longer fill up **Blocked addresses**. A country rule now checks each request's country as it arrives and turns it away on the spot, instead of adding a block entry for every address. **Blocked addresses** is now just the addresses you blocked yourself; automatic lockdown blocks moved to their own **Automatically blocked** list. The Country rule card shows how many requests each country has had turned away, and the Activity **Blocked** view lists country-rule denials. Any old country entries are cleared from your block list automatically.

## 0.7.16

- The **?** help icons now match the user's other apps: the same help-circle outline, the same size, and the same behaviour everywhere. Hover one (or focus it with the keyboard) to read the explanation; on a phone, tap to show it and tap away or scroll to close.

## 0.7.15

- The dashboard uses the whole window on wider screens: **Overview**, **Security** and **Settings** lay their cards out in two columns on desktop and landscape tablets, while phones keep the single column.
- Less on-screen text, AdGuard-style. Each page now shows just what you need to make a choice, with the longer explanations tucked behind a small **?** next to the setting. Hover it on a computer; on a phone, tap to show it and tap away or scroll to close.

## 0.7.14

- Notifications can now go to more than one place at once. Add the notification bell, your phone and any `notify` service side by side, each with its own on/off switch and its own choice of alerts — so your phone can get everything while the bell only gets what matters. **Add a place** and **Remove** manage the list, and **Send test** checks one place. Your existing single choice carries over as the first place.
- Trimmed the wordier help text on the **Security** and **Settings** tabs down to what you need to make a choice, and tucked the longer explanations behind a small **i** you can tap.

## 0.7.13

- Documentation: clearer setup for forwarding visitors' real address. Set the trusted proxy in Home Assistant's **Settings → System → Network** (the `http:` block in `configuration.yaml` is migrated and ignored on recent Home Assistant), trust the whole `172.30.32.0/23` add-on network rather than a single address, and confirm the change when Home Assistant prompts so it isn't auto-reverted. Relay unchanged (0.5.5).

## 0.7.12

- `forward_client_ip` takes effect: 0.7.11 still couldn’t read the option, because the service also runs without root. The add-on now reads it (and the size limits) as root at start-up.
- Added a Ko-fi support link.

## 0.7.11

- The tunnel’s size limits are now adjustable in the add-on **Configuration**: the largest request body, WebSocket message and response, in MB (up to the relay’s built-in ceilings). Lower them to cap resource use; changing one restarts the add-on briefly.
- Removed the Developer section from the dashboard. The allow-list (“what the tunnel lets through”) is unchanged and still fixed in the relay and app; it is just no longer shown.
- Use a neutral example address range in the country-database tests.
- `forward_client_ip` now takes effect: the connector couldn’t read the option, so Home Assistant kept seeing every visitor as the app.

## 0.7.10

- Relay 0.5.5 sends each visitor's address with HTTP requests too, not only WebSockets. It is the socket address; headers a visitor sends are still ignored.
- New app option `forward_client_ip` (off by default): pass that address to Home Assistant as `X-Forwarded-For`. Without it, Home Assistant sees every tunnel visitor as this app's internal address, so a user's *Local network only* setting doesn't stop them signing in through the tunnel, and Home Assistant's login ban would block the app itself. Turn it on only after adding the `http:` settings in the app's documentation: until Home Assistant trusts the app, it refuses requests carrying the header.

## 0.7.9

- Large frontend replies no longer drop the connection. The add-on store (HACS) catalogue and other multi-megabyte WebSocket messages were cut off by a 1 MB per-message limit; raised it to 8 MB (tunnel frame limit 12 MB). Needs relay 0.5.4.
- New **Developer** section in Settings: “What the tunnel lets through” moved here from Security, alongside the tunnel’s size limits (read-only).
- Fixed a stray “null” shown at the bottom of the dashboard.

## 0.7.8

- Relay 0.5.3: pass Home Assistant's `X-Frame-Options` and `Content-Security-Policy` through to the browser, and set `Strict-Transport-Security` on what the relay serves over HTTPS. Earlier relays dropped these, so the tunnelled frontend had no clickjacking or HSTS protection.
- Let crawlers fetch the IIS relay so they can read its no-index response header.
- Add an app icon and logo for the Home Assistant app store, and rewrite the README, app documentation and architecture guide with screenshots, badges and My Home Assistant buttons.

## 0.7.7

- Redesigned the dashboard to be less cluttered. A new **Security** tab holds blocked addresses, the country rule, automatic lockdown and what the tunnel lets through.
- Overview is one status card and one traffic chart: select a number to chart it. Connection details fold away.
- Activity is one list that switches between callers, requests and refused WebSockets, with one status per caller and a country filter.
- Settings groups the relay and versions, notifications, locations and maintenance (key rotation, clearing history, unpairing).
- Travel mode: let a country through the country rule for 1 to 90 days. It lifts that country's existing blocks and ends by itself.
- Caller details: select an address for its country, devices, sign-in and first-seen times, recent requests and block controls.
- **Problems only** on Activity's request list shows just the denied and failed requests.
- A timeline on Overview lists sign-ins, blocks, outages, forwarding and rule changes, with anything that needs you pinned on top. The app keeps the last 100 events.
- A 24-hour uptime strip on Overview shows when the tunnel was online, had forwarding off or was offline.
- Overview shows the latest block. The About text in Settings is gone.
- Clearer country rule: it says in plain words what it blocks and how many recent callers that hits, asks before a change blocks callers (or you), and confirms before switching between blocking and allowing. Removing a country, turning the rule off or using travel mode now lifts that country's existing blocks at once, instead of leaving them for up to 30 days.

## 0.7.6

- Country rules now block addresses that have signed in to Home Assistant too. The dashboard asks before saving a rule that would block the browser you're using.
- Keep the page's scroll position when it refreshes; it no longer jumps to the top.

## 0.7.5

- Look up countries offline with DB-IP's free country database (IP geolocation by DB-IP, CC BY 4.0), downloaded once a month. Every caller gets a country within seconds, with no rate limits or daily cap, and no caller address is sent anywhere. Country rules no longer depend on ipapi.co.
- City names on Activity are now a separate, optional setting (*Show city names*) that still uses ipapi.co.

## 0.7.4

- Show which kind of device used each caller address, such as "Safari · iPhone" or "Home Assistant app · iOS 18", from the User-Agent of the browser or app that opened Home Assistant. Only this short label is kept, up to four per address. Search, CSV export and new sign-in notifications include it.
- Needs relay 0.5.2 to stop iPhones offering to download a file named "authorize" while Home Assistant reconnects.

### Relay 0.5.2

- Give every relay error a body and a content type. A bare 502 or 503 while the connector reconnected made Safari, and home-screen web apps above all, offer to download the sign-in page as a file named "authorize". Browsers now get a short page that retries by itself.

## 0.7.3

- Bring the configuration and security guides up to date, and remove emoji from the documentation.
- Show countries as two-letter codes instead of flag emoji on the Activity and Settings pages.
- Fix country blocking missing most callers: location lookups now run one at a time, pause when ipapi.co rate-limits, and retry instead of remembering an empty answer for 15 minutes. The Settings page says when lookups are limited or used up.
- Fix the dashboard's location lookups failing through the tunnel on hosts whose firewall refuses a comma-separated list of IP addresses.
- Fix the notify service list failing on installs with many integrations, and the release check, which could read a partial answer.

## 0.7.2

- Let every app web UI work through the tunnel, not only Zigbee2MQTT: WebSockets anywhere below an app's web UI address are now allowed. Home Assistant checks the app session for these; paths that try to step outside are still refused.
- Show what the tunnel lets through on the Settings page, read-only, including whether Companion app connections are allowed.
- List the WebSocket connections the relay refused on the Activity page, with the reason, so a broken app web UI is easy to diagnose.
- Hide app web UI session tokens in every displayed path, not only on the socket path.
- Needs relay 0.5.1 for app web UIs other than Zigbee2MQTT and for the refused list.

### Relay 0.5.1

- Allow WebSockets anywhere below an app's web UI address, and keep refusing percent-encoded and dot segments.
- Remember the last 20 refused WebSocket connections and report them, and whether Companion app connections are on, to the authenticated app.
- Hide app web UI session tokens in every displayed path.

## 0.7.1

- Fix the dashboard failing to load (`/api/status` returned an error) in 0.7.0.

## 0.7.0

- Replace the MyStay-style dashboard with one that matches Home Assistant and the Access panel: theme colours, Overview / Activity / Settings tabs, and a step-by-step relay setup.
- Keep 24 hours of per-minute traffic in the app (requests, latency, data sent, denied and failed answers, sign-ins) and chart 1, 6 or 24 hours.
- Block an address or range at the relay from the Activity page, for a set time or until you unblock it.
- Automatic lockdown, on by default: block an address for an hour after 20 denied answers or 15 login attempts in 10 minutes. Addresses that have signed in to Home Assistant are never blocked automatically.
- Send notifications through Home Assistant when the tunnel goes offline or recovers, a new address signs in, the security review needs attention, an address is blocked, a relay update is published, or the relay certificate is about to expire. The app now has Home Assistant API access for this; the connector still has none.
- Block by country on first sight: block listed countries, or allow only listed ones. Needs caller locations (ipapi.co); turning locations off also turns off country data and country blocking. Each new address is checked once, its first requests still get through, signed-in addresses are never blocked, and lookups share the 200-a-day limit.
- Show each caller's country, a per-country summary, and a country filter on the Activity page.
- Rotate the connector key and unpair from the Settings page.
- Check the relay's HTTPS certificate expiry and response time.
- Show callers in the last 15 minutes and open signed-in sessions.
- Export callers, recent requests and traffic history as CSV.
- Requires relay 0.5.0 for blocking, key rotation and remote unpairing. Older relays keep working without these.

### Relay 0.5.0

- Enforce the app's block list (`App_Data/home-tunnel-blocks.json`) before a request reaches the connector.
- Add authenticated `rotate`, `confirm_rotation`, `unpair` and `blocks` pairing actions; the old key keeps working until the app confirms the new one.
- Report supported features from the `version` action.

## 0.6.1

- Keep the Home Tunnel wordmark inside the desktop sidebar and label the connection status.

## 0.6.0

- Match the MyStay dashboard layout on desktop and mobile, with a system, light or dark theme and a local accent picker.
- Separate requests and callers in Activity and move pairing and preferences into focused dialogs.

## 0.5.1

- Filter recent activity by caller search and authenticated or unknown status.
- Click an IP in the caller list or request log to filter both views to that address.
- Label IPs with a confirmed Home Assistant login as “This device”.

## 0.5.0

- Show every sanitized relay path and keep a searchable, private caller IP history with confirmed HA login status.
- Keep caller IP history for 30 days, cap it at 2,048 addresses, and add a clear-history control.
- Record all successful frontend requests in the recent activity list.
- Show up to 20 recent relay requests instead of 10.

## 0.4.9

- Replace the AdGuard-like layout with Home Tunnel's own responsive sidebar and navy-and-teal theme.
- Keep the overview to core connection health, request rate, latency, active WebSockets, and one live graph.
- Show caller IP addresses and sanitized request paths in the recent activity list.
- Offer optional, disabled-by-default approximate geolocation through ipapi.co; the provider receives each public caller IP looked up.
- Mask ingress tokens and login-flow IDs, and omit query strings from displayed paths.
- Keep request identity and location cache data in bounded, in-memory buffers.

## 0.4.8

- Replace the dashboard's text arrow brand mark with an inline shield-and-route icon.

## 0.4.7

- Split the app into Dashboard, Settings, About, and Activity views.
- Add live graphs for request rate, traffic, and latency with a selectable time window.
- Use Home Assistant's internal destination automatically; retain the Configuration-tab override for advanced networks.
- Restyle the dashboard with a dark overview, metric cards, and responsive management panels.
- Keep relay controls, setup, version information, and activity in the Home Tunnel app.
- The Home Assistant app reports the paired relay version and checks the public compatibility manifest.
- Add an authenticated relay version action and a manual IIS update guide.
- Keep older relay deployments connected when version reporting is unavailable.
- Declare Home Assistant Core 2026.9.0 as the minimum version for the app and optional integration.
- Add automated connector, relay, container-build, and custom-integration import checks.
- Add the MIT license, contribution instructions, and explicit stable-release gates.

## 0.4.6-dev

- Rework the single dashboard into a responsive, AdGuard-inspired dark layout with a compact header and statistics cards.
- Keep setup, connection controls, settings, and relay release information reachable on the same page.

## 0.4.5-dev

- Explain when the relay version matches development metadata but no stable release is available.
- Prepare tagged development releases with verified relay packages and changelog notes.

## 0.4.4-dev

- Generate and persist a private metrics credential when none is configured, so the unified dashboard shows telemetry without extra setup.

## 0.4.3-dev

- Combine connection management and private relay telemetry in the single Home Tunnel ingress dashboard.
- Keep the Home Assistant URL and optional metrics token available in the app's Configuration tab, with changed app options reconciled on restart.
- Remove the separate Lovelace dashboard; the custom integration remains optional for HA entities.

## 0.4.2-dev

- Add a named Home Tunnel ingress sidebar panel and manage the local Home Assistant URL from the app web UI.
- Store the editable URL in private app state and restart the connector when it changes.

## 0.4.1-dev

- Fix connector startup when Home Assistant keeps `/data/options.json` root-only by passing only the configured destination URL into the isolated connector environment.
- Keep Supervisor options unreadable by the connector; its explicit destination remains validated by the existing URL policy.

## 0.4.0-dev

- Development version; not a supported public release.
