<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Btn from '@/components/Btn.vue'
import Field from '@/components/Field.vue'
import Icon from '@/components/Icon.vue'
import Modal from '@/components/Modal.vue'
import { Empty, Segmented } from '@/components/Bits'
import { ApiError, get, M, post, uploadFile } from '@/api/client'
import { applyTheme, badgeStyle } from '@/theme/engine'
import { applyFix, checkDraft, draftToConfig, emptyDraft, type PresetDraft } from '@/theme/preset'
import { contrastRatio, normalizeHex } from '@/theme/contrast'
import { useToast } from '@/stores/toast'
import { useUI } from '@/stores/ui'
import { t } from '@/i18n'

const toast = useToast()
const ui = useUI()
const route = useRoute()
const presets = ref<any[]>([])
const schema = ref<any>(null)
const draft = ref<PresetDraft | null>(null)
const saved = ref('')
const tab = ref('colors')
const mode = ref<'light' | 'dark'>('light')
const previewEl = ref<HTMLElement | null>(null)
const saving = ref(false)
const versions = ref<any[]>([])
const newOpen = ref(false)
const newName = ref('')
const dupName = ref('')
const dupOpen = ref(false)
const importEl = ref<HTMLInputElement | null>(null)
const scheduleDate = ref('')

const TABS = [
  { value: 'colors', label: 'Colours' },
  { value: 'type', label: 'Typography' },
  { value: 'shape', label: 'Shape' },
  { value: 'layout', label: 'Layout' },
  { value: 'widgets', label: 'Widgets' },
  { value: 'labels', label: 'Labels' },
  { value: 'visibility', label: 'Visibility' },
  { value: 'status', label: 'Status' },
  { value: 'branding', label: 'Branding' },
  { value: 'versions', label: 'Versions' },
]
const STATUSES = ['Scheduled', 'Confirmed', 'Checked In', 'In Consultation', 'Completed', 'Cancelled', 'No Show']

async function loadList() {
  presets.value = await get(M.ui('list_presets'))
}
async function open(name: string) {
  const data = await get<PresetDraft>(M.ui('get_preset'), { name })
  data.theme_tokens = data.theme_tokens || {}
  data.theme_tokens.light ||= {}
  data.theme_tokens.dark ||= {}
  data.theme_tokens.typography ||= {}
  data.theme_tokens.shape ||= {}
  data.layout_options ||= {}
  data.layout_options.landing ||= { ...ui.config.layout.landing }
  data.status_styles ||= []
  for (const st of STATUSES) {
    if (!data.status_styles.some((x) => x.status === st)) {
      const base = ui.config.status_styles[st] || { color: '#5E5A53', style: 'soft' }
      data.status_styles.push({
        status: st,
        color: base.color,
        style: base.style[0].toUpperCase() + base.style.slice(1),
      })
    }
  }
  draft.value = data
  saved.value = JSON.stringify(data)
  versions.value = []
  if (tab.value === 'versions') loadVersions()
}
onMounted(async () => {
  try {
    ;[schema.value] = await Promise.all([get(M.ui('schema')), loadList()])
    const first =
      (route.query.preset as string) ||
      presets.value.find((p) => p.is_active && p.scope === 'Global')?.name ||
      presets.value[0]?.name
    if (first) await open(first)
  } catch (e) {
    toast.error(e)
  }
})

const dirty = computed(() => !!draft.value && JSON.stringify(draft.value) !== saved.value)
const check = computed(() => (draft.value ? checkDraft(draft.value) : { errors: [], contrast: [] }))
const previewConfig = computed(() => (draft.value ? draftToConfig(draft.value, ui.config) : ui.config))

// Live preview: CSS variables applied to the preview pane only, never the app.
watch(
  [previewConfig, mode, previewEl],
  async () => {
    await nextTick()
    if (previewEl.value) applyTheme(previewConfig.value, previewEl.value, mode.value)
  },
  { deep: true, immediate: true },
)

