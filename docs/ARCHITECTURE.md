# Architecture

```mermaid
flowchart LR
    subgraph internet[Internet]
        browser["Browser or<br/>Companion app"]
    end
    subgraph host[Your IIS host]
        relay["Relay<br/>_relay.ashx · _connect.ashx · _pair.ashx"]
        state[("App_Data<br/>pairing state · block list")]
        relay --- state
    end
    subgraph ha[Home Assistant host]
        subgraph app[Home Tunnel app]
            service["Setup service<br/>management API · pairing · alerts"]
            connector["Connector<br/>unprivileged"]
            service -- "starts, reads metrics" --> connector
        end
        core["Home Assistant"]
    end
    browser -- HTTPS / WSS --> relay
    connector -- "outgoing WSS<br/>connector key" --> relay
    connector -- "HTTP to one fixed origin" --> core
    service -- "pairing, forwarding, blocks<br/>(HTTPS, connector key)" --> relay
    service -. "notifications only" .-> core
```

## Parts

**Relay** (`relay/`): classic ASP.NET handlers on IIS.

- `_relay.ashx` receives every public request (URL Rewrite sends everything there). It turns away blocked addresses, refuses everything while forwarding is off or the connector is missing, limits concurrency, and passes requests to the connector as framed messages.
- `_connect.ashx` accepts the connector's WebSocket when it presents the connector key. Its receive loop never waits for a visitor or for a send:
  - Each visitor's WebSocket has its own queue and a single sender, up to 16 MiB per visitor and 32 MiB in total. A visitor that goes over its limit, or takes nothing for 10 seconds, is closed on its own and the connector gets one `ws_close`. When the shared limit is reached, the visitor with the most queued is closed.
  - Pongs and telemetry are sent by a separate task.
  - Cancelling a .NET WebSocket send aborts the whole socket, so a send to the connector is cancelled only when the tunnel ends. A request that waits more than 10 seconds for its send fails alone. A dead connector is found by the readiness limit (20 seconds) and the receive limit (60 seconds).
- `_pair.ashx` handles pairing (challenge, claim, finalize), forwarding on and off, the version check, key rotation, unpairing, the block list and the list of refused WebSockets. Everything after pairing needs the connector key.
- State lives in `App_Data`: `home-tunnel-state.json` holds the origin, a hash of the key and the forwarding flag; `home-tunnel-blocks.json` holds the block list the app sent.

**Connector** (`home-assistant/connector/connector.py`): runs as an unprivileged user with no capabilities, no Home Assistant configuration folder and no Home Assistant API token, and checks all of that before connecting. It validates every frame from the relay, joins each request path to the one configured Home Assistant origin, rejects redirects, and only allows Home Assistant's WebSocket and WebSockets below an app web UI's ingress address (no percent-encoded or dot segments). The relay applies the same rule and remembers its last 20 refusals for the dashboard. It also probes its own public address to prove requests return through this connection, and serves read-only metrics on the private app network (`metrics.py`, port 8100): per-caller history, 24-hour traffic and lockdown candidates.

One task in the connector writes to the relay. Heartbeats, refusals and close notices go ahead of page data. A request or browser socket whose message isn't written within 10 seconds ends on its own; the tunnel closes only when the connection breaks, no heartbeat is answered for 45 seconds (or nothing at all arrives for about 30), a frame is invalid, or audit storage fails.

In the other direction, the connector's receive loop never waits for Home Assistant. Each WebSocket to Home Assistant has its own ordered queue and a single sender, up to 16 MiB per socket and 32 MiB in total; tiny messages count as 256 bytes, and a socket with nothing waiting always gets its message accepted. A socket that goes over its limit, or takes more than 10 seconds for one message, is cut on its own and the relay gets one `ws_close`. When the shared limit is reached, the socket with the most queued is cut. A `ws_close` from the relay goes through the same queue, so it applies after the data sent before it, and the socket then has 10 seconds in total to deliver and close. Closing sockets don't count towards the 8 open ones, but at most 8 may be closing: beyond that the oldest is cut.

**Setup service** (`home-assistant/connector/service.py`): serves the management API the dashboard uses (port 8099 on the private app network; every request needs the `metrics_token` as a bearer token, and no address is trusted without it) and supervises the connector process. The app has no web page of its own. Background tasks:

