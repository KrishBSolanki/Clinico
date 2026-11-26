"""Master UI Panel: validation, contrast, merge order, caching (rule 11), versions and rollback."""

import json

import frappe

from clinic_hub.exceptions import InvalidThemeError
from clinic_hub.services import ui_config
from clinic_hub.tests.integration.utils import ClinicTestCase, make_user


def preset(name, scope="Role", role=None, branch=None, light=None, active=1):
	if frappe.db.exists("Clinic UI Preset", name):
		frappe.delete_doc("Clinic UI Preset", name, force=True)
	return frappe.get_doc(
		{
			"doctype": "Clinic UI Preset",
			"preset_name": name,
			"scope": scope,
			"role": role,
			"branch": branch,
			"is_active": active,
			"theme_tokens": json.dumps({"light": light or {}}),
		}
	).insert()


class TestUIConfig(ClinicTestCase):
	def test_rejects_low_contrast_with_suggestion(self):
		with self.assertRaises(InvalidThemeError) as ctx:
			preset("_Low Contrast", light={"text": "#EEEEEE"})
		self.assertIn("Suggested fix", str(ctx.exception))

	def test_rejects_unknown_token_and_css(self):
		with self.assertRaises(InvalidThemeError):
			preset("_Bad Token", light={"glow": "#000000"})
		with self.assertRaises(InvalidThemeError):
			frappe.get_doc(
				{
					"doctype": "Clinic UI Preset",
					"preset_name": "_CSS",
					"scope": "Role",
					"role": "Doctor",
					"theme_tokens": json.dumps({"css": "body{}"}),
				}
			).insert()

	def test_merge_order_role_over_global_and_cache_invalidation(self):
		frappe.set_user("Administrator")
		before = ui_config.get_config(user="Administrator")["tokens"]["light"]["primary"]
		p = preset("_Admin Role", role="System Manager", light={"primary": "#123456"})
		cfg = ui_config.get_config(user="Administrator")
		self.assertEqual(cfg["tokens"]["light"]["primary"], "#123456")
		self.assertIn("on_primary", cfg["tokens"]["light"])
		p.theme_tokens = json.dumps({"light": {"primary": "#234567"}})
		p.save()
		self.assertEqual(ui_config.get_config(user="Administrator")["tokens"]["light"]["primary"], "#234567")
		p.is_active = 0
		p.save()
		self.assertEqual(ui_config.get_config(user="Administrator")["tokens"]["light"]["primary"], before)

	def test_versions_and_rollback(self):
		p = preset("_Versioned", role="Nurse", light={"primary": "#0F6B63"})
		p.theme_tokens = json.dumps({"light": {"primary": "#1F5FBF"}})
		p.save()
		self.assertEqual(frappe.db.count("Clinic UI Preset Version", {"preset": p.name}), 2)
		ui_config.rollback(p.name, 1)
		p.reload()
		self.assertEqual(json.loads(p.theme_tokens)["light"]["primary"], "#0F6B63")
		self.assertEqual(p.version_number, 3)

	def test_single_active_per_scope(self):
		a = preset("_Scope A", role="Pharmacist", light={"primary": "#0F6B63"})
		preset("_Scope B", role="Pharmacist", light={"primary": "#1F5FBF"})
		self.assertEqual(frappe.db.get_value("Clinic UI Preset", a.name, "is_active"), 0)

	def test_export_import_roundtrip(self):
		p = preset("_Export", role="Lab Technician", light={"accent": "#B4471C"})
		data = ui_config.export_preset(p)
		data["preset_name"] = "_Imported"
		if frappe.db.exists("Clinic UI Preset", "_Imported"):
			frappe.delete_doc("Clinic UI Preset", "_Imported", force=True)
		name = ui_config.import_preset(data)
		self.assertEqual(
			json.loads(frappe.db.get_value("Clinic UI Preset", name, "theme_tokens"))["light"]["accent"],
			"#B4471C",
		)

	def test_only_admin_can_write(self):
		user = make_user("rec.ui@example.com", ["Receptionist"])
		frappe.set_user(user)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{"doctype": "Clinic UI Preset", "preset_name": "_Nope", "scope": "Global"}
			).insert()
		from clinic_hub.api.ui_config import validate_draft

		with self.assertRaises(frappe.PermissionError):
			validate_draft({"tokens": {}})
		# but every user can read the merged config
		from clinic_hub.api.ui_config import get_ui_config

		self.assertIn("tokens", get_ui_config())
