# Master UI Panel: presets and tokens

The Clinic UI reads one merged config at startup from `clinic_hub.api.ui_config.get_ui_config`. The server builds it in five steps:

1. **Bundled defaults:** `clinic_hub/services/ui_defaults.json`. The SPA also bundles this file as its fallback, so it is never unstyled.
2. **Global preset:** the one active preset with scope Global (`Clinic UI Settings.active_preset`).
3. **Branch preset:** the active preset for the user's selected branch.
4. **Role presets:** active presets for each of the user's roles, oldest first.
5. **User preference:** colour mode and density from `Clinic UI User Preference`, if the UI settings allow them.

In each step, objects merge key by key and `widgets` replaces the list. The `hidden` lists are combined across steps. The result is cached per branch, role set and language, and the cache is cleared on every preset save.

The SPA writes the tokens to CSS custom properties on `<html>`, and components use only those variables, through Tailwind. When a preset is saved, the server publishes `clinic_ui_updated` and open sessions re-apply the config without reloading.

## Preset document (`Clinic UI Preset`)

| Field | Type | Notes |
| --- | --- | --- |
| `preset_name` | Data | Unique name |
| `scope` | Global / Branch / Role | Only one preset can be active per scope target |
| `branch`, `role` | Link | Required for Branch and Role scope |
| `is_active` | Check | Activating a preset deactivates the others in the same scope |
| `activate_on` | Date | Scheduled activation, run by a daily job |
| `theme_tokens` | JSON | `{ light, dark, typography, shape }`, described below |
| `layout_options` | JSON | `{ nav_style, sidebar_default, dashboard_columns, landing }` |
| `clinic_name`, `logo_light`, `logo_dark`, `favicon`, `hero_image`, `print_header_image` | Data / Attach Image | PNG, JPG, WEBP or ICO only, 2 MB maximum, uploaded through Frappe |
| `widgets` | Table | widget, role (empty = all roles), enabled, position, width (1–4), height (1–3) |
| `label_overrides` | Table | source_label → target_label, with an optional language |
| `visibility_rules` | Table | role, target_type (Menu, Field or Action), target, hidden |
| `status_styles` | Table | status → colour and style (Soft, Solid or Outline) |
| `version_number` | Int | Incremented on every save |

Every save writes a `Clinic UI Preset Version` snapshot. Any snapshot can be restored with **Roll back**. Export and import use the same JSON shape (`api.ui_config.export_preset` / `import_preset`).

## Tokens

### Colours (`theme_tokens.light` and `theme_tokens.dark`)

| Token | Used for |
| --- | --- |
| `primary` | Brand colour: primary buttons, active navigation, focus ring |
| `secondary` | Avatars and secondary chips |
| `accent` | Highlights and the "now" line in the calendar |
| `background` | Page background |
| `surface` | Cards, dialogs and inputs |
| `text` | Body text |
| `muted` | Secondary text and labels |
| `border` | Rules and outlines |
| `success`, `warning`, `danger`, `info` | Status colours |

Values must be `#RGB` or `#RRGGBB`. On save they are normalised to upper-case `#RRGGBB`.

The server also derives `on_<token>` values (near-black or white, whichever reads better) for `primary`, `secondary`, `accent`, `success`, `warning`, `danger` and `info`.

The required contrast is **4.5:1** for `text` on `background`, `text` on `surface`, `muted` on `surface`, and `muted` on `background`. A preset that fails is rejected. The error names the failing pair and its ratio, and suggests one colour that passes against all of that token's backgrounds. The panel offers an **Auto-fix** button with the same suggestion.

### Typography (`theme_tokens.typography`)

| Key | Allowed values |
| --- | --- |
| `heading_font`, `body_font` | `system`, `humanist`, `geometric`, `classical`, `transitional`, `old-style`, `rounded`, `mono` (system font stacks, so nothing loads from a CDN), or the name of an uploaded `Clinic UI Font` (WOFF2 only, 500 KB maximum) |
| `base_size` | 12–20 (px) |
| `scale` | 1.05–1.6 (modular type scale) |
| `weight_regular`, `weight_medium`, `weight_bold` | 300–900 |

### Shape (`theme_tokens.shape`)

| Key | Allowed values |
| --- | --- |
| `radius` | 0–24 (px) |
| `border_width` | 0–3 (px) |
| `shadow` | `none`, `sm`, `md`, `lg` |
| `density` | `compact`, `comfortable`, `spacious` (controls spacing, row height and touch target size) |

### Layout (`layout_options`)

| Key | Allowed values |
| --- | --- |
| `nav_style` | `rail` or `topbar` |
| `sidebar_default` | `expanded` or `collapsed` |
| `dashboard_columns` | 1–6 |
| `landing` | `{ "<Role>": "/route" }`, with routes matching `^/[a-z0-9-/]*$` |

**Widgets:** `appointments_today`, `queue`, `revenue`, `no_show_rate`, `low_stock`, `near_expiry`, `outstanding`, `new_patients`, `utilisation`, `lab_pending`, `upcoming`.

**Menu keys:** `dashboard`, `appointments`, `reception`, `patients`, `consult`, `billing`, `pharmacy`, `lab`, `reports`, `master-ui`, `settings`, `portal`.

## CSS variables written by the engine

| Variable | Source |
| --- | --- |
| `--c-<token>`, `--c-on-<token>` | Colours as space-separated RGB channels, so Tailwind can apply opacity: `rgb(var(--c-primary) / 0.1)` |
| `--font-heading`, `--font-body`, `--text-base`, `--type-scale`, `--weight-*` | Typography |
| `--radius`, `--border-width`, `--shadow`, `--shadow-pop` | Shape |
| `--space`, `--row-h`, `--touch` | Density |

## Security

- Only Clinic Admin (and System Manager) can write presets. This is enforced by DocPerm and by the `require_roles` check on every panel API.
- Free-form CSS is impossible. Unknown keys and token groups are rejected, labels must be plain text, and landing routes are validated.
- Uploaded images and fonts are checked for type and size on the server.
- Visibility rules only hide UI. Server permissions are unchanged.
