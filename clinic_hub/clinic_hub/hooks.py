app_name = "clinic_hub"
app_title = "Clinic Hub"
app_publisher = "Clinic Hub Contributors"
app_description = "Clinic appointments, clinical records, billing and a configurable modern UI for ERPNext"
app_email = "maintainers@example.com"
app_license = "mit"
required_apps = ["frappe/erpnext"]

app_home = "/clinic"
add_to_apps_screen = [
	{
		"name": app_name,
		"logo": "/assets/clinic_hub/images/clinic-hub.svg",
		"title": app_title,
		"route": "/clinic",
		"has_permission": "clinic_hub.permissions.has_app_permission",
	}
]

# Desk helpers only (the SPA never loads Desk assets)
app_include_js = "clinic_hub_desk.bundle.js"

# The SPA lives at /clinic and every sub path resolves to the same page
website_route_rules = [
	{"from_route": "/clinic/<path:app_path>", "to_route": "clinic"},
]

# ------------------------------------------------------------------ install / migrate
after_install = "clinic_hub.setup.install.after_install"
after_migrate = "clinic_hub.setup.install.after_migrate"
before_uninstall = "clinic_hub.setup.install.before_uninstall"

# Fixtures: order matters. States and actions must exist before the workflow.
fixtures = [
	{
		"dt": "Workflow State",
		"filters": [
			[
				"name",
				"in",
				[
					"Scheduled",
					"Confirmed",
					"Checked In",
					"In Consultation",
					"Completed",
					"Cancelled",
					"No Show",
				],
			]
		],
	},
	{
		"dt": "Workflow Action Master",
		"filters": [
			[
				"name",
				"in",
				[
					"Confirm",
					"Check In",
					"Start Consultation",
					"Complete",
					"Cancel",
					"Mark No Show",
					"Reopen",
				],
			]
		],
	},
	{"dt": "Workflow", "filters": [["name", "=", "Clinic Appointment Workflow"]]},
	{"dt": "Email Template", "filters": [["name", "like", "Clinic %"]]},
]

# ------------------------------------------------------------------ permissions
permission_query_conditions = {
	"Clinic Appointment": "clinic_hub.permissions.appointment_query",
	"Clinic Encounter": "clinic_hub.permissions.encounter_query",
	"Clinic Patient": "clinic_hub.permissions.patient_query",
	"Clinic Lab Order": "clinic_hub.permissions.lab_order_query",
	"Clinic Lab Result": "clinic_hub.permissions.lab_result_query",
	"Clinic Queue Token": "clinic_hub.permissions.queue_token_query",
	"Clinic Feedback": "clinic_hub.permissions.feedback_query",
}

has_permission = {
	"Clinic Appointment": "clinic_hub.permissions.appointment_has_permission",
	"Clinic Encounter": "clinic_hub.permissions.encounter_has_permission",
	"Clinic Patient": "clinic_hub.permissions.patient_has_permission",
	"Clinic Lab Order": "clinic_hub.permissions.lab_order_has_permission",
	"Clinic Lab Result": "clinic_hub.permissions.lab_result_has_permission",
	"Clinic Feedback": "clinic_hub.permissions.feedback_has_permission",
}

# ------------------------------------------------------------------ ERPNext integration
doc_events = {
	"Sales Invoice": {
		"on_submit": "clinic_hub.services.links.on_sales_invoice_change",
		"on_cancel": "clinic_hub.services.links.on_sales_invoice_change",
		"on_trash": "clinic_hub.services.links.on_sales_invoice_trash",
		"on_update_after_submit": "clinic_hub.services.links.on_sales_invoice_change",
	},
	"Payment Entry": {
		"on_submit": "clinic_hub.services.links.on_payment_entry_change",
		"on_cancel": "clinic_hub.services.links.on_payment_entry_change",
	},
	"Delivery Note": {"on_cancel": "clinic_hub.services.links.on_stock_document_cancel"},
	"Stock Entry": {"on_cancel": "clinic_hub.services.links.on_stock_document_cancel"},
	"Purchase Invoice": {"on_cancel": "clinic_hub.services.links.on_payout_document_cancel"},
	"Journal Entry": {"on_cancel": "clinic_hub.services.links.on_payout_document_cancel"},
	"Additional Salary": {"on_cancel": "clinic_hub.services.links.on_payout_document_cancel"},
	"Event": {"on_trash": "clinic_hub.services.links.on_event_trash"},
	"Leave Application": {
		"on_submit": "clinic_hub.services.schedule_cache.on_leave_change",
		"on_cancel": "clinic_hub.services.schedule_cache.on_leave_change",
	},
	"Holiday List": {"on_update": "clinic_hub.services.schedule_cache.clear_all"},
	"Employee": {"on_update": "clinic_hub.services.schedule_cache.clear_all"},
	"Customer": {"on_trash": "clinic_hub.services.patient_sync.on_customer_trash"},
}

# ------------------------------------------------------------------ jobs
scheduler_events = {
	"cron": {
		"*/5 * * * *": [
			"clinic_hub.services.appointments.mark_no_shows",
			"clinic_hub.services.notifications.send_due_reminders",
		],
	},
	"hourly": [
		"clinic_hub.services.billing.retry_pending_invoices",
	],
	"daily": [
		"clinic_hub.services.payouts.calculate_nightly_payouts",
		"clinic_hub.services.ui_config.activate_scheduled_presets",
		"clinic_hub.services.packages.expire_packages",
		"clinic_hub.services.pharmacy.stock_alerts",
		"clinic_hub.services.notifications.send_follow_up_due",
	],
}

# ------------------------------------------------------------------ misc
jinja = {
	"methods": [
		"clinic_hub.services.printing.print_header_image",
		"clinic_hub.services.printing.clinic_name",
	]
}

global_search_doctypes = {
	"Default": [
		{"doctype": "Clinic Patient", "index": 1},
		{"doctype": "Clinic Appointment", "index": 2},
		{"doctype": "Clinic Practitioner", "index": 3},
		{"doctype": "Clinic Service", "index": 4},
	]
}

standard_portal_menu_items = [
	{"title": "My Clinic", "route": "/clinic/portal", "role": "Clinic Portal User"},
]

auto_cancel_exempted_doctypes = ["Clinic Payout Entry"]

ignore_links_on_delete = ["Clinic Access Log", "Clinic Message Log", "Clinic UI Preset Version"]

export_python_type_annotations = True
