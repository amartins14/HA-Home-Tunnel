# Deploying the IIS relay

1. Create a dedicated IIS site with a dedicated hostname and valid TLS certificate. Enable WebSocket Protocol, ASP.NET 4.8, and IIS URL Rewrite.
2. Extract the relay ZIP into the site application root. The ZIP ships `web.config.example`, not `web.config`: on a first install, copy `web.config.example` to `web.config`. The app pool needs persistent write access to the site's private `App_Data` directory. Do not publish that directory.
3. Start the Home Tunnel app in Home Assistant and install the required integration: set `metrics_token` in the app options, or copy the generated token from `/data/state`, then enter it in the integration's setup form (see [Installing the integration](CONFIGURATION.md#installing-the-integration)). Open the **Home Tunnel** dashboard from the sidebar (the panel of the required Home Tunnel integration, the only UI) and choose **Create setup code** on **Overview**. Replace the blank `HaTunnelBootstrapCodeHash` entry in the existing `<appSettings>` section of the `web.config` you just created with the line shown. Keep the hash private because it acts as a setup credential.
4. Keep the supplied `robots.txt` crawlable and the `X-Robots-Tag` IIS response header in place. Google must be able to crawl a response to read its `noindex` instruction. These crawler instructions keep responses out of search results. Access control is handled separately.
5. Confirm that `/_connect.ashx` and `/_pair.ashx` are reachable over HTTPS and that WebSocket upgrade works through IIS and every upstream proxy. Do not publish `App_Data` or source-control/deployment metadata.
6. In the Home Tunnel dashboard, enter the IIS site's public HTTPS URL and choose **Pair**. The relay proves its identity and the app proves the matching one-time code with HMAC challenge-response; neither side sends the code. They derive a unique permanent connector key, which is stored in private app data. Pairing is one-time and forwarding remains disabled.
7. On **Overview**, wait for the pairing steps to finish and for **Connection details** to show the connector as **Connected**. Then clear the bootstrap hash and verify reconnection as described below.
8. Enable **Forwarding** only after reviewing the public endpoint. Check from outside your home network that the public URL reaches the Home Assistant sign-in page and that you can sign in.

## Clear the bootstrap hash after pairing

`HaTunnelBootstrapCodeHash` is the key the relay uses to prove itself and to check the app during pairing, so anyone who can read `web.config` holds it. From relay 0.5.7 the relay refuses every new pairing attempt while it is paired, records the setup code that completed the pairing as used, and keeps that record after an unpair, so the same hash can never pair again. Blanking the setting as well means a copy of `web.config` taken later reveals nothing useful.

1. Confirm pairing has finished: **Overview** shows no pairing step still waiting and **Connection details** shows the connector as **Connected**. Do not blank the setting while pairing is still in progress; the relay needs it until the app finalizes.
2. Edit the existing entry in the site's `web.config` so it reads as follows, leaving every other setting unchanged:

   ```xml
   <add key="HaTunnelBootstrapCodeHash" value="" />
   ```

3. Saving `web.config` reloads the IIS application and can briefly disconnect the connector. The established connector uses its permanent key and reconnects on its own. From your local Home Assistant URL, return to **Overview → Connection details** and verify that the connector shows **Connected** again within a minute, with forwarding as you left it. If it does not, check that the edit left `web.config` well-formed, then look at the IIS logs.

Keep the bootstrap setting blank until you have a newly generated code for a new pairing. The relay rejects a hash that already completed a pairing with the same 409 the app shows as "rejected the setup code hash". The Home Tunnel app always generates a new random code, so it never produces a used one.

## Updating the IIS relay

The IIS relay is updated manually. The Home Assistant app checks the public `release-manifest.json` over HTTPS, reports the paired relay version, and links to the release notes and this procedure. This check sends no Home Assistant configuration or entity data. Release metadata lists the Home Tunnel app versions verified with that relay build. If the installed app version is not listed, review compatibility notes before updating.