- pairing, finalizing, and finishing interrupted key rotations;
- checking the relay version every 5 minutes and its HTTPS certificate every 6 hours;
- every 15 seconds: applying automatic lockdown, sending the block list to the relay when it changes, and raising notifications;
- every minute: fetching the relay's refused WebSocket list for the Activity page;
- monthly: downloading DB-IP's free country database, which `countrydb.py` loads into compact arrays (about 15 MB) for offline country lookups.

**Relay name lookups** (`home-assistant/connector/relaydns.py`): both processes reach the relay through one resolver. Every new connection tries a fresh lookup first. The last address where the relay answered a tunnel's ping is kept in `/data/state/relay-address.json` (mode 0600), for that host name only. It is used when the lookup fails or takes longer than 3 seconds, and as a second try when the lookup gives a different address and the server there doesn't accept the connector, the public check or a relay request. Pairing requests never get that second try. The certificate check uses the remembered address while the tunnel is connected and the lookup while it isn't, and runs again when the tunnel turns out to be at another address. A public check that only works at the remembered address keeps the tunnel, unless the relay at the looked-up address accepts the connector key: then the relay has moved, and the connector reconnects to it. TLS validates the certificate against the relay's host name on every address, before the connector key is sent.

**Outages** (`home-assistant/connector/relayfailure.py`): both processes reduce a failed relay request to one fixed word (`lookup`, `connect`, `tls`, `http_<status>` or `other`), so logs and the timeline never carry host names, addresses or exception text. The connector writes that word, when the tunnel went down and the last finished outage to `/data/state/status.json`. The setup service reads it every 15 seconds and is the only writer of the timeline and the offline alert.

The setup service holds the Home Assistant API token (from `homeassistant_api`) for notifications only. `start.sh` hands it the token under a private name; the service removes it from its environment, never passes it to the connector, and marks itself non-dumpable so the connector can't read it from `/proc`.

**Integration** (`custom_components/home_tunnel/`): required. Its panel is the only UI. It registers the admin-only **Home Tunnel** sidebar panel, whose WebSocket commands it proxies to the setup service's API (only an allow-listed set of calls), and polls the metrics endpoint for sensors and binary sensors.

**Before pairing** there is no connector, so nothing listens on port 8100. When the integration's metrics port is 8100 and it can't be connected to, the setup forms and the coordinator ask the setup service (`GET :8099/api/status`, same bearer token) instead. A 403 means the token is wrong, and is treated like a rejected token on port 8100: the setup forms refuse it, and a loaded entry starts reauthentication. `paired: false` lets the entry be added and loaded, so the panel is there to pair from: the status sensor reads `not_paired` and every other entity is unknown. A paired app, or one that doesn't answer on 8099, is a connection failure as usual. The next poll after pairing picks up the connector's metrics without a reload.

## Pairing

1. The app creates a 256-bit setup code. You put `sha256(code)` in the relay's `web.config`.
2. The app sends a nonce and its origin; the relay answers with its own nonce and an HMAC proving it knows the hash.
3. The app checks that proof, sends its own, and both sides derive the connector key. The relay stores only a hash of it.
4. The app finalizes; from then on the relay refuses new pairings until it is unpaired. From relay 0.5.7, finalizing also records a fingerprint of the setup hash as used. That record survives unpairing, so pairing again needs a newly generated code.

The code itself is never sent. Rotation asks the relay for a new key, which works alongside the old one until the app confirms it; the relay then drops the connector so it reconnects with the new key.

## Blocking

The app owns the block list: manual blocks and automatic lockdowns. It sends the whole list to the relay whenever it changes and every 5 minutes. The relay enforces it before anything else, including the forwarding check, and re-reads it every 30 seconds so every IIS worker agrees. Lockdown needs data only the app has: which addresses signed in to Home Assistant and failed requests per caller. That's why it runs in the app, not the relay.

Country rules don't use the block list. The service writes the rule to `/data/state/country-policy.json`, and the connector checks each request's address against the offline country database as it arrives, denying it before it reaches Home Assistant.

## Hosting

The relay targets IIS with classic ASP.NET Framework 4.8. Hosting it elsewhere would need a new implementation of the same protocol and isn't supported. TLS ends at IIS or whatever is in front of it, so the relay host can see proxied traffic.
