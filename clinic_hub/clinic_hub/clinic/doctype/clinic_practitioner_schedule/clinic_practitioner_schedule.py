# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from clinic_hub.services import schedule_cache
from clinic_hub.services.slot_engine import overlaps, to_minutes


class ClinicPractitionerSchedule(Document):
	def validate(self):
		if self.valid_to and getdate(self.valid_to) < getdate(self.valid_from):
			frappe.throw(_("Valid To cannot be before Valid From"))
		by_day: dict[str, list[tuple[int, int, int]]] = {}
		for row in self.slots:
			start, end = to_minutes(row.start_time), to_minutes(row.end_time)
			if end <= start:
				frappe.throw(_("Row {0}: end time must be after start time").format(row.idx))
			if (row.slot_minutes or 0) < 5 or row.slot_minutes > end - start:
				frappe.throw(
					_("Row {0}: slot length must be at least 5 minutes and fit in the window").format(row.idx)
				)
			if (row.max_overbook or 0) < 0:
				frappe.throw(_("Row {0}: overbook cannot be negative").format(row.idx))
			for s, e, idx in by_day.get(row.weekday, []):
				if overlaps(start, end, s, e):
					frappe.throw(_("Rows {0} and {1} overlap on {2}").format(idx, row.idx, _(row.weekday)))
			by_day.setdefault(row.weekday, []).append((start, end, row.idx))
		for row in [*self.breaks, *[e for e in self.exceptions if not e.full_day]]:
			if row.start_time and row.end_time and to_minutes(row.end_time) <= to_minutes(row.start_time):
				frappe.throw(_("Break/exception row {0}: end time must be after start time").format(row.idx))

	def on_update(self):
		schedule_cache.clear_practitioner(self.practitioner)
		before = self.get_doc_before_save()
		if before and before.practitioner != self.practitioner:
			schedule_cache.clear_practitioner(before.practitioner)

	def on_trash(self):
		schedule_cache.clear_practitioner(self.practitioner)
