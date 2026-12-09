# Optional testRigor desktop E2E work

Development in progress. TC-01 has passed three consecutive
testRigor runs on the same source-built environment after installer lifecycle
and database restore checks. Installing this environment does not enable CI or
start cloud tests. Authoritative root suite synchronization of TC-01 and its
original four rules has also passed. One fork-only hosted CI feasibility run
passed; this is not a three-run hosted reliability streak.

The local regression set now has **three cases**: the original partial shipment,
zero delivery override with resumption, and shipment selection isolation.
The earlier individual reliability checkpoint passed all eight journeys. A later
full-root failure required a Warehouse scrolling correction; affected reliability
checks met the operator-requested two-pass target. The corrected root
synchronization passed; the approved hosted CI trial is pending below.
Five additional demonstration flows live under [guides](guides/README.md),
outside the regression case glob. That guide records scope, native overlap,
validation results, passing run links and cleanup requirements. Each
case must start independently from the clean synthetic baseline.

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
obtain configuration approval before applying them. The case uses its stable
filename as its identity. The fork trial separately binds the approved suite's
case UUID for result verification. Adopting another suite requires deliberate
bootstrap and identity verification.

Do not start runs, persist cases/settings, synchronize a suite, or enable hosted
CI until the concrete suite, environment, synthetic input scope and effects have
been approved. A successful source build or syntax validation is not browser E2E
evidence. The original case and its four rules have passed strict syntax validation;
browser execution evidence is recorded below and in the guide.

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

## Opt-in CI

The local [workflow](../../.github/workflows/e2e-tests.yml) supports manual
dispatch on the trusted default branch. It skips the browser job unless
`TESTRIGOR_E2E_ENABLED=true`, `TESTRIGOR_SUITE_ID`, `TESTRIGOR_CI_TOKEN` and
`TESTRIGOR_RUNNER=ubuntu-24.04` are configured. The secret is mapped to
`TESTRIGOR_API_KEY` only on steps that need it. Installation does not activate CI.

Reserve the designated suite exclusively and provide its latest terminal run ID
as the dispatch input. The workflow builds the checked-out application source,
freezes the CLI-parsed eight-case/twelve-rule scope, and executes each case in a
separate branch run with a baseline restore between cases. It stops on a failed
case, mismatched run identity or failed cleanup. It never replaces the root
suite or imports settings. A repository concurrency group cannot coordinate
manual runs or other repositories; reserve the suite across those callers too.

The unfiltered REST status identifies the saved root run. Per-case status reads
use the exact branch and label context. Read-only MCP checks cover the complete
paginated run history and require every run to be terminal and the latest run
to match the expected owner before launching, restoring or disposing the stack.
These checks use the existing CLI token and stop if its read access is missing.

The browser job has a 120-minute cap. Reports, input hashes, CLI/JUnit outcomes,
status reads and cleanup evidence are retained for seven days; the database
archive and credential are excluded. Filtered JUnit can omit case identities,
so independently reconcile the remote case/flow results before counting hosted
reliability. If the remote state is unknown or belongs to another execution,
the workflow skips explicit destructive cleanup. Disposable worker termination
can still remove that environment and end the tunnel; reconcile the remote run
before starting another attempt.

Local checks: Actionlint 1.7.12, workflow Bash syntax, eight credential/gate
fixtures, twenty-two evidence/ownership/HTTP/pagination tests and the installed CLI parser all
passed. Hosted verification of this expanded workflow is pending. The historical
one-case hosted result below does not cover it.

Suite ownership, token rotation, cost acceptance and upstream adoption remain
maintainer decisions. To retire the integration, disable its opt-in variable,
reconcile any active run, then revoke its dedicated CI token and remove the
workflow through the normal review process.

<!-- expanded-reliability-start -->
## Expanded development reliability — current correction

The target is **two clean current-input passes per journey**. For metasfresh
only, the operator permits a fully successful unfiltered eight-case sync to
provide the second pass after a clean standalone first pass. The sync shares
one database and receives one terminal restore. Failed syncs never qualify;
no combined-suite two-run streak is claimed.

