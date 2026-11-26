"""after_install / after_migrate. Everything here is idempotent and safe on an empty site
(no Company yet) as well as on a site with ERPNext demo data."""

from __future__ import annotations

import frappe

from clinic_hub.constants import ALL_ROLES, ROLE_PORTAL, WORKFLOW_NAME
from clinic_hub.services import status_rules
from clinic_hub.setup import custom_fields

INDEXES = (
	("Clinic Appointment", ["practitioner", "appointment_date"], "clinic_prac_date"),
	("Clinic Appointment", ["appointment_date", "status"], "clinic_date_status"),
	("Clinic Appointment", ["patient", "appointment_date"], "clinic_patient_date"),
	("Clinic Encounter", ["patient", "encounter_date"], "clinic_enc_patient_date"),
	("Clinic Queue Token", ["token_date", "branch"], "clinic_token_date_branch"),
	("Clinic Access Log", ["patient", "accessed_on"], "clinic_access_patient"),
	("Clinic Message Log", ["reference_name", "template_key"], "clinic_msg_ref"),
)
STATE_STYLES = {
	"Scheduled": "Primary",
	"Confirmed": "Info",
	"Checked In": "Warning",
	"In Consultation": "Primary",
	"Completed": "Success",
	"Cancelled": "Inverse",
	"No Show": "Danger",
}


def after_install() -> None:
	frappe.flags.in_install = True
	try:
		run_setup()
	finally:
		frappe.flags.in_install = False


def after_migrate() -> None:
	run_setup()


def run_setup() -> None:
	create_roles()
	custom_fields.apply()
	add_indexes()
	ensure_workflow()
	set_default_settings()
	ensure_item_groups()
	from clinic_hub.services.ui_config import ensure_default_preset

	ensure_default_preset()
	frappe.clear_cache()


def create_roles() -> None:
	for role in ALL_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc(
				{"doctype": "Role", "role_name": role, "desk_access": 0 if role == ROLE_PORTAL else 1}
			).insert(ignore_permissions=True)


def add_indexes() -> None:
	for doctype, fields, name in INDEXES:
		frappe.db.add_index(doctype, fields, index_name=name)


def ensure_workflow() -> None:
	"""Workflow states, actions and the workflow itself. The same definition ships as fixtures;
	creating it here guarantees ordering on fresh installs."""
	for state, style in STATE_STYLES.items():
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc(
				{"doctype": "Workflow State", "workflow_state_name": state, "style": style}
			).insert(ignore_permissions=True)
	for action in status_rules.TRANSITIONS:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)
	if frappe.db.exists("Workflow", WORKFLOW_NAME):
		return
	frappe.get_doc(workflow_definition()).insert(ignore_permissions=True)


def workflow_definition() -> dict:
	edit_roles = {
		"Scheduled": ("Receptionist", "Clinic Admin"),
		"Confirmed": ("Receptionist", "Clinic Admin"),
		"Checked In": ("Receptionist", "Nurse", "Doctor", "Clinic Admin"),
		"In Consultation": ("Doctor", "Clinic Admin"),
		"Completed": ("Clinic Admin",),
		"Cancelled": ("Clinic Admin",),
		"No Show": ("Clinic Admin",),
	}
	states = [
		{"doctype": "Workflow Document State", "state": state, "doc_status": "0", "allow_edit": role}
		for state, roles in edit_roles.items()
		for role in roles
	]
	transitions = [
		{"doctype": "Workflow Transition", **t, "allow_self_approval": 1}
		for t in status_rules.workflow_transitions()
	]
	return {
		"doctype": "Workflow",
		"name": WORKFLOW_NAME,
		"workflow_name": WORKFLOW_NAME,
		"document_type": "Clinic Appointment",
		"workflow_state_field": "status",
		"is_active": 1,
		"override_status": 1,
		"send_email_alert": 0,
		"states": states,
		"transitions": transitions,
	}


def set_default_settings() -> None:
	s = frappe.get_single("Clinic Settings")
	changed = False
	company = (
		s.default_company
		or frappe.defaults.get_global_default("company")
		or frappe.db.get_value("Company", {}, "name")
	)
	if company and not s.default_company:
		s.default_company, changed = company, True
	if company:
		c = (
			frappe.db.get_value(
				"Company",
				company,
				["default_income_account", "default_receivable_account", "cost_center"],
				as_dict=True,
			)
			or {}
		)
		for field, value in (
			("default_income_account", c.get("default_income_account")),
			("default_receivable_account", c.get("default_receivable_account")),
			("default_cost_center", c.get("cost_center")),
		):
			if value and not s.get(field):
				s.set(field, value)
				changed = True
		if not s.default_warehouse:
			wh = frappe.db.get_value(
				"Warehouse",
				{"company": company, "is_group": 0, "warehouse_name": ("like", "Stores%")},
				"name",
			)
			if wh:
				s.default_warehouse, changed = wh, True
	if not s.default_price_list:
		pl = frappe.db.get_single_value("Selling Settings", "selling_price_list") or (
			"Standard Selling" if frappe.db.exists("Price List", "Standard Selling") else None
		)
		if pl:
			s.default_price_list, changed = pl, True
	if changed:
		s.flags.ignore_mandatory = True
		s.save(ignore_permissions=True)


def ensure_item_groups() -> None:
	if frappe.db.exists("Item Group", "All Item Groups") and not frappe.db.exists(
		"Item Group", "Clinic Services"
	):
		frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": "Clinic Services",
				"parent_item_group": "All Item Groups",
				"is_group": 0,
			}
		).insert(ignore_permissions=True)
	if frappe.db.exists("Item Group", "Clinic Services") and not frappe.db.get_single_value(
		"Clinic Settings", "service_item_group"
	):
		frappe.db.set_single_value("Clinic Settings", "service_item_group", "Clinic Services")


def before_uninstall() -> None:
	custom_fields.remove()
	if frappe.db.exists("Workflow", WORKFLOW_NAME):
		frappe.delete_doc("Workflow", WORKFLOW_NAME, ignore_permissions=True, force=True)
