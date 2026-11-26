<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Btn from '@/components/Btn.vue'
import Icon from '@/components/Icon.vue'
import PatientForm from '@/components/PatientForm.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { Empty, Segmented } from '@/components/Bits'
import { ApiError, get, M, post } from '@/api/client'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

const props = defineProps<{ name: string }>()
const session = useSession()
const toast = useToast()
const patient = ref<Record<string, any> | null>(null)
const timeline = ref<any[]>([])
const tab = ref('timeline')
const draft = ref<Record<string, any>>({})
const saving = ref(false)

const KIND: Record<string, { icon: string; label: string }> = {
  appointment: { icon: 'calendar', label: 'Appointment' },
  encounter: { icon: 'stethoscope', label: 'Consultation' },
  lab: { icon: 'flask', label: 'Lab order' },
  lab_result: { icon: 'flask', label: 'Lab result' },
  invoice: { icon: 'billing', label: 'Invoice' },
  dispense: { icon: 'pill', label: 'Pharmacy' },
  file: { icon: 'download', label: 'File' },
}

async function load() {
  patient.value = null
  try {
    patient.value = await get(M.patients('get_patient'), { name: props.name })
    draft.value = { ...patient.value }
    timeline.value = await get(M.patients('get_timeline'), { name: props.name }).catch(() => [])
  } catch (e) {
    toast.error(e)
  }
}
watch(() => props.name, load, { immediate: true })

async function save() {
  saving.value = true
  try {
    patient.value = await post(M.patients('update_patient'), {
      name: props.name,
      data: draft.value,
      modified: patient.value?.modified,
    })
    draft.value = { ...patient.value! }
    toast.success(t('Saved'))
  } catch (e) {
    toast.error(e)
    if (e instanceof ApiError && e.code === 'STALE_DOCUMENT') await load()
  } finally {
    saving.value = false
  }
}

const grouped = computed(() => {
  const out: Record<string, any[]> = {}
  for (const item of timeline.value) (out[item.date.slice(0, 7)] ||= []).push(item)
  return out
})
function linkFor(item: any): string | null {
  if (item.kind === 'encounter') return `/consult/${item.name}`
  if (item.kind === 'appointment') return `/appointments?open=${item.name}`
  if (item.kind === 'lab' || item.kind === 'lab_result')
    return `/lab?${item.kind === 'lab' ? 'order' : 'result'}=${item.name}`
  return null
}
</script>

<template>
  <div class="mx-auto max-w-6xl space-y-5">
    <div v-if="!patient" class="ch-card space-y-3 p-6"><div v-for="i in 5" :key="i" class="ch-skeleton h-8" /></div>
    <template v-else>
      <section class="ch-card flex flex-wrap items-start gap-5 p-5">
        <div
          class="grid h-16 w-16 place-items-center rounded-full bg-primary/10 font-heading text-2xl text-primary"
          aria-hidden="true"
        >
          {{ patient.first_name?.[0] }}
        </div>
        <div class="min-w-0 flex-1">
          <h1 class="text-2xl">{{ patient.full_name }}</h1>
          <p class="text-sm text-muted">
            {{ patient.name }} · {{ patient.gender || '—' }} · {{ patient.age || '—' }} · {{ patient.mobile }}
          </p>
          <div class="mt-3 flex flex-wrap gap-2">
            <span
              v-for="a in patient.allergies"
              :key="a.name"
              class="inline-flex items-center gap-1 rounded-full bg-danger/10 px-2.5 py-0.5 text-xs font-medium text-danger"
            >
              <Icon name="alert" :size="13" />{{ a.allergen
              }}<template v-if="a.severity"> · {{ t(a.severity) }}</template>
            </span>
            <span
              v-for="c in patient.chronic_conditions"
              :key="c.name"
              class="rounded-full bg-info/10 px-2.5 py-0.5 text-xs font-medium text-info"
              >{{ c.condition }}</span
            >
            <span v-if="patient.blood_group" class="rounded-full bg-secondary/10 px-2.5 py-0.5 text-xs">{{
              patient.blood_group
            }}</span>
          </div>
        </div>
        <dl class="grid grid-cols-2 gap-x-6 gap-y-1 text-sm">
          <dt class="text-muted">{{ t('ID') }}</dt>
          <dd>{{ patient.id_type ? patient.id_type + ' ' + (patient.id_number_masked || '') : '—' }}</dd>
          <dt class="text-muted">{{ t('Outstanding') }}</dt>
          <dd :class="patient.outstanding_amount > 0 ? 'font-medium text-warning' : ''">
            {{ patient.outstanding_amount ?? '—' }}
          </dd>
          <dt class="text-muted">{{ t('Consent') }}</dt>
          <dd>{{ patient.consent_data_use ? t('Recorded') : t('Missing') }}</dd>
        </dl>
      </section>

      <Segmented
        v-model="tab"
        :label="t('Sections')"
        :options="[
          { value: 'timeline', label: t('Timeline') },
          { value: 'details', label: t('Details') },
        ]"
      />

      <section v-if="tab === 'timeline'" class="ch-card p-5" :aria-label="t('Timeline')">
        <Empty v-if="!timeline.length" icon="clock" :title="t('No history yet')" />
        <div v-for="(items, month) in grouped" :key="month" class="mb-6 last:mb-0">
          <h2 class="mb-3 font-heading text-lg">
            {{ new Date(month + '-01T00:00:00').toLocaleDateString(undefined, { month: 'long', year: 'numeric' }) }}
          </h2>
          <ol class="relative space-y-3 border-l border-border pl-6">
            <li v-for="item in items" :key="item.kind + item.name" class="relative">
              <span
                class="absolute -left-[2.05rem] top-0.5 grid h-7 w-7 place-items-center rounded-full border border-border bg-surface text-primary"
                aria-hidden="true"
                ><Icon :name="KIND[item.kind]?.icon || 'dashboard'" :size="15"
              /></span>
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-xs uppercase tracking-wide text-muted">{{
                  t(KIND[item.kind]?.label || item.kind)
                }}</span>
                <span class="text-xs text-muted">{{ item.date.slice(0, 10) }}</span>
                <StatusBadge v-if="item.kind === 'appointment' && item.status" :status="item.status" />
                <span v-else-if="item.status" class="text-xs text-muted">· {{ t(item.status) }}</span>
              </div>
              <RouterLink v-if="linkFor(item)" :to="linkFor(item)!" class="font-medium hover:underline">{{
                item.title
              }}</RouterLink>
              <a
                v-else-if="item.url"
                :href="item.url"
                target="_blank"
                rel="noopener"
                class="font-medium hover:underline"
                >{{ item.title }}</a
              >
              <p v-else class="font-medium">{{ item.title }}</p>
            </li>
          </ol>
        </div>
      </section>

      <section v-else class="ch-card p-5" :aria-label="t('Details')">
        <PatientForm v-model="draft" :can-edit-id="patient.can_view_id" />
        <div class="mt-5 flex justify-end gap-2">
          <Btn variant="ghost" @click="draft = { ...patient }">{{ t('Reset') }}</Btn>
          <Btn v-if="session.hasRole('Receptionist')" variant="primary" :loading="saving" @click="save">{{
            t('Save changes')
          }}</Btn>
        </div>
      </section>
    </template>
  </div>
</template>
