"""Appointment lifecycle: booking, transitions, reschedule, follow-up fees, no-shows."""

from __future__ import annotations

import datetime as dt

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate

from clinic_hub.constants import (
	CANCELLED,
	CHECKED_IN,
	COMPLETED,
	CONFIRMED,
	IN_CONSULTATION,
	INACTIVE_STATUSES,
	NO_SHOW,
	SCHEDULED,
)
from clinic_hub.exceptions import InvalidTransitionError, SlotConflictError
from clinic_hub.services import calendar_sync, realtime, rules, tokens
from clinic_hub.services import slot_engine as se
from clinic_hub.services import status_rules as sr
from clinic_hub.services.booking import appointment_start, is_unique_violation
from clinic_hub.utils.common import ensure_not_stale, log, log_error, settings

BOOKABLE_FIELDS = (
	"patient",
	"practitioner",
	"service",
	"room",
	"branch",
	"appointment_date",
	"start_time",
	"duration",
	"mode",
	"reason",
	"source",
	"follow_up_of",
	"package_usage",
)


# ------------------------------------------------------------------ booking
def book(data: dict, *, ignore_permissions: bool = False) -> frappe.model.document.Document:
	values = {k: data.get(k) for k in BOOKABLE_FIELDS if data.get(k) not in (None, "")}
	doc = frappe.new_doc("Clinic Appointment")
	doc.update(values)
	doc.status = SCHEDULED
	if doc.mode == "Walk-in":
		doc.appointment_date = doc.appointment_date or nowdate()
		doc.start_time = doc.start_time or now_datetime().strftime("%H:%M:00")
	if not ignore_permissions:
		doc.check_permission("create")
	try:
		doc.insert(ignore_permissions=ignore_permissions)
	except Exception as exc:
		if is_unique_violation(exc):
			frappe.throw(_("This slot was just booked. Pick another time."), SlotConflictError)
		raise
	if doc.mode == "Walk-in":
		transition(doc.name, "Check In", ignore_permissions=ignore_permissions)
		doc.reload()
	return doc


def apply_defaults(doc) -> None:
	"""Controller validate: company, branch, room, video link and fee."""
	s = settings()
	prac = (
		frappe.db.get_value(
			"Clinic Practitioner",
			doc.practitioner,
			[
				"company",
				"default_branch",
				"default_room",
				"consultation_fee",
				"follow_up_fee",
				"follow_up_validity_days",
			],
			as_dict=True,
		)
		or frappe._dict()
	)
	doc.company = doc.company or prac.company or s.default_company
	doc.branch = (
		doc.branch
		or prac.default_branch
		or (frappe.db.get_value("Clinic Room", doc.room, "branch") if doc.room else None)
	)
	doc.room = doc.room or prac.default_room
	if doc.mode == "Video" and s.enable_video and not doc.video_link and not doc.is_new():
		doc.video_link = (s.video_link_template or "https://meet.jit.si/clinic-{name}").replace(
			"{name}", doc.name.lower()
		)
	if doc.is_new() or doc.has_value_changed("appointment_date") or doc.has_value_changed("service"):
		_apply_fee(doc, prac)


def _apply_fee(doc, prac) -> None:
	service_type = (
		frappe.db.get_value("Clinic Service", doc.service, "service_type") if doc.service else "Consultation"
	)
	last = None
	if doc.patient and doc.practitioner:
		appt = DocType("Clinic Appointment")
		q = (
			frappe.qb.from_(appt)
			.select(appt.name, appt.appointment_date)
			.where(
				(appt.patient == doc.patient)
				& (appt.practitioner == doc.practitioner)
				& (appt.status == COMPLETED)
				& (appt.appointment_date <= doc.appointment_date)
			)
			.orderby(appt.appointment_date, order=frappe.qb.desc)
			.limit(1)
		)
		if not doc.is_new():
			q = q.where(appt.name != doc.name)
		rows = q.run(as_dict=True)
		last = rows[0] if rows else None
	follow_up = bool(
		service_type == "Consultation"
		and last
		and rules.is_follow_up(last.appointment_date, doc.appointment_date, prac.follow_up_validity_days)
	)
	doc.is_follow_up = 1 if follow_up else 0
	if follow_up and not doc.follow_up_of:
		doc.follow_up_of = last.name
	if service_type == "Consultation" and (prac.consultation_fee or follow_up):
		doc.fee_amount = rules.consultation_fee(prac.consultation_fee, prac.follow_up_fee, follow_up)
	elif doc.service:
		doc.fee_amount = flt(frappe.db.get_value("Clinic Service", doc.service, "default_price"))


# ------------------------------------------------------------------ transitions
def transition(
	name: str,
	action: str,
	*,
	client_modified: str | None = None,
	reason: str | None = None,
	ignore_permissions: bool = False,
):
	doc = frappe.get_doc("Clinic Appointment", name, for_update=True)
	if not ignore_permissions:
		doc.check_permission("write")
	ensure_not_stale(doc, client_modified)
	target = sr.next_state(doc.status, action)
	if not target:
		frappe.throw(
			_("Cannot {0} an appointment that is {1}").format(_(action), _(doc.status)),
			InvalidTransitionError,
		)
	if not ignore_permissions:
		allowed = sr.allowed_actions(doc.status, frappe.get_roles())
		if action not in allowed:
			frappe.throw(
				_("You are not allowed to {0} this appointment").format(_(action)), frappe.PermissionError
			)
	doc.status = target
	if target == CANCELLED:
		doc.cancellation_reason = reason or doc.cancellation_reason
	doc.save(ignore_permissions=ignore_permissions)
	return doc


