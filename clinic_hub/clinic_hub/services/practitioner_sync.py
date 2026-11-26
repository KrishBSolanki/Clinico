"""Sync rule 2: Clinic Practitioner <-> Employee (staff) or Supplier (visiting doctors)."""

from __future__ import annotations

import frappe
from frappe import _

from clinic_hub.utils.common import settings


def link_employee(doc) -> None:
	"""validate: link the Employee by user id, and never link one Employee to two practitioners."""
	if doc.practitioner_type != "Employee":
		doc.employee = None
		return
	if not doc.employee and doc.user:
		doc.employee = frappe.db.get_value("Employee", {"user_id": doc.user, "status": "Active"}, "name")
	if doc.employee:
		other = frappe.db.get_value(
			"Clinic Practitioner", {"employee": doc.employee, "name": ("!=", doc.name)}, "name"
		)
		if other:
			frappe.throw(_("Employee {0} is already linked to practitioner {1}").format(doc.employee, other))


def ensure_supplier(doc) -> None:
	"""after_insert / on_update: create or link exactly one Supplier for visiting practitioners."""
	if doc.practitioner_type != "Visiting":
		return
	if doc.supplier and frappe.db.exists("Supplier", doc.supplier):
		if frappe.db.get_value("Supplier", doc.supplier, "supplier_name") != doc.practitioner_name:
			frappe.db.set_value("Supplier", doc.supplier, "supplier_name", doc.practitioner_name)
		return
	supplier = frappe.db.get_value("Supplier", {"clinic_practitioner": doc.name}, "name")
	if not supplier:
		group = settings().supplier_group or frappe.db.get_single_value("Buying Settings", "supplier_group")
		if not group and frappe.db.exists("Supplier Group", "All Supplier Groups"):
			group = "All Supplier Groups"
		sup = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": doc.practitioner_name,
				"supplier_type": "Individual",
				"supplier_group": group,
				"clinic_practitioner": doc.name,
			}
		)
		sup.flags.ignore_mandatory = True
		sup.insert(ignore_permissions=True)
		supplier = sup.name
	doc.db_set("supplier", supplier, update_modified=False)


def sync_user_permission(doc) -> None:
	"""Doctors see only their own appointments: User Permission on Clinic Practitioner for Clinic Appointment."""
	before = doc.get_doc_before_save()
	old_user = before.user if before else None
	if old_user and old_user != doc.user:
		frappe.db.delete(
			"User Permission", {"user": old_user, "allow": "Clinic Practitioner", "for_value": doc.name}
		)
	if not doc.user:
		return
	filters = {
		"user": doc.user,
		"allow": "Clinic Practitioner",
		"for_value": doc.name,
		"applicable_for": "Clinic Appointment",
	}
	if not frappe.db.exists("User Permission", filters):
		frappe.get_doc(
			{"doctype": "User Permission", **filters, "apply_to_all_doctypes": 0, "is_default": 1}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Has Role", {"parent": doc.user, "role": "Doctor"}):
		user = frappe.get_doc("User", doc.user)
		if user.user_type == "System User":
			user.add_roles("Doctor")
