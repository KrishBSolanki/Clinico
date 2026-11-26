<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Btn from '@/components/Btn.vue'
import Field from '@/components/Field.vue'
import Icon from '@/components/Icon.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { Empty } from '@/components/Bits'
import { ApiError, get, M, post } from '@/api/client'
import { fmtTime, localISO, type Appointment } from '@/stores/appointments'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { useRealtime, useShortcuts } from '@/composables/useRealtime'
import { t } from '@/i18n'

const props = defineProps<{ name?: string }>()
const router = useRouter()
const session = useSession()
const toast = useToast()
const worklist = ref<Appointment[]>([])
const enc = ref<Record<string, any> | null>(null)
const templates = ref<{ prescription: any[]; diagnosis: any[] }>({ prescription: [], diagnosis: [] })
const labTemplates = ref<any[]>([])
const saving = ref(false)
const dirty = ref(false)

async function loadWorklist() {
  worklist.value = (
    await get<Appointment[]>(M.appt('list_appointments'), {
      from_date: localISO(),
      practitioner: session.boot?.practitioner || undefined,
    })
  ).filter((a) => ['Checked In', 'In Consultation', 'Confirmed', 'Scheduled'].includes(a.status))
}
async function loadEncounter() {
  if (!props.name) {
    enc.value = null
    return
  }
  try {
    enc.value = await get(M.enc('get_encounter'), { name: props.name })
    dirty.value = false
  } catch (e) {
    toast.error(e)
  }
}
onMounted(async () => {
  await Promise.all([
    loadWorklist(),
    get(M.enc('templates'))
      .then((r) => (templates.value = r))
      .catch(() => undefined),
    session.feature('lab')
      ? get(M.lab('templates'))
          .then((r) => (labTemplates.value = r))
          .catch(() => undefined)
      : undefined,
  ])
})
watch(() => props.name, loadEncounter, { immediate: true })
watch(enc, () => (dirty.value = true), { deep: true, flush: 'sync' })
useRealtime('clinic_appointment_update', loadWorklist)

async function start(a: Appointment) {
  try {
    const res = await post(M.enc('start'), { appointment: a.name })
    router.push(`/consult/${res.name}`)
  } catch (e) {
    toast.error(e)
  }
}
async function save(extra: Record<string, unknown> = {}) {
  if (!enc.value) return
  saving.value = true
  try {
    const data = {
      complaints: enc.value.complaints,
      examination_notes: enc.value.examination_notes,
      follow_up_date: enc.value.follow_up_date,
      follow_up_notes: enc.value.follow_up_notes,
      certificate_from: enc.value.certificate_from,
      certificate_to: enc.value.certificate_to,
      certificate_remarks: enc.value.certificate_remarks,
      vitals: enc.value.vitals,
      diagnoses: enc.value.diagnoses,
      prescriptions: enc.value.prescriptions,
      investigations: enc.value.investigations,
      ...extra,
    }
    enc.value = await post(M.enc('save'), { name: enc.value.name, data, modified: enc.value.modified })
    dirty.value = false
    toast.success(t('Saved'))
  } catch (e) {
    toast.error(e)
    if (e instanceof ApiError && e.code === 'STALE_DOCUMENT') await loadEncounter()
  } finally {
    saving.value = false
  }
}
async function complete() {
  if (!enc.value) return
  if (dirty.value) await save()
  try {
    enc.value = await post(M.enc('complete'), { name: enc.value.name, modified: enc.value.modified })
    toast.success(t('Consultation completed'))
    await loadWorklist()
  } catch (e) {
    toast.error(e)
  }
}
async function repeatFrom(source: string) {
  if (!enc.value) return
  try {
    enc.value = await post(M.enc('repeat_prescription'), { name: enc.value.name, source, modified: enc.value.modified })
    toast.success(t('Prescription repeated'))
  } catch (e) {
    toast.error(e)
  }
}
useShortcuts({ 'mod+s': () => save(), 'mod+enter': () => complete() })

