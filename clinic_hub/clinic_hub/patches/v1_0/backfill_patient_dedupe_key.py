"""Recompute Clinic Patient.dedupe_key with the configured rule. Duplicates keep the key on the
oldest record only (the rest get NULL and are listed in the Error Log for review). Idempotent."""

import frappe

from clinic_hub.utils.masking import dedupe_key


def execute():
	if not frappe.db.table_exists("Clinic Patient"):
		return
	rule = frappe.db.get_single_value("Clinic Settings", "patient_dedupe_rule") or "Mobile + Date of Birth"
	seen: dict[str, str] = {}
	dupes = []
	for p in frappe.get_all(
		"Clinic Patient", fields=["name", "mobile", "dob", "dedupe_key"], order_by="creation asc"
	):
		key = dedupe_key(rule, p.mobile, str(p.dob) if p.dob else None)
		if key and key in seen:
			dupes.append((p.name, seen[key]))
			key = None
		elif key:
			seen[key] = p.name
		if key != p.dedupe_key:
			frappe.db.set_value("Clinic Patient", p.name, "dedupe_key", key, update_modified=False)
	if dupes:
		frappe.log_error(
			title="Clinic Hub: possible duplicate patients",
			message="\n".join(f"{a} duplicates {b}" for a, b in dupes),
		)