Both earlier full root attempts failed: [five passed / three failed](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/THLBGjPEHsTF4tuBJ), then
[six passed / two failed](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/xgZcQJdEvYcJYPEem).
Each saved-content readback matched eight cases/twelve rules, settings/testdata
were unchanged and the terminal baseline restore passed. Both one-run root
allowances are consumed. Another full root execution needs its own approval.

The second failure showed that generic scrolling could move the page while
leaving the Warehouse list at its top. Four selection sites now use native
ArrowDown actions to reveal the list end, then click the exact generated option
from independently captured fixture code/name. This is bounded to the owned
synthetic catalog (at most thirteen options in stress probes). Populated-catalog
probes do not count toward baseline reliability. The seven affected scopes
restart; GUIDE01 retains its unchanged-input evidence. All superseded passes
and failures remain archived. TC01 case text is unchanged; its order rule changed.

| Case | Current clean passes | Verified run links |
| --- | --- | --- |
| TC-01 | 2/2 | [oLxDsHQyrL6qHjaJg](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/oLxDsHQyrL6qHjaJg), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |
| TC-02 | 2/2 | [a6sKntcMdhThsKC6z](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/a6sKntcMdhThsKC6z), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |
| TC-03 | 2/2 | [dN9ETirgbCj5dJJvi](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/dN9ETirgbCj5dJJvi), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |
| GUIDE-01 | 2/2 | [DvFmtftKdpJYSZev3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/DvFmtftKdpJYSZev3), [NpAq8BHLPGffP99hp](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/NpAq8BHLPGffP99hp) |
| GUIDE-02 | 2/2 | [6K466zfwWAr3q8Xkn](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/6K466zfwWAr3q8Xkn), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |
| GUIDE-03 | 2/2 | [ie35TwPpGD8msRjt4](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/ie35TwPpGD8msRjt4), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |
| GUIDE-04 | 2/2 | [BeeDxpNkwqc64A5eD](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/BeeDxpNkwqc64A5eD), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |
| GUIDE-05 | 2/2 | [rns7aHG8egjg9kxnY](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/rns7aHG8egjg9kxnY), [igZmNgxy87aCgWXy3](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) |

Each counted standalone pass requires CLI0, fresh JUnit1/0/0/0, one independently
matched passing case/flow, zero reported errors and verified baseline restore.
Sync credit additionally requires8/8passed, CLI0/JUnit8/0/0/0, saved8/12match,
unchanged settings/testdata and a verified terminal restore. Hashes, image IDs,
baseline digest and evidence attribution are retained in the private proof.

The invoice rule explicitly targets the enabled green main Generate invoices
action and waits for Start; all invoice business assertions remain unchanged.
Application pin `41a007d8bb3d8040fa68b916adade8558f13d216`; CLI3.0.0;
Node22.15.0; suite `qHJHfZnYvNi8tJbEA`; localhost18300. Whole-test retries0;
previous-click retries2. No settings or variables are imported.

The separately approved hosted trial is unused: one fast-forward push,
workflow4/attempt1, at most eight serial cloud executions and a120minute
browser-job cap. Phase5 remains incomplete until reliability, successful root
synchronization, hosted execution and final readback gates pass.

Counted evidence: 9 standalone passes plus 7 distinct case/flow passes from one successful full sync. The shared run URL in those rows is intentional.
<!-- expanded-reliability-end -->

## Original development evidence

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
accounts and data only. The separate fork-only hosted feasibility run
[47951190055](https://github.com/AntonioVCruz/metasfresh/actions/runs/47951190055)
passed with one remote case, CLI exit 0, clean JUnit and successful cleanup.
This evidence covers the original TC-01 scope on historical pinned inputs;
it does not cover the new cases/guides, current default or latest release.
Upstream maintainer acceptance is pending.

<!-- expanded-root-pre-ci-start -->
## Corrected root synchronization

[The corrected full root run](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) passed all eight cases.
Independent saved-content readback matched eight cases/twelve rules; exported
settings/test data were unchanged and terminal baseline restoration passed.
Each exact journey scope meets the operator-requested two-pass target.
The separately approved eight-case hosted CI trial is pending at this checkpoint.
<!-- expanded-root-pre-ci-end -->
