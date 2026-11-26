// Copyright (c) 2026, Clinic Hub Contributors

frappe.query_reports["Clinic Daily Appointments"] = {
	filters: [
	{
		"fieldname": "date",
		"label": "Date",
		"fieldtype": "Date",
		"default": frappe.datetime.get_today(),
		"reqd": 1
	},
	{
		"fieldname": "practitioner",
		"label": "Practitioner",
		"fieldtype": "Link",
		"options": "Clinic Practitioner"
	},
	{
		"fieldname": "branch",
		"label": "Branch",
		"fieldtype": "Link",
		"options": "Branch"
	},
	{
		"fieldname": "status",
		"label": "Status",
		"fieldtype": "Select",
		"options": "\\nScheduled\\nConfirmed\\nChecked In\\nIn Consultation\\nCompleted\\nCancelled\\nNo Show"
	}
],
};
