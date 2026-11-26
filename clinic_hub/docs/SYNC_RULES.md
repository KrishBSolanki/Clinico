# Synchronisation and consistency rules

Each rule from section 5 of the brief is listed with its implementation and the test that proves it. Tests under `tests/integration` run with `bench --site <site> run-tests --app clinic_hub`. Tests under `tests/unit` run without a site.

| # | Rule | Implementation | Test |
| --- | --- | --- | --- |
| 1 | A patient creates or links exactly one Customer. Name, mobile, email and address changes propagate to Customer, Contact and Address. A unique key prevents duplicate patients. Delete is blocked while linked records exist. | `services/patient_sync.py`, `ClinicPatient` controller, `dedupe_key` column with a unique index, `utils/masking.dedupe_key` | `test_master_sync.TestPatientCustomerSync` (one customer, propagation, duplicate blocked, delete blocked, customer delete blocked), `unit/test_rules.test_masking` |
| 2 | A practitioner links to Employee (by user) or Supplier (visiting doctors) and is never duplicated. An inactive practitioner blocks new bookings but keeps history. | `services/practitioner_sync.py`, `booking.assign_slot` raises `PractitionerInactiveError` | `test_master_sync.TestPractitionerSync` |
| 3 | A service creates or updates a non-stock Item. Price changes go to Item Price on the default selling price list. | `services/item_sync.py`, `ClinicService.on_update` | `test_master_sync.TestServiceItemSync` |
| 4 | Slot locking: one transaction, `SELECT … FOR UPDATE` on the practitioner and room, a locking re-check, and a unique `slot_key` as a database backstop. Errors carry the `SLOT_CONFLICT` code. | `services/booking.py` | `test_booking.TestSlotLocking`, `test_booking.TestConcurrentBooking.test_two_connections_same_slot` (two threads with separate DB connections), `unit/test_slot_engine` |
| 5 | Idempotent invoicing: the appointment row is locked, `sales_invoice` is re-checked, and orphan invoices are re-linked. Retried jobs never create a second invoice. | `services/billing.create_invoice_for_appointment`, `invoice_job` (deduplicated `job_id`), `retry_pending_invoices` | `test_billing.test_repeated_invoice_calls_and_jobs_create_one_invoice`, `test_billing.test_relinks_orphan_invoice_instead_of_duplicating` |
| 6 | Cancelling a paid appointment creates a Credit Note (or cancels the invoice, per settings). Cancelled ERPNext documents clear or flag their clinic links, and amended invoices take over the link. | `billing.handle_cancellation` / `make_credit_note`, `services/links.py` doc_events, `link_flags` fields | `test_billing.test_cancel_paid_prepaid_appointment_creates_credit_note`, `test_billing.test_cancelled_invoice_clears_link` |
| 7 | Stock moves only through ERPNext documents (Delivery Note or Stock Entry). Expired batches are blocked. | `services/pharmacy.py` | `test_clinical.TestPharmacy.test_expired_batch_blocked`, `unit/test_rules` (batch expiry) |
| 8 | A confirmed appointment creates or updates a Frappe Event shared with the practitioner. Cancellation removes it. | `services/calendar_sync.py` | `test_booking.TestWorkflowAndQueue.test_calendar_event_sync` |
| 9 | Every status change publishes a realtime event after commit. The SPA refetches rather than trusting the payload. | `services/realtime.py`, `frontend/src/composables/useRealtime.ts` | `frontend stores.spec` (rollback and refetch on conflict). E2E: `master-ui.spec` (hot update across sessions). |
| 10 | Optimistic concurrency: writes carry `modified`, and a stale value returns `STALE_DOCUMENT`. | `utils/common.ensure_not_stale`, used by every update API | `test_booking.TestSlotLocking.test_stale_update_rejected` |
| 11 | Read-heavy config is cached and invalidated explicitly. | Schedules: `schedule_cache.py` (cleared on schedule, practitioner, holiday and leave changes). UI config: `ui_config.get_config` (cleared on preset, font or UI settings save). Settings: `frappe.get_cached_doc`. | `test_ui_config.test_merge_order_role_over_global_and_cache_invalidation` |
| 12 | Every rule above has a test, including concurrent booking and a repeated invoice job. | See the rows above | — |

## Other behaviours covered by tests

- **Workflow transitions, roles, tokens, walk-ins and auto no-show:** `test_booking.TestWorkflowAndQueue`, `unit/test_rules.test_status_machine`
- **Follow-up fee and payments:** `test_billing.test_follow_up_fee`, `test_billing.test_payment_updates_outstanding`
- **Row-level permissions, access log, ID masking, and a permission-denied case for every API module:** `test_permissions_api`
- **Encounters, lab flags and verification, packages, payouts:** `test_clinical`
- **Theme validation, contrast, merge order, versions, rollback, import and export:** `test_ui_config`, `unit/test_theme`, `frontend/src/theme/__tests__`