1. Download the relay package attached to the selected GitHub release. Do not deploy a source checkout or a development build as a production update. If pairing is in progress, let it finish before updating.
2. Stop the IIS application pool and make a temporary recovery copy of the current relay files, `web.config`, and `App_Data` in protected storage outside the public web root. These files contain the pairing configuration and live connector state; keep them out of Git.
3. Replace `App_Code`, the `.ashx` handlers and `robots.txt` with the ones from the package. Keep the live `App_Data` directory and the site's `web.config` in place: they hold the bootstrap-code hash setting, crawler header and rewrite rules, and the active key verifier and state. The package contains `web.config.example`, never `web.config`, so extracting it does not overwrite yours. Do not copy `web.config.example` over `web.config`. Compare the two and merge any new or changed URL Rewrite rules, headers or `appSettings` keys into your `web.config`, keeping your own `HaTunnelBootstrapCodeHash` value. Blank `HaTunnelBootstrapCodeHash` for a completed pairing before starting the pool, and leave an already blank setting blank. An already-paired relay keeps its connector and forwarding state across the update; no new pairing is needed.
4. Start the pool. Confirm the site responds over HTTPS, `robots.txt` permits crawling, site responses include `X-Robots-Tag: noindex`, and the Home Tunnel dashboard reports the relay version and the connector as **Connected**. If forwarding is enabled, verify that the public Home Assistant login works.
5. If a health check fails, stop the pool and restore the previous relay code and static files only. Keep the live `App_Data` and `web.config` exactly as they are now: an older `App_Data` loses the record of used setup hashes and any later pairing or key rotation, and an older `web.config` can bring back a setup hash you already cleared or retired. If you must restore `web.config` from the recovery copy, blank `HaTunnelBootstrapCodeHash` before starting the pool. Never restore a used bootstrap value from a backup. Start the pool and repeat the health checks. Remove the temporary recovery copy once the update or rollback has been verified.

A relay with an existing finalized pairing can upgrade with its connector key intact. A relay paired before 0.5.7 never recorded which hash it used. On the updated relay, authenticated **Unpair** retires any valid hash still configured in `web.config` at that moment. If the original hash was already cleared or replaced, the relay cannot recover it and cannot retire it: leave a cleared value blank, make sure the old value is never pasted back, and generate a fresh setup code for re-pairing.

Rolling back below relay 0.5.7 drops the used-hash protection: an older relay still refuses new pairings while paired, but after an unpair it would accept any hash left in `web.config`, so keep the setting blank.

Home Assistant app updates remain managed by Supervisor. An app update does not install relay files on IIS. If the Home Tunnel dashboard reports an unknown relay version, it may be an older relay without the authenticated version action. This does not by itself indicate a tunnel failure.

The relay requires full-trust classic ASP.NET on IIS and the .NET Framework 4.8 runtime. Linux containers and non-IIS reverse-proxy hosting are not supported by this code. Shared hosting must allow the application pool to write persistent files under `App_Data`. Use the host's permission controls or ask the provider if it does not.

Preserve `App_Data` after pairing. It contains the active key verifier, forwarding state, from relay 0.5.0 the block list sent by the app (`home-tunnel-blocks.json`), and from relay 0.5.7 the fingerprints of setup hashes that have already been used. Removing it unpairs the connector, disables forwarding and forgets which hashes were used. Never place backups or keys in Git or the public web root.

## Re-pairing and manual recovery

1. From your local Home Assistant URL, open **Home Tunnel → Settings** and use **Unpair** while the app can still authenticate to the relay (relay 0.5.0 or newer). The relay clears the connector credentials and block list, disables forwarding, and from 0.5.7 retains the consumed bootstrap fingerprint in private `App_Data` across IIS restarts. Keep that directory in place.
2. Once unpaired, choose **Create setup code** on **Overview**. Install only the new code's `HaTunnelBootstrapCodeHash` entry in `web.config` and pair with the public HTTPS URL. The relay rejects the recorded consumed hash. If a code is lost or expires before pairing finishes, generate a replacement in Home Tunnel and update the setting. The app keeps a pending code for up to 24 hours.
3. After pairing completes, [clear the bootstrap hash and verify reconnection](#clear-the-bootstrap-hash-after-pairing). Forwarding starts disabled. Enable it when you are ready to restore public access.

**Unpair** needs a reachable relay; the panel can't unpair only the Home Assistant side. Removing the app's data (uninstalling the app) resets that side, but the relay still holds its pairing state. For manual recovery, stop the IIS application pool, blank the bootstrap setting, and make a protected copy of `App_Data` outside the web root. Remove `App_Data/home-tunnel-state.json` and, if present, `App_Data/home-tunnel-blocks.json` from the live site while keeping the directory and its permissions. Removing the state file also removes any recorded consumed fingerprint. Start the pool with the setting blank. Once both sides are reset, use a freshly generated setup code and follow the re-pairing steps above. Keep retired bootstrap values out of the live configuration, including during recovery from backups.
