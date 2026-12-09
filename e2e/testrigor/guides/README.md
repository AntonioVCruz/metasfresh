# testRigor desktop business-flow examples

Five independent flows illustrate reusable rules, synthetic data, related-document
scoping and persistence checks. Native coverage overlap is intentional; an external
service is an optional authoring alternative, not a claim of missing tests.

Priority is a qualitative assessment of business impact and routine ERP work,
supported by the workflows in the repository. No production usage or traffic
measurements were available. Actual frequency and rollout priority require
maintainer/customer input.

The organization and emphasis on data ownership, persistence and recovery are
informed by the [OFBiz guide at the supplied revision](https://github.com/AntonioVCruz/ofbiz-framework/blob/0131e1ab510f24944783a604b6515dc121c5c679/tests/E2E/guides/README.md).
The metasfresh scenarios and steps were derived from this repository.

## Regression examples

Three cases exercise complementary fulfillment behaviors.

| Case | Business outcome | Evidence and remaining checks |
| --- | --- | --- |
| [TC-01](../test-cases/TC-01%20Partial%20shipments%20preserve%20the%20remaining%20quantity.yaml) | Order 10; ship 6; reload and verify remainder 4; ship 4; verify two completed notes | Order, persisted remainder and both completed delivery notes are checked. |
| [TC-02](../test-cases/TC-02%20Zero%20delivery%20override%20persists%20and%20delivery%20can%20resume.yaml) | An explicit zero survives reload and causes no delivered quantity; resuming with 10 yields exactly one completed note | Browser passed: zero persisted, balances remained zero after invocation, and resumption produced exactly one completed note. The zero attempt does not assert a successful terminal no-work process result. |
| [TC-03](../test-cases/TC-03%20Shipment%20generation%20affects%20only%20the%20selected%20product.yaml) | Of two products, only the selected ten-unit line ships; the seven-unit line stays untouched; delivery note contains only the selected product and ten units | Browser passed: only the selected product shipped; the other line remained at seven units outstanding. |

Native overlap is intentional and documented: backend
[`salesOrderQty.feature`](../../../backend/de.metas.cucumber/src/test/resources/de/metas/cucumber/features/salesOrder/salesOrderQty.feature)
covers zero override and partial/close/reopen behavior;
[`generateShipmentsLockedSelection.feature`](../../../backend/de.metas.cucumber/src/test/resources/de/metas/cucumber/features/shipment/generateShipmentsLockedSelection.feature)
covers schedule selection/locking. The additional browser value is the connection
between user edits or selection, persisted values and resulting documents.

## Demonstration flows

Each YAML starts with its own fixture creation and login. GUIDE-05 creates its
own invoice through nested rules; it never consumes GUIDE-03's output.

| Flow | Priority rationale and user journey | Observable result | Techniques and native reference |
| --- | --- | --- | --- |
| [GUIDE-01 Customer onboarding](GUIDE-01%20Customer%20onboarding%20and%20saved%20master%20data.yaml) | Foundational: create a customer business partner, reload, update its name and reload again | Same record URL and generated search key; original then updated company name; customer flag retained | Unique data, captured identifiers, repeated persistence checks. [`business-partner-create.spec.js`](../../frontend-webui/tests/spec/business-partner-create.spec.js). |
| [GUIDE-02 Sales amendment](GUIDE-02%20Sales%20order%20quantity%20amendment%20survives%20completion.yaml) | Daily sales entry: change a draft line from 10 to 7 before completion | Seven units remain after reload/completion and propagate to the shipment schedule | Grid editing and downstream consistency. [`order-line-qty-keyboard-edit.spec.js`](../../frontend-webui/tests/spec/order-line-qty-keyboard-edit.spec.js). This guide uses a mouse to open the editor; it does not reproduce the native keyboard-only regression. |
| [GUIDE-03 Order to invoice](GUIDE-03%20Sales%20order%20through%20shipment%20and%20customer%20invoice.yaml) | Revenue-critical: complete an order, ship it and generate its customer invoice | Ten shipped, zero remaining, one completed delivery note and one completed invoice for the correct product/quantity | Reusable business rules, scoped related documents and UI-created outcomes. [`shipment.spec.js`](../../frontend-webui/tests/spec/shipment.spec.js). No payment/settlement claim. |
| [GUIDE-04 Purchase receiving](GUIDE-04%20Purchase%20order%20through%20material%20receipt.yaml) | Stock-critical: order goods from a vendor and receive them through the two-stage HU workflow | Planning HUs become active; a completed material receipt contains the correct product and ten units after reload | Vendor-specific fixtures, modal actions and final-document checks. [`receipt.spec.js`](../../frontend-webui/tests/spec/receipt.spec.js). This guide ends at receipt; it does not verify vendor invoicing or payment. |
| [GUIDE-05 Invoice correction](GUIDE-05%20Correct%20a%20customer%20invoice%20through%20reversal.yaml) | High-impact exception: reverse a completed customer invoice when a correction is needed | Original invoice retains its identity and becomes Reversed after reload; Reverse-Correct is no longer offered | Independent setup, nested rules, negative action assertions and state transitions. [`invoice-reversal.spec.js`](../../frontend-webui/tests/spec/invoice-reversal.spec.js). No general-ledger or correcting-document amount claim. |

## Running and maintaining a flow

Use the isolated environment and execution procedure in the [parent README](../README.md).
Core rules are in `../rules`; guide rules are in `rules`. Supply transitive
dependencies from both sets. Shared rule changes affect every caller, including
the regression cases; compare dependencies and repeat affected verification.

Each case owns its generated fixture key, partners, products, warehouse and stock
where needed. Orders, shipments, invoices and receipts are created through the UI.
GUIDE-01 seeds only a user and creates its customer through the UI. Capture generated
identifiers and execution evidence before cleanup. A reversal is business behavior,
not fixture cleanup; completed documents are not assumed deletable.

Use one clean migrated database baseline per standalone or CI case and restore
after success or failure. Stop on cleanup failure or unknown remote ownership.
Restore is external to the testRigor steps and needs its own successful exit and
baseline receipt. A deliberately approved full-suite run may instead share one
clean database across independently owned fixtures and restore after the whole
run; keep that distinction explicit in evidence.

Case filenames are remote identities; do not casually rename them or borrow a UUID.
Labels select purpose, not guaranteed isolation. Confirm exactly one intended
case/flow and the selected rules before running. File-bearing CLI runs may persist
their supplied content. Authoritative replacement, configuration changes and cloud
execution require deliberate authorization; building or syntax validation is not
browser execution evidence. See [verification scope](../README.md#verification-scope)
for the tested revision, run links and limits.