const palette = computed(() => (draft.value ? previewConfig.value.tokens[mode.value] : {}))
function setColor(key: string, value: string) {
  if (!draft.value) return
  draft.value.theme_tokens[mode.value] = { ...(draft.value.theme_tokens[mode.value] || {}), [key]: value }
}
function ratioFor(key: string): number | null {
  const pairs: Record<string, string> = { text: 'surface', muted: 'surface', primary: 'surface', danger: 'surface' }
  const bg = pairs[key]
  const fg = normalizeHex(palette.value[key])
  const b = bg ? normalizeHex(palette.value[bg]) : null
  return fg && b ? contrastRatio(fg, b) : null
}

async function save() {
  if (!draft.value) return
  if (check.value.errors.length) return toast.push(check.value.errors.join('\n'), 'danger')
  if (check.value.contrast.length) return toast.push(t('Fix the contrast warnings first (use Auto-fix).'), 'warning')
  saving.value = true
  try {
    const res = await post<PresetDraft>(M.ui('save_preset'), { data: draft.value, modified: draft.value.modified })
    await open(res.name || res.preset_name)
    await loadList()
    toast.success(t('Saved version {0}. Open sessions update live.', res.version_number))
  } catch (e) {
    toast.error(e)
    if (e instanceof ApiError && e.code === 'STALE_DOCUMENT') await open(draft.value.preset_name)
  } finally {
    saving.value = false
  }
}
async function createPreset() {
  const d = emptyDraft(newName.value.trim())
  d.scope = 'Global'
  d.is_active = 0
  try {
    const res = await post(M.ui('save_preset'), { data: d })
    newOpen.value = false
    await loadList()
    await open(res.name)
  } catch (e) {
    toast.error(e)
  }
}
async function action(method: string, params: Record<string, unknown>, message: string) {
  try {
    const res = await post(M.ui(method), params)
    await loadList()
    await open(res?.name || (params.name as string))
    toast.success(message)
  } catch (e) {
    toast.error(e)
  }
}
async function duplicate() {
  if (!draft.value) return
  await action('duplicate_preset', { name: draft.value.preset_name, new_name: dupName.value.trim() }, t('Duplicated'))
  dupOpen.value = false
}
async function exportJson() {
  if (!draft.value) return
  const data = await get(M.ui('export_preset'), { name: draft.value.preset_name })
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `${draft.value.preset_name}.preset.json`
  a.click()
  URL.revokeObjectURL(a.href)
}
async function importJson(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file) return
  if (file.size > 256 * 1024) return toast.push(t('Preset files must be under 256 KB'), 'danger')
  try {
    const data = JSON.parse(await file.text())
    const exists = presets.value.some((p) => p.name === data.preset_name)
    await action(
      'import_preset',
      { data, overwrite: exists && window.confirm(t('Overwrite existing preset {0}?', data.preset_name)) ? 1 : 0 },
      t('Imported'),
    )
  } catch (err) {
    toast.error(err instanceof SyntaxError ? new Error(t('That file is not valid JSON')) : err)
  } finally {
    if (importEl.value) importEl.value.value = ''
  }
}
async function loadVersions() {
  if (draft.value) versions.value = await get(M.ui('list_versions'), { name: draft.value.preset_name })
}
watch(tab, (v) => v === 'versions' && loadVersions())

async function upload(field: keyof PresetDraft, e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0]
  if (!file || !draft.value) return
  try {
    const url = await uploadFile(file, { accept: /\.(png|jpe?g|webp|ico)$/i, maxBytes: 2 * 1024 * 1024 })
    ;(draft.value as any)[field] = url
  } catch (err) {
    toast.error(err)
  }
}
function moveWidget(i: number, dir: -1 | 1) {
  const list = draft.value!.widgets
  const j = i + dir
  if (j < 0 || j >= list.length) return
  ;[list[i], list[j]] = [list[j], list[i]]
  list.forEach((w, idx) => (w.position = idx + 1))
}
function seedWidgets() {
  draft.value!.widgets = ui.config.widgets.map((w, i) => ({
    widget: w.widget,
    role: w.roles[0] || null,
    enabled: 1,
    position: i + 1,
    width: w.width,
    height: w.height,
  }))
}
function askReset() {
  if (draft.value && window.confirm(t('Reset this preset to the bundled defaults?')))
    action('reset_preset', { name: draft.value.preset_name }, t('Reset to defaults'))
}
const sampleRows = [
  { time: '09:00', name: 'Aarav Sharma', status: 'Checked In' },
  { time: '09:15', name: 'Diya Patel', status: 'Confirmed' },
  { time: '09:30', name: 'Kabir Nair', status: 'In Consultation' },
  { time: '09:45', name: 'Meera Das', status: 'No Show' },
]
function openNew() {
  newName.value = ''
  newOpen.value = true
}
function openDuplicate() {
  dupName.value = (draft.value?.preset_name || '') + ' copy'
  dupOpen.value = true
}
</script>

