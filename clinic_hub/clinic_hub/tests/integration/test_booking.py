"""Rule 4 (slot locking, including two concurrent connections), rule 8 (calendar), rule 10 (optimistic concurrency),
the workflow, tokens and the no-show job."""

import threading

import frappe
from frappe.utils import add_days, nowdate

from clinic_hub.exceptions import (
	InvalidTransitionError,
	OutsideScheduleError,
	SlotConflictError,
	StaleDocumentError,
)
from clinic_hub.services import appointments as svc
from clinic_hub.tests.integration.utils import (
	ClinicTestCase,
	book,
	make_patient,
	make_practitioner,
	next_weekday,
)


class TestSlotLocking(ClinicTestCase):
	def test_double_booking_blocked(self):
		prac = make_practitioner()
		a, b = make_patient("A"), make_patient("B")
		book(a.name, prac.name, time="09:00:00")
		with self.assertRaises(SlotConflictError):
			book(b.name, prac.name, time="09:00:00")

	def test_overbook_capacity(self):
		prac = make_practitioner(max_overbook=1)
		ps = [make_patient(f"O{i}") for i in range(3)]
		first = book(ps[0].name, prac.name, time="10:00:00")
		second = book(ps[1].name, prac.name, time="10:00:00")
		self.assertEqual((first.overbook_index, second.overbook_index), (0, 1))
		with self.assertRaises(SlotConflictError):
			book(ps[2].name, prac.name, time="10:00:00")

	def test_cancel_frees_slot(self):
		prac = make_practitioner()
		a, b = make_patient("C1"), make_patient("C2")
		appt = book(a.name, prac.name, time="09:15:00")
		svc.transition(appt.name, "Cancel", reason="test", ignore_permissions=True)
		self.assertIsNone(frappe.db.get_value("Clinic Appointment", appt.name, "slot_key"))
		book(b.name, prac.name, time="09:15:00")

	def test_outside_schedule(self):
		prac = make_practitioner()
		with self.assertRaises(OutsideScheduleError):
			book(make_patient("Late").name, prac.name, time="18:00:00")

	def test_unique_index_backstop(self):
		prac = make_practitioner()
		appt = book(make_patient("U1").name, prac.name, time="11:00:00")
		other = book(make_patient("U2").name, prac.name, time="11:15:00")
		with self.assertRaises((frappe.UniqueValidationError, frappe.DuplicateEntryError)):
			frappe.db.set_value("Clinic Appointment", other.name, "slot_key", appt.slot_key)

	def test_reschedule_appends_history_and_checks_conflict(self):
		prac = make_practitioner()
		a = book(make_patient("R1").name, prac.name, time="09:00:00")
		book(make_patient("R2").name, prac.name, time="09:30:00")
		with self.assertRaises(SlotConflictError):
			svc.reschedule(a.name, a.appointment_date, "09:30")
		moved = svc.reschedule(a.name, a.appointment_date, "09:45", reason="patient request")
		self.assertEqual(len(moved.reschedule_history), 1)
		self.assertEqual(str(moved.start_time)[:5], "09:45")

	def test_stale_update_rejected(self):
		appt = book(make_patient("S1").name, make_practitioner().name)
		old_modified = str(appt.modified)
		svc.transition(appt.name, "Confirm", client_modified=old_modified, ignore_permissions=True)
		with self.assertRaises(StaleDocumentError):
			svc.transition(appt.name, "Check In", client_modified=old_modified, ignore_permissions=True)


def _book_in_new_connection(site, sites_path, data, barrier, results):
	frappe.init(site=site, sites_path=sites_path)
	frappe.connect()
	try:
		frappe.set_user("Administrator")
		frappe.flags.clinic_mute = True
		barrier.wait(timeout=30)
		doc = svc.book(data, ignore_permissions=True)
		frappe.db.commit()
		results.append(("ok", doc.name))
	except Exception as exc:
		frappe.db.rollback()
		results.append(("error", type(exc).__name__))
	finally:
		frappe.destroy()


