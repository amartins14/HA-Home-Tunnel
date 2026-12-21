# Contributing

## CI and releases

GitHub is the source of truth and this repository's GitHub Actions workflows are
the only CI system. Do not use Jenkins or a local Jenkins runner for Home Tunnel.
Add release notes to the changelog, push the commit to GitHub, wait for all
required Actions checks on that exact commit to pass, then publish the GitHub tag
and release with those changelog notes. Apply the same sequence to the Home
Assistant app and the IIS relay.

Home Tunnel is a self-hosted project with two separately deployed parts: a Home
Assistant app and an IIS relay. Changes to their pairing protocol must preserve
compatibility or document the required matched update for both sides.

## Run the existing checks

The repository verification workflow runs the same checks on pull requests and
pushes:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m unittest discover -s tests -v
docker build --tag home-tunnel-check home-assistant
```

The integration's behaviour tests are in `tests/ha/` and need Home Assistant, so
the command above skips them. They run inside its container image, which already has
everything they use:

```sh
docker run --rm --network none --volume "$PWD/custom_components/home_tunnel:/work/home_tunnel:ro" --volume "$PWD/tests/ha:/work/tests:ro" --workdir /work --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable -m unittest discover -s tests -v
```

The relay checks require Windows with the .NET Framework 4.8 compiler and runtime.
From PowerShell:

```powershell
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$source = (Resolve-Path 'relay\App_Code').Path
& $compiler /nologo /out:RelayTests.exe /r:System.Web.dll /r:System.Web.Extensions.dll /r:System.Configuration.dll /r:System.Core.dll (Join-Path $source 'HaTunnel.cs') (Join-Path $source 'RelayState.cs') (Resolve-Path 'tests\RelayTests.cs').Path
if ($LASTEXITCODE -ne 0) { throw 'Relay compilation failed' }
Copy-Item 'tests\RelayTests.exe.config' 'RelayTests.exe.config'
& .\RelayTests.exe
if ($LASTEXITCODE -ne 0) { throw 'Relay checks failed' }
```

Do not run diagnostic scripts against a production relay unless their procedure
explicitly says they are read-only. Never include real pairing codes, connector
keys, metrics tokens, cookies, signed URLs, or unredacted logs in a change.

## Release scope

The app, the integration and the relay keep their own version numbers. When one changes,
bump it everywhere it is written: the app in `home-assistant/config.yaml` and
`home-assistant/connector/metrics.py`, the integration in
`custom_components/home_tunnel/manifest.json` and `custom_components/home_tunnel/const.py`,
and the relay in `relay/App_Code/HaTunnel.cs` and `release-manifest.json`
(`latest_relay_version`). Every app release goes into `compatible_home_tunnel_versions`
and gets a section in both changelogs. `tests/test_versions.py` fails if any of these disagree.

Keep `home-assistant/CHANGELOG.md` current alongside the repository changelog.
Supervisor reads the file inside the app folder when it shows update notes; a
root-only changelog is not displayed in the app update dialog.

The supported hosting target is currently IIS with classic ASP.NET Framework 4.8
and URL Rewrite. Pull requests should not imply support for other relay hosts.
Before a stable release, require green verification checks for the exact commit,
validate a fresh relay deployment on a clean IIS host, verify pairing and rollback,
and review the security limitations in `docs/SECURITY.md`. If a separate IIS test
host is unavailable, the owner may approve a production maintenance deployment
after a private recovery copy is verified and a rollback path is ready. The
development version must remain marked as a development build until those checks
are complete.

Development tags matching `v*-dev` publish GitHub prereleases only after the
verification workflow succeeds. They include a relay ZIP and changelog notes and
are explicitly marked as unsuitable for production. Stable releases remain a
separate, deliberate step after all stable-release checks above pass; do not move
the development manifest to a stable version before then.

The **IIS relay check** workflow (`.github/workflows/iis-check.yml`) covers the
clean-host part on a fresh Windows runner: it installs IIS with WebSockets, ASP.NET 4.8
and URL Rewrite, deploys the relay to a new HTTPS site, pairs with it using the app's own
pairing code, forwards a request through a stand-in connector, checks that a browser which
never reads is closed alone while everything else keeps working, then rolls back to the
previous relay (keeping `web.config` and `App_Data`) and forward again, checking that
pairing survives each step. It runs on pull requests that touch the relay and can be
started by hand with another rollback tag. It does not replace checking the production
host after you deploy there.

Pushing a stable `v*` tag runs the same verification and creates a **draft** GitHub
Release with the relay ZIP and matching changelog section. Keep that release in
draft until a clean IIS deployment, pairing, and rollback have been verified and
the security review is complete. Then publish it and confirm the manifest and
downloaded asset match the deployed relay version.
