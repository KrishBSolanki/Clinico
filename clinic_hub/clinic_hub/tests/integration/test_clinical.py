"""Encounters, lab, pharmacy (rule 7), packages and payouts."""

import frappe
from frappe.utils import add_days, nowdate

from clinic_hub.exceptions import ExpiredBatchError, InvalidTransitionError, PackageUnavailableError
from clinic_hub.services import appointments as svc
from clinic_hub.services import encounters, lab, packages, payouts
from clinic_hub.tests.integration.utils import (
	COMPANY,
	ClinicTestCase,
	book,
	make_patient,
	make_practitioner,
	make_service,
)


class TestEncounter(ClinicTestCase):
	def test_requires_check_in_and_prefills_vitals(self):
		prac = make_practitioner()
		patient = make_patient("Enc")
		appt = book(patient.name, prac.name)
		with self.assertRaises(InvalidTransitionError):
			encounters.create_from_appointment(appt.name)
		svc.transition(appt.name, "Check In", ignore_permissions=True)
		name = encounters.create_from_appointment(appt.name)
		enc = frappe.get_doc("Clinic Encounter", name)
		enc.append("vitals", {"height_cm": 170, "weight_kg": 65, "pulse": 72})
		enc.save()
		self.assertEqual(enc.vitals[-1].bmi, 22.5)
		self.assertEqual(frappe.db.get_value("Clinic Appointment", appt.name, "status"), "In Consultation")
		# same appointment -> same encounter (one click, idempotent)
		self.assertEqual(encounters.create_from_appointment(appt.name), name)
		encounters.complete(name)
		self.assertEqual(frappe.db.get_value("Clinic Appointment", appt.name, "status"), "Completed")
		# next visit carries the last vitals forward
		appt2 = book(patient.name, prac.name, date=add_days(appt.appointment_date, 1))
		svc.transition(appt2.name, "Check In", ignore_permissions=True)
		enc2 = frappe.get_doc("Clinic Encounter", encounters.create_from_appointment(appt2.name))
		self.assertEqual(enc2.vitals[0].pulse, 72)


class TestLab(ClinicTestCase):
	def test_result_flags_and_verification(self):
		if not frappe.db.exists("Clinic Lab Test Template", "_Test CBC"):
			frappe.get_doc(
				{
					"doctype": "Clinic Lab Test Template",
					"test_name": "_Test CBC",
					"service": make_service("_Test CBC Service", 300, "Lab").name,
					"parameters": [{"parameter": "Hb", "uom": "g/dL", "normal_min": 12, "normal_max": 16}],
				}
			).insert()
		order = frappe.get_doc(
			{
				"doctype": "Clinic Lab Order",
				"patient": make_patient("Lab").name,
				"tests": [{"test_template": "_Test CBC"}],
			}
		).insert()
		lab.collect_sample(order.name)
		result = frappe.get_doc("Clinic Lab Result", lab.create_result(order.name, "_Test CBC"))
		result.result_items[0].value = "10.5"
		result.save()
		self.assertEqual(result.result_items[0].flag, "Low")
		self.assertEqual(result.visible_to_patient, 0)
		lab.verify(result.name)
		self.assertEqual(frappe.db.get_value("Clinic Lab Result", result.name, "visible_to_patient"), 1)
		self.assertEqual(frappe.db.get_value("Clinic Lab Order", order.name, "status"), "Completed")
		inv = lab.bill_order(order.name)
		self.assertEqual(lab.bill_order(order.name), inv)


class TestPharmacy(ClinicTestCase):
	def test_expired_batch_blocked(self):
		item = "_Test Clinic Drug"
		if not frappe.db.exists("Item", item):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": item,
					"item_group": "All Item Groups",
					"stock_uom": "Nos",
					"is_stock_item": 1,
					"has_batch_no": 1,
					"has_expiry_date": 1,
				}
			).insert()
		batch = frappe.get_doc(
			{
				"doctype": "Batch",
				"batch_id": f"_EXP-{frappe.generate_hash(length=5)}",
				"item": item,
				"expiry_date": add_days(nowdate(), -1),
			}
		).insert()
		warehouse = frappe.db.get_value("Warehouse", {"company": COMPANY, "is_group": 0}, "name")
		with self.assertRaises(ExpiredBatchError):
			frappe.get_doc(
				{
					"doctype": "Clinic Dispense",
					"patient": make_patient("Rx").name,
					"warehouse": warehouse,
					"company": COMPANY,
					"items": [{"item_code": item, "batch_no": batch.name, "qty": 1}],
				}
			).insert()


class TestPackages(ClinicTestCase):
	def test_consumes_and_blocks_when_exhausted(self):
		svc_name = make_service("_Test Physio", 400, "Procedure").name
		if not frappe.db.exists("Clinic Package", "_Test Physio x2"):
			frappe.get_doc(
				{
					"doctype": "Clinic Package",
					"package_name": "_Test Physio x2",
					"price": 700,
					"items": [{"service": svc_name, "qty": 2}],
				}
			).insert()
		usage = frappe.get_doc(
			{
				"doctype": "Clinic Package Usage",
				"patient": make_patient("Pkg").name,
				"package": "_Test Physio x2",
			}
		).insert()
		packages.consume(usage.name, svc_name, "APPT-1")
		packages.consume(usage.name, svc_name, "APPT-1")  # idempotent per appointment
		packages.consume(usage.name, svc_name, "APPT-2")
		usage.reload()
		self.assertEqual(usage.status, "Exhausted")
		with self.assertRaises(PackageUnavailableError):
			packages.consume(usage.name, svc_name, "APPT-3")


class TestPayouts(ClinicTestCase):
	def test_percentage_payout(self):
		prac = make_practitioner(fee=1000, payout_rules=[{"payout_type": "Percentage", "value": 40}])
		appt = book(
			make_patient("Pay").name, prac.name, service=make_service("_Test Payout Consult", 1000).name
		)
		for action in ("Check In", "Start Consultation", "Complete"):
			svc.transition(appt.name, action, ignore_permissions=True)
		created = payouts.calculate_payouts(to_date=add_days(nowdate(), 30))
		entry = frappe.get_doc(
			"Clinic Payout Entry", frappe.db.get_value("Clinic Appointment", appt.name, "payout_entry")
		)
		self.assertIn(entry.name, created)
		self.assertEqual(entry.total_amount, 400)
		self.assertEqual(payouts.calculate_payouts(to_date=add_days(nowdate(), 30)), [])  # never paid twice
