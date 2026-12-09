# Optional testRigor desktop E2E examples

Three regression cases and five independent demonstration flows exercise desktop
sales, customer, purchasing and invoicing behavior using testRigor plain-English
commands. API fixtures create prerequisites; business documents and assertions
use the UI. These examples complement the repository's native Playwright and
Cucumber coverage rather than claiming those workflows are otherwise untested.

The regression cases cover partial shipment (10 units shipped as 6 + 4), persisted
zero-delivery override with resumption, and shipment of only the selected product.
The [five demonstration flows](guides/README.md) cover customer master data,
quantity amendment, order through invoice, purchase receiving and invoice reversal.
Traffic priority is qualitative; no production usage measurements were available.

This directory is optional. Installation does not start a cloud run or activate CI.
Use synthetic data in a dedicated suite and isolated environment. Maintainers
decide whether to adopt the service and who owns credentials, costs and triage.

## Local source environment

Use Linux, WSL, or Git Bash with Docker, Docker Compose >= 2.24.4 and Git. The
backend build runs the repository's Maven/Java Docker toolchain; host Java is not
required. Choose a private state directory **outside** this checkout:

```bash
export METASFRESH_E2E_STATE_DIR=/absolute/private/metasfresh/artifacts/environment
bash e2e/testrigor/scripts/install-metasfresh.sh install
```

For E2E-only development commits, optionally set `METASFRESH_E2E_SOURCE_REVISION`
to the application commit already built in this private state directory. The
installer verifies that the checkout differs from that commit only under
`e2e/testrigor`. Application/build changes require their own source build and
isolated state. Keep the application commit and E2E revision/hashes in run
evidence separately.

The installer builds the current checked-out source, installs the legacy Maven
artifacts from the project's public repository pinned at
`907c5b23abcdd0638eda6df3d54614c5c4f5ac4f`, restores the supported database seed,
applies source migrations, and starts the repository's E2E stack with an isolation
overlay. Build logs and numeric exits go to the private state directory. Generated
build metadata stays in the repository's existing ignored metadata directory;
the installer refuses to replace metadata it did not create.

The frontend is at `http://localhost:18300/login`. Other services have no host
ports. The single-origin proxy includes WebSocket routing and the test fixture
API. This stack contains synthetic data and enables `frontendTesting`; keep it
local. Browser rendering, fixture operations and any future cloud tunnel must be
verified separately from container health.

Each private state directory owns a persistent random installation ID. Each ID selects its own Docker project and volume names. Containers
and the database volume also carry that ID and the source revision. Concurrent
fresh state directories cannot target each other's resource names. Each instance
uses loopback port18300, so separate Docker hosts are needed for simultaneous
browser access with this default overlay. A different state
directory or source cannot up/restart/restore/reset the existing stack. Keep the
state directory; changing its ID is not an adoption mechanism. Older stacks carrying
only the generic owner label are deliberately refused and require reconciliation
using their original installer before a fresh installation.

Repeated installation preserves the database. Use the same source revision for
an existing deployment. Available commands:

```bash
bash e2e/testrigor/scripts/install-metasfresh.sh build
bash e2e/testrigor/scripts/install-metasfresh.sh up
bash e2e/testrigor/scripts/install-metasfresh.sh status
bash e2e/testrigor/scripts/install-metasfresh.sh logs
bash e2e/testrigor/scripts/install-metasfresh.sh restart
bash e2e/testrigor/scripts/install-metasfresh.sh snapshot
bash e2e/testrigor/scripts/install-metasfresh.sh restore
bash e2e/testrigor/scripts/install-metasfresh.sh reset
```

`reset` removes only the state directory's `metasfresh-testrigor-<installation-id>`
Compose project and its
synthetic database volume after checking ownership labels. It retains images,
private build logs, dependency sources and source-identity receipts. It does not
create a new instance; follow it with `up`. Do not use this environment for real
customer data.

