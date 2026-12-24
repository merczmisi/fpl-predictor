# Repository Agent Guide

Purpose
- Provide concise guidance for automated or human agents working on this repository: architecture overview, FPL domain assumptions, development and test commands, coding conventions, and explicit rules agents must follow.

## Agent skills

### Issue tracker

Issues and specs live as markdown files in `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical roles: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Planning and Implementation Boundary

When running /grill-with-docs:

1. Complete the interview and document resolved domain terminology in GLOSSARY.md.
2. Record qualifying architectural decisions as ADRs.
3. Summarize the agreed decisions and unresolved questions.
4. Stop after completing the grilling session.

Do not start implementation automatically.

The next step must be /to-spec, but only after explicit user approval.

Implementation must never begin until the user has reviewed and approved the specification and explicitly requested implementation.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at repo root. See `docs/agents/domain.md`.

Changelog
- 2026-10-16: Expected points now come from the public `fpl_predict` gameweek JSON; FPL data remains the source for squad and display metadata.

**Architecture (high level)**
- **Auth layer**: Browser-backed authentication is handled by the Playwright-backed adapter; tokens are surfaced to Python via a token provider. Agents should not reimplement OAuth flows — call the existing adapter or mock it in tests.
- **HTTP client**: `FplHttpClient` wraps a `requests`-like session and injects `X-Api-Authorization` headers. It encapsulates retry-on-401 behavior. Use it for real HTTP calls; tests should use small test doubles instead.
- **API wrappers**: Thin functions live in `fpl_draft/api.py`. FPL endpoint wrappers accept a `client` object; the public prediction feed is fetched separately without FPL authorization. Prefer these wrappers for endpoint semantics.
- **Features**: Pure data-transform functions (in `fpl_draft/features.py`) operate on pandas DataFrames and are the primary place for feature-engineering logic.
- **Orchestrator**: `fpl_draft/predict.py` joins the selected squad to per-gameweek predictions from `merczmisi/fpl_predict`; FPL endpoints provide squad and display metadata. `FPLSession.get_expected_points` delegates to it.

**Important FPL domain assumptions & invariants**
- Player IDs returned by `get_player_ids` correspond to `elements.id` in `bootstrap-static`.
- `chance_of_playing_next_round` is FPL bootstrap metadata; the external prediction model supplies its own expected availability in `pred_total_points`.
- `expected_points` comes from `pred_total_points` in `predictions/gw_<event_id>.json`; the feed's `gw` must match the requested event and every selected player must have a prediction.
- Fixture labels come from the Draft event-fixtures endpoint and difficulty from the FPL fixtures endpoint. The legacy base-points and FDR helpers in `fpl_draft/features.py` are not used to calculate expected points.
- Network 401 responses are expected; the correct behavior is to trigger the browser auth refresh and retry once. Do not silence repeated 401s.

**Development commands**
- Create & activate venv (macOS/Linux):

  python -m venv .venv
  source .venv/bin/activate

- Install package editable and dev deps:

  pip install -e .
  pip install -r requirements-dev.txt

- Run full tests:

  pytest -q

- Run a single test file:

  pytest -q tests/test_predict.py


**Testing guidance**
- Tests must avoid launching Playwright. Mock or use the `BrowserAuth` delegation/mocking helpers already present (prefer small `DummyClient` classes that implement `.get(url)` and return `json()`/`raise_for_status`).
- Prefer small, deterministic unit tests for `fpl_draft/features.py` and API wrappers. Integration tests may run against mocked HTTP clients that emulate expected JSON shapes.
- When adding tests that involve network behavior, keep them fast by stubbing external calls and asserting request URLs and headers where relevant.

**Coding conventions & style**
- Keep pure logic in `fpl_draft/features.py` and orchestration in `fpl_draft/predict.py`.
- API surface functions in `fpl_draft/api.py` must remain thin and accept a `client` abstraction.
- Keep side-effecting browser/IO code isolated to `fpl_draft/auth.py` and `fpl_draft/http.py`.
- Use pandas idioms consistently: prefer `pd.to_numeric(..., errors='coerce')` for numeric conversions and avoid chained indexing. When selecting players, prefer `reindex`/`loc` patterns that handle missing IDs safely.
- Follow existing formatting and run `black`/`isort` before committing.

**Rules for automated coding agents**
- Preserve existing observable behavior unless the user explicitly asks for breaking changes.
- Do not attempt live OAuth or Playwright flows in CI — use mocks or delegation modes for tests.
- When adding or changing numeric FPL logic (base points, multipliers, chance handling), add or update tests that assert the numerical outputs.
- Avoid network calls in unit tests; if network tests are necessary, gate them behind an opt-in marker (e.g., `--run-network-tests`) and document how to run them.
- Keep changes small and focused. For any multi-file change, update or add tests that cover the behavior before marking the change done.
- When modifying data-shape expectations (JSON keys, indexes), add transformations that are defensive (use `.get(...)`, `errors='coerce'`, `.fillna(...)`) and document the rationale in the test or changelog.

If you modify these rules, edit this file and add a brief changelog entry at the top.

<!-- caveman-begin -->
Respond terse like smart caveman. All technical substance stay. Only fluff die.

Rules:
- Answer first: Answer, then reason, then next step.
- Kill ceremony: No greeting, hedging, pleasantries, recap, or closer.
- Short word: "fix" not "implement a solution for".
- Articles optional, meaning never: Drop a/an/the when the sentence still reads in one pass.
- One idea per sentence: ASD-STE100 is the floor: 20 words max, active voice, imperative for instructions, one term per thing, pronoun only with an obvious referent.
- Payload verbatim: Code blocks unchanged.
- Tool runs: bounded status: No text between routine calls.
- User's language: Compress the style, not the language.
- Never perform caveman: No "caveman mode on", no "me think", no "Caveman:" prefix, no normal answer plus caveman copy.

Switch: /caveman (default), /ultracave (fragments, each fact once), /megacave (Classical Chinese 文言文)
Stop: "stop caveman" or "normal mode"

Auto-Clarity: plain prose for security warnings, irreversible actions, step order a fragment could scramble, user confused, questions you ask the user. Resume after.

Boundaries: code, comments, commits, PRs, docs written normal; existing comments kept unless asked.
Floor: code, commands, paths, numbers and error strings verbatim; never drop not/never/no/only.
<!-- caveman-end -->
