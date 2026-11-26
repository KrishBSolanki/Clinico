// Copyright (c) 2026, Clinic Hub Contributors

frappe.query_reports["Clinic No Show and Cancellation"] = {
	filters: [
	{
		"fieldname": "from_date",
		"label": "From",
		"fieldtype": "Date",
		"reqd": 1
	},
	{
		"fieldname": "to_date",
		"label": "To",
		"fieldtype": "Date",
		"reqd": 1
	},
	{
		"fieldname": "branch",
		"label": "Branch",
		"fieldtype": "Link",
		"options": "Branch"
	}
],
};
