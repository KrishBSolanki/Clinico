"""Appointment state machine. Pure module.

The Frappe Workflow fixture (fixtures/workflow.json) is generated from TRANSITIONS,
and the controller re-checks every status change against it, so the rules hold even
if an administrator deactivates the workflow.
"""

from __future__ import annotations

from clinic_hub.constants import (
	CANCELLED,
	CHECKED_IN,
	COMPLETED,
	CONFIRMED,
	IN_CONSULTATION,
	NO_SHOW,
	ROLE_ADMIN,
	ROLE_DOCTOR,
	ROLE_NURSE,
	ROLE_PORTAL,
	ROLE_RECEPTIONIST,
	SCHEDULED,
)

# action -> (allowed from states, next state, roles)
TRANSITIONS: dict[str, tuple[tuple[str, ...], str, tuple[str, ...]]] = {
	"Confirm": ((SCHEDULED,), CONFIRMED, (ROLE_RECEPTIONIST, ROLE_ADMIN, ROLE_DOCTOR)),
	"Check In": ((SCHEDULED, CONFIRMED), CHECKED_IN, (ROLE_RECEPTIONIST, ROLE_NURSE, ROLE_ADMIN)),
	"Start Consultation": ((CHECKED_IN,), IN_CONSULTATION, (ROLE_DOCTOR, ROLE_ADMIN)),
	"Complete": ((CHECKED_IN, IN_CONSULTATION), COMPLETED, (ROLE_DOCTOR, ROLE_ADMIN)),
	"Cancel": (
		(SCHEDULED, CONFIRMED, CHECKED_IN),
		CANCELLED,
		(ROLE_RECEPTIONIST, ROLE_ADMIN, ROLE_DOCTOR, ROLE_PORTAL),
	),
	"Mark No Show": ((SCHEDULED, CONFIRMED), NO_SHOW, (ROLE_RECEPTIONIST, ROLE_ADMIN)),
	"Reopen": ((NO_SHOW,), SCHEDULED, (ROLE_ADMIN, ROLE_RECEPTIONIST)),
}

RESCHEDULABLE = (SCHEDULED, CONFIRMED)


def next_state(current: str, action: str) -> str | None:
	rule = TRANSITIONS.get(action)
	if not rule or current not in rule[0]:
		return None
	return rule[1]


def action_for(current: str, target: str) -> str | None:
	for action, (sources, dest, _roles) in TRANSITIONS.items():
		if dest == target and current in sources:
			return action
	return None


def is_valid_transition(current: str | None, target: str) -> bool:
	if not current or current == target:
		return True
	return action_for(current, target) is not None


def allowed_actions(current: str, roles: list[str] | set[str] | tuple[str, ...]) -> list[str]:
	role_set = set(roles)
	privileged = bool(role_set & {"System Manager", "Administrator"})
	return [
		action
		for action, (sources, _dest, allowed) in TRANSITIONS.items()
		if current in sources and (privileged or role_set & set(allowed))
	]


def workflow_transitions() -> list[dict]:
	"""Rows for the Frappe Workflow fixture (one row per state, action and role)."""
	rows = []
	for action, (sources, dest, roles) in TRANSITIONS.items():
		for src in sources:
			for role in roles:
				rows.append({"state": src, "action": action, "next_state": dest, "allowed": role})
	return rows
