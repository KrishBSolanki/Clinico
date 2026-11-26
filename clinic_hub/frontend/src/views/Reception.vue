<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Btn from '@/components/Btn.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import BookingModal from '@/components/BookingModal.vue'
import AppointmentDrawer from '@/components/AppointmentDrawer.vue'
import Modal from '@/components/Modal.vue'
import Field from '@/components/Field.vue'
import { Empty } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { fmtTime, localISO, useAppointments, type Appointment, type Practitioner } from '@/stores/appointments'
import { useQueue } from '@/stores/queue'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { useRealtime } from '@/composables/useRealtime'
import { t } from '@/i18n'

const session = useSession()
const queue = useQueue()
const appts = useAppointments()
const toast = useToast()
const today = ref<Appointment[]>([])
const practitioners = ref<Practitioner[]>([])
const walkIn = ref(false)
const drawer = ref(false)
const selected = ref<string | null>(null)
const filter = ref('')
const busy = ref('')
const vitalsFor = ref<Appointment | null>(null)
const vitals = ref<Record<string, any>>({})

async function load() {
  const [list, cal] = await Promise.all([
    get<Appointment[]>(M.appt('today'), { branch: session.branch || undefined }),
    get(M.appt('calendar'), { from_date: localISO(), branch: session.branch || undefined }),
    queue.fetch(session.branch),
  ])
  today.value = list
  practitioners.value = cal.practitioners
}
onMounted(load)
useRealtime('clinic_queue_update', () => queue.fetch(session.branch))
useRealtime('clinic_appointment_update', load)

const arrivals = computed(() =>
  today.value
    .filter((a) => ['Scheduled', 'Confirmed'].includes(a.status))
    .filter((a) => !filter.value || a.patient_name.toLowerCase().includes(filter.value.toLowerCase())),
)

async function checkIn(a: Appointment) {
  busy.value = a.name
  try {
    const updated = await appts.act(a.name, 'Check In')
    toast.success(t('{0} checked in · token {1}', a.patient_name, updated.token_number))
    await load()
  } catch (e) {
    toast.error(e)
  } finally {
    busy.value = ''
  }
}
async function callNext(practitioner: string) {
  try {
    const next = await post(M.appt('call_next'), { practitioner, branch: session.branch || undefined })
    toast.push(
      next ? t('Calling token {0}: {1}', next.token_number, next.patient_name) : t('No one is waiting'),
      next ? 'info' : 'warning',
    )
    await queue.fetch(session.branch)
  } catch (e) {
    toast.error(e)
  }
}
async function move(token: string, state: any) {
  try {
    await queue.setState(token, state)
  } catch (e) {
    toast.error(e)
  }
}
function openVitals(a: Appointment) {
  vitalsFor.value = a
  vitals.value = {}
}
async function saveVitals() {
  if (!vitalsFor.value) return
  try {
    await post(M.enc('record_vitals'), { appointment: vitalsFor.value.name, vitals: vitals.value })
    toast.success(t('Vitals recorded'))
    vitalsFor.value = null
  } catch (e) {
    toast.error(e)
  }
}
const COLS = ['Waiting', 'Called', 'In Room', 'Done'] as const
function openDrawer(name: string) {
  selected.value = name
  drawer.value = true
}
</script>

