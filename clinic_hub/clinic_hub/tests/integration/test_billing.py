"""Rules 5 and 6: idempotent invoicing, pricing, payments, credit notes and link hygiene."""

import frappe
from frappe.utils import add_days, nowdate

from clinic_hub.services import appointments as svc
from clinic_hub.services import billing
from clinic_hub.tests.integration.utils import (
	ClinicTestCase,
	book,
	make_patient,
	make_practitioner,
	make_service,
)


def complete(name):
	for action in ("Check In", "Start Consultation", "Complete"):
		svc.transition(name, action, ignore_permissions=True)
	return frappe.get_doc("Clinic Appointment", name)


class TestBilling(ClinicTestCase):
	def setUp(self):
		super().setUp()
		self.service = make_service("_Test Billing Consult", price=500)
		self.prac = make_practitioner(fee=800, follow_up_fee=200)
		self.patient = make_patient("Bill")

	def test_invoice_on_completion_uses_practitioner_fee(self):
		appt = complete(book(self.patient.name, self.prac.name, service=self.service.name).name)
		self.assertTrue(appt.sales_invoice)
		si = frappe.get_doc("Sales Invoice", appt.sales_invoice)
		self.assertEqual(si.docstatus, 1)
		self.assertEqual(si.customer, frappe.db.get_value("Clinic Patient", self.patient.name, "customer"))
		self.assertEqual(si.clinic_appointment, appt.name)
		self.assertEqual(si.items[0].rate, 800)

	def test_repeated_invoice_calls_and_jobs_create_one_invoice(self):
		appt = complete(book(self.patient.name, self.prac.name, service=self.service.name).name)
		first = appt.sales_invoice
		self.assertEqual(billing.create_invoice_for_appointment(appt.name), first)
		billing.invoice_job(appt.name)
		billing.invoice_job(appt.name)
		billing.retry_pending_invoices()
		self.assertEqual(
			frappe.db.count(
				"Sales Invoice", {"clinic_appointment": appt.name, "docstatus": 1, "is_return": 0}
			),
			1,
		)

	def test_relinks_orphan_invoice_instead_of_duplicating(self):
		appt = complete(book(self.patient.name, self.prac.name, service=self.service.name).name)
		si = appt.sales_invoice
		frappe.db.set_value(
			"Clinic Appointment", appt.name, "sales_invoice", None
		)  # simulate crash after insert
		self.assertEqual(billing.create_invoice_for_appointment(appt.name), si)

	def test_follow_up_fee(self):
		from clinic_hub.tests.integration.utils import next_weekday

		first_day = next_weekday(0)
		first = complete(
			book(self.patient.name, self.prac.name, service=self.service.name, date=first_day).name
		)
		self.assertTrue(first.sales_invoice)
		second = book(
			self.patient.name, self.prac.name, service=self.service.name, date=add_days(first_day, 2)
		)
		self.assertTrue(second.is_follow_up)
		self.assertEqual(second.follow_up_of, first.name)
		self.assertEqual(second.fee_amount, 200)
		late = book(
			self.patient.name,
			self.prac.name,
			service=self.service.name,
			date=add_days(first_day, 10),
			time="09:30:00",
		)
		self.assertFalse(late.is_follow_up)
		self.assertEqual(late.fee_amount, 800)

	def test_payment_updates_outstanding(self):
		appt = complete(book(self.patient.name, self.prac.name, service=self.service.name).name)
		billing.collect_payment(appt.sales_invoice, 800, "Cash")
		self.assertEqual(frappe.db.get_value("Clinic Appointment", appt.name, "outstanding_amount"), 0)
		self.assertEqual(frappe.db.get_value("Clinic Appointment", appt.name, "invoice_status"), "Paid")

	def test_cancelled_invoice_clears_link(self):
		appt = complete(book(self.patient.name, self.prac.name, service=self.service.name).name)
		si = frappe.get_doc("Sales Invoice", appt.sales_invoice)
		si.cancel()
		appt.reload()
		self.assertIsNone(appt.sales_invoice)
		self.assertIn("cancelled", appt.link_flags)

	def test_cancel_paid_prepaid_appointment_creates_credit_note(self):
		frappe.db.set_single_value("Clinic Settings", "invoice_trigger", "On Checked In")
		try:
			appt = book(self.patient.name, self.prac.name, service=self.service.name)
			svc.transition(appt.name, "Check In", ignore_permissions=True)
			appt.reload()
			self.assertTrue(appt.sales_invoice)
			billing.collect_payment(appt.sales_invoice, 800, "Cash")
			svc.transition(appt.name, "Cancel", reason="changed plans", ignore_permissions=True)
			appt.reload()
			self.assertTrue(appt.credit_note)
			self.assertEqual(frappe.db.get_value("Sales Invoice", appt.credit_note, "is_return"), 1)
		finally:
			frappe.db.set_single_value("Clinic Settings", "invoice_trigger", "On Completed")
