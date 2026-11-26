"""Names shared by backend, fixtures and tests. Pure module (no frappe import)."""

ROLE_ADMIN = "Clinic Admin"
ROLE_RECEPTIONIST = "Receptionist"
ROLE_DOCTOR = "Doctor"
ROLE_NURSE = "Nurse"
ROLE_LAB = "Lab Technician"
ROLE_PHARMACIST = "Pharmacist"
ROLE_ACCOUNTANT = "Clinic Accountant"
ROLE_PORTAL = "Clinic Portal User"

DESK_ROLES = (
	ROLE_ADMIN,
	ROLE_RECEPTIONIST,
	ROLE_DOCTOR,
	ROLE_NURSE,
	ROLE_LAB,
	ROLE_PHARMACIST,
	ROLE_ACCOUNTANT,
)
ALL_ROLES = (*DESK_ROLES, ROLE_PORTAL)

# Appointment statuses (also the Workflow states)
SCHEDULED = "Scheduled"
CONFIRMED = "Confirmed"
CHECKED_IN = "Checked In"
IN_CONSULTATION = "In Consultation"
COMPLETED = "Completed"
CANCELLED = "Cancelled"
NO_SHOW = "No Show"

APPOINTMENT_STATUSES = (SCHEDULED, CONFIRMED, CHECKED_IN, IN_CONSULTATION, COMPLETED, CANCELLED, NO_SHOW)
INACTIVE_STATUSES = (CANCELLED, NO_SHOW)
ACTIVE_STATUSES = tuple(s for s in APPOINTMENT_STATUSES if s not in INACTIVE_STATUSES)

WORKFLOW_NAME = "Clinic Appointment Workflow"

# Realtime events
EVT_APPOINTMENT = "clinic_appointment_update"
EVT_QUEUE = "clinic_queue_update"
EVT_UI = "clinic_ui_updated"

# Cache keys
CACHE_UI = "clinic_hub:ui_config"
CACHE_SCHEDULE = "clinic_hub:schedule"
CACHE_HOLIDAYS = "clinic_hub:holidays"
