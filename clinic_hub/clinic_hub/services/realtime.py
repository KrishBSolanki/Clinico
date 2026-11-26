"""Realtime events (rule 9). Payloads carry IDs only; clients refetch the data they show."""

from __future__ import annotations

import frappe

from clinic_hub.constants import EVT_APPOINTMENT, EVT_QUEUE, EVT_UI


def appointment_changed(doc, change: str = "updated") -> None:
	frappe.publish_realtime(
		EVT_APPOINTMENT,
		{
			"name": doc.name,
			"change": change,
			"status": doc.status,
			"date": str(doc.appointment_date),
			"practitioner": doc.practitioner,
			"branch": doc.branch,
		},
		after_commit=True,
	)


def queue_changed(branch: str | None, token_date) -> None:
	frappe.publish_realtime(EVT_QUEUE, {"branch": branch, "date": str(token_date)}, after_commit=True)


def ui_changed(preset: str | None, version: int | None) -> None:
	frappe.publish_realtime(EVT_UI, {"preset": preset, "version": version}, after_commit=True)
