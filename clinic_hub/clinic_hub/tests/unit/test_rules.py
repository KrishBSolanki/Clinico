import datetime as dt
import unittest

from clinic_hub.services import rules
from clinic_hub.services import status_rules as sr
from clinic_hub.utils import masking


class TestRules(unittest.TestCase):
	def test_follow_up(self):
		self.assertTrue(rules.is_follow_up("2026-11-01", "2026-11-08", 7))
		self.assertFalse(rules.is_follow_up("2026-11-01", "2026-11-09", 7))
		self.assertFalse(rules.is_follow_up(None, "2026-11-09", 7))
		self.assertEqual(rules.consultation_fee(500, 0, True), 0)
		self.assertEqual(rules.consultation_fee(500, 200, False), 500)

	def test_cancellation_and_no_show(self):
		start = dt.datetime(2026, 11, 30, 10)
		self.assertTrue(rules.is_late_cancellation(start, dt.datetime(2026, 11, 30, 7), 4))
		self.assertFalse(rules.is_late_cancellation(start, dt.datetime(2026, 11, 30, 5), 4))
		self.assertTrue(rules.is_no_show_due(start, dt.datetime(2026, 11, 30, 10, 30), 30))
		self.assertFalse(rules.is_no_show_due(start, dt.datetime(2026, 11, 30, 10, 29), 30))

	def test_token_date(self):
		now = dt.datetime(2026, 11, 30, 4, 0)
		self.assertEqual(rules.token_business_date(now, "05:00:00"), dt.date(2026, 11, 29))
		self.assertEqual(rules.token_business_date(now, dt.timedelta(hours=3)), dt.date(2026, 11, 30))
		self.assertEqual(rules.token_business_date(now, None), dt.date(2026, 11, 30))

	def test_payout(self):
		rows = [
			{"service": "", "payout_type": "Percentage", "value": 40},
			{"service": "X", "payout_type": "Fixed", "value": 150},
		]
		self.assertEqual(rules.payout_amount(rules.pick_payout_rule(rows, "X"), 1000), 150)
		self.assertEqual(rules.payout_amount(rules.pick_payout_rule(rows, "Y"), 1000), 400)
		self.assertEqual(rules.payout_amount(None, 1000), 0)

	def test_vitals_lab_packages(self):
		self.assertEqual(rules.bmi(170, 65), 22.5)
		self.assertIsNone(rules.bmi(0, 65))
		self.assertEqual(rules.lab_flag("15", 12, 16), "Normal")
		self.assertEqual(rules.lab_flag("11.9", 12, 16), "Low")
		self.assertEqual(rules.lab_flag("17", 12, 16), "High")
		self.assertEqual(rules.lab_flag("Positive", normal_text="Negative"), "Abnormal")
		self.assertEqual(rules.lab_flag("5", 0, 0), "")
		self.assertTrue(rules.package_can_consume("Active", "2026-12-01", "2026-11-30", 1)[0])
		self.assertFalse(rules.package_can_consume("Active", "2026-11-01", "2026-11-30", 1)[0])
		self.assertFalse(rules.package_can_consume("Active", None, "2026-11-30", 0)[0])
		self.assertFalse(rules.package_can_consume("Exhausted", None, "2026-11-30", 5)[0])
		self.assertTrue(rules.batch_is_expired("2026-11-29", "2026-11-30"))
		self.assertFalse(rules.batch_is_expired("2026-11-30", "2026-11-30"))

	def test_reminders(self):
		self.assertEqual(rules.parse_lead_hours("24, 2,x,0,2"), [24, 2])
		start = dt.datetime(2026, 11, 30, 10)
		self.assertTrue(rules.reminder_due(start, dt.datetime(2026, 11, 30, 8, 2), 2))
		self.assertFalse(rules.reminder_due(start, dt.datetime(2026, 11, 30, 8, 6), 2))

	def test_status_machine(self):
		self.assertEqual(sr.next_state("Scheduled", "Confirm"), "Confirmed")
		self.assertIsNone(sr.next_state("Completed", "Cancel"))
		self.assertTrue(sr.is_valid_transition("Confirmed", "Checked In"))
		self.assertFalse(sr.is_valid_transition("Completed", "Scheduled"))
		self.assertIn("Check In", sr.allowed_actions("Scheduled", ["Receptionist"]))
		self.assertNotIn("Complete", sr.allowed_actions("Checked In", ["Receptionist"]))
		self.assertGreater(len(sr.workflow_transitions()), 10)

	def test_masking(self):
		self.assertEqual(masking.mask_identifier("1234 5678 9012"), "XXXXXXXX9012")
		self.assertEqual(masking.normalize_mobile("+91 98765-43210"), "9876543210")
		self.assertEqual(
			masking.dedupe_key("Mobile + Date of Birth", "09876543210", "1990-01-01"),
			"md:9876543210:1990-01-01",
		)
		self.assertIsNone(masking.dedupe_key("None", "9876543210", None))
		self.assertEqual(masking.dedupe_key("Mobile", "9876543210", None), "m:9876543210")