<template>
  <div class="grid gap-5 2xl:grid-cols-[15rem_minmax(0,1fr)_26rem] xl:grid-cols-[15rem_minmax(0,1fr)]">
    <!-- Presets -->
    <aside class="ch-card h-fit p-3" :aria-label="t('Presets')">
      <div class="mb-2 flex items-center justify-between px-1">
        <h1 class="text-lg">{{ t('Master UI') }}</h1>
        <Btn size="sm" variant="ghost" icon="plus" :label="t('New preset')" data-testid="new-preset" @click="openNew" />
      </div>
      <ul class="space-y-0.5">
        <li v-for="p in presets" :key="p.name">
          <button
            class="flex w-full items-center gap-2 rounded-sm px-2 py-2 text-left text-sm"
            :class="draft?.preset_name === p.name ? 'bg-primary/10 text-primary' : 'hover:bg-text/5'"
            @click="open(p.name)"
          >
            <span
              class="h-2 w-2 rounded-full"
              :class="p.is_active ? 'bg-success' : 'bg-border'"
              :aria-label="p.is_active ? t('Active') : t('Inactive')"
            />
            <span class="min-w-0 flex-1 truncate">{{ p.name }}</span>
            <span class="text-xs text-muted"
              >{{ t(p.scope) }}{{ p.role ? ' · ' + p.role : p.branch ? ' · ' + p.branch : '' }}</span
            >
          </button>
        </li>
      </ul>
      <div class="mt-3 border-t border-border pt-3">
        <input
          ref="importEl"
          type="file"
          accept="application/json,.json"
          class="ch-sr"
          :aria-label="t('Import preset JSON')"
          @change="importJson"
        />
        <Btn size="sm" variant="ghost" icon="upload" @click="importEl?.click()">{{ t('Import JSON') }}</Btn>
      </div>
    </aside>

    <!-- Editor -->
    <section v-if="!draft" class="ch-card"><Empty icon="palette" :title="t('Select or create a preset')" /></section>
    <section v-else class="min-w-0 space-y-4" :aria-label="t('Preset editor')">
      <header class="ch-card flex flex-wrap items-center gap-2 p-3">
        <div class="mr-auto min-w-0">
          <h2 class="truncate text-lg">
            {{ draft.preset_name }} <span class="text-sm text-muted">v{{ draft.version_number }}</span>
          </h2>
          <p class="text-xs text-muted">
            {{ draft.is_active ? t('Active') : t('Inactive')
            }}<template v-if="draft.activate_on"> · {{ t('activates {0}', draft.activate_on) }}</template
            ><template v-if="dirty">
              · <span class="text-warning">{{ t('unsaved changes') }}</span></template
            >
          </p>
        </div>
        <Btn size="sm" variant="ghost" icon="copy" @click="openDuplicate">{{ t('Duplicate') }}</Btn>
        <Btn size="sm" variant="ghost" icon="download" @click="exportJson">{{ t('Export') }}</Btn>
        <Btn size="sm" variant="ghost" icon="undo" @click="askReset">{{ t('Reset') }}</Btn>
        <Btn
          v-if="!draft.is_active"
          size="sm"
          icon="check"
          @click="action('activate_preset', { name: draft.preset_name }, t('Activated'))"
          >{{ t('Activate') }}</Btn
        >
        <Btn variant="primary" :loading="saving" :disabled="!dirty" data-testid="save-preset" @click="save">{{
          t('Save')
        }}</Btn>
      </header>

      <div class="ch-card grid gap-3 p-4 sm:grid-cols-4">
        <Field
          v-model="draft.scope"
          as="select"
          :label="t('Scope')"
          :options="['Global', 'Branch', 'Role'].map((s) => ({ value: s, label: t(s) }))"
        />
        <Field
          v-if="draft.scope === 'Branch'"
          v-model="draft.branch"
          as="select"
          :label="t('Branch')"
          :options="schema?.branches || []"
        />
        <Field
          v-if="draft.scope === 'Role'"
          v-model="draft.role"
          as="select"
          :label="t('Role')"
          :options="schema?.roles || []"
        />
        <Field v-model="draft.description" class="sm:col-span-2" :label="t('Description')" />
        <div class="flex items-end gap-2">
          <Field v-model="scheduleDate" type="date" :label="t('Schedule activation')" />
          <Btn
            size="sm"
            :disabled="!scheduleDate"
            @click="action('schedule_preset', { name: draft.preset_name, activate_on: scheduleDate }, t('Scheduled'))"
            >{{ t('Set') }}</Btn
          >
        </div>
      </div>

      <div class="overflow-x-auto">
        <Segmented
          v-model="tab"
          :label="t('Settings group')"
          :options="TABS.map((x) => ({ value: x.value, label: t(x.label) }))"
        />
      </div>

      <div
        v-if="check.contrast.length || check.errors.length"
        role="alert"
        class="rounded border border-warning/50 bg-warning/10 p-3 text-sm"
      >
        <p v-for="e in check.errors" :key="e" class="text-danger">{{ e }}</p>
        <div
          v-for="c in check.contrast"
          :key="c.mode + c.token + c.against"
          class="flex flex-wrap items-center gap-2 py-0.5"
        >
          <Icon name="alert" :size="15" />
          <span>{{
            t('{0} mode: {1} on {2} is {3}:1 (needs {4}:1).', t(c.mode), c.token, c.against, c.ratio, c.required)
          }}</span>
          <span
            class="inline-block h-4 w-4 rounded-sm border border-border"
            :style="{ background: c.suggestion }"
            aria-hidden="true"
          />
          <Btn size="sm" variant="outline" data-testid="autofix" @click="applyFix(draft!, c)">{{
            t('Auto-fix to {0}', c.suggestion)
          }}</Btn>
        </div>
      </div>

      <div class="ch-card p-4">
        <!-- Colours -->
        <div v-if="tab === 'colors'">
          <div class="mb-4 flex items-center gap-3">
            <Segmented
              v-model="mode"
              :label="t('Mode')"
              :options="[
                { value: 'light', label: t('Light') },
                { value: 'dark', label: t('Dark') },
              ]"
            />
            <span class="text-sm text-muted">{{ t('Text tokens must reach 4.5:1 on surfaces.') }}</span>
          </div>
          <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div
              v-for="key in schema?.color_keys || []"
              :key="key"
              class="flex items-center gap-3 rounded border border-border p-2"
            >
              <input
                type="color"
                class="h-10 w-12 cursor-pointer rounded-sm border border-border bg-transparent"
                :value="normalizeHex(palette[key]) || '#000000'"
                :aria-label="t('{0} colour ({1})', key, mode)"
                :data-testid="`token-${mode}-${key}`"
                @input="setColor(key, ($event.target as HTMLInputElement).value.toUpperCase())"
              />
              <div class="min-w-0 flex-1">
                <p class="text-sm font-medium capitalize">{{ t(key) }}</p>
                <input
                  class="w-full bg-transparent font-mono text-xs text-muted"
                  :value="palette[key]"
                  :aria-label="t('{0} hex value', key)"
                  @change="setColor(key, ($event.target as HTMLInputElement).value)"
                />
              </div>
              <span
                v-if="ratioFor(key) !== null"
                class="text-xs tabular-nums"
                :class="(ratioFor(key) || 0) >= 4.5 ? 'text-success' : 'text-danger'"
                >{{ ratioFor(key) }}:1</span
              >
            </div>
          </div>
        </div>
        <!-- Typography -->
        <div v-else-if="tab === 'type'" class="grid gap-4 sm:grid-cols-3">
          <Field
            v-model="draft.theme_tokens.typography!.heading_font"
            as="select"
            :label="t('Heading font')"
            :options="[...(schema?.fonts || []), ...(schema?.uploaded_fonts || [])]"
          />
          <Field
            v-model="draft.theme_tokens.typography!.body_font"
            as="select"
            :label="t('Body font')"
            :options="[...(schema?.fonts || []), ...(schema?.uploaded_fonts || [])]"
          />
          <Field
            v-model.number="draft.theme_tokens.typography!.base_size"
            type="number"
            :label="t('Base size (12–20 px)')"
          />
          <Field
            v-model.number="draft.theme_tokens.typography!.scale"
            type="number"
            :label="t('Type scale (1.05–1.6)')"
          />
          <Field
            v-model.number="draft.theme_tokens.typography!.weight_regular"
            type="number"
            :label="t('Regular weight')"
          />
          <Field v-model.number="draft.theme_tokens.typography!.weight_bold" type="number" :label="t('Bold weight')" />
          <p class="text-sm text-muted sm:col-span-3">
            {{ t('Upload WOFF2 fonts as Clinic UI Font records in Desk; they appear in these lists after upload.') }}
          </p>
        </div>
        <!-- Shape -->
        <div v-else-if="tab === 'shape'" class="grid gap-4 sm:grid-cols-4">
          <Field v-model.number="draft.theme_tokens.shape!.radius" type="number" :label="t('Corner radius (0–24)')" />
          <Field
            v-model.number="draft.theme_tokens.shape!.border_width"
            type="number"
            :label="t('Border width (0–3)')"
          />
          <Field
            v-model="draft.theme_tokens.shape!.shadow"
            as="select"
            :label="t('Shadow')"
            :options="schema?.shadows || []"
          />
          <Field
            v-model="draft.theme_tokens.shape!.density"
            as="select"
            :label="t('Density')"
            :options="schema?.densities || []"
          />
        </div>
        <!-- Layout -->
        <div v-else-if="tab === 'layout'" class="space-y-4">
          <div class="grid gap-4 sm:grid-cols-3">
            <Field
              v-model="draft.layout_options.nav_style"
              as="select"
              :label="t('Navigation')"
              :options="[
                { value: 'rail', label: t('Left rail') },
                { value: 'topbar', label: t('Top bar') },
              ]"
            />
            <Field
              v-model="draft.layout_options.sidebar_default"
              as="select"
              :label="t('Sidebar default')"
              :options="[
                { value: 'expanded', label: t('Expanded') },
                { value: 'collapsed', label: t('Collapsed') },
              ]"
            />
            <Field
              v-model.number="draft.layout_options.dashboard_columns"
              type="number"
              :label="t('Dashboard columns (1–6)')"
            />
          </div>
          <h3 class="ch-label">{{ t('Landing page per role') }}</h3>
          <div class="grid gap-2 sm:grid-cols-2">
            <div v-for="(_r, role) in draft.layout_options.landing" :key="role" class="flex items-center gap-2">
              <span class="w-40 text-sm">{{ role }}</span>
              <input
                v-model="draft.layout_options.landing[role]"
                class="ch-input h-9"
                :aria-label="t('Landing route for {0}', role)"
              />
            </div>
          </div>
        </div>
        <!-- Widgets -->
        <div v-else-if="tab === 'widgets'">
          <div class="mb-3 flex items-center justify-between">
            <p class="text-sm text-muted">
              {{ t('Enable, reorder and resize dashboard widgets. Role-specific rows override generic ones.') }}
            </p>
            <Btn size="sm" @click="seedWidgets">{{ t('Load current') }}</Btn>
          </div>
          <table class="ch-table">
            <thead>
              <tr>
                <th>{{ t('Order') }}</th>
                <th>{{ t('Widget') }}</th>
                <th>{{ t('Role') }}</th>
                <th>{{ t('On') }}</th>
                <th>{{ t('Width') }}</th>
                <th>{{ t('Height') }}</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(w, i) in draft.widgets" :key="i">
                <td class="whitespace-nowrap">
                  <Btn
                    size="sm"
                    variant="quiet"
                    icon="left"
                    class="rotate-90"
                    :label="t('Move up')"
                    @click="moveWidget(i, -1)"
                  /><Btn
                    size="sm"
                    variant="quiet"
                    icon="right"
                    class="rotate-90"
                    :label="t('Move down')"
                    @click="moveWidget(i, 1)"
                  />
                </td>
                <td>
                  <select v-model="w.widget" class="ch-input h-9" :aria-label="t('Widget')">
                    <option v-for="x in schema?.widgets || []" :key="x" :value="x">{{ x }}</option>
                  </select>
                </td>
                <td>
                  <select v-model="w.role" class="ch-input h-9" :aria-label="t('Role')">
                    <option :value="null">{{ t('All') }}</option>
                    <option v-for="r in schema?.roles || []" :key="r" :value="r">{{ r }}</option>
                  </select>
                </td>
                <td>
                  <input
                    v-model="w.enabled"
                    type="checkbox"
                    :true-value="1"
                    :false-value="0"
                    :aria-label="t('Enabled')"
                  />
                </td>
                <td>
                  <select v-model.number="w.width" class="ch-input h-9 w-16" :aria-label="t('Width')">
                    <option v-for="n in 4" :key="n" :value="n">{{ n }}</option>
                  </select>
                </td>
                <td>
                  <select v-model.number="w.height" class="ch-input h-9 w-16" :aria-label="t('Height')">
                    <option v-for="n in 3" :key="n" :value="n">{{ n }}</option>
                  </select>
                </td>
                <td>
                  <Btn
                    size="sm"
                    variant="quiet"
                    icon="trash"
                    :label="t('Remove')"
                    @click="draft.widgets.splice(i, 1)"
                  />
                </td>
              </tr>
            </tbody>
          </table>
          <Btn
            class="mt-2"
            size="sm"
            icon="plus"
            @click="
              draft.widgets.push({
                widget: 'appointments_today',
                role: null,
                enabled: 1,
                position: draft.widgets.length + 1,
                width: 1,
                height: 1,
              })
            "
            >{{ t('Add widget') }}</Btn
          >
        </div>
        <!-- Labels -->
        <div v-else-if="tab === 'labels'">
          <p class="mb-3 text-sm text-muted">
            {{ t('Rename common terms everywhere in the Clinic UI, e.g. Patient → Client.') }}
          </p>
          <div v-for="(l, i) in draft.label_overrides" :key="i" class="mb-2 grid grid-cols-[1fr_1fr_auto] gap-2">
            <input
              v-model="l.source_label"
              class="ch-input h-9"
              :placeholder="t('Original')"
              :aria-label="t('Original label')"
            />
            <input
              v-model="l.target_label"
              class="ch-input h-9"
              :placeholder="t('Shown as')"
              :aria-label="t('Replacement label')"
            />
            <Btn
              size="sm"
              variant="quiet"
              icon="trash"
              :label="t('Remove')"
              @click="draft.label_overrides.splice(i, 1)"
            />
          </div>
          <Btn size="sm" icon="plus" @click="draft.label_overrides.push({ source_label: '', target_label: '' })">{{
            t('Add override')
          }}</Btn>
        </div>
        <!-- Visibility -->
        <div v-else-if="tab === 'visibility'">
          <p class="mb-3 text-sm text-muted">
            {{ t('Hide menus, fields or actions per role. This only changes the UI; server permissions still apply.') }}
          </p>
          <div
            v-for="(r, i) in draft.visibility_rules"
            :key="i"
            class="mb-2 grid grid-cols-[10rem_8rem_1fr_auto] gap-2"
          >
            <select v-model="r.role" class="ch-input h-9" :aria-label="t('Role')">
              <option :value="null">{{ t('All roles') }}</option>
              <option v-for="x in schema?.roles || []" :key="x" :value="x">{{ x }}</option>
            </select>
            <select v-model="r.target_type" class="ch-input h-9" :aria-label="t('Type')">
              <option v-for="x in ['Menu', 'Field', 'Action']" :key="x" :value="x">{{ t(x) }}</option>
            </select>
            <select v-if="r.target_type === 'Menu'" v-model="r.target" class="ch-input h-9" :aria-label="t('Target')">
              <option v-for="x in schema?.menu_keys || []" :key="x" :value="x">{{ x }}</option>
            </select>
            <input
              v-else
              v-model="r.target"
              class="ch-input h-9"
              :placeholder="r.target_type === 'Field' ? 'Clinic Patient.blood_group' : 'Mark No Show'"
              :aria-label="t('Target')"
            />
            <Btn
              size="sm"
              variant="quiet"
              icon="trash"
              :label="t('Remove')"
              @click="draft.visibility_rules.splice(i, 1)"
            />
          </div>
          <Btn
            size="sm"
            icon="plus"
            @click="draft.visibility_rules.push({ role: null, target_type: 'Menu', target: 'reports', hidden: 1 })"
            >{{ t('Add rule') }}</Btn
          >
        </div>
        <!-- Status styles -->
        <div v-else-if="tab === 'status'" class="grid gap-3 sm:grid-cols-2">
          <div
            v-for="row in draft.status_styles"
            :key="row.status"
            class="flex items-center gap-3 rounded border border-border p-2"
          >
            <input
              v-model="row.color"
              type="color"
              class="h-9 w-11 rounded-sm border border-border"
              :aria-label="t('{0} colour', row.status)"
            />
            <select v-model="row.style" class="ch-input h-9 w-28" :aria-label="t('{0} badge style', row.status)">
              <option v-for="x in ['Soft', 'Solid', 'Outline']" :key="x" :value="x">{{ t(x) }}</option>
            </select>
            <span
              class="rounded-full px-2.5 py-0.5 text-xs font-medium"
              :style="badgeStyle(previewConfig, row.status)"
              >{{ t(row.status) }}</span
            >
          </div>
        </div>
        <!-- Branding -->
        <div v-else-if="tab === 'branding'" class="grid gap-4 sm:grid-cols-2">
          <Field v-model="draft.clinic_name" class="sm:col-span-2" :label="t('Clinic name')" />
          <div
            v-for="f in ['logo_light', 'logo_dark', 'favicon', 'hero_image', 'print_header_image'] as const"
            :key="f"
          >
            <span class="ch-label">{{ t(f.replace(/_/g, ' ')) }}</span>
            <div class="flex items-center gap-3">
              <img
                v-if="draft[f]"
                :src="draft[f]!"
                alt=""
                class="h-12 w-12 rounded border border-border object-contain"
              />
              <label class="cursor-pointer rounded-sm border border-border px-3 py-2 text-sm hover:border-primary">
                {{ t('Upload')
                }}<input type="file" class="ch-sr" accept=".png,.jpg,.jpeg,.webp,.ico" @change="upload(f, $event)" />
              </label>
              <Btn v-if="draft[f]" size="sm" variant="quiet" @click="draft[f] = null">{{ t('Remove') }}</Btn>
            </div>
          </div>
          <p class="text-xs text-muted sm:col-span-2">
            {{ t('PNG, JPG, WEBP or ICO up to 2 MB. SVG is not accepted.') }}
          </p>
        </div>
        <!-- Versions -->
        <div v-else-if="tab === 'versions'">
          <Empty v-if="!versions.length" icon="clock" :title="t('No versions yet')" />
          <ul v-else class="divide-y divide-border/70">
            <li v-for="v in versions" :key="v.name" class="flex items-center gap-3 py-2 text-sm">
              <span class="w-14 font-medium">v{{ v.version_number }}</span>
              <span class="flex-1 text-muted">{{ v.saved_on }} · {{ v.saved_by }}</span>
              <Btn
                v-if="v.version_number !== draft.version_number"
                size="sm"
                icon="undo"
                @click="
                  action(
                    'rollback_preset',
                    { name: draft.preset_name, version_number: v.version_number },
                    t('Rolled back to v{0}', v.version_number),
                  )
                "
                >{{ t('Roll back') }}</Btn
              >
              <span v-else class="text-xs text-success">{{ t('current') }}</span>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <!-- Live preview -->
    <aside class="xl:col-span-2 2xl:col-span-1" :aria-label="t('Live preview')">
      <div class="sticky top-20">
        <div class="mb-2 flex items-center justify-between">
          <h2 class="text-lg">{{ t('Live preview') }}</h2>
          <Segmented
            v-model="mode"
            :label="t('Preview mode')"
            :options="[
              { value: 'light', label: t('Light') },
              { value: 'dark', label: t('Dark') },
            ]"
          />
        </div>
        <div
          ref="previewEl"
          data-testid="preview-pane"
          class="overflow-hidden rounded-lg border border-border bg-background font-body text-text"
          style="font-size: var(--text-base)"
        >
          <div class="flex">
            <div class="w-14 space-y-2 border-r border-border bg-surface p-2" aria-hidden="true">
              <div class="grid h-9 w-9 place-items-center rounded bg-primary font-heading text-on-primary">
                {{ (previewConfig.branding.clinic_name || 'C')[0] }}
              </div>
              <div
                v-for="i in ['dashboard', 'calendar', 'users', 'billing']"
                :key="i"
                class="grid h-9 w-9 place-items-center rounded-sm text-muted"
                :class="i === 'calendar' ? 'bg-primary/10 text-primary' : ''"
              >
                <Icon :name="i" />
              </div>
            </div>
            <div class="flex-1 space-y-3 p-3">
              <p class="font-heading text-lg">{{ previewConfig.branding.clinic_name || 'Clinic' }}</p>
              <div class="grid grid-cols-2 gap-2">
                <div class="rounded border border-border bg-surface p-3 shadow-card">
                  <p class="text-xs uppercase tracking-wide text-muted">
                    {{ previewConfig.labels['Appointments'] || t('Appointments') }}
                  </p>
                  <p class="font-heading text-xl">24</p>
                </div>
                <div class="rounded border border-border bg-surface p-3 shadow-card">
                  <p class="text-xs uppercase tracking-wide text-muted">{{ t('Revenue') }}</p>
                  <p class="font-heading text-xl text-success">₹ 18,400</p>
                </div>
              </div>
              <div class="rounded border border-border bg-surface shadow-card">
                <div
                  v-for="r in sampleRows"
                  :key="r.time"
                  class="flex items-center gap-2 border-b border-border/70 px-3 py-2 text-sm last:border-0"
                >
                  <span class="w-10 font-heading">{{ r.time }}</span><span class="flex-1 truncate">{{ r.name }}</span>
                  <span
                    class="rounded-full px-2 py-0.5 text-xs font-medium"
                    :style="badgeStyle(previewConfig, r.status)"
                    >{{ previewConfig.labels[r.status] || r.status }}</span
                  >
                </div>
              </div>
              <div class="flex flex-wrap gap-2">
                <span
                  class="inline-flex items-center rounded-sm bg-primary px-3 py-2 text-sm font-medium text-on-primary"
                  data-testid="preview-primary-button"
                  >{{ t('Check in') }}</span
                >
                <span class="inline-flex items-center rounded-sm border border-border bg-surface px-3 py-2 text-sm">{{
                  t('Reschedule')
                }}</span>
                <span class="inline-flex items-center rounded-sm bg-danger px-3 py-2 text-sm text-on-danger">{{
                  t('Cancel')
                }}</span>
              </div>
              <p class="text-sm text-muted">{{ t('Muted text sample for notes and hints.') }}</p>
            </div>
          </div>
        </div>
      </div>
    </aside>

    <Modal v-model="newOpen" :title="t('New preset')">
      <Field v-model="newName" :label="t('Preset name')" required />
      <template #footer
        ><Btn variant="primary" :disabled="!newName.trim()" @click="createPreset">{{ t('Create') }}</Btn></template
      >
    </Modal>
    <Modal v-model="dupOpen" :title="t('Duplicate preset')">
      <Field v-model="dupName" :label="t('Name for the copy')" required />
      <template #footer
        ><Btn variant="primary" :disabled="!dupName.trim()" @click="duplicate">{{ t('Duplicate') }}</Btn></template
      >
    </Modal>
  </div>
</template>
