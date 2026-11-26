"""Demo data: bench --site <site> execute clinic_hub.demo.create_demo_data

Creates departments, services, rooms, practitioners with schedules, lab templates,
patients and a spread of appointments. Idempotent: existing records are reused."""

from __future__ import annotations

import random

import frappe
from frappe.utils import add_days, nowdate

from clinic_hub.services import booking

DEPARTMENTS = ["General Medicine", "Paediatrics", "Dermatology"]
SERVICES = [
	("General Consultation", "Consultation", "General Medicine", 15, 500),
	("Paediatric Consultation", "Consultation", "Paediatrics", 20, 600),
	("Skin Consultation", "Consultation", "Dermatology", 20, 700),
	("Dressing", "Procedure", "General Medicine", 15, 300),
	("Complete Blood Count", "Lab", "General Medicine", 10, 350),
	("Late Cancellation Fee", "Other", None, 5, 200),
]
PRACTITIONERS = [
	("Dr. Asha Menon", "General Medicine", "Employee", 500, 0, "#0F6B63"),
	("Dr. Rohan Iyer", "Paediatrics", "Employee", 600, 200, "#5B5BD6"),
	("Dr. Kavya Shah", "Dermatology", "Visiting", 700, 300, "#B4471C"),
]
FIRST = [
	"Aarav",
	"Diya",
	"Vihaan",
	"Ananya",
	"Kabir",
	"Meera",
	"Arjun",
	"Isha",
	"Reyansh",
	"Sara",
	"Neel",
	"Tara",
]
LAST = ["Sharma", "Patel", "Nair", "Reddy", "Gupta", "Das", "Joshi", "Kulkarni"]


def _get_or_create(doctype: str, name: str, values: dict) -> str:
	if frappe.db.exists(doctype, name):
		return name
	return frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True).name


def create_demo_data(appointments: int = 18) -> dict:
	frappe.flags.clinic_mute = True
	random.seed(42)
	for d in DEPARTMENTS:
		_get_or_create("Clinic Department", d, {"department_name": d})
	for room in ["Room 1", "Room 2", "Room 3", "Procedure Room"]:
		_get_or_create(
			"Clinic Room",
			room,
			{
				"room_name": room,
				"room_type": "Procedure" if "Procedure" in room else "Consultation",
				"capacity": 1,
			},
		)
	for name, kind, dept, minutes, price in SERVICES:
		_get_or_create(
			"Clinic Service",
			name,
			{
				"service_name": name,
				"service_type": kind,
				"department": dept,
				"duration_minutes": minutes,
				"default_price": price,
			},
		)
	frappe.db.set_single_value("Clinic Settings", "cancellation_fee_service", "Late Cancellation Fee")

	_get_or_create(
		"Clinic Lab Test Template",
		"Complete Blood Count",
		{
			"test_name": "Complete Blood Count",
			"service": "Complete Blood Count",
			"sample_type": "Blood",
			"parameters": [
				{"parameter": "Haemoglobin", "uom": "g/dL", "normal_min": 12, "normal_max": 16},
				{"parameter": "WBC", "uom": "10^3/uL", "normal_min": 4, "normal_max": 11},
				{"parameter": "Platelets", "uom": "10^3/uL", "normal_min": 150, "normal_max": 450},
			],
		},
	)
	_get_or_create(
		"Clinic Prescription Template",
		"Common Cold",
		{
			"template_name": "Common Cold",
			"items": [
				{
					"drug_name": "Paracetamol 500 mg",
					"dosage": "1 tab",
					"frequency": "1-1-1",
					"duration": "3 days",
					"instructions": "After food",
				},
				{
					"drug_name": "Cetirizine 10 mg",
					"dosage": "1 tab",
					"frequency": "0-0-1",
					"duration": "5 days",
				},
			],
		},
	)

	rooms = ["Room 1", "Room 2", "Room 3"]
	practitioners = []
	for (name, dept, kind, fee, follow_up, color), room in zip(PRACTITIONERS, rooms, strict=True):
		existing = frappe.db.get_value("Clinic Practitioner", {"practitioner_name": name}, "name")
		if not existing:
			existing = (
				frappe.get_doc(
					{
						"doctype": "Clinic Practitioner",
						"practitioner_name": name,
						"department": dept,
						"practitioner_type": kind,
						"consultation_fee": fee,
						"follow_up_fee": follow_up,
						"follow_up_validity_days": 7,
						"calendar_color": color,
						"default_room": room,
						"qualification": "MBBS, MD",
						"registration_number": f"KMC-{random.randint(10000, 99999)}",
						"payout_rules": [
							{"payout_type": "Percentage", "value": 40 if kind == "Visiting" else 20}
						],
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		practitioners.append(existing)
		if not frappe.db.exists("Clinic Practitioner Schedule", {"practitioner": existing}):
			frappe.get_doc(
				{
					"doctype": "Clinic Practitioner Schedule",
					"practitioner": existing,
					"valid_from": add_days(nowdate(), -30),
					"slots": [
						{
							"weekday": day,
							"start_time": start,
							"end_time": end,
							"slot_minutes": 15,
							"room": room,
							"max_overbook": 1,
						}
						for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
						for start, end in (("09:00:00", "13:00:00"), ("14:00:00", "18:00:00"))
					],
					"breaks": [
						{"weekday": "All", "start_time": "11:00:00", "end_time": "11:15:00", "label": "Tea"}
					],
				}
			).insert(ignore_permissions=True)

	patients = []
	for i in range(12):
		first, last = FIRST[i], random.choice(LAST)
		mobile = f"98{random.randint(10000000, 99999999)}"
		existing = frappe.db.get_value("Clinic Patient", {"first_name": first, "last_name": last}, "name")
		if not existing:
			existing = (
				frappe.get_doc(
					{
						"doctype": "Clinic Patient",
						"first_name": first,
						"last_name": last,
						"gender": random.choice(["Male", "Female"])
						if frappe.db.exists("Gender", "Male")
						else None,
						"dob": add_days(nowdate(), -random.randint(2 * 365, 70 * 365)),
						"mobile": mobile,
						"city": "Bengaluru",
						"consent_data_use": 1,
						"consent_sms": 1,
						"allergies": [{"allergen": "Penicillin", "severity": "Moderate"}]
						if i % 4 == 0
						else [],
					}
				)
				.insert(ignore_permissions=True)
				.name
			)
		patients.append(existing)

	created = 0
	services = {
		"General Medicine": "General Consultation",
		"Paediatrics": "Paediatric Consultation",
		"Dermatology": "Skin Consultation",
	}
	for day_offset in range(0, 4):
		date = add_days(nowdate(), day_offset)
		for prac in practitioners:
			slots = [s for s in booking.get_slots(prac, date, date) if s.available]
			random.shuffle(slots)
			for slot in slots[: max(1, appointments // 12)]:
				dept = frappe.db.get_value("Clinic Practitioner", prac, "department")
				frappe.db.savepoint("clinic_demo")
				try:
					frappe.get_doc(
						{
							"doctype": "Clinic Appointment",
							"patient": random.choice(patients),
							"practitioner": prac,
							"service": services.get(dept),
							"appointment_date": date,
							"start_time": f"{slot.start}:00",
							"source": random.choice(["Reception", "Phone", "Portal"]),
						}
					).insert(ignore_permissions=True)
					created += 1
				except Exception:
					frappe.db.rollback(save_point="clinic_demo")
	frappe.db.commit()
	frappe.flags.clinic_mute = False
	return {"practitioners": len(practitioners), "patients": len(patients), "appointments": created}
