"""Slot generation and overlap checks.

Pure module: no frappe import, so it is unit-tested without a site and reused by
the booking service, the SPA slot API, the public booking page and the reports.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import asdict, dataclass

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def to_minutes(value) -> int:
	"""Accepts 'HH:MM[:SS]', datetime.time, datetime.timedelta (MariaDB TIME) or int minutes."""
	if value is None or value == "":
		raise ValueError("time value is empty")
	if isinstance(value, int):
		return value
	if isinstance(value, dt.timedelta):
		return int(value.total_seconds() // 60)
	if isinstance(value, dt.datetime):
		return value.hour * 60 + value.minute
	if isinstance(value, dt.time):
		return value.hour * 60 + value.minute
	parts = str(value).strip().split(":")
	hours = int(parts[0])
	minutes = int(parts[1]) if len(parts) > 1 else 0
	return hours * 60 + minutes


def fmt(minutes: int) -> str:
	return f"{minutes // 60:02d}:{minutes % 60:02d}"


def to_date(value) -> dt.date:
	if isinstance(value, dt.datetime):
		return value.date()
	if isinstance(value, dt.date):
		return value
	return dt.date.fromisoformat(str(value)[:10])


def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
	return a_start < b_end and b_start < a_end


@dataclass
class Slot:
	date: str
	start: str
	end: str
	room: str | None
	capacity: int
	booked: int
	available: bool
	past: bool = False

	def to_dict(self) -> dict:
		return asdict(self)


def _rows_for(rows: Iterable[dict], weekday: str, include_all: bool = False) -> list[dict]:
	out = []
	for r in rows or []:
		w = r.get("weekday")
		if w == weekday or (include_all and w == "All"):
			out.append(r)
	return out


def _exception_windows(exceptions: Iterable[dict], day: dt.date) -> tuple[bool, list[tuple[int, int]]]:
	full = False
	windows = []
	for ex in exceptions or []:
		if to_date(ex.get("exception_date")) != day:
			continue
		if ex.get("full_day") or not ex.get("start_time") or not ex.get("end_time"):
			full = True
		else:
			windows.append((to_minutes(ex["start_time"]), to_minutes(ex["end_time"])))
	return full, windows


def generate_slots(
	*,
	slots: Iterable[dict],
	breaks: Iterable[dict] = (),
	exceptions: Iterable[dict] = (),
	blocked_dates: Iterable = (),
	booked: Iterable[dict] = (),
	start_date,
	end_date,
	valid_from=None,
	valid_to=None,
	allow_overbooking: bool = True,
	now: dt.datetime | None = None,
) -> list[Slot]:
	"""Bookable slots between start_date and end_date (inclusive).

	slots: weekly rows {weekday, start_time, end_time, slot_minutes, room, max_overbook}
	breaks: {weekday ('All' or a weekday), start_time, end_time}
	exceptions: {exception_date, full_day, start_time, end_time}
	blocked_dates: holidays and approved leave days
	booked: active appointments {appointment_date, start_time, end_time}
	"""
	start_d, end_d = to_date(start_date), to_date(end_date)
	if end_d < start_d:
		return []
	blocked = {to_date(d) for d in blocked_dates or []}
	valid_from_d = to_date(valid_from) if valid_from else None
	valid_to_d = to_date(valid_to) if valid_to else None

	booked_by_date: dict[dt.date, list[tuple[int, int]]] = {}
	for b in booked or []:
		s = to_minutes(b["start_time"])
		e = to_minutes(b["end_time"]) if b.get("end_time") else s + 1
		booked_by_date.setdefault(to_date(b["appointment_date"]), []).append((s, e))

	slot_rows = list(slots or [])
	break_rows = list(breaks or [])
	exception_rows = list(exceptions or [])
	out: list[Slot] = []
	day = start_d
	while day <= end_d:
		if day in blocked or (valid_from_d and day < valid_from_d) or (valid_to_d and day > valid_to_d):
			day += dt.timedelta(days=1)
			continue
		weekday = WEEKDAYS[day.weekday()]
		full_off, ex_windows = _exception_windows(exception_rows, day)
		if full_off:
			day += dt.timedelta(days=1)
			continue
		day_breaks = [
			(to_minutes(b["start_time"]), to_minutes(b["end_time"]))
			for b in _rows_for(break_rows, weekday, include_all=True)
		] + ex_windows
		taken = booked_by_date.get(day, [])
		for row in sorted(_rows_for(slot_rows, weekday), key=lambda r: to_minutes(r["start_time"])):
			step = int(row.get("slot_minutes") or 15)
			if step <= 0:
				continue
			cursor, stop = to_minutes(row["start_time"]), to_minutes(row["end_time"])
			capacity = 1 + (int(row.get("max_overbook") or 0) if allow_overbooking else 0)
			while cursor + step <= stop:
				s, e = cursor, cursor + step
				cursor += step
				if any(overlaps(s, e, bs, be) for bs, be in day_breaks):
					continue
				count = sum(1 for bs, be in taken if overlaps(s, e, bs, be))
				past = bool(now and dt.datetime.combine(day, dt.time(s // 60, s % 60)) <= now)
				out.append(
					Slot(
						date=day.isoformat(),
						start=fmt(s),
						end=fmt(e),
						room=row.get("room"),
						capacity=capacity,
						booked=count,
						available=(count < capacity) and not past,
						past=past,
					)
				)
		day += dt.timedelta(days=1)
	return out


def find_slot(slots: Iterable[Slot], date, start) -> Slot | None:
	d = to_date(date).isoformat()
	s = fmt(to_minutes(start))
	for slot in slots:
		if slot.date == d and slot.start == s:
			return slot
	return None


def free_overbook_index(taken_indexes: Iterable[int], capacity: int) -> int | None:
	"""Lowest free position (0 = primary slot, 1.. = overbook) or None when full."""
	used = set(taken_indexes)
	for i in range(capacity):
		if i not in used:
			return i
	return None


def make_slot_key(practitioner: str, date, start, index: int) -> str:
	"""Value of the unique `slot_key` column. Cancelled rows set it to NULL, freeing the slot."""
	return f"{practitioner}|{to_date(date).isoformat()}|{fmt(to_minutes(start))}|{index}"
