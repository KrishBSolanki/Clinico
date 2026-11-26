// Copyright (c) 2026, Clinic Hub Contributors

frappe.query_reports["Clinic Outstanding Payments"] = {
	filters: [
	{
		"fieldname": "company",
		"label": "Company",
		"fieldtype": "Link",
		"options": "Company"
	}
],
};
