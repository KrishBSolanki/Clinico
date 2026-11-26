from __future__ import annotations

import csv
import io

import frappe
from frappe import _

from clinic_hub.api import clean_choice, clean_link, date_range
from clinic_hub.constants import DESK_ROLES
from clinic_hub.services import dashboard

REPORTS = (
	"Clinic Daily Appointments",
	"Clinic Practitioner Utilisation",
	"Clinic No Show and Cancellation",
	"Clinic Revenue Analysis",
	"Clinic Outstanding Payments",
	"Clinic New vs Returning Patients",
	"Clinic Top Diagnoses",
	"Clinic Stock Expiry",
)


def _staff() -> None:
	if not set(frappe.get_roles()) & {*DESK_ROLES, "System Manager"}:
		raise frappe.PermissionError


@frappe.whitelist(methods=["GET"])
def dashboard_summary(
	from_date: str | None = None, to_date: str | None = None, branch: str | None = None
) -> dict:
	_staff()
	f, t = date_range(from_date or frappe.utils.nowdate(), to_date, max_days=366)
	return dashboard.summary(f, t, clean_link("Branch", branch, required=False))


@frappe.whitelist(methods=["GET"])
def utilisation(from_date: str, to_date: str | None = None, branch: str | None = None) -> list[dict]:
	_staff()
	f, t = date_range(from_date, to_date, max_days=31)
	return dashboard.utilisation(f, t, clean_link("Branch", branch, required=False))


@frappe.whitelist(methods=["GET"])
def list_reports() -> list[dict]:
	_staff()
	out = []
	for name in REPORTS:
		if frappe.db.exists("Report", name) and frappe.has_permission("Report", "read", name):
			try:
				from frappe.desk.query_report import get_report_doc

				if get_report_doc(name).is_permitted():
					out.append({"name": name})
			except Exception:
				continue
	return out


@frappe.whitelist(methods=["GET"])
def run(report: str, filters: dict | str | None = None) -> dict:
	"""Runs a clinic Script Report through Frappe's report engine (permissions included)."""
	_staff()
	clean_choice(report, REPORTS, "report")
	from frappe.desk.query_report import run as run_report

	result = run_report(report, filters=frappe.parse_json(filters) or {}, ignore_prepared_report=True)
	return {
		"columns": result.get("columns"),
		"result": result.get("result"),
		"chart": result.get("chart"),
		"report_summary": result.get("report_summary"),
	}


@frappe.whitelist(methods=["POST"])
def export(report: str, filters: dict | str | None = None) -> dict:
	"""Queues a CSV export; the file is attached privately and the user is notified."""
	_staff()
	clean_choice(report, REPORTS, "report")
	frappe.enqueue(
		"clinic_hub.api.reports.export_job",
		queue="long",
		report=report,
		filters=frappe.parse_json(filters) or {},
		user=frappe.session.user,
		enqueue_after_commit=True,
	)
	return {"queued": True}


def export_job(report: str, filters: dict, user: str) -> None:
	frappe.set_user(user)
	from frappe.desk.query_report import run as run_report

	result = run_report(report, filters=filters, ignore_prepared_report=True)
	columns = result.get("columns") or []
	keys = [c.get("fieldname") if isinstance(c, dict) else str(c) for c in columns]
	buf = io.StringIO()
	writer = csv.writer(buf)
	writer.writerow([c.get("label") if isinstance(c, dict) else str(c) for c in columns])
	for row in result.get("result") or []:
		if isinstance(row, dict):
			writer.writerow([row.get(k) for k in keys])
		elif isinstance(row, (list, tuple)):
			writer.writerow(row)
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{frappe.scrub(report)}-{frappe.utils.now_datetime():%Y%m%d%H%M%S}.csv",
			"is_private": 1,
			"content": buf.getvalue(),
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": user,
			"type": "Alert",
			"subject": _("Your export of {0} is ready").format(report),
			"document_type": "File",
			"document_name": file.name,
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
