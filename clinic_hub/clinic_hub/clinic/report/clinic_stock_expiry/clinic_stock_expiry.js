// Copyright (c) 2026, Clinic Hub Contributors

frappe.query_reports["Clinic Stock Expiry"] = {
	filters: [
	{
		"fieldname": "days",
		"label": "Expiring within (days)",
		"fieldtype": "Int",
		"default": 30
	}
],
};