class TestConcurrentBooking(ClinicTestCase):
	"""Two database connections race for the same slot. Exactly one may win."""

	def setUp(self):
		super().setUp()
		self.prac = make_practitioner()
		self.patients = [make_patient("Race1"), make_patient("Race2")]
		frappe.db.commit()

	def tearDown(self):
		frappe.db.rollback()
		for name in frappe.get_all(
			"Clinic Appointment", filters={"practitioner": self.prac.name}, pluck="name"
		):
			frappe.delete_doc("Clinic Appointment", name, force=True, ignore_permissions=True)
		frappe.db.commit()
		super().tearDown()

	def test_two_connections_same_slot(self):
		date = str(next_weekday(2))
		site, sites_path = frappe.local.site, frappe.local.sites_path
		barrier = threading.Barrier(2)
		results: list = []
		threads = [
			threading.Thread(
				target=_book_in_new_connection,
				args=(
					site,
					sites_path,
					{
						"patient": p.name,
						"practitioner": self.prac.name,
						"appointment_date": date,
						"start_time": "09:00:00",
					},
					barrier,
					results,
				),
			)
			for p in self.patients
		]
		for t in threads:
			t.start()
		for t in threads:
			t.join(timeout=60)
		outcomes = sorted(r[0] for r in results)
		self.assertEqual(outcomes, ["error", "ok"], results)
		self.assertIn(
			next(r[1] for r in results if r[0] == "error"),
			("SlotConflictError", "UniqueValidationError", "DuplicateEntryError"),
		)
		self.assertEqual(
			frappe.db.count(
				"Clinic Appointment",
				{
					"practitioner": self.prac.name,
					"appointment_date": date,
					"status": ("not in", ["Cancelled", "No Show"]),
				},
			),
			1,
		)


class TestWorkflowAndQueue(ClinicTestCase):
	def test_full_flow_and_invalid_transition(self):
		appt = book(make_patient("Flow").name, make_practitioner().name)
		for action, status in (
			("Confirm", "Confirmed"),
			("Check In", "Checked In"),
			("Start Consultation", "In Consultation"),
			("Complete", "Completed"),
		):
			appt = svc.transition(appt.name, action, ignore_permissions=True)
			self.assertEqual(appt.status, status)
		with self.assertRaises(InvalidTransitionError):
			svc.transition(appt.name, "Cancel", ignore_permissions=True)

	def test_desk_style_invalid_status_change(self):
		appt = book(make_patient("Desk").name, make_practitioner().name)
		appt.status = "Completed"
		with self.assertRaises(Exception):
			appt.save()

	def test_receptionist_cannot_complete(self):
		from clinic_hub.tests.integration.utils import make_user

		user = make_user("rec.flow@example.com", ["Receptionist"])
		appt = book(make_patient("RecFlow").name, make_practitioner().name)
		svc.transition(appt.name, "Check In", ignore_permissions=True)
		frappe.set_user(user)
		with self.assertRaises(frappe.PermissionError):
			svc.transition(appt.name, "Complete")

	def test_tokens_increment_per_branch_day(self):
		prac = make_practitioner()
		a = book(make_patient("T1").name, prac.name, time="09:00:00")
		b = book(make_patient("T2").name, prac.name, time="09:15:00")
		svc.transition(a.name, "Check In", ignore_permissions=True)
		svc.transition(b.name, "Check In", ignore_permissions=True)
		t1 = frappe.db.get_value("Clinic Appointment", a.name, "token_number")
		t2 = frappe.db.get_value("Clinic Appointment", b.name, "token_number")
		self.assertEqual(t2, t1 + 1)
		self.assertEqual(frappe.db.count("Clinic Queue Token", {"appointment": a.name}), 1)

	def test_walk_in_gets_token_without_slot(self):
		appt = book(
			make_patient("Walk").name,
			make_practitioner().name,
			mode="Walk-in",
			date=nowdate(),
			time="23:50:00",
		)
		self.assertEqual(appt.status, "Checked In")
		self.assertTrue(appt.token_number)
		self.assertIsNone(appt.slot_key)

	def test_calendar_event_sync(self):
		appt = book(make_patient("Cal").name, make_practitioner().name)
		appt = svc.transition(appt.name, "Confirm", ignore_permissions=True)
		appt.reload()
		self.assertTrue(appt.event and frappe.db.exists("Event", appt.event))
		event = appt.event
		svc.transition(appt.name, "Cancel", reason="x", ignore_permissions=True)
		self.assertFalse(frappe.db.exists("Event", event))
		self.assertIsNone(frappe.db.get_value("Clinic Appointment", appt.name, "event"))

	def test_auto_no_show(self):
		prac = make_practitioner()
		appt = book(make_patient("NoShow").name, prac.name, date=add_days(nowdate(), 7))
		# move it into the past without going through validation
		frappe.db.set_value(
			"Clinic Appointment",
			appt.name,
			{"appointment_date": add_days(nowdate(), -1), "status": "Confirmed"},
		)
		svc.mark_no_shows()
		self.assertEqual(frappe.db.get_value("Clinic Appointment", appt.name, "status"), "No Show")
