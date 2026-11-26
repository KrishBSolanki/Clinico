import unittest

from clinic_hub.services import theme


class TestTheme(unittest.TestCase):
	def test_hex(self):
		self.assertEqual(theme.normalize_hex("#abc"), "#AABBCC")
		self.assertIsNone(theme.normalize_hex("red"))
		self.assertIsNone(theme.normalize_hex("url(javascript:1)"))

	def test_contrast(self):
		self.assertEqual(theme.contrast_ratio("#000000", "#FFFFFF"), 21.0)
		fixed = theme.suggest_accessible("#AAAAAA", "#FFFFFF")
		self.assertGreaterEqual(theme.contrast_ratio(fixed, "#FFFFFF"), 4.5)
		fixed_dark = theme.suggest_accessible("#444444", "#111111")
		self.assertGreaterEqual(theme.contrast_ratio(fixed_dark, "#111111"), 4.5)

	def test_defaults_are_accessible(self):
		_clean, result = theme.validate_layer(theme.load_defaults_layer())
		self.assertTrue(result.ok, result.as_dict())

	def test_rejects_bad_input(self):
		_clean, result = theme.validate_layer(
			{"tokens": {"light": {"text": "#EEEEEE", "glow": "#fff"}}, "css": "body{}"}
		)
		self.assertFalse(result.ok)
		self.assertTrue(any("css" in e for e in result.errors))
		self.assertTrue(any("glow" in e for e in result.errors))
		self.assertEqual(result.contrast[0]["token"], "text")
		self.assertIn("suggestion", result.contrast[0])

	def test_typography_shape_layout(self):
		_clean, result = theme.validate_layer(
			{
				"typography": {"heading_font": "Comic", "base_size": 40},
				"shape": {"shadow": "xl"},
				"layout": {"landing": {"Doctor": "javascript:alert(1)"}},
			}
		)
		self.assertEqual(len(result.errors), 4, result.errors)
		_clean, result = theme.validate_layer(
			{"typography": {"heading_font": "Brand Sans"}}, uploaded_fonts=("Brand Sans",)
		)
		self.assertTrue(result.ok)

	def test_merge_order_and_roles(self):
		defaults = theme.load_defaults()
		g = {"tokens": {"light": {"primary": "#111111"}}, "hidden": {"menu": ["lab"]}}
		b = {"tokens": {"light": {"primary": "#222222"}}}
		r = {"tokens": {"light": {"primary": "#333333"}}, "hidden": {"menu": ["pharmacy"]}}
		merged = theme.merge_layers([g, b, r], defaults)
		self.assertEqual(merged["tokens"]["light"]["primary"], "#333333")
		self.assertEqual(merged["tokens"]["light"]["surface"], defaults["tokens"]["light"]["surface"])
		self.assertEqual(merged["hidden"]["menu"], ["lab", "pharmacy"])
		resolved = theme.resolve_for_roles(merged, ["Doctor"])
		self.assertEqual(resolved["layout"]["landing_route"], "/consult")
		self.assertNotIn("revenue", [w["widget"] for w in resolved["widgets"]])
		derived = theme.derive(resolved)
		self.assertIn("on_primary", derived["tokens"]["light"])
		self.assertEqual(theme.css_variables(derived)["--c-primary"], "51 51 51")


class TestSuggestionCoversAllBackgrounds(unittest.TestCase):
	def test_fix_passes_on_every_surface(self):
		_clean, result = theme.validate_layer({"tokens": {"light": {"text": "#EEEEEE"}}})
		suggestion = result.contrast[0]["suggestion"]
		layer = {"tokens": {"light": {"text": suggestion}}}
		_clean, again = theme.validate_layer(layer)
		self.assertEqual(again.contrast, [], again.contrast)
