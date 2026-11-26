// Copyright (c) 2026, Clinic Hub Contributors

frappe.query_reports["Clinic Revenue Analysis"] = {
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
		"fieldname": "group_by",
		"label": "Group By",
		"fieldtype": "Select",
		"options": "Practitioner\\nService\\nDepartment",
		"default": "Practitioner"
	},
	{
		"fieldname": "company",
		"label": "Company",
		"fieldtype": "Link",
		"options": "Company"
	}
],
};
