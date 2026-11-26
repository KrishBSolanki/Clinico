# Clinic Hub

A Frappe app that adds a full clinic to ERPNext v16: appointments, queue, consultations, lab, pharmacy, packages, billing and practitioner payouts. It ships its own UI at `/clinic`, built in Vue 3, and a Master UI Panel that lets clinic admins restyle that UI without code.

ERPNext stays the system of record for customers, items, prices, invoices, payments and stock. Clinic Hub links to those documents and never writes to their tables directly.

## Requirements

- Frappe and ERPNext **v16** (Python 3.14, Node 24, MariaDB 11.x, Redis)
- Optional: HRMS (leave-aware slots, Additional Salary payouts), SMS Settings, a WhatsApp sender app

## Install

```bash
cd ~/frappe-bench
bench get-app https://github.com/<you>/clinic_hub      # or a local path
bench --site <site> install-app clinic_hub
bench --site <site> migrate
bench build --app clinic_hub                            # builds the SPA too
```

Then go to **Clinic Settings** (Desk or `/clinic/settings`) and confirm:

- the company and price list
- the income and receivable accounts
- the warehouse
- the invoice trigger
- the enabled modules

Finally, assign the roles listed below to your staff.

Optional demo data:

```bash
bench --site <site> execute clinic_hub.demo.create_demo_data
```

## Upgrade

```bash
bench update --apps clinic_hub   # or: git pull in apps/clinic_hub
bench --site <site> migrate      # doctypes, patches, custom fields, workflow
bench build --app clinic_hub
```

All patches in `clinic_hub/patches.txt` are safe to run twice. Custom fields, indexes, roles and the workflow are also re-applied on every migrate.

## Develop

```bash
cd apps/clinic_hub/frontend
npm install                      # or yarn
CLINIC_SITE_URL=http://<site>:8000 npm run dev    # Vite on :8080, proxies /api, /assets and socket.io
```

For local development the site needs `developer_mode: 1`, so the dev server can fetch the CSRF token from `get_boot`.

| Task | Command |
| --- | --- |
| Python integration tests | `bench --site <site> run-tests --app clinic_hub` |
| Pure Python rule tests (no site) | `python -m unittest discover -s clinic_hub/tests/unit -t .` |
| Frontend unit tests | `cd frontend && npm test` |
| End-to-end tests (needs a running site with demo data) | `cd frontend && CLINIC_SITE_URL=... CLINIC_ADMIN_PASSWORD=... npx playwright test` |
| Lint | `ruff check clinic_hub && ruff format --check clinic_hub`, `cd frontend && npm run lint` |

CI is in `.github/workflows/ci.yml`. It runs lint, unit tests and the SPA build, then builds a v16 bench and runs the integration suite.

## Roles

| Role | Can do |
| --- | --- |
| Clinic Admin | Everything, including the Master UI Panel and settings |
| Receptionist | Patients, appointments, queue, invoices view and payment collection. No clinical notes. |
| Doctor | Own appointments and own patients, consultations, prescriptions, lab orders |
| Nurse | Vitals and queue |
| Lab Technician | Lab orders, samples and results |
| Pharmacist | Dispensing and stock alerts |
| Clinic Accountant | Invoices, payments, payouts and reports |
| Clinic Portal User | Patients' own portal (book, cancel, results, feedback) |

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how clinic doctypes link to ERPNext
- [docs/SYNC_RULES.md](docs/SYNC_RULES.md): each consistency rule and the test that proves it
- [docs/UI_CONFIG.md](docs/UI_CONFIG.md): preset schema and design tokens for the Master UI Panel
- [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md): assumptions and differences from the original brief
