# Deployment gate

The CI workflow is [.github/workflows/ci.yml](../.github/workflows/ci.yml).
It runs backend tests, frontend tests, and a frontend build for every pull
request and every push to `main`.

## GitHub settings

The repository owner must configure a branch protection rule for `main`:

1. Enable **Require a pull request before merging**.
2. Enable **Require status checks to pass before merging**.
3. Require the `Deployment Gate` status check.
4. Enable **Require branches to be up to date before merging**.
5. Enable **Do not allow bypassing the above settings**.
6. Protect direct pushes to `main`, including pushes by administrators.

Status check names are unique: `backend tests`, `frontend tests`,
`frontend build`, and `Deployment Gate`.

The `Deployment Gate` job succeeds only after all three jobs succeed. It
queries GitHub for the exact commit SHA and rejects failed, cancelled,
skipped, stale, missing, or non-success conclusions.

## Railway settings

At least one project member must connect a GitHub account with contributor
access to this repository. The account owner, not the agent, authorizes the
Railway GitHub App and account access.

In Railway service settings:

1. Set the deploy trigger branch to `main`.
2. Enable autodeploy.
3. Enable **Wait for CI**.
4. Keep autodeploy disabled until GitHub branch protection is active.

Railway's Wait for CI feature is not sufficient by itself. Railway can treat
skipped or neutral workflow runs as non-blocking and has cancellation behavior
that differs from a required status check. GitHub branch protection is the
merge-time gate. Railway waits for CI as a second deployment signal.

Do not enable automatic deployment or connect provider resources as part of
routine implementation.

## Exercise the gate

Run local proof:

```bash
pytest -q tests/test_deployment_gate.py
```

For each GitHub scenario, start from a commit containing CI changes:

1. Passing commit: all three jobs succeed. Confirm `Deployment Gate` reports
   success for that exact SHA.
2. Backend failure: make only the backend job fail. Confirm `Deployment Gate`
   does not report success and no merge or deployment uses that SHA.
3. Frontend test failure: make only the frontend test job fail. Repeat the
   gate check.
4. Frontend build failure: make only the frontend build fail. Repeat the gate
   check.
5. Cancelled workflow: cancel one required job or workflow. Confirm no
   successful `Deployment Gate` check exists.
6. Missing check: temporarily remove or disable the workflow or required job.
   Confirm branch protection cannot find `Deployment Gate` and blocks merge.
7. Skipped check: verify that a skipped or neutral required conclusion cannot
   satisfy `Deployment Gate`.

For Railway provider exercise, inspect the deployment history for one passing
and one non-passing commit. Confirm the provider does not deploy absent or
non-success results. Record commit SHA, timestamps, and deployment IDs.
