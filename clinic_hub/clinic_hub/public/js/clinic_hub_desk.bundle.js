// Desk helpers: every Clinic doctype form gets an "Open in Clinic UI" link.
const CLINIC_ROUTES = {
	"Clinic Patient": (n) => `/clinic/patients/${encodeURIComponent(n)}`,
	"Clinic Appointment": (n) => `/clinic/appointments?open=${encodeURIComponent(n)}`,
	"Clinic Encounter": (n) => `/clinic/consult/${encodeURIComponent(n)}`,
	"Clinic Queue Token": () => `/clinic/reception`,
	"Clinic Lab Order": (n) => `/clinic/lab?order=${encodeURIComponent(n)}`,
	"Clinic Lab Result": (n) => `/clinic/lab?result=${encodeURIComponent(n)}`,
	"Clinic Dispense": () => `/clinic/pharmacy`,
	"Clinic Practitioner": () => `/clinic/appointments`,
	"Clinic Practitioner Schedule": () => `/clinic/appointments`,
	"Clinic Service": () => `/clinic/settings`,
	"Clinic Department": () => `/clinic/settings`,
	"Clinic Room": () => `/clinic/settings`,
	"Clinic Package": () => `/clinic/billing`,
	"Clinic Package Usage": () => `/clinic/billing`,
	"Clinic Payout Entry": () => `/clinic/billing`,
	"Clinic Feedback": () => `/clinic/reports`,
	"Clinic Settings": () => `/clinic/settings`,
	"Clinic UI Preset": (n) => `/clinic/master-ui?preset=${encodeURIComponent(n)}`,
	"Clinic UI Settings": () => `/clinic/master-ui`,
};

Object.entries(CLINIC_ROUTES).forEach(([doctype, route]) => {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			const url = () => route(frm.doc.name);
			const open = () => window.open(url(), "_blank", "noopener");
			if (frm.sidebar && typeof frm.sidebar.add_user_action === "function") {
				if (!frm.sidebar.__clinic_link) {
					frm.sidebar.__clinic_link = frm.sidebar.add_user_action(__("Open in Clinic UI"), open);
				}
			} else {
				frm.add_custom_button(__("Open in Clinic UI"), open);
			}
		},
	});
});
