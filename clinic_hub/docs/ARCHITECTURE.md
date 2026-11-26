# Architecture

## Layers

| Layer | Where | Rules |
| --- | --- | --- |
| Pure rules | `services/slot_engine.py`, `status_rules.py`, `rules.py`, `theme.py`, `utils/masking.py` | No `frappe` import. Unit-tested without a site. |
| Services | `services/*.py` | Business logic, ERPNext integration, locking and caching. Hooks and controllers call these and contain no logic of their own. |
| Controllers | `clinic/doctype/*/*.py` | Validate and delegate. Every write path (Desk, SPA, portal, API) goes through them. |
| API | `api/*.py` | Whitelisted with explicit HTTP methods. Inputs are validated, permissions checked and plain JSON returned. |
| Hooks | `hooks.py`, `permissions.py`, `services/links.py` | `doc_events` on ERPNext doctypes, permission query conditions and `has_permission`. |
| SPA | `frontend/` → `clinic_hub/public/frontend`, served by `www/clinic.py` at `/clinic/*` | Vue 3, Pinia and Tailwind. Talks only to `/api/method/*` and socket.io. |

## How clinic doctypes link to ERPNext

```mermaid
flowchart LR
  subgraph Clinic
    CP[Clinic Patient]
    PR[Clinic Practitioner]
    SV[Clinic Service]
    PK[Clinic Package]
    DP[Clinic Department]
    RM[Clinic Room]
    SC[Clinic Practitioner Schedule]
    AP[Clinic Appointment]
    QT[Clinic Queue Token]
    EN[Clinic Encounter]
    LO[Clinic Lab Order]
    LR[Clinic Lab Result]
    DS[Clinic Dispense]
    PU[Clinic Package Usage]
    PE[Clinic Payout Entry]
  end
  subgraph ERPNext
    CU[Customer]
    CO[Contact / Address]
    EM[Employee]
    SU[Supplier]
    IT[Item]
    IP[Item Price]
    SI[Sales Invoice]
    PY[Payment Entry]
    DN[Delivery Note]
    SE[Stock Entry]
    PI[Purchase Invoice]
    JE[Journal Entry / Additional Salary]
    EV[Event]
    BR[Branch]
    HL[Holiday List / Leave Application]
    CC[Cost Center / Account]
  end
  CP -- after_insert, 1:1 --> CU
  CP --> CO
  PR -- Employee by user_id --> EM
  PR -- Visiting: 1:1 --> SU
  SV -- on_update --> IT
  PK --> IT
  SV -- price --> IP
  DP --> CC
  RM --> BR
  BR -- clinic_cost_center --> CC
  SC -. holidays and leave .-> HL
  AP -- Completed / Checked In --> SI
  SI --> PY
  AP -- Confirmed --> EV
  AP --> QT
  AP --> EN
  EN --> LO --> LR
  LO --> SI
  EN --> DS
  DS --> DN
  DS --> SE
  PU --> SI
  AP -- nightly --> PE
  PE -- Visiting --> PI
  PE -- Employee --> JE
```

Back-links on ERPNext documents are Custom Fields: `Customer.clinic_patient`, `Supplier.clinic_practitioner`, `Sales Invoice.clinic_appointment` / `clinic_patient` / `clinic_lab_order` / `clinic_package_usage`, `Delivery Note` / `Stock Entry.clinic_dispense`, `Purchase Invoice` / `Journal Entry` / `Additional Salary.clinic_payout_entry`, and `Branch.clinic_company` / `clinic_cost_center`.

## Request flow: booking

1. The SPA's `BookingModal` calls `clinic_hub.api.appointments.book` with `POST` and the CSRF header.
2. The API validates inputs and calls `services.appointments.book`, which calls `doc.insert()`.
3. `ClinicAppointment.validate` applies defaults and fees, checks the status transition, then calls `services.booking.assign_slot`:
   - It locks the practitioner row and room row, `SELECT … FOR UPDATE`.
   - It re-reads overlapping bookings with a locking read.
   - It picks a free position and writes `slot_key`, which has a unique index.
4. `after_insert` queues the booking notification (`frappe.enqueue`, after commit). It also publishes `clinic_appointment_update`, after commit.
5. Every open calendar refetches.

## Realtime events

| Event | Payload | Who listens |
| --- | --- | --- |
| `clinic_appointment_update` | name, status, date, practitioner, branch | Calendar, reception, dashboard, consultation list |
| `clinic_queue_update` | branch, date | Reception queue board, dashboard |
| `clinic_ui_updated` | preset, version | Every SPA session: reloads `get_ui_config` and re-applies CSS variables |

All events are sent with `after_commit=True`, and payloads carry IDs only.

## Background work

- **Every 5 minutes (cron):** auto no-show, and reminders.
- **Hourly:** invoice retries.
- **Daily:** payouts, scheduled preset activation, package expiry, stock alerts, follow-up reminders.

Notifications, invoice retries and report exports use `frappe.enqueue`. Invoice jobs carry a `job_id` and are deduplicated.