Take `snapshot` on the clean, migrated instance before creating test data. It
preserves an existing verified snapshot. `restore` checks the source receipt,
installation/source ownership and snapshot digest before stopping the application, recreating
the synthetic database from the snapshot, clearing this project's search state and
restarting. Run this cleanup after each case, including failed cases. Archive
listing validation alone does not prove a successful restore; test it locally.

## Cloud execution

The selected CLI version is `@testrigor/testrigor-cli@3.0.0`. Suite selection,
credentials and execution approval are supplied privately. Credentials must be
read into `TESTRIGOR_API_KEY` for the process; never pass a token as an argument or
commit it. No global CLI defaults are changed.

`settings.yaml` records the observed non-secret profile for deliberate suite
setup. The example below does not import settings. Compare the target suite and
obtain configuration approval before applying them. The case uses its stable
filename as its identity. Adopting another suite requires deliberate bootstrap and identity verification.

Do not start runs, persist cases/settings, synchronize a suite, or enable hosted
CI until the concrete suite, environment, synthetic input scope and effects have
been approved. A successful source build or syntax validation is not browser E2E
evidence. All eight cases and their twelve rules have execution evidence below.

Once execution is authorized, use a dedicated suite and a project PAT loaded
securely into the process environment. File-bearing runs can persist cases,
rules and the target URL. The following example uses the tested CLI version
with Node 22 (development runtime: 22.15.0), without changing CLI defaults:

```bash
: "${TESTRIGOR_SUITE_ID:?Designate the dedicated suite}"
: "${TESTRIGOR_API_KEY:?Load the designated project PAT securely}"
: "${METASFRESH_E2E_STATE_DIR:?Use the private state directory}"
run_dir="$METASFRESH_E2E_STATE_DIR/runs/$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$run_dir"
if env -u TR_BRANCH -u TR_COMMIT npx --yes \
  --package=@testrigor/testrigor-cli@3.0.0 testrigor test-suite run \
  "$TESTRIGOR_SUITE_ID" --localhost --url http://localhost:18300/login \
  --labels partial-shipment \
  --test-cases-path 'e2e/testrigor/test-cases/TC-01*.yaml' \
  --rules-path 'e2e/testrigor/rules/metasfresh-{create-sales-fixtures,login,create-order-for-ten,generate-selected-shipment}.txt' \
  --junit-report-save-path "$run_dir/junit.xml" >"$run_dir/cli.log" 2>&1; then
  run_exit=0
else
  run_exit=$?
fi
printf '%s\n' "$run_exit" >"$run_dir/cli.exit"
(exit "$run_exit")
```

Reconcile the CLI result, remote run and JUnit report against the single intended
case. Once the remote run is terminal, restore the private baseline with the
installer's `restore` command, including after a failed case. Keep runs serial.
The fixture user requests English after login; the pre-login password caption
accepts English or the German seed language. Quantity assertions compare numbers
and table cells, rather than depending on clipped input captions.

## Optional GitHub Actions workflow

`.github/workflows/e2e-tests.yml` is manual-only and runs only from the trusted
default branch. Existing native CI is unchanged. Configure the repository variables
`TESTRIGOR_E2E_ENABLED=true`, `TESTRIGOR_SUITE_ID` and
`TESTRIGOR_RUNNER=ubuntu-24.04`, and a protected GitHub environment named `testrigor-e2e`. Store
`TESTRIGOR_CI_TOKEN` only as an environment secret, not a repository/organization
secret accessible to arbitrary workflow refs. Configure that environment's selected
deployment branches to permit only the trusted default branch. Verify the rules
with a dummy credential before adding the service token: changing a workflow on
another ref must not grant access. The shell gate checks configuration; GitHub's
environment branch policy supplies the credential boundary. No environment or
secret is created or changed by this contribution. The current
guard needs the existing token to support both CLI execution and read-only MCP
run history. Verify those capabilities deliberately; CLI and suite tokens are not
assumed interchangeable. Do not place credentials in files or command arguments.

