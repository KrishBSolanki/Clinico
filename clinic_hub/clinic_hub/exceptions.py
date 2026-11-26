"""Error types with stable codes. The SPA maps `exc_type` in the JSON error response to a code."""

import frappe


class ClinicError(frappe.ValidationError):
	code = "CLINIC_ERROR"
	http_status_code = 417


class SlotConflictError(ClinicError):
	code = "SLOT_CONFLICT"
	http_status_code = 409


class StaleDocumentError(ClinicError):
	code = "STALE_DOCUMENT"
	http_status_code = 409


class InvalidTransitionError(ClinicError):
	code = "INVALID_TRANSITION"


class PractitionerInactiveError(ClinicError):
	code = "PRACTITIONER_INACTIVE"


class OutsideScheduleError(ClinicError):
	code = "OUTSIDE_SCHEDULE"


class DuplicatePatientError(ClinicError):
	code = "DUPLICATE_PATIENT"
	http_status_code = 409


class LinkedRecordsError(ClinicError):
	code = "HAS_LINKED_RECORDS"


class PackageUnavailableError(ClinicError):
	code = "PACKAGE_UNAVAILABLE"


class ExpiredBatchError(ClinicError):
	code = "EXPIRED_BATCH"


class InvalidThemeError(ClinicError):
	code = "INVALID_THEME"


class FeatureDisabledError(ClinicError):
	code = "FEATURE_DISABLED"
	http_status_code = 403
