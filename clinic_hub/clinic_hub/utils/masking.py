"""Pure helpers for masking personal identifiers (DPDP minimisation)."""

from __future__ import annotations


def mask_identifier(value: str | None, visible: int = 4) -> str:
	if not value:
		return ""
	clean = "".join(ch for ch in str(value) if ch.isalnum())
	if len(clean) <= visible:
		return "X" * len(clean)
	return "X" * (len(clean) - visible) + clean[-visible:]


def mask_phone(value: str | None) -> str:
	if not value:
		return ""
	digits = "".join(ch for ch in str(value) if ch.isdigit())
	if len(digits) < 4:
		return "***"
	return "*" * (len(digits) - 2) + digits[-2:]


def normalize_mobile(value: str | None) -> str:
	"""Digits only; strips a leading country code 91 for 12 digit Indian numbers."""
	if not value:
		return ""
	digits = "".join(ch for ch in str(value) if ch.isdigit())
	if len(digits) == 12 and digits.startswith("91"):
		digits = digits[2:]
	if len(digits) == 11 and digits.startswith("0"):
		digits = digits[1:]
	return digits


def dedupe_key(rule: str | None, mobile: str | None, dob: str | None) -> str | None:
	"""Key backing the unique index on Clinic Patient. None disables the constraint for the row."""
	m = normalize_mobile(mobile)
	if not rule or rule == "None" or not m:
		return None
	if rule == "Mobile":
		return f"m:{m}"
	if not dob:
		return None
	return f"md:{m}:{dob}"
