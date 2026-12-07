# Optional testRigor desktop E2E work

Development in progress. The complete workflow has passed three consecutive
testRigor runs on the same source-built environment after installer lifecycle
and database restore checks. Installing this environment does not enable CI or
start cloud tests. Authoritative root suite synchronization has also passed;
hosted CI verification remains pending.

The initial coverage candidate is partial sales fulfillment through the desktop
shipment schedule: ship 6 of 10 units, verify the saved remaining quantity, then
ship the remaining 4. Existing Playwright tests already cover the full
order-to-cash flow, partial purchase receipts, and invoice reversal. The intended
focus is the entered delivery override and persisted remainder shown in the
desktop shipment schedule, followed by two completed delivery notes.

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

`reset` removes only the named `metasfresh-testrigor-e2e` Compose project and its
synthetic database volume after checking ownership labels. It retains images,
private build logs, dependency sources and source-identity receipts. It does not
create a new instance; follow it with `up`. Do not use this environment for real
customer data.

Take `snapshot` on the clean, migrated instance before creating test data. It
preserves an existing verified snapshot. `restore` checks the source receipt,
resource ownership and snapshot digest before stopping the application, recreating
the synthetic database from the snapshot, clearing this project's search state and
restarting. Run this cleanup after each case, including failed cases. Archive
listing validation alone does not prove a successful restore; test it locally.

The English case currently uses the untranslated `Liefermenge abw.` field caption.
Its assertions check the selected product's ordered, shipped and remaining
quantities, persistence after reload, and two completed delivery notes. The
fixture rule creates prerequisites; it does not create the order or shipments.

## Cloud execution

The selected CLI version is `@testrigor/testrigor-cli@3.0.0`. Suite selection,
credentials and execution approval are supplied privately. Credentials must be
read into `TESTRIGOR_API_KEY` for the process; never pass a token as an argument or
commit it. No global CLI defaults are changed.

`settings.yaml` records the observed non-secret profile for deliberate suite
setup. The example below does not import settings. Compare the target suite and
obtain configuration approval before applying them. The case YAML pins the
development case UUID; adopting another suite requires its own identity mapping
and verification.

Do not start runs, persist cases/settings, synchronize a suite, or enable hosted
CI until the concrete suite, environment, synthetic input scope and effects have
been approved. A successful source build or syntax validation is not browser E2E
evidence. The local case and its four rules have passed strict syntax validation;
this does not establish a passing browser run.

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
  --test-cases-path 'e2e/testrigor/test-cases/*.yaml' \
  --rules-path 'e2e/testrigor/rules/*.txt' \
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

## Development evidence

Application commit: `41a007d8bb3d8040fa68b916adade8558f13d216`. CLI: `3.0.0`;
Node: `22.15.0`. These runs used the same case/rule hashes, runtime images,
database baseline and suite profile. Each had one passing case/flow, CLI exit 0,
JUnit with no failures/errors/skips, and successful database cleanup.

| Consecutive run | testRigor evidence |
| --- | --- |
| 1 | [ri4RJSw3SDxm2M3RG](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/ri4RJSw3SDxm2M3RG) |
| 2 | [34CFmWBHKiXXPEniv](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/34CFmWBHKiXXPEniv) |
| 3 | [m5T9m3PH3CbSYRH8L](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/m5T9m3PH3CbSYRH8L) |

The separate [authoritative root synchronization](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/McCbkNfpp76m8TFAi)
also passed. Independent readback matched the enabled case and four rules;
native settings exports before and after were identical. Database cleanup passed.

Whole-test retries were disabled; previous-click retries remained configured at
2. Collected diagnostics exposed no step errors or warning/retry signals. This
does not establish that every internal recovery mechanism is disabled.

The development suite is public and contains synthetic data. testRigor executes
the browser remotely and retains run history/screenshots. Use an explicitly
designated suite with an agreed visibility and retention policy; use synthetic
accounts and data only. No hosted CI run or upstream maintainer acceptance is
claimed.
