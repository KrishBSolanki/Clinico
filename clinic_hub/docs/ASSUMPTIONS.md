# Assumptions and differences from the brief

## Build environment and what was verified

The app was written on a Windows machine without a runnable Frappe bench:

- Bench needs Linux, so it fails on native Windows (`No module named 'pwd'`).
- The WSL Ubuntu disk sits on a full C: drive (1.2 GB free).
- Docker is not installed.

So `bench version`, `install-app`, `migrate` and `run-tests` were **not** run. Instead, v16 conventions were taken from the Frappe Healthcare (Marley) v16 source in `d:\Clinico\marley`: Python 3.14 and Node 24, `desktop_icon/` and `workspace_sidebar/`, `[tool.bench.frappe-dependencies]`, and `frappe.tests.IntegrationTestCase`.

| Check | Result |
| --- | --- |
| Pure Python rule tests (`clinic_hub/tests/unit`, 23 tests) | Pass |
| `ruff check` / `ruff format --check` | Clean |
| Every `.py` file byte-compiles | Yes |
| Doctype JSON integrity: Link and Table targets, `fetch_from` paths, Dynamic Links, title and search fields, controller class names | Checked by script, no problems |
| Frontend `vue-tsc` type check, ESLint, Prettier | Clean |
| Vitest (21 tests) | Pass |
| `vite build` | Succeeds |
| Frappe integration tests (`clinic_hub/tests/integration`) | **Not run** |
| Playwright e2e (`frontend/e2e`) | **Not run** |

The integration and e2e suites are written against v16 APIs, but they need a real site. Run them first on a bench (see the README). The CI workflow does this automatically. Expect a short fix-up round on first run, because these tests have never executed.

## Design assumptions

1. **App location:** a standalone repository at `d:\Clinico\clinic_hub`, installable with `bench get-app`.
2. **Module folder:** module `Clinic` lives in `clinic_hub/clinic/`.
3. **Doctype names:** every clinic doctype is prefixed `Clinic …`. "Practitioner Schedule" became **Clinic Practitioner Schedule** so it cannot collide with Healthcare's doctype of the same name on a shared bench.
4. **Branches** are the ERPNext **Branch** doctype. Each branch's cost center and company are Custom Fields (`clinic_cost_center`, `clinic_company`).
5. **Unique index on non-cancelled slots:** MariaDB has no partial indexes, so the unique index is on a `slot_key` column. Active rows store `practitioner|date|time|position`. Cancelled and no-show rows store NULL, which frees the slot. Overbooking uses positions 1…N.
6. **Walk-ins** are served from the token queue and don't consume schedule slots (`slot_key` is NULL). Booking a walk-in checks the patient in immediately and issues a token.
7. **Tokens are issued at check-in** for every appointment, not only walk-ins. The daily counter is per branch. Its "day" starts at `token_reset_time`, so tokens issued before that time belong to the previous day.
8. **Workflow:** the Frappe Workflow is shipped as a fixture and also created in `after_install`, which guarantees ordering on fresh sites. The controller re-checks the same transition map (`services/status_rules.py`), so the rules hold even if an admin deactivates the workflow. Status changes from code set `status` and save, so Frappe's `validate_workflow` checks the user's roles.
9. **Pricing:** lines are priced by ERPNext (`set_missing_values()`: Price List and Pricing Rules). Only clinic-specific fees (practitioner consultation fee, follow-up fee, cancellation or no-show fee) replace `price_list_rate`, and any pricing-rule discount is reapplied on top. A zero-fee follow-up with no other lines creates no invoice; the appointment shows "Not Billable".
10. **Billing writes as system:** invoices, payments and credit notes are created with `ignore_permissions` after the clinic role checks pass. Receptionists don't need DocPerms on ERPNext accounting doctypes.
11. **Refunds:** the default is a Credit Note, plus a refund Payment Entry when the invoice was paid. If the refund fails, the appointment shows "Refund Pending" for an accountant to finish.
12. **Employee link:** the practitioner is linked to an existing Employee by user ID. An Employee is never created automatically, because ERPNext needs HR data (joining date, DOB and so on). A Supplier is created automatically for visiting doctors.
13. **HRMS is optional:**
    - Leave Applications and Additional Salary are used only if HRMS is installed.
    - Without HRMS, employee payouts are posted as a Journal Entry using the payout accounts in Clinic Settings.
    - A new setting, `payout_salary_component`, names the Salary Component used for Additional Salary.
14. **Doctor scoping:** a User Permission on Clinic Practitioner applies to Clinic Appointment only. Permission query conditions limit patients, encounters and lab records to patients the doctor has seen. Broad operational roles are governed by DocPerm only.
15. **ID masking:** `id_number` is at permlevel 1, readable by Clinic Admin and Receptionist (they register patients). Everyone else sees `id_number_masked`, computed on save.
16. **Access log:** reads of encounters (Desk `onload` and the API), patient history, the timeline and printed clinical documents each write a `Clinic Access Log` row. Rows are immutable.
17. **Calendar events** use the subject "Appointment CA-…" with no patient name. They are Private and shared read-only with the practitioner's user.
18. **Notifications** use Email Templates named `Clinic …` (shipped as fixtures):
    - Email goes through `frappe.sendmail` and SMS through Frappe SMS Settings.
    - WhatsApp is "ready": another app registers a `clinic_whatsapp_sender` hook to send.
    - Sends respect consent, are idempotent per document and template, and are logged in `Clinic Message Log`.
19. **Feedback rating** uses Frappe's Rating field (0–1). The portal converts 1–5 stars to it.
20. **Public booking:**
    - Lives at `/clinic/book` and needs `enable_public_booking`.
    - Rate limited per IP: 10 bookings per hour, 60 slot queries per minute, 120 catalog reads per minute.
    - Silently matches an existing patient on the dedupe key and never reveals whether one exists.
    - The `public_booking_limit_per_hour` setting is informational; the limit is fixed in the decorator.
21. **Patient portal** is `/clinic/portal` for users with Clinic Portal User. Linking a User to a Clinic Patient grants that role.
22. **SPA delivery:**
    - Vite builds into `clinic_hub/public/frontend` and copies `index.html` to `clinic_hub/www/clinic.html` (a Jinja page). Both are gitignored build outputs.
    - The root `package.json` `build` script is picked up by `bench build --app clinic_hub`.
    - Boot data, including the CSRF token, is embedded as JSON in the page. The dev server fetches it from `get_boot`, which returns the token only in developer mode.
23. **No frappe-ui:** the SPA uses its own components and icon set to keep its visual identity separate from Desk. Fonts are system font stacks, so nothing is fetched from third-party CDNs, plus optional uploaded WOFF2 fonts.
24. **SVG is not accepted** for logos or images in the Master UI Panel, because SVG can carry script.
25. **Reports** are Script Reports run through `frappe.desk.query_report.run`, so report permissions apply. Exports are queued and attached privately, and the user gets a Notification Log entry.
26. **Desk link:** "Open in Clinic UI" is added through one Desk bundle (`clinic_hub_desk.bundle.js`) as a sidebar user action, or a form button if the v16 sidebar API isn't available.
27. **Python version:** `requires-python` is `>=3.10` so the pure tests run on older interpreters. The bench constraint is v16 (`[tool.bench.frappe-dependencies]`).
28. **ICD codes** are free text. No ICD master is shipped.
