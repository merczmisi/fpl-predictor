# FPL Draft Web API

Minimal FastAPI backend that exposes computed expected points from the `fpl_draft` package.

Run locally (inside the project's virtualenv):

```bash
pip install fastapi uvicorn requests
uvicorn webapi.app:app --reload --host 127.0.0.1 --port 8000
```

For the local companion workflow, build the frontend first:

```bash
cd frontend
npm install
npm run build
cd ..
uvicorn webapi.app:app --host 127.0.0.1 --port 8000
```

After installing the project in editable mode, the same workflow can be started
with one command. It opens the dashboard in the default browser automatically:

```bash
pip install -e .
fpl-draft
```

Use `fpl-draft --no-browser` when the dashboard should start without opening a tab.

To create a friend-facing macOS app and disk image:

```bash
./packaging/build-dmg.sh 0.1.0
```

Give friends `dist/fpl-draft-0.1.0-macos-arm64.dmg`. They open it and drag
**FPL Draft.app** into **Applications**. Existing browser profiles in
`~/.fpl-playwright` are not deleted when they install a newer app version.

The default build uses an ad-hoc signature for local testing. For a build that
can be distributed without Gatekeeper warnings, use an Apple Developer ID
certificate and notarize the DMG:

```bash
security find-identity -v -p codesigning
MACOS_SIGNING_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
	./packaging/build-dmg.sh 0.1.0
xcrun notarytool submit dist/fpl-draft-0.1.0-macos-arm64.dmg \
	--keychain-profile YOUR_NOTARY_PROFILE --wait
xcrun stapler staple dist/fpl-draft-0.1.0-macos-arm64.dmg
```

Without signing and notarization, macOS may report a downloaded app as
damaged. For a private test build on another Mac, remove the quarantine flag
after downloading:

```bash
xattr -dr com.apple.quarantine "/Applications/FPL Draft.app"
```

Then open `http://127.0.0.1:8000` and enter a Draft team ID. Public team and
league views do not require FPL login.

Health check:

```bash
curl http://127.0.0.1:8000/health
```

## Hosted service

The Docker image serves the built frontend and FastAPI API from one process.
Set `HOST=0.0.0.0` and `PORT=<provider port>` for providers that launch the
local launcher instead of invoking `uvicorn` directly.

Railway configuration:

1. Deploy this repository with `railway.toml` and the Dockerfile.
2. Attach one volume to `/data` and set `RAILWAY_VOLUME_MOUNT_PATH=/data`.
3. Verify actual Railway client-IP behavior before launch. Capture the direct
   peer IP and forwarding headers for a hosted request. Confirm which header
   contains the original client IP and which CIDR networks contain the trusted
   Railway proxies.
4. Set `FPL_TRUSTED_PROXY_CIDRS` to the verified Railway proxy CIDRs, and set
   `FPL_RAILWAY_CLIENT_IP_VERIFIED=true`. Hosted startup fails unless both
   settings are present. Do not copy client-supplied forwarding headers
   without the direct peer matching this allowlist.
5. Keep `FPL_DB_PATH` unset. The app writes hosted history to
   `/data/league_history.sqlite`, which starts empty and is separate from
   `~/.fpl/league_history.sqlite`.
6. Use one service instance. Railway volume-backed redeployments require brief
   downtime and a shared volume does not support replicas.

If `FPL_DB_PATH` is set, it is the explicit SQLite path and takes precedence
over the Railway mount path. Hosted startup fails if a configured persistent
mount is missing or unwritable; it never silently creates or uses local history.

Persistence has no automated backups or provider-failure recovery. Volume
deletion, account loss, provider failure, or service deletion can permanently
remove historical results. Back up the SQLite file manually if needed.

Example requests:

```bash
curl "http://127.0.0.1:8000/game_state"
curl "http://127.0.0.1:8000/draft/resolve?entry_id=293299"
curl "http://127.0.0.1:8000/draft/squad?entry_id=293299&league_id=55729&event_id=4"
curl "http://127.0.0.1:8000/league/expected_points?league_id=55729&event_id=7"
curl "http://127.0.0.1:8000/league/expected_points_summary?league_id=55729"
curl "http://127.0.0.1:8000/league/optimal_points?league_id=55729&event_id=7"
curl "http://127.0.0.1:8000/league/optimal_points_summary?league_id=55729"
```

Notes:
- Public team requests use explicit Draft identifiers. `entry_id` is the public
  Draft team ID; `league_id` is the Draft league ID. These identifiers are not
  interchangeable, and the team ID is not ownership verification. The team is
  checked as a member of the explicitly selected or discovered league, but the
  app does not verify account control.
- Public endpoints use a plain `requests.Session()` and make unauthenticated
  requests to the public FPL/Draft APIs. Prediction JSON is also fetched from
  its public feed without FPL authorization. Supported public paths do not use
  auth status, browser login, token acquisition, or the removed login routes.
- Team squad results are suggestions for the current squad. League history uses
  published event picks and automatic substitutions, so historical Results and
  optimal or bench calculations do not replace the suggested lineup.
- Obsolete browser authentication state is not removed automatically. It may
  remain at `~/.fpl-playwright`; `~/.fpl/league_history.sqlite` contains
  league-history data and should not be removed as authentication cleanup.
  Developers and users may delete only `~/.fpl-playwright` manually if they
  intentionally want to discard old login state.
- Optimal points use the highest-scoring goalkeeper and outfield selection among
  3-4-3, 3-5-2, 4-3-3, 4-4-2, 4-5-1, 5-2-3, 5-3-2, and 5-4-1. Automatic substitutions
  are applied first, and player multipliers are ignored. Successful totals for
  finished matches are stored in the separate `league_optimal_points` table.
  Totals cached under older formation rules are recalculated on demand.
  The summary endpoint calculates missing results across all finished gameweeks;
  its `data` records contain `league_id`, `gameweek`, `league_entry_id`, and
  `optimal_points`. Its `errors` list identifies gameweeks and entries that
  could not be calculated. Missing player positions or live points are reported,
  not cached as zero.
- The Results tab requests expected points for all completed gameweeks using
  `/league/expected_points_summary`. The summary returns `data` records with
  `league_id`, `gameweek`, `league_entry_id`, and `expected_points`, plus
  `errors` containing the gameweek, league entry, and failure detail.
  It sums the first 11 picks returned by the Draft event endpoint (which can
  already reflect automatic substitutions), without applying multipliers.
  It fetches the prediction feed once per uncached gameweek and caches successful
  totals per league entry in `~/.fpl/league_history.sqlite`. Missing feeds or
  players are reported and can be retried; they are not saved as zero.
- New gameweeks are cached when Results is opened after matches finish, not by a
  background scheduler. The cache preserves the first successfully calculated
  total, but cannot guarantee a deadline-time snapshot: it uses whatever
  gameweek prediction file is available at calculation time. Historical files
  that are missing, replaced, or from a different season cannot be recovered
  automatically. A reliable unattended deadline snapshot would require an
  always-on scheduled job and an immutable, season-aware prediction archive.
- CORS is permissive for local development. Tighten in production.
- The endpoint calls public FPL/Draft APIs; consider caching requests and adding rate-limit handling for production.
- The Vite development server proxies these local API routes to port 8000.
