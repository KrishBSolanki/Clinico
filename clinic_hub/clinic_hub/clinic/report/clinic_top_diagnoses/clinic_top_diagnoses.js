// Copyright (c) 2026, Clinic Hub Contributors

frappe.query_reports["Clinic Top Diagnoses"] = {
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
		"fieldname": "practitioner",
		"label": "Practitioner",
		"fieldtype": "Link",
		"options": "Clinic Practitioner"
	},
	{
		"fieldname": "limit",
		"label": "Top N",
		"fieldtype": "Int",
		"default": 25
	}
],
};
