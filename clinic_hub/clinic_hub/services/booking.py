"""Slot locking and double-booking prevention (sync rule 4).

Every path that writes an appointment (Desk form, SPA, portal, public page, API)
reaches `assign_slot` through the Clinic Appointment controller's validate, so the
same rule applies everywhere:

1. Lock the practitioner row (and the room row) with SELECT ... FOR UPDATE. Concurrent
   bookings for the same practitioner are serialised from here on.
2. Re-read overlapping appointments with a locking read, so the check sees rows
   committed by the transaction that held the lock before us, whatever the isolation level.
3. Pick a free position (primary or overbook) and write `slot_key`, a column with a
   UNIQUE index. Cancelled and no-show rows set it to NULL, which frees the slot.
   If two writers still collide, the database rejects the second.
"""

from __future__ import annotations

import datetime as dt

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import cint, get_datetime, getdate, now_datetime

from clinic_hub.constants import INACTIVE_STATUSES, ROLE_ADMIN
from clinic_hub.exceptions import OutsideScheduleError, PractitionerInactiveError, SlotConflictError
from clinic_hub.services import slot_engine as se
from clinic_hub.services.schedule_cache import blocked_dates, get_schedules
from clinic_hub.utils.common import settings


def get_slots(
	practitioner: str, from_date, to_date, *, include_past: bool = False, exclude: str | None = None
) -> list[se.Slot]:
	"""Slots for one practitioner across all active schedules. One query for bookings."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	schedules = get_schedules(practitioner)
	if not schedules:
		return []
	blocked = blocked_dates(practitioner, from_date, to_date)
	booked = _booked_rows(practitioner, from_date, to_date, exclude=exclude)
	allow_ob = bool(settings().allow_overbooking)
	now = None if include_past else now_datetime()
	seen: dict[tuple[str, str], se.Slot] = {}
	for sched in schedules:
		for slot in se.generate_slots(
			slots=sched["slots"],
			breaks=sched["breaks"],
			exceptions=sched["exceptions"],
			blocked_dates=blocked,
			booked=booked,
			start_date=from_date,
			end_date=to_date,
			valid_from=sched["valid_from"],
			valid_to=sched["valid_to"],
			allow_overbooking=allow_ob,
			now=now,
		):
			seen.setdefault((slot.date, slot.start), slot)
	return sorted(seen.values(), key=lambda s: (s.date, s.start))


def _booked_rows(
	practitioner: str, from_date, to_date, exclude: str | None = None, for_update: bool = False
) -> list[dict]:
	appt = DocType("Clinic Appointment")
	q = (
		frappe.qb.from_(appt)
		.select(
			appt.name, appt.appointment_date, appt.start_time, appt.end_time, appt.overbook_index, appt.room
		)
		.where(
			(appt.practitioner == practitioner)
			& (appt.appointment_date.between(from_date, to_date))
			& (appt.status.notin(INACTIVE_STATUSES))
			& (appt.mode != "Walk-in")
		)
	)
	if exclude:
		q = q.where(appt.name != exclude)
	if for_update:
		q = q.for_update()
	return q.run(as_dict=True)


def _end_time(start: str, minutes: int) -> str:
	total = se.to_minutes(start) + minutes
	return f"{total // 60:02d}:{total % 60:02d}:00"


def lock_practitioner(practitioner: str) -> dict:
	row = frappe.db.get_value(
		"Clinic Practitioner",
		practitioner,
		["name", "active", "company", "default_branch", "default_room", "practitioner_name"],
		as_dict=True,
		for_update=True,
	)
	if not row:
		frappe.throw(_("Practitioner {0} not found").format(practitioner), frappe.DoesNotExistError)
	return row


def assign_slot(doc) -> None:
	"""Called from Clinic Appointment.validate. Sets end_time, slot_key and overbook_index."""
	if doc.status in INACTIVE_STATUSES:
		doc.slot_key = None
		return

	before = doc.get_doc_before_save() if not doc.is_new() else None
	moved = (
		before is None
		or before.practitioner != doc.practitioner
		or str(before.appointment_date) != str(doc.appointment_date)
		or se.to_minutes(before.start_time) != se.to_minutes(doc.start_time)
		or before.room != doc.room
		or before.status in INACTIVE_STATUSES
		or cint(before.duration) != cint(doc.duration)
	)
	if not moved and doc.slot_key:
		return

	prac = lock_practitioner(doc.practitioner)
	if not cint(prac.active):
		frappe.throw(
			_("{0} is inactive and cannot take new bookings").format(prac.practitioner_name),
			PractitionerInactiveError,
		)
	if doc.room:
		frappe.db.get_value("Clinic Room", doc.room, "name", for_update=True)

	start_m = se.to_minutes(doc.start_time)
	if not doc.duration:
		service_minutes = (
			cint(frappe.db.get_value("Clinic Service", doc.service, "duration_minutes")) if doc.service else 0
		)
		doc.duration = service_minutes or 15
	doc.end_time = _end_time(doc.start_time, cint(doc.duration))
	end_m = start_m + cint(doc.duration)

	if doc.mode == "Walk-in":
		# Walk-ins are served from the token queue and do not consume schedule slots.
		doc.slot_key = None
		doc.overbook_index = 0
		return

	date = getdate(doc.appointment_date)
	slots = get_slots(
		doc.practitioner, date, date, include_past=True, exclude=None if doc.is_new() else doc.name
	)
	slot = se.find_slot(slots, date, doc.start_time)
	force = doc.flags.allow_outside_schedule and ROLE_ADMIN in frappe.get_roles()
	if not slot and not force:
		frappe.throw(
			_("{0} {1} is not an available slot for this practitioner").format(date, se.fmt(start_m)),
			OutsideScheduleError,
		)
	capacity = slot.capacity if slot else 1
	if slot and not doc.room:
		doc.room = slot.room

	# Locking read: sees anything committed by whoever held the practitioner lock before us.
	others = [
		r
		for r in _booked_rows(
			doc.practitioner, date, date, exclude=None if doc.is_new() else doc.name, for_update=True
		)
		if se.overlaps(
			start_m,
			end_m,
			se.to_minutes(r.start_time),
			se.to_minutes(r.end_time) if r.end_time else start_m + 1,
		)
	]
	index = se.free_overbook_index([cint(r.overbook_index) for r in others], capacity)
	if index is None or len(others) >= capacity:
		frappe.throw(_("This slot was just booked. Pick another time."), SlotConflictError)

	if doc.room:
		_check_room(doc, date, start_m, end_m)

	doc.overbook_index = index
	doc.slot_key = se.make_slot_key(doc.practitioner, date, doc.start_time, index)


def _check_room(doc, date, start_m: int, end_m: int) -> None:
	capacity = cint(frappe.db.get_value("Clinic Room", doc.room, "capacity")) or 1
	appt = DocType("Clinic Appointment")
	q = (
		frappe.qb.from_(appt)
		.select(appt.name, appt.start_time, appt.end_time)
		.where(
			(appt.room == doc.room)
			& (appt.appointment_date == date)
			& (appt.status.notin(INACTIVE_STATUSES))
			& (appt.practitioner != doc.practitioner)
			& (appt.mode != "Walk-in")
		)
		.for_update()
	)
	if not doc.is_new():
		q = q.where(appt.name != doc.name)
	clashes = [
		r
		for r in q.run(as_dict=True)
		if se.overlaps(start_m, end_m, se.to_minutes(r.start_time), se.to_minutes(r.end_time))
	]
	if len(clashes) >= capacity:
		frappe.throw(_("Room {0} is occupied at this time").format(doc.room), SlotConflictError)


def appointment_start(doc) -> dt.datetime:
	return get_datetime(f"{doc.appointment_date} {se.fmt(se.to_minutes(doc.start_time))}:00")


def is_unique_violation(exc: Exception) -> bool:
	return isinstance(
		exc, (frappe.UniqueValidationError, frappe.DuplicateEntryError)
	) or frappe.db.is_unique_key_violation(exc)