<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-xl">{{ t('Reception') }}</h1>
      <Btn icon="refresh" variant="ghost" @click="load">{{ t('Refresh') }}</Btn>
      <Btn variant="primary" icon="plus" @click="walkIn = true">{{ t('Walk-in') }}</Btn>
    </div>

    <div class="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <section class="ch-card flex flex-col" :aria-label="t('Arrivals')">
        <header class="flex items-center gap-3 border-b border-border p-4">
          <h2 class="text-lg">{{ t('Expected today') }}</h2>
          <span class="rounded-full bg-primary/10 px-2 text-sm text-primary">{{ arrivals.length }}</span>
          <input
            v-model="filter"
            type="search"
            class="ch-input ml-auto h-9 w-44"
            :placeholder="t('Filter')"
            :aria-label="t('Filter arrivals')"
          />
        </header>
        <Empty
          v-if="!arrivals.length"
          icon="check"
          :title="t('Everyone is in')"
          :text="t('No pending arrivals for today.')"
        />
        <ul v-else class="divide-y divide-border/70 overflow-y-auto" style="max-height: 70vh">
          <li v-for="a in arrivals" :key="a.name" class="flex flex-wrap items-center gap-3 px-4 py-3">
            <span class="w-12 font-heading tabular-nums">{{ fmtTime(a.start_time) }}</span>
            <button class="min-w-0 flex-1 text-left" @click="openDrawer(a.name)">
              <span class="block truncate font-medium">{{ a.patient_name }}</span>
              <span class="block truncate text-sm text-muted">{{ a.practitioner_name }}</span>
            </button>
            <StatusBadge :status="a.status" />
            <Btn variant="primary" :loading="busy === a.name" @click="checkIn(a)">{{ t('Check in') }}</Btn>
          </li>
        </ul>
      </section>

      <section :aria-label="t('Live queue')">
        <div class="mb-3 flex flex-wrap items-center gap-2">
          <h2 class="mr-auto text-lg">{{ t('Live queue') }}</h2>
          <Btn
            v-for="p in practitioners"
            :key="p.name"
            size="sm"
            variant="outline"
            icon="bolt"
            @click="callNext(p.name)"
            >{{ t('Call next: {0}', p.practitioner_name) }}</Btn
          >
        </div>
        <div class="grid gap-3 sm:grid-cols-2 2xl:grid-cols-4">
          <div v-for="col in COLS" :key="col" class="rounded border border-border bg-background/60 p-2">
            <h3 class="mb-2 flex items-center justify-between px-1 text-sm font-medium">
              {{ t(col) }}<span class="text-muted">{{ queue.columns[col].length }}</span>
            </h3>
            <ul class="space-y-2" :aria-label="t(col)">
              <li v-for="tk in queue.columns[col]" :key="tk.name" class="ch-card p-3">
                <div class="flex items-center gap-3">
                  <span
                    class="grid h-11 w-11 place-items-center rounded bg-primary/10 font-heading text-lg text-primary tabular-nums"
                    :aria-label="t('Token {0}', tk.token_number)"
                    >{{ tk.token_number }}</span
                  >
                  <span class="min-w-0 flex-1"
                    ><span class="block truncate font-medium">{{ tk.patient_name }}</span
                    ><span class="block truncate text-xs text-muted">{{ tk.room || '' }}</span></span
                  >
                </div>
                <div class="mt-2 flex flex-wrap gap-1">
                  <Btn v-if="tk.state === 'Waiting'" size="sm" variant="outline" @click="move(tk.name, 'Called')">{{
                    t('Call')
                  }}</Btn>
                  <Btn v-if="tk.state === 'Called'" size="sm" variant="outline" @click="move(tk.name, 'In Room')">{{
                    t('In room')
                  }}</Btn>
                  <Btn
                    v-if="tk.state === 'Waiting' || tk.state === 'Called'"
                    size="sm"
                    variant="quiet"
                    @click="move(tk.name, 'Skipped')"
                    >{{ t('Skip') }}</Btn
                  >
                  <Btn
                    v-if="session.hasRole('Nurse', 'Receptionist') && tk.state !== 'Done'"
                    size="sm"
                    variant="quiet"
                    icon="heart"
                    @click="openVitals({ name: tk.appointment, patient_name: tk.patient_name } as any)"
                    >{{ t('Vitals') }}</Btn
                  >
                </div>
              </li>
            </ul>
          </div>
        </div>
      </section>
    </div>

    <BookingModal v-model="walkIn" walk-in :practitioners="practitioners" @booked="load" />
    <AppointmentDrawer v-model="drawer" :name="selected" />
    <Modal
      :model-value="!!vitalsFor"
      :title="t('Vitals · {0}', vitalsFor?.patient_name || '')"
      @update:model-value="(v: boolean) => !v && (vitalsFor = null)"
    >
      <form class="grid grid-cols-2 gap-3 sm:grid-cols-3" @submit.prevent="saveVitals">
        <Field v-model="vitals.bp_systolic" type="number" :label="t('BP systolic')" />
        <Field v-model="vitals.bp_diastolic" type="number" :label="t('BP diastolic')" />
        <Field v-model="vitals.pulse" type="number" :label="t('Pulse')" />
        <Field v-model="vitals.temperature" type="number" :label="t('Temperature °C')" />
        <Field v-model="vitals.spo2" type="number" :label="t('SpO2 %')" />
        <Field v-model="vitals.respiratory_rate" type="number" :label="t('Resp. rate')" />
        <Field v-model="vitals.height_cm" type="number" :label="t('Height cm')" />
        <Field v-model="vitals.weight_kg" type="number" :label="t('Weight kg')" />
      </form>
      <template #footer
        ><Btn variant="primary" @click="saveVitals">{{ t('Save vitals') }}</Btn></template
      >
    </Modal>
  </div>
</template>
