# metasfresh testRigor demonstration flows

These five independent demonstration flows show how testRigor can exercise core desktop ERP
workflows using reusable rules, generated synthetic data, related-document
scoping and saved-value checks. They deliberately overlap existing Playwright
coverage. They demonstrate an alternative authoring approach; they do not
establish that metasfresh lacks native coverage or that maintainers prefer an
external testing service.

Priority is a qualitative assessment of business impact and routine ERP work,
supported by the workflows in the repository. No production usage or traffic
measurements were available. Actual frequency and rollout priority require
maintainer/customer input.

The organization and emphasis on data ownership, persistence and recovery are
informed by the [OFBiz guide at the supplied revision](https://github.com/AntonioVCruz/ofbiz-framework/blob/0131e1ab510f24944783a604b6515dc121c5c679/tests/E2E/guides/README.md).
The metasfresh scenarios and steps were derived from this repository.

## Regression set: three TCs total

The recommended three-case set retains TC-01 and adds two independent cases.
The close/reopen and delivery-stop candidates were not selected for this set.

| Case | Business outcome | Evidence and remaining checks |
| --- | --- | --- |
| [TC-01](../test-cases/TC-01%20Partial%20shipments%20preserve%20the%20remaining%20quantity.yaml) | Order 10; ship 6; reload and verify remainder 4; ship 4; verify two completed notes | Existing case unchanged. Three clean development runs, root synchronization and one hosted feasibility pass on historical inputs. |
| [TC-02](../test-cases/TC-02%20Zero%20delivery%20override%20persists%20and%20delivery%20can%20resume.yaml) | An explicit zero survives reload and causes no delivered quantity; resuming with 10 yields exactly one completed note | Browser passed: zero persisted, no quantity shipped, and resumption produced exactly one completed note. |
| [TC-03](../test-cases/TC-03%20Shipment%20generation%20affects%20only%20the%20selected%20product.yaml) | Of two products, only the selected ten-unit line ships; the seven-unit line stays untouched; delivery note contains only the selected product and ten units | Browser passed: only the selected product shipped; the other line remained at seven units outstanding. |

Native overlap is intentional and documented: backend
[`salesOrderQty.feature`](../../../backend/de.metas.cucumber/src/test/resources/de/metas/cucumber/features/salesOrder/salesOrderQty.feature)
covers zero override and partial/close/reopen behavior;
[`generateShipmentsLockedSelection.feature`](../../../backend/de.metas.cucumber/src/test/resources/de/metas/cucumber/features/shipment/generateShipmentsLockedSelection.feature)
covers schedule selection/locking. The additional browser value is the connection
between user edits or selection, persisted values and resulting documents.

## Demonstration flows

Each YAML starts with its own fixture creation and login. GUIDE-05 creates its
own invoice through nested rules; it never consumes GUIDE-03's output. The initial
reliability checkpoint passed all five guides. Current corrected-input evidence
is recorded below; affected streaks restart after the Warehouse correction.

| Flow | Priority rationale and user journey | Observable result | Techniques and native reference |
| --- | --- | --- | --- |
| [GUIDE-01 Customer onboarding](GUIDE-01%20Customer%20onboarding%20and%20saved%20master%20data.yaml) | Foundational: create a customer business partner, reload, update its name and reload again | Same record URL and generated search key; original then updated company name; customer flag retained | Unique data, captured identifiers, repeated persistence checks. [`business-partner-create.spec.js`](../../frontend-webui/tests/spec/business-partner-create.spec.js). |
| [GUIDE-02 Sales amendment](GUIDE-02%20Sales%20order%20quantity%20amendment%20survives%20completion.yaml) | Daily sales entry: change a draft line from 10 to 7 before completion | Seven units remain after reload/completion and propagate to the shipment schedule | Grid editing and downstream consistency. [`order-line-qty-keyboard-edit.spec.js`](../../frontend-webui/tests/spec/order-line-qty-keyboard-edit.spec.js). This guide uses a mouse to open the editor; it does not reproduce the native keyboard-only regression. |
| [GUIDE-03 Order to invoice](GUIDE-03%20Sales%20order%20through%20shipment%20and%20customer%20invoice.yaml) | Revenue-critical: complete an order, ship it and generate its customer invoice | Ten shipped, zero remaining, one completed delivery note and one completed invoice for the correct product/quantity | Reusable business rules, scoped related documents and UI-created outcomes. [`shipment.spec.js`](../../frontend-webui/tests/spec/shipment.spec.js). No payment/settlement claim. |
| [GUIDE-04 Purchase receiving](GUIDE-04%20Purchase%20order%20through%20material%20receipt.yaml) | Stock-critical: order goods from a vendor and receive them through the two-stage HU workflow | Planning HUs become active; a completed material receipt contains the correct product and ten units after reload | Vendor-specific fixtures, modal actions and final-document checks. [`receipt.spec.js`](../../frontend-webui/tests/spec/receipt.spec.js). This guide ends at receipt; it does not verify vendor invoicing or payment. |
| [GUIDE-05 Invoice correction](GUIDE-05%20Correct%20a%20customer%20invoice%20through%20reversal.yaml) | High-impact exception: reverse a completed customer invoice when a correction is needed | Original invoice retains its identity and becomes Reversed after reload; Reverse-Correct is no longer offered | Independent setup, nested rules, negative action assertions and state transitions. [`invoice-reversal.spec.js`](../../frontend-webui/tests/spec/invoice-reversal.spec.js). No general-ledger or correcting-document amount claim. |

## Execution inputs and isolation

Use the pinned source-built environment described in the parent README, with
frontendTesting enabled and English fixture users. Do not use shared or customer
data. The fixture API creates prerequisites only: users, partners, products,
warehouses and stock where needed. The order, shipment, invoice and receipt
under test are created through the UI. GUIDE-01 seeds only a user and creates
its partner through the UI.

The regression rules are in `../rules/*.txt`; guide-only rules are in
`rules/*.txt`. Guide validation/execution must supply both rule sets, including
nested dependencies. Do not change the original four rules merely to tune a
guide; that would affect TC-01's frozen execution inputs.

Keep the sets separate:

| Purpose | Case pattern relative to repository root | Rule inputs |
| --- | --- | --- |
| Existing verified journey | `e2e/testrigor/test-cases/TC-01*.yaml` | The original four rules listed in the parent README |
| Additional regression cases | One exact TC-02 or TC-03 YAML path | `e2e/testrigor/rules/*.txt` |
| Demonstration flow | One exact `e2e/testrigor/guides/GUIDE-0N*.yaml` path | Both `e2e/testrigor/rules/*.txt` and `e2e/testrigor/guides/rules/*.txt` |

Labels identify purpose; they do not guarantee isolation from saved suite cases.
Do not import or run the expanded set using an unreviewed wildcard. Confirm the
effective selected case identities and multiplicity with the installed CLI
before execution. No new UUID is borrowed from TC-01. The saved remote suite
still has only the previously synchronized TC-01/four-rule scope; the expanded inputs were executed on branch `metasfresh-browser-20261208`,
without replacing the root scope.

## Data ownership and cleanup

Each case owns its generated fixture key and the records it creates. Capture
those values, order/invoice IDs, run ID and screenshots before recovery.
Completed ERP documents are not assumed deletable. Reversal is a business
operation, not cleanup; it does not remove fixture data or accounting history.

For this isolated source environment, use the installer's verified synthetic
database snapshot/restore lifecycle. Start each case from the clean migrated
baseline and restore after that case, including failures. Run one case at a
time; do not launch a multi-case cloud run against one database when the
orchestrator cannot restore between cases. Cleanup is performed outside the
testRigor steps and must have its own successful exit and baseline verification.

If cleanup fails, stop subsequent write cases and recover only the owned
environment. Preserve the failed run and restore evidence. Do not delete shared
partners/products, truncate tables or reset an unrelated Docker project.

## Initial individual browser evidence — 2026-12-08

All three regression cases and five guides passed individually against application
`41a007d8bb3d8040fa68b916adade8558f13d216`, using CLI 3.0.0, Node 22.15.0
and branch `metasfresh-browser-20261208`. Each selected case has CLI exit 0,
one passing remote case/flow, JUnit 1 test with zero failures/errors/skips,
and verified baseline restoration. Passing input snapshots matched the case
and transitive rule files at that checkpoint. The later readiness correction
affected GUIDE-03/05 at that checkpoint. Later corrections also affected TC02/03
and every Warehouse selection site. TC01 case text is unchanged; its create-order
rule was updated. Current-input reliability evidence appears below.

| Case | Passing browser run |
| --- | --- |
| TC-01 | [CJLcnsiBYMCuDfr9S](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/CJLcnsiBYMCuDfr9S) |
| TC-02 | [3HKCHJ8w63HjaPtqo](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/3HKCHJ8w63HjaPtqo) |
| TC-03 | [ybb6kqMgTiyHz5HYa](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/ybb6kqMgTiyHz5HYa) |
| GUIDE-01 | [xBmKtgxzbMWeWqSpv](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/xBmKtgxzbMWeWqSpv) |
| GUIDE-02 | [pjFPzJCsPbj9fTTaY](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/pjFPzJCsPbj9fTTaY) |
| GUIDE-03 | [y2LLbsyHJzwdSH5kJ](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/y2LLbsyHJzwdSH5kJ) |
| GUIDE-04 | [CJHofWQm8SpW8dLdo](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/CJHofWQm8SpW8dLdo) |
| GUIDE-05 | [WuCviY6xayErATriC](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/WuCviY6xayErATriC) |

Browser debugging corrected menu captions, explicit row selection, exact Quantity
headers, invoice-reference refreshes, customer-grid visibility and receipt actions.
Failed attempts remain in private evidence. GUIDE-01 checks the customer flag and
saved identifiers/name after reload; its owned-record snapshot independently
confirms the customer flag and updated name. GUIDE-04 verifies a completed receipt
for the correct product and ten units after reload, beyond opening the HU editor.

All 12 rules and eight final cases passed strict syntax validation. Local checks
cover YAML, rule dependencies/cycles, variable definitions, fixture JSON and links.
At that initial checkpoint, root readback contained the original one case/four
rules with matching content and unchanged exported settings. A later full root
run saved all eight cases/twelve rules; see its execution outcome below.
Whole-test retries remained zero; previous-click retries remained two.

These initial individual passes are retained as historical evidence. Current-input
reliability is documented below. Expanded authoritative root synchronization
and hosted verification remain pending.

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


<!-- expanded-root-pre-ci-start -->
## Corrected root synchronization

[The corrected full root run](https://app.testrigor.com/test-suites/qHJHfZnYvNi8tJbEA/runs/igZmNgxy87aCgWXy3) passed all eight cases.
Independent saved-content readback matched eight cases/twelve rules; exported
settings/test data were unchanged and terminal baseline restoration passed.
Each exact journey scope meets the operator-requested two-pass target.
The separately approved eight-case hosted CI trial is pending at this checkpoint.
<!-- expanded-root-pre-ci-end -->
