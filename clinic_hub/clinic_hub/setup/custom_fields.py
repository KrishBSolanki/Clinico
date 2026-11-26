"""Custom Fields on ERPNext doctypes. Applied idempotently on install and every migrate."""

from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def _link(fieldname, label, options, insert_after, **kw):
	return {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": "Link",
		"options": options,
		"insert_after": insert_after,
		"read_only": kw.pop("read_only", 1),
		"no_copy": kw.pop("no_copy", 1),
		**kw,
	}


def get_custom_fields() -> dict[str, list[dict]]:
	fields = {
		"Customer": [
			_link("clinic_patient", "Clinic Patient", "Clinic Patient", "customer_group", search_index=1)
		],
		"Supplier": [
			_link(
				"clinic_practitioner",
				"Clinic Practitioner",
				"Clinic Practitioner",
				"supplier_group",
				search_index=1,
			)
		],
		"Sales Invoice": [
			{
				"fieldname": "clinic_section",
				"label": "Clinic",
				"fieldtype": "Section Break",
				"insert_after": "due_date",
				"collapsible": 1,
			},
			# no_copy=0 so an amended invoice keeps its appointment and takes over the link (rule 6)
			_link(
				"clinic_appointment",
				"Clinic Appointment",
				"Clinic Appointment",
				"clinic_section",
				no_copy=0,
				search_index=1,
			),
			_link(
				"clinic_patient",
				"Clinic Patient",
				"Clinic Patient",
				"clinic_appointment",
				no_copy=0,
				search_index=1,
			),
			_link("clinic_lab_order", "Clinic Lab Order", "Clinic Lab Order", "clinic_patient", no_copy=0),
			_link(
				"clinic_package_usage",
				"Clinic Package Usage",
				"Clinic Package Usage",
				"clinic_lab_order",
				no_copy=0,
			),
		],
		"Delivery Note": [_link("clinic_dispense", "Clinic Dispense", "Clinic Dispense", "customer_name")],
		"Stock Entry": [_link("clinic_dispense", "Clinic Dispense", "Clinic Dispense", "stock_entry_type")],
		"Purchase Invoice": [
			_link("clinic_payout_entry", "Clinic Payout Entry", "Clinic Payout Entry", "supplier_name")
		],
		"Journal Entry": [
			_link("clinic_payout_entry", "Clinic Payout Entry", "Clinic Payout Entry", "voucher_type")
		],
		"Branch": [
			_link("clinic_company", "Company", "Company", "branch", read_only=0, no_copy=0),
			_link(
				"clinic_cost_center", "Cost Center", "Cost Center", "clinic_company", read_only=0, no_copy=0
			),
		],
	}
	if frappe.db.exists("DocType", "Additional Salary"):
		fields["Additional Salary"] = [
			_link("clinic_payout_entry", "Clinic Payout Entry", "Clinic Payout Entry", "salary_component")
		]
	return fields


def apply() -> None:
	create_custom_fields(get_custom_fields(), ignore_validate=True, update=True)


def remove() -> None:
	for doctype, fields in get_custom_fields().items():
		for f in fields:
			name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": f["fieldname"]}, "name")
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
