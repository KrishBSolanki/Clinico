"""Small pure business rules: fees, cancellation windows, tokens, payouts, vitals, lab flags."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable


def is_follow_up(last_completed_date, new_date, validity_days: int | None) -> bool:
	if not last_completed_date or not validity_days or int(validity_days) <= 0:
		return False
	last = _d(last_completed_date)
	new = _d(new_date)
	return 0 <= (new - last).days <= int(validity_days)


def consultation_fee(base_fee: float | None, follow_up_fee: float | None, follow_up: bool) -> float:
	if follow_up:
		return float(follow_up_fee or 0)
	return float(base_fee or 0)


def is_late_cancellation(appointment_start: dt.datetime, now: dt.datetime, window_hours: int | None) -> bool:
	if not window_hours:
		return False
	return appointment_start - now < dt.timedelta(hours=int(window_hours))


def is_no_show_due(appointment_start: dt.datetime, now: dt.datetime, grace_minutes: int | None) -> bool:
	return now >= appointment_start + dt.timedelta(minutes=int(grace_minutes or 0))


def token_business_date(now: dt.datetime, reset_time) -> dt.date:
	"""The day a walk-in token belongs to. Before the reset time it still counts as the previous day."""
	if not reset_time:
		return now.date()
	if isinstance(reset_time, dt.timedelta):
		seconds = int(reset_time.total_seconds())
	elif isinstance(reset_time, dt.time):
		seconds = reset_time.hour * 3600 + reset_time.minute * 60
	else:
		parts = [int(p) for p in str(reset_time).split(":")[:3]] + [0, 0]
		seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
	return (now - dt.timedelta(seconds=seconds)).date()


def pick_payout_rule(rules: Iterable[dict], service: str | None) -> dict | None:
	"""Service-specific rule beats the generic (empty service) rule."""
	generic = None
	for rule in rules or []:
		if rule.get("service") and rule.get("service") == service:
			return rule
		if not rule.get("service") and generic is None:
			generic = rule
	return generic


def payout_amount(rule: dict | None, invoice_amount: float) -> float:
	if not rule:
		return 0.0
	value = float(rule.get("value") or 0)
	if rule.get("payout_type") == "Fixed":
		return round(value, 2)
	return round(float(invoice_amount or 0) * value / 100.0, 2)


def bmi(height_cm: float | None, weight_kg: float | None) -> float | None:
	if not height_cm or not weight_kg or float(height_cm) <= 0:
		return None
	metres = float(height_cm) / 100.0
	return round(float(weight_kg) / (metres * metres), 1)


def lab_flag(value, normal_min=None, normal_max=None, normal_text: str | None = None) -> str:
	"""Normal / Low / High for numbers, Normal / Abnormal for text results. '' when no range is defined."""
	if value in (None, ""):
		return ""
	try:
		number = float(value)
	except (TypeError, ValueError):
		if normal_text:
			return "Normal" if str(value).strip().lower() == str(normal_text).strip().lower() else "Abnormal"
		return ""
	lo = float(normal_min) if normal_min not in (None, "") else 0.0
	hi = float(normal_max) if normal_max not in (None, "") else 0.0
	if lo == 0 and hi == 0:  # Frappe stores unset Float as 0
		return ""
	if number < lo:
		return "Low"
	if hi and number > hi:
		return "High"
	return "Normal"


def package_can_consume(status: str, valid_till, today, remaining: int, qty: int = 1) -> tuple[bool, str]:
	if status != "Active":
		return False, f"Package is {status}"
	if valid_till and _d(valid_till) < _d(today):
		return False, "Package has expired"
	if remaining < qty:
		return False, "No remaining quantity for this service"
	return True, ""


def batch_is_expired(expiry_date, on_date) -> bool:
	return bool(expiry_date) and _d(expiry_date) < _d(on_date)


def reminder_due(
	appointment_start: dt.datetime, now: dt.datetime, lead_hours: int, window_minutes: int = 5
) -> bool:
	"""True during the scheduler tick that falls `lead_hours` before the appointment."""
	fire_at = appointment_start - dt.timedelta(hours=lead_hours)
	return fire_at <= now < fire_at + dt.timedelta(minutes=window_minutes)


def parse_lead_hours(value: str | None) -> list[int]:
	out = []
	for part in str(value or "").split(","):
		part = part.strip()
		if part.isdigit() and int(part) > 0:
			out.append(int(part))
	return sorted(set(out), reverse=True)


def _d(value) -> dt.date:
	if isinstance(value, dt.datetime):
		return value.date()
	if isinstance(value, dt.date):
		return value
	return dt.date.fromisoformat(str(value)[:10])