def validate_status_change(doc) -> None:
	before = doc.get_doc_before_save()
	if not before or before.status == doc.status:
		return
	if not sr.is_valid_transition(before.status, doc.status):
		frappe.throw(
			_("Status cannot change from {0} to {1}").format(_(before.status), _(doc.status)),
			InvalidTransitionError,
		)
	if doc.status in INACTIVE_STATUSES:
		doc.slot_key = None
		doc.cancelled_at = now_datetime()


def after_status_change(doc, old_status: str | None) -> None:
	"""Controller on_update side effects. Each step is isolated so one failure cannot block the others."""
	from clinic_hub.services import billing, notifications, packages

	new = doc.status
	trigger = settings().invoice_trigger
	steps = []
	if new == CONFIRMED:
		steps += [lambda: calendar_sync.upsert_event(doc), lambda: notifications.notify("confirmation", doc)]
	elif new == CHECKED_IN:
		steps += [lambda: tokens.issue_token(doc), lambda: calendar_sync.upsert_event(doc)]
		if trigger == "On Checked In":
			steps.append(lambda: billing.invoice_appointment_safely(doc.name))
	elif new == IN_CONSULTATION:
		steps.append(lambda: tokens.sync_from_appointment(doc, "In Room"))
	elif new == COMPLETED:
		steps += [lambda: tokens.sync_from_appointment(doc, "Done"), lambda: calendar_sync.remove_event(doc)]
		if doc.package_usage:
			steps.append(lambda: packages.consume_for_appointment(doc))
		if trigger in ("On Completed", "On Checked In"):
			steps.append(lambda: billing.invoice_appointment_safely(doc.name))
	elif new == CANCELLED:
		steps += [
			lambda: tokens.sync_from_appointment(doc, "Skipped"),
			lambda: calendar_sync.remove_event(doc),
			lambda: billing.handle_cancellation(doc.name, late=_is_late(doc)),
			lambda: notifications.notify("cancellation", doc),
		]
	elif new == NO_SHOW:
		steps += [
			lambda: tokens.sync_from_appointment(doc, "Skipped"),
			lambda: calendar_sync.remove_event(doc),
		]
		if settings().no_show_policy == "Mark and Charge":
			steps.append(lambda: billing.charge_fee(doc.name, settings().no_show_fee, "no_show"))
	elif new == SCHEDULED and old_status == NO_SHOW:
		steps.append(lambda: None)
	for step in steps:
		_run_step(step, doc)
	log("appointment_status", appointment=doc.name, old=old_status, new=new)


def _run_step(step, doc) -> None:
	frappe.db.savepoint("clinic_side_effect")
	try:
		step()
	except Exception:
		frappe.db.rollback(save_point="clinic_side_effect")
		log_error(
			"appointment side effect failed", appointment=doc.name, patient=doc.patient, status=doc.status
		)


def _is_late(doc) -> bool:
	return rules.is_late_cancellation(
		appointment_start(doc), now_datetime(), settings().cancellation_window_hours
	)


# ------------------------------------------------------------------ reschedule
def reschedule(
	name: str,
	new_date,
	new_time,
	*,
	client_modified: str | None = None,
	reason: str | None = None,
	practitioner: str | None = None,
):
	doc = frappe.get_doc("Clinic Appointment", name, for_update=True)
	doc.check_permission("write")
	ensure_not_stale(doc, client_modified)
	if doc.status not in sr.RESCHEDULABLE:
		frappe.throw(_("Only scheduled or confirmed appointments can be rescheduled"), InvalidTransitionError)
	doc.append(
		"reschedule_history",
		{
			"from_date": doc.appointment_date,
			"from_time": doc.start_time,
			"to_date": new_date,
			"to_time": new_time,
			"changed_by": frappe.session.user,
			"changed_on": now_datetime(),
			"reason": reason,
		},
	)
	doc.appointment_date = getdate(new_date)
	doc.start_time = f"{se.fmt(se.to_minutes(new_time))}:00"
	if practitioner and practitioner != doc.practitioner:
		doc.practitioner = practitioner
		doc.room = None
	doc.flags.rescheduled = True
	try:
		doc.save()
	except Exception as exc:
		if is_unique_violation(exc):
			frappe.throw(_("This slot was just booked. Pick another time."), SlotConflictError)
		raise
	return doc


def after_reschedule(doc) -> None:
	from clinic_hub.services import notifications

	if doc.status in calendar_sync.CALENDAR_STATUSES:
		_run_step(lambda: calendar_sync.upsert_event(doc), doc)
	_run_step(lambda: notifications.notify("reschedule", doc), doc)


# ------------------------------------------------------------------ jobs
def mark_no_shows() -> None:
	"""Scheduler (every 5 minutes): confirmed or scheduled appointments past start + grace."""
	s = settings()
	grace = cint(s.no_show_grace_minutes) or 30
	now = now_datetime()
	appt = DocType("Clinic Appointment")
	rows = (
		frappe.qb.from_(appt)
		.select(appt.name, appt.appointment_date, appt.start_time)
		.where(
			(appt.status.isin([SCHEDULED, CONFIRMED]))
			& (appt.appointment_date.between(add_days(now.date(), -7), now.date()))
			& (appt.mode != "Walk-in")
		)
	).run(as_dict=True)
	for r in rows:
		start = dt.datetime.combine(getdate(r.appointment_date), dt.time(0)) + dt.timedelta(
			minutes=se.to_minutes(r.start_time)
		)
		if not rules.is_no_show_due(start, now, grace):
			continue
		try:
			transition(r.name, "Mark No Show", ignore_permissions=True)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			log_error("auto no-show failed", appointment=r.name)
