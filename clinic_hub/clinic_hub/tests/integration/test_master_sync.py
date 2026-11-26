"""Sync rules 1-3: Patient <-> Customer/Contact/Address, Practitioner <-> Supplier/Employee, Service <-> Item/Item Price."""

import frappe

from clinic_hub.exceptions import DuplicatePatientError, LinkedRecordsError, PractitionerInactiveError
from clinic_hub.tests.integration.utils import (
	PRICE_LIST,
	ClinicTestCase,
	book,
	make_patient,
	make_practitioner,
	make_service,
)


class TestPatientCustomerSync(ClinicTestCase):
	def test_creates_exactly_one_customer(self):
		p = make_patient("Sync", address_line1="1 MG Road", city="Bengaluru", email="sync@example.com")
		p.reload()
		self.assertTrue(p.customer)
		self.assertEqual(frappe.db.count("Customer", {"clinic_patient": p.name}), 1)
		self.assertEqual(frappe.db.get_value("Customer", p.customer, "customer_name"), "Sync Patient")
		self.assertTrue(p.contact and p.address)
		# re-running the sync never creates a second customer
		from clinic_hub.services.patient_sync import ensure_customer

		ensure_customer(p)
		self.assertEqual(frappe.db.count("Customer", {"clinic_patient": p.name}), 1)

	def test_updates_propagate(self):
		p = make_patient("Before", email="before@example.com")
		p.reload()
		p.first_name = "After"
		p.mobile = "9811122233"
		p.email = "after@example.com"
		p.save()
		self.assertEqual(frappe.db.get_value("Customer", p.customer, "customer_name"), "After Patient")
		contact = frappe.get_doc("Contact", p.contact)
		self.assertEqual(contact.first_name, "After")
		self.assertIn("9811122233", [x.phone for x in contact.phone_nos])
		self.assertIn("after@example.com", [x.email_id for x in contact.email_ids])
		p.status = "Disabled"
		p.save()
		self.assertEqual(frappe.db.get_value("Customer", p.customer, "disabled"), 1)

	def test_duplicate_mobile_and_dob_blocked(self):
		make_patient("Dup", mobile="9000000001", dob="1985-05-05")
		with self.assertRaises(DuplicatePatientError):
			make_patient("Dup2", mobile="+91 90000 00001", dob="1985-05-05")
		# same mobile, different DOB is allowed (family members)
		make_patient("Sibling", mobile="9000000001", dob="2010-05-05")

	def test_delete_blocked_when_linked(self):
		p = make_patient("Linked")
		prac = make_practitioner()
		book(p.name, prac.name)
		with self.assertRaises(LinkedRecordsError):
			frappe.delete_doc("Clinic Patient", p.name)
		p.reload()
		with self.assertRaises(LinkedRecordsError):
			frappe.delete_doc("Customer", p.customer)

	def test_delete_unlinked_patient_disables_customer(self):
		p = make_patient("Lonely")
		p.reload()
		customer = p.customer
		frappe.delete_doc("Clinic Patient", p.name)
		self.assertEqual(frappe.db.get_value("Customer", customer, "disabled"), 1)

	def test_id_number_masked(self):
		p = make_patient("Masked", id_type="Aadhaar", id_number="1234 5678 9012")
		self.assertEqual(p.id_number_masked, "XXXXXXXX9012")


class TestPractitionerSync(ClinicTestCase):
	def test_visiting_creates_one_supplier(self):
		prac = make_practitioner(kind="Visiting")
		prac.reload()
		self.assertTrue(prac.supplier)
		self.assertEqual(frappe.db.count("Supplier", {"clinic_practitioner": prac.name}), 1)
		prac.practitioner_name = prac.practitioner_name + " Jr"
		prac.save()
		self.assertEqual(frappe.db.count("Supplier", {"clinic_practitioner": prac.name}), 1)
		self.assertEqual(
			frappe.db.get_value("Supplier", prac.supplier, "supplier_name"), prac.practitioner_name
		)

	def test_inactive_blocks_new_bookings_keeps_history(self):
		p = make_patient("Hist")
		prac = make_practitioner()
		appt = book(p.name, prac.name)
		prac.active = 0
		prac.save()
		with self.assertRaises(PractitionerInactiveError):
			book(p.name, prac.name, time="09:30:00")
		self.assertTrue(frappe.db.exists("Clinic Appointment", appt.name))

	def test_user_permission_for_doctor(self):
		from clinic_hub.tests.integration.utils import make_user

		user = make_user("doc.sync@example.com", ["Doctor"])
		prac = make_practitioner(user=user)
		self.assertTrue(
			frappe.db.exists(
				"User Permission",
				{
					"user": user,
					"allow": "Clinic Practitioner",
					"for_value": prac.name,
					"applicable_for": "Clinic Appointment",
				},
			)
		)


class TestServiceItemSync(ClinicTestCase):
	def test_item_and_price(self):
		svc = make_service("_Test Sync Service", price=750)
		svc.reload()
		item = frappe.get_doc("Item", svc.item)
		self.assertEqual(item.is_stock_item, 0)
		self.assertEqual(item.item_group, "Clinic Services")
		self.assertEqual(
			frappe.db.get_value(
				"Item Price", {"item_code": svc.item, "price_list": PRICE_LIST}, "price_list_rate"
			),
			750,
		)
		svc.default_price = 900
		svc.save()
		self.assertEqual(frappe.db.count("Item Price", {"item_code": svc.item, "price_list": PRICE_LIST}), 1)
		self.assertEqual(
			frappe.db.get_value(
				"Item Price", {"item_code": svc.item, "price_list": PRICE_LIST}, "price_list_rate"
			),
			900,
		)
		self.assertEqual(
			frappe.db.get_value("Item", svc.item, "valuation_rate") or 0, 0
		)  # item rate untouched

	def test_inactive_service_disables_item(self):
		svc = make_service("_Test Inactive Service", price=100)
		svc.reload()
		svc.is_active = 0
		svc.save()
		self.assertEqual(frappe.db.get_value("Item", svc.item, "disabled"), 1)