const addRow = (table: string, row: Record<string, unknown>) => enc.value![table].push(row)
const removeRow = (table: string, i: number) => enc.value![table].splice(i, 1)
const latestVitals = computed(() => enc.value?.vitals?.[enc.value.vitals.length - 1])
const readOnly = computed(() => enc.value?.status === 'Completed' && !session.isAdmin)
const PRINT_LABELS: Record<string, string> = {
  prescription: 'Prescription',
  certificate: 'Certificate',
  summary: 'Summary',
}
const previous = computed(() => (enc.value?.history?.encounters || []).filter((e: any) => e.name !== enc.value?.name))
function addLabTest(e: Event) {
  const el = e.target as HTMLSelectElement
  if (el.value) addRow('investigations', { test_template: el.value, test_name: el.value })
  el.value = ''
}
</script>

<template>
  <div class="grid gap-5 lg:grid-cols-[18rem_minmax(0,1fr)]">
    <aside class="ch-card h-fit p-3 lg:sticky lg:top-20" :aria-label="t('Today’s patients')">
      <h2 class="px-2 pb-2 text-lg">{{ t('Today') }}</h2>
      <Empty v-if="!worklist.length" icon="stethoscope" :title="t('No patients waiting')" />
      <ul class="space-y-1">
        <li v-for="a in worklist" :key="a.name">
          <button
            class="flex w-full items-center gap-3 rounded-sm px-2 py-2 text-left hover:bg-primary/5"
            @click="a.status === 'Checked In' || a.status === 'In Consultation' ? start(a) : undefined"
          >
            <span class="w-11 text-sm tabular-nums text-muted">{{ fmtTime(a.start_time) }}</span>
            <span class="min-w-0 flex-1 truncate font-medium">{{ a.patient_name }}</span>
            <StatusBadge :status="a.status" />
          </button>
        </li>
      </ul>
    </aside>

    <section v-if="!enc" class="ch-card">
      <Empty
        icon="stethoscope"
        :title="t('Choose a checked-in patient')"
        :text="t('Opening a patient starts the consultation and moves the appointment to In Consultation.')"
      />
    </section>

    <section v-else class="space-y-4" :aria-label="t('Consultation')">
      <header class="ch-card flex flex-wrap items-center gap-3 p-4">
        <div class="min-w-0 flex-1">
          <h1 class="text-xl">{{ enc.patient_name }}</h1>
          <p class="text-sm text-muted">{{ enc.name }} · {{ enc.encounter_date }} · {{ enc.practitioner_name }}</p>
        </div>
        <span
          v-for="a in enc.history?.allergies"
          :key="a.name"
          class="rounded-full bg-danger/10 px-2.5 py-0.5 text-xs font-medium text-danger"
          >⚠ {{ a.allergen }}</span
        >
        <a
          v-for="(url, k) in enc.print_urls"
          :key="k"
          :href="url"
          target="_blank"
          rel="noopener"
          class="inline-flex items-center gap-1 rounded-sm border border-border px-2.5 py-1.5 text-sm hover:border-primary"
          ><Icon name="printer" :size="15" />{{ t(PRINT_LABELS[String(k)] || 'Summary') }}</a
        >
        <Btn :loading="saving" :disabled="readOnly" @click="save()"
          >{{ t('Save') }} <span class="ch-kbd">Ctrl S</span></Btn
        >
        <Btn variant="primary" :disabled="readOnly || enc.status === 'Completed'" @click="complete">{{
          t('Complete')
        }}</Btn>
      </header>

      <div class="grid gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div class="space-y-4">
          <fieldset class="ch-card p-4" :disabled="readOnly">
            <legend class="sr-only">{{ t('Vitals') }}</legend>
            <div class="mb-3 flex items-center justify-between">
              <h2 class="text-lg">{{ t('Vitals') }}</h2>
              <Btn size="sm" variant="ghost" icon="plus" @click="addRow('vitals', {})">{{ t('Add reading') }}</Btn>
            </div>
            <div v-if="latestVitals" class="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Field v-model="latestVitals.bp_systolic" type="number" :label="t('BP sys')" />
              <Field v-model="latestVitals.bp_diastolic" type="number" :label="t('BP dia')" />
              <Field v-model="latestVitals.pulse" type="number" :label="t('Pulse')" />
              <Field v-model="latestVitals.temperature" type="number" :label="t('Temp °C')" />
              <Field v-model="latestVitals.spo2" type="number" :label="t('SpO2 %')" />
              <Field v-model="latestVitals.height_cm" type="number" :label="t('Height cm')" />
              <Field v-model="latestVitals.weight_kg" type="number" :label="t('Weight kg')" />
              <div>
                <span class="ch-label">BMI</span>
                <p class="font-heading text-xl tabular-nums">{{ latestVitals.bmi || '—' }}</p>
              </div>
            </div>
            <p v-else class="text-sm text-muted">{{ t('No vitals recorded yet.') }}</p>
          </fieldset>

          <fieldset class="ch-card grid gap-4 p-4 md:grid-cols-2" :disabled="readOnly">
            <Field v-model="enc.complaints" as="textarea" :label="t('Complaints')" :rows="4" />
            <Field v-model="enc.examination_notes" as="textarea" :label="t('Examination')" :rows="4" />
          </fieldset>

          <fieldset class="ch-card p-4" :disabled="readOnly">
            <div class="mb-3 flex flex-wrap items-center gap-2">
              <h2 class="mr-auto text-lg">{{ t('Diagnosis') }}</h2>
              <select
                class="ch-input h-9 w-52"
                :aria-label="t('Apply diagnosis template')"
                @change="save({ diagnosis_template: ($event.target as HTMLSelectElement).value })"
              >
                <option value="">{{ t('Apply template…') }}</option>
                <option v-for="tp in templates.diagnosis" :key="tp.name" :value="tp.name">{{ tp.name }}</option>
              </select>
              <Btn
                size="sm"
                variant="ghost"
                icon="plus"
                @click="addRow('diagnoses', { diagnosis: '', is_primary: enc.diagnoses.length ? 0 : 1 })"
                >{{ t('Add') }}</Btn
              >
            </div>
            <div
              v-for="(d, i) in enc.diagnoses"
              :key="i"
              class="mb-2 grid grid-cols-[1fr_8rem_auto_auto] items-end gap-2"
            >
              <Field v-model="d.diagnosis" :label="i === 0 ? t('Diagnosis') : undefined" />
              <Field v-model="d.icd_code" :label="i === 0 ? t('ICD code') : undefined" />
              <label class="flex h-[var(--touch)] items-center gap-1 text-sm"
                ><input v-model="d.is_primary" type="checkbox" :true-value="1" :false-value="0" />{{
                  t('Primary')
                }}</label
              >
              <Btn variant="quiet" icon="trash" :label="t('Remove')" @click="removeRow('diagnoses', i)" />
            </div>
          </fieldset>

          <fieldset class="ch-card p-4" :disabled="readOnly">
            <div class="mb-3 flex flex-wrap items-center gap-2">
              <h2 class="mr-auto text-lg">℞ {{ t('Prescription') }}</h2>
              <select
                class="ch-input h-9 w-52"
                :aria-label="t('Apply prescription template')"
                @change="save({ prescription_template: ($event.target as HTMLSelectElement).value })"
              >
                <option value="">{{ t('Apply template…') }}</option>
                <option v-for="tp in templates.prescription" :key="tp.name" :value="tp.name">{{ tp.name }}</option>
              </select>
              <Btn size="sm" variant="ghost" icon="plus" @click="addRow('prescriptions', { drug_name: '' })">{{
                t('Add')
              }}</Btn>
            </div>
            <div class="overflow-x-auto">
              <table class="ch-table min-w-[44rem]">
                <thead>
                  <tr>
                    <th>{{ t('Medicine') }}</th>
                    <th>{{ t('Dose') }}</th>
                    <th>{{ t('Frequency') }}</th>
                    <th>{{ t('Duration') }}</th>
                    <th>{{ t('Instructions') }}</th>
                    <th>
                      <span class="ch-sr">{{ t('Actions') }}</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(p, i) in enc.prescriptions" :key="i">
                    <td><input v-model="p.drug_name" class="ch-input h-9" :aria-label="t('Medicine')" /></td>
                    <td><input v-model="p.dosage" class="ch-input h-9 w-24" :aria-label="t('Dose')" /></td>
                    <td>
                      <input
                        v-model="p.frequency"
                        class="ch-input h-9 w-24"
                        placeholder="1-0-1"
                        :aria-label="t('Frequency')"
                      />
                    </td>
                    <td><input v-model="p.duration" class="ch-input h-9 w-24" :aria-label="t('Duration')" /></td>
                    <td><input v-model="p.instructions" class="ch-input h-9" :aria-label="t('Instructions')" /></td>
                    <td>
                      <Btn
                        size="sm"
                        variant="quiet"
                        icon="trash"
                        :label="t('Remove')"
                        @click="removeRow('prescriptions', i)"
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </fieldset>

          <fieldset class="ch-card p-4" :disabled="readOnly">
            <div class="mb-3 flex items-center gap-2">
              <h2 class="mr-auto text-lg">{{ t('Investigations') }}</h2>
              <select class="ch-input h-9 w-56" :aria-label="t('Add lab test')" @change="addLabTest">
                <option value="">{{ t('Add lab test…') }}</option>
                <option v-for="lt in labTemplates" :key="lt.name" :value="lt.name">{{ lt.name }}</option>
              </select>
            </div>
            <ul class="flex flex-wrap gap-2">
              <li
                v-for="(inv, i) in enc.investigations"
                :key="i"
                class="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm"
              >
                {{ inv.test_name }}<span v-if="inv.lab_order" class="text-xs text-success">{{ t('ordered') }}</span>
                <button
                  v-if="!inv.lab_order"
                  class="text-muted hover:text-danger"
                  :aria-label="t('Remove')"
                  @click="removeRow('investigations', i)"
                >
                  <Icon name="x" :size="14" />
                </button>
              </li>
            </ul>
          </fieldset>

          <fieldset class="ch-card grid gap-4 p-4 md:grid-cols-3" :disabled="readOnly">
            <Field v-model="enc.follow_up_date" type="date" :label="t('Follow-up date')" />
            <Field v-model="enc.follow_up_notes" class="md:col-span-2" :label="t('Follow-up notes')" />
            <Field v-model="enc.certificate_from" type="date" :label="t('Rest from')" />
            <Field v-model="enc.certificate_to" type="date" :label="t('Rest to')" />
            <Field v-model="enc.certificate_remarks" :label="t('Certificate remarks')" />
          </fieldset>
        </div>

        <aside class="space-y-4" :aria-label="t('History')">
          <div class="ch-card p-4">
            <h2 class="mb-2 text-lg">{{ t('Previous visits') }}</h2>
            <p v-if="!previous.length" class="text-sm text-muted">{{ t('First visit') }}</p>
            <ul class="space-y-3">
              <li v-for="p in previous" :key="p.name" class="text-sm">
                <p class="font-medium">{{ p.encounter_date }} · {{ p.practitioner_name }}</p>
                <p class="text-muted">
                  {{
                    (enc.history.diagnoses || [])
                      .filter((d: any) => d.parent === p.name)
                      .map((d: any) => d.diagnosis)
                      .join(', ') ||
                    p.complaints ||
                    '—'
                  }}
                </p>
                <button
                  v-if="!readOnly && (enc.history.prescriptions || []).some((r: any) => r.parent === p.name)"
                  class="mt-1 text-xs text-primary hover:underline"
                  @click="repeatFrom(p.name)"
                >
                  {{ t('Repeat prescription') }}
                </button>
              </li>
            </ul>
          </div>
          <div v-if="enc.history?.conditions?.length" class="ch-card p-4">
            <h2 class="mb-2 text-lg">{{ t('Chronic conditions') }}</h2>
            <ul class="list-disc pl-5 text-sm">
              <li v-for="c in enc.history.conditions" :key="c.name">{{ c.condition }}</li>
            </ul>
          </div>
        </aside>
      </div>
    </section>
  </div>
</template>