The proposed fork-only PR uses dedicated nondefault base/head branches and leaves
the fork default unchanged. Its Actions workflow cannot be dispatched under that
layout: GitHub requires the workflow on the default branch, and its gate also
requires that branch. This is a source demonstration until maintainers deliberately
adopt it on their default branch and configure the protected environment. The
historical fork trial used a different activation variant.

Reserve the suite across manual callers and repositories. Dispatch with its latest
terminal global task ID. The harness records and rechecks the root-scoped task ID
separately, so a later dispatch may start after a branch task. The job pins Node22.15.0 and CLI3.0.0, builds the checked-out
application, snapshots a clean database, then selects exactly one case and its
transitive rules for each of eight serial runs. Each case has its own restore.
No settings/variables file is imported and no authoritative root replacement is
requested. File-bearing runs may persist supplied content in their selected context.

The root REST status is checked separately from the exact branch/label status.
Read-only paginated MCP checks require all runs terminal and the expected latest
owner before starting, restoring or disposing. Unknown state stops the job; there
is no automatic cloud retry or cancellation of an unrelated run. Repository
concurrency alone cannot reserve the suite against external callers.

The browser job is capped at120minutes on the standard ubuntu-24.04 runner.
Only the allowlisted `public/summary.json` is uploaded for seven days. It contains
sanitized, provisional CLI/JUnit task results and cleanup exits. Raw CLI/JUnit,
database dumps, build logs and infrastructure logs stay in the disposable runner's
private temporary directory and are not uploaded. Infrastructure subprocesses do
not receive cloud credentials. A worker can terminate
at its platform timeout even if explicit disposal was refused, so reconcile any
interrupted remote run before another attempt. Filtered JUnit can omit case/flow
identities. Every summary is provisional until independent remote readback
confirms the intended case and exactly one passed flow for each task. A green job
alone is not eight verified case passes or a reliability claim.

To retire the example, disable its opt-in variable, reconcile active work, revoke
the dedicated service token and remove the workflow through normal review.

## Local checks

```bash
python3 e2e/testrigor/scripts/test-ci-run.py
python3 e2e/testrigor/scripts/test-installer.py
bash -n e2e/testrigor/scripts/install-metasfresh.sh
```

The CI tests cover exit/report ownership, URL context, paginated global history,
credential boundaries, cleanup and stop-on-failure behavior. They are harness
checks, not a native application test-suite pass.

## Verification scope

Historical versions of the eight case definitions and twelve reusable rules were exercised against
application source `41a007d8bb3d8040fa68b916adade8558f13d216` using CLI3.0.0
and Node22.15.0. The [full saved-suite run](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3)
passed eight cases; independent readback matched eight cases/twelve rules and
their exposed metadata, with exported settings unchanged and a terminal database restore.

The project-specific development target was two current-input passes per journey.
Nine standalone passes and seven case/flow contributions from that successful
shared-database full run supply the counted evidence. It is not a two-run
combined-suite streak. A [bounded fork CI trial](https://github.com/AntonioVCruz/metasfresh/actions/runs/48296228093)
on harness commit `b2346108b41e683df6d8a9eae275ba2effdfab61` passed all eight
serial cases and disposed its stack. Its application source content matched the
revision above. That trial used fork-only activation gates; this candidate uses
the manual workflow. The manual dispatch variant has local gate checks but has
not itself been activated in this candidate. Review corrections changed installer
ownership checks, CI credential/artifact guards and dispatch handling after that
trial; those revised harness paths have offline verification only. Historical
execution must not be treated as execution of this revised harness. Hosted evidence is one feasibility
pass, not a hosted reliability streak or proof for a newer source/release.

The fixture warehouse sorts last in the owned synthetic catalog. Selection uses
bounded native key navigation then clicks the exact captured option; the stress
catalog held at most13options. This is not an arbitrary production-catalog selector.
Whole-test retries were0; previous-click retries remained2. Full native export
restoration, unexposed server fields and peak worker resource usage are unverified.
This fork demonstration is deliberately based on tested application41a007d.
Current-default and release compatibility executions are outside its scope. The
revised harness has offline verification only; historical browser and CI results
must not be relabeled as execution of this harness.
