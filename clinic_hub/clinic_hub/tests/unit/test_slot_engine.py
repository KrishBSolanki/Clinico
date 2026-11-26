import datetime as dt
import time
import unittest

from clinic_hub.services import slot_engine as se

MONDAY = dt.date(2026, 11, 30)


def week(**kw):
	base = dict(
		slots=[
			{
				"weekday": "Monday",
				"start_time": "09:00:00",
				"end_time": "11:00:00",
				"slot_minutes": 30,
				"room": "R1",
				"max_overbook": 0,
			}
		],
		start_date=MONDAY,
		end_date=MONDAY + dt.timedelta(days=6),
	)
	base.update(kw)
	return se.generate_slots(**base)


class TestSlotEngine(unittest.TestCase):
	def test_basic_generation(self):
		slots = week()
		self.assertEqual([s.start for s in slots], ["09:00", "09:30", "10:00", "10:30"])
		self.assertTrue(all(s.available for s in slots))

	def test_break_removes_slot(self):
		slots = week(breaks=[{"weekday": "All", "start_time": "09:30", "end_time": "10:00"}])
		self.assertEqual([s.start for s in slots], ["09:00", "10:00", "10:30"])

	def test_full_day_exception_and_holiday(self):
		self.assertEqual(week(exceptions=[{"exception_date": MONDAY, "full_day": 1}]), [])
		self.assertEqual(week(blocked_dates=[MONDAY.isoformat()]), [])

	def test_partial_exception(self):
		slots = week(
			exceptions=[{"exception_date": MONDAY, "full_day": 0, "start_time": "10:00", "end_time": "11:00"}]
		)
		self.assertEqual([s.start for s in slots], ["09:00", "09:30"])

	def test_booked_and_overbook(self):
		booked = [
			{
				"appointment_date": MONDAY,
				"start_time": dt.timedelta(hours=9),
				"end_time": dt.timedelta(hours=9, minutes=30),
			}
		]
		self.assertFalse(week(booked=booked)[0].available)
		rows = [
			{
				"weekday": "Monday",
				"start_time": "09:00",
				"end_time": "10:00",
				"slot_minutes": 30,
				"max_overbook": 1,
			}
		]
		s = week(slots=rows, booked=booked)[0]
		self.assertEqual((s.capacity, s.booked, s.available), (2, 1, True))
		self.assertFalse(week(slots=rows, booked=booked, allow_overbooking=False)[0].available)

	def test_validity_and_past(self):
		self.assertEqual(week(valid_from=MONDAY + dt.timedelta(days=1)), [])
		slots = week(now=dt.datetime.combine(MONDAY, dt.time(9, 45)))
		self.assertEqual([s.available for s in slots], [False, False, True, True])

	def test_helpers(self):
		self.assertEqual(se.to_minutes(dt.timedelta(hours=1, minutes=5)), 65)
		self.assertEqual(se.free_overbook_index([0, 2], 3), 1)
		self.assertIsNone(se.free_overbook_index([0], 1))
		self.assertEqual(se.make_slot_key("P1", "2026-11-30", "9:00:00", 0), "P1|2026-11-30|09:00|0")
		self.assertTrue(se.overlaps(0, 30, 29, 40))
		self.assertFalse(se.overlaps(0, 30, 30, 40))

	def test_week_performance_under_200ms(self):
		rows = [
			{"weekday": d, "start_time": "08:00", "end_time": "20:00", "slot_minutes": 10}
			for d in se.WEEKDAYS
		]
		booked = [
			{"appointment_date": MONDAY, "start_time": f"{h:02d}:00", "end_time": f"{h:02d}:10"}
			for h in range(8, 20)
		]
		t = time.perf_counter()
		out = week(slots=rows, booked=booked)
		self.assertEqual(len(out), 72 * 7)
		self.assertLess(time.perf_counter() - t, 0.2)
