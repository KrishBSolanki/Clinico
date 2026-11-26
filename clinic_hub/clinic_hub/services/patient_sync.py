"""Sync rule 1: Clinic Patient <-> ERPNext Customer, Contact and Address."""

from __future__ import annotations

import frappe
from frappe import _

from clinic_hub.exceptions import LinkedRecordsError
from clinic_hub.utils.common import settings

SYNCED_FIELDS = (
	"first_name",
	"last_name",
	"mobile",
	"email",
	"address_line1",
	"address_line2",
	"city",
	"state",
	"pincode",
	"country",
	"status",
)


def _default(settings_doctype: str, field: str, root_doctype: str, root: str) -> str | None:
	value = frappe.db.get_single_value(settings_doctype, field)
	return value or (root if frappe.db.exists(root_doctype, root) else None)


def ensure_customer(patient) -> str:
	"""Create or link exactly one Customer. Safe to call repeatedly."""
	if patient.customer and frappe.db.exists("Customer", patient.customer):
		return patient.customer

	existing = frappe.db.get_value("Customer", {"clinic_patient": patient.name}, "name")
	if existing:
		customer = existing
	else:
		s = settings()
		doc = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": patient.full_name,
				"customer_type": "Individual",
				"customer_group": s.customer_group
				or _default("Selling Settings", "customer_group", "Customer Group", "All Customer Groups"),
				"territory": s.territory
				or _default("Selling Settings", "territory", "Territory", "All Territories"),
				"clinic_patient": patient.name,
			}
		)
		doc.flags.ignore_mandatory = True
		doc.insert(ignore_permissions=True)
		customer = doc.name

	patient.db_set("customer", customer, update_modified=False)
	sync_contact(patient)
	sync_address(patient)
	return customer


def sync_to_erpnext(patient) -> None:
	"""on_update: push name, mobile, email, address and status changes."""
	if not patient.customer or not frappe.db.exists("Customer", patient.customer):
		ensure_customer(patient)
		return
	before = patient.get_doc_before_save()
	changed = before is None or any(before.get(f) != patient.get(f) for f in SYNCED_FIELDS)
	if not changed:
		return
	frappe.db.set_value(
		"Customer",
		patient.customer,
		{"customer_name": patient.full_name, "disabled": 1 if patient.status == "Disabled" else 0},
	)
	sync_contact(patient)
	sync_address(patient)


def sync_contact(patient) -> None:
	if not (patient.mobile or patient.email):
		return
	if patient.contact and frappe.db.exists("Contact", patient.contact):
		contact = frappe.get_doc("Contact", patient.contact)
	else:
		contact = frappe.new_doc("Contact")
		contact.append("links", {"link_doctype": "Customer", "link_name": patient.customer})
	contact.first_name = patient.first_name
	contact.last_name = patient.last_name
	contact.set("phone_nos", [])
	contact.set("email_ids", [])
	if patient.mobile:
		contact.append("phone_nos", {"phone": patient.mobile, "is_primary_mobile_no": 1})
	if patient.email:
		contact.append("email_ids", {"email_id": patient.email, "is_primary": 1})
	contact.flags.ignore_mandatory = True
	contact.save(ignore_permissions=True)
	if patient.contact != contact.name:
		patient.db_set("contact", contact.name, update_modified=False)
		frappe.db.set_value(
			"Customer", patient.customer, "customer_primary_contact", contact.name, update_modified=False
		)


def sync_address(patient) -> None:
	if not (patient.address_line1 and patient.city):
		return
	country = patient.country or frappe.db.get_single_value("System Settings", "country") or "India"
	if patient.address and frappe.db.exists("Address", patient.address):
		address = frappe.get_doc("Address", patient.address)
	else:
		address = frappe.new_doc("Address")
		address.address_type = "Billing"
		address.append("links", {"link_doctype": "Customer", "link_name": patient.customer})
	address.address_title = patient.full_name
	address.address_line1 = patient.address_line1
	address.address_line2 = patient.address_line2
	address.city = patient.city
	address.state = patient.state
	address.pincode = patient.pincode
	address.country = country
	address.flags.ignore_mandatory = True
	address.save(ignore_permissions=True)
	if patient.address != address.name:
		patient.db_set("address", address.name, update_modified=False)
		frappe.db.set_value(
			"Customer", patient.customer, "customer_primary_address", address.name, update_modified=False
		)


def linked_record_counts(patient_name: str, customer: str | None) -> dict[str, int]:
	counts = {
		"Clinic Appointment": frappe.db.count("Clinic Appointment", {"patient": patient_name}),
		"Clinic Encounter": frappe.db.count("Clinic Encounter", {"patient": patient_name}),
		"Sales Invoice": frappe.db.count("Sales Invoice", {"clinic_patient": patient_name}),
	}
	if customer:
		counts["Sales Invoice"] += frappe.db.count(
			"Sales Invoice", {"customer": customer, "clinic_patient": ("is", "not set")}
		)
	return counts


def block_delete_if_linked(patient) -> None:
	counts = linked_record_counts(patient.name, patient.customer)
	used = {k: v for k, v in counts.items() if v}
	if used:
		frappe.throw(
			_("Cannot delete patient {0}: linked {1}. Set the status to Disabled instead.").format(
				patient.name, ", ".join(f"{_(k)} ({v})" for k, v in used.items())
			),
			LinkedRecordsError,
		)


def after_patient_delete(patient) -> None:
	"""Keep the Customer for accounting history but disable and unlink it."""
	if patient.customer and frappe.db.exists("Customer", patient.customer):
		frappe.db.set_value("Customer", patient.customer, {"clinic_patient": None, "disabled": 1})


def on_customer_trash(doc, method=None) -> None:
	patient = frappe.db.get_value("Clinic Patient", {"customer": doc.name}, "name")
	if patient and not frappe.flags.in_clinic_patient_delete:
		frappe.throw(
			_("Customer {0} is linked to Clinic Patient {1}. Disable the patient instead.").format(
				doc.name, patient
			),
			LinkedRecordsError,
		)
