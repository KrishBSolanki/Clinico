"""Serves the Clinic UI single-page app at /clinic and /clinic/<path>."""

import frappe

from clinic_hub.api.session import boot

no_cache = 1


def get_context(context):
	data = boot()
	if frappe.session.user != "Guest":
		data["csrf_token"] = frappe.sessions.get_csrf_token()
	context.boot = data
	context.no_breadcrumbs = True
	return context
