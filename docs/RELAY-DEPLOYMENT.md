# Deploying the IIS relay

1. Create a dedicated IIS site with a dedicated hostname and valid TLS certificate. Enable WebSocket Protocol, ASP.NET 4.8, and IIS URL Rewrite.
2. Deploy the contents of `relay/` as the site application root. The app pool needs persistent write access to the site's private `App_Data` directory. Do not publish that directory.
3. Start the Home Tunnel app in Home Assistant. Open **Home Tunnel** from the sidebar and choose **Create a setup code** on **Overview**. Replace the blank `HaTunnelBootstrapCodeHash` entry in the existing `<appSettings>` section of the site's `web.config` with the line shown. Keep the hash private because it acts as a setup credential.
4. Keep the supplied `robots.txt` crawlable and the `X-Robots-Tag` IIS response header in place. Google must be able to crawl a response to read its `noindex` instruction. These crawler instructions keep responses out of search results. Access control is handled separately.
5. Confirm that `/_connect.ashx` and `/_pair.ashx` are reachable over HTTPS and that WebSocket upgrade works through IIS and every upstream proxy. Do not publish `App_Data` or source-control/deployment metadata.
6. In the Home Tunnel panel, enter the IIS site's public HTTPS URL and choose **Pair**. The app and relay verify the setup code without sending it and derive a permanent connector key. Forwarding remains disabled.
7. On **Overview**, wait for the pairing steps to finish and for **Connection details** to show the connector as **Connected**. Then clear the bootstrap hash and verify reconnection as described below.
8. Enable **Forwarding** only after reviewing the public endpoint. Check from outside your home network that the public URL reaches the Home Assistant sign-in page and that you can sign in.

## Clear the bootstrap hash after pairing

Once pairing is complete, edit the existing entry in the site's `web.config` so it reads:

```xml
<add key="HaTunnelBootstrapCodeHash" value="" />
```

Saving `web.config` reloads the IIS application and can briefly disconnect the connector. From your local Home Assistant URL, return to **Overview → Connection details** and verify that the connector shows **Connected** after the reload. The established connector uses its permanent key. Keep the bootstrap setting blank until you have a newly generated code for a new pairing.

## Updating the IIS relay

The IIS relay is updated manually. The Home Assistant app checks the public `release-manifest.json` over HTTPS, reports the paired relay version, and links to the release notes and this procedure. This check sends no Home Assistant configuration or entity data. Release metadata lists the Home Tunnel app versions verified with that relay build. If the installed app version is not listed, review compatibility notes before updating.

1. Download the relay package attached to the selected GitHub release. Do not deploy a source checkout or a development build as a production update. If pairing is in progress, let it finish before updating.
2. Stop the IIS application pool and make a temporary recovery copy of the current relay files, `web.config`, and `App_Data` in protected storage outside the public web root. Keep these files out of Git.
3. Replace the relay code and static files from the package. Keep the live `App_Data` directory and the site's `web.config` in place. Preserve site settings such as the crawler header and rewrite rules, and blank `HaTunnelBootstrapCodeHash` for a completed pairing before starting the pool. Leave an already blank setting blank. Avoid extracting the whole ZIP over the live site because the package includes its own `web.config`.
4. Start the pool. Confirm the site responds over HTTPS, `robots.txt` permits crawling, site responses include `X-Robots-Tag: noindex`, and the Home Tunnel panel reports the relay version and the connector as **Connected**. If forwarding is enabled, verify that the public Home Assistant login works.
5. If a health check fails, stop the pool and restore the previous relay code and static files. Keep the current private `App_Data` and live site configuration. If you also need to restore `web.config` from the recovery copy, blank `HaTunnelBootstrapCodeHash` before starting the pool. Never restore a used bootstrap value from a backup. Start the pool and repeat the health checks. Remove the temporary recovery copy once the update or rollback has been verified.

A relay with an existing finalized pairing can upgrade with its connector key intact. A legacy finalized pairing may lack a record of the consumed bootstrap hash. On the updated relay, authenticated **Unpair** retires a valid hash still configured at that time. If the original hash was already cleared or replaced, the relay cannot recover it. Leave a cleared value blank and generate a fresh setup code for re-pairing.

Home Assistant app updates remain managed by Supervisor. An app update does not install relay files on IIS. If the Home Tunnel panel reports an unknown relay version, it may be an older relay without the authenticated version action. This does not by itself indicate a tunnel failure.

The relay requires full-trust classic ASP.NET on IIS and the .NET Framework 4.8 runtime. Linux containers and non-IIS reverse-proxy hosting are not supported by this code. Shared hosting must allow the application pool to write persistent files under `App_Data`. Use the host's permission controls or ask the provider if it does not.

## Re-pairing and manual recovery

1. From your local Home Assistant URL, open **Home Tunnel → Settings** and use **Unpair** while the app can still authenticate to the relay. The relay clears the connector credentials and block list, disables forwarding, and retains the consumed bootstrap fingerprint in private `App_Data` across IIS restarts. Keep that directory in place.
2. Once unpaired, choose **Create a setup code** on **Overview**. Install only the new code's `HaTunnelBootstrapCodeHash` entry in `web.config` and pair with the public HTTPS URL. The relay rejects the recorded consumed hash. If a code is lost or expires before pairing finishes, generate a replacement in Home Tunnel and update the setting. The app keeps a pending code for up to 24 hours.
3. After pairing completes, [clear the bootstrap hash and verify reconnection](#clear-the-bootstrap-hash-after-pairing). Forwarding starts disabled. Enable it when you are ready to restore public access.

If authenticated unpair is unavailable and you use **Unpair only here**, the relay still holds its pairing state. For manual recovery, stop the IIS application pool, blank the bootstrap setting, and make a protected copy of `App_Data` outside the web root. Remove `App_Data/home-tunnel-state.json` and, if present, `App_Data/home-tunnel-blocks.json` from the live site while keeping the directory and its permissions. Removing the state file also removes any recorded consumed fingerprint. Start the pool with the setting blank. Once both sides are reset, use a freshly generated setup code and follow the re-pairing steps above. Keep retired bootstrap values out of the live configuration, including during recovery from backups.
