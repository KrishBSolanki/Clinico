<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Btn from '@/components/Btn.vue'
import Icon from '@/components/Icon.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import VirtualList from '@/components/VirtualList.vue'
import BookingModal from '@/components/BookingModal.vue'
import AppointmentDrawer from '@/components/AppointmentDrawer.vue'
import { Empty, Segmented } from '@/components/Bits'
import { addDays, fmtTime, localISO, toMinutes, useAppointments, type Appointment } from '@/stores/appointments'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { useRealtime, useShortcuts } from '@/composables/useRealtime'
import { t } from '@/i18n'

const store = useAppointments()
const session = useSession()
const toast = useToast()
const route = useRoute()
const booking = ref(false)
const drawer = ref(false)
const selected = ref<string | null>(null)
const dragging = ref<string | null>(null)
const resource = ref<'practitioner' | 'room'>('practitioner')

const DAY_START = 8 * 60
const DAY_END = 20 * 60
const STEP = 15
const PX = 1.6 // pixels per minute
const hours = Array.from({ length: (DAY_END - DAY_START) / 60 }, (_, i) => DAY_START / 60 + i)

onMounted(async () => {
  if (session.boot?.practitioner && session.hasRole('Doctor') && !session.hasRole('Receptionist'))
    store.practitioner = session.boot.practitioner
  await store.fetch(session.branch)
  if (route.query.open) openDrawer(String(route.query.open))
})
watch(
  () => [store.date, store.view, store.practitioner],
  () => store.fetch(session.branch),
)
useRealtime('clinic_appointment_update', () => store.fetch(session.branch))
useShortcuts({
  n: () => (booking.value = true),
  t: () => (store.date = localISO()),
  arrowleft: () => shift(-1),
  arrowright: () => shift(1),
})

function shift(dir: number) {
  store.date = addDays(store.date, dir * (store.view === 'week' ? 7 : 1))
}
function openDrawer(name: string) {
  selected.value = name
  drawer.value = true
}

const columns = computed(() => {
  if (store.view === 'week') {
    const [from] = store.range
    return Array.from({ length: 7 }, (_, i) => {
      const d = addDays(from, i)
      return {
        key: d,
        label: new Date(d + 'T00:00:00').toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' }),
        date: d,
        practitioner: store.practitioner || undefined,
      }
    })
  }
  if (resource.value === 'room') {
    const rooms = [...new Set(store.items.map((a) => a.room).filter(Boolean))] as string[]
    return rooms.map((r) => ({ key: r, label: r, date: store.date, room: r }))
  }
  return store.practitioners.map((p) => ({
    key: p.name,
    label: p.practitioner_name,
    date: store.date,
    practitioner: p.name,
    color: p.calendar_color,
  }))
})

function itemsFor(col: { date: string; practitioner?: string; room?: string }) {
  return store.items.filter(
    (a) =>
      a.appointment_date === col.date &&
      (!col.practitioner || a.practitioner === col.practitioner) &&
      (!col.room || a.room === col.room) &&
      a.status !== 'Cancelled',
  )
}
function blockStyle(a: Appointment) {
  const start = toMinutes(a.start_time)
  const end = a.end_time ? toMinutes(a.end_time) : start + (a.duration || 15)
  return { top: (start - DAY_START) * PX + 'px', height: Math.max((end - start) * PX - 2, 22) + 'px' }
}
function onDragStart(e: DragEvent, a: Appointment) {
  if (!['Scheduled', 'Confirmed'].includes(a.status)) return e.preventDefault()
  dragging.value = a.name
  e.dataTransfer?.setData('text/plain', a.name)
}
async function onDrop(e: DragEvent, col: { date: string; practitioner?: string }) {
  const name = dragging.value
  dragging.value = null
  if (!name) return
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const minutes = DAY_START + Math.round((e.clientY - rect.top) / PX / STEP) * STEP
  const hh = String(Math.floor(minutes / 60)).padStart(2, '0')
  const mm = String(minutes % 60).padStart(2, '0')
  try {
    await store.reschedule(name, col.date, `${hh}:${mm}`, col.practitioner)
    toast.success(t('Moved to {0}', `${hh}:${mm}`))
  } catch (err) {
    toast.error(err)
  }
}
const nowTop = computed(() => {
  const d = new Date()
  const m = d.getHours() * 60 + d.getMinutes()
  return m >= DAY_START && m <= DAY_END ? (m - DAY_START) * PX : null
})
const title = computed(() =>
  store.view === 'week'
    ? `${store.range[0]} – ${store.range[1]}`
    : new Date(store.date + 'T00:00:00').toLocaleDateString(undefined, {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
        year: 'numeric',
      }),
)
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-xl">{{ t('Appointments') }}</h1>
      <Segmented
        v-model="store.view"
        :label="t('View')"
        :options="[
          { value: 'day', label: t('Day') },
          { value: 'week', label: t('Week') },
          { value: 'list', label: t('List') },
        ]"
      />
      <Segmented
        v-if="store.view === 'day'"
        v-model="resource"
        :label="t('Group by')"
        :options="[
          { value: 'practitioner', label: t('Practitioner') },
          { value: 'room', label: t('Room') },
        ]"
      />
      <Btn variant="primary" icon="plus" @click="booking = true"
        >{{ t('Book') }} <span class="ch-kbd ml-1 hidden bg-transparent text-on-primary/80 sm:inline">N</span></Btn
      >
    </div>

    <div class="ch-card flex flex-wrap items-center gap-2 p-2">
      <Btn variant="ghost" size="sm" icon="left" :label="t('Previous')" @click="shift(-1)" />
      <Btn variant="ghost" size="sm" @click="store.date = localISO()">{{ t('Today') }}</Btn>
      <Btn variant="ghost" size="sm" icon="right" :label="t('Next')" @click="shift(1)" />
      <input v-model="store.date" type="date" class="ch-input h-9 w-40" :aria-label="t('Date')" />
      <span class="font-heading text-lg">{{ title }}</span>
      <select v-model="store.practitioner" class="ch-input ml-auto h-9 w-56" :aria-label="t('Practitioner')">
        <option value="">{{ t('All practitioners') }}</option>
        <option v-for="p in store.practitioners" :key="p.name" :value="p.name">{{ p.practitioner_name }}</option>
      </select>
    </div>

    <div v-if="store.loading && !store.items.length" class="ch-card space-y-2 p-4">
      <div v-for="i in 8" :key="i" class="ch-skeleton h-8" />
    </div>

    <!-- List -->
    <div v-else-if="store.view === 'list'" class="ch-card overflow-hidden">
      <Empty
        v-if="!store.items.length"
        icon="calendar"
        :title="t('No appointments')"
        :text="t('Nothing booked for this day yet.')"
      />
      <VirtualList v-else :items="store.items" :row-height="60" class="h-[65vh]" :label="t('Appointments')">
        <template #default="{ item }">
          <button
            class="flex h-full w-full items-center gap-4 border-b border-border/70 px-4 text-left hover:bg-primary/5"
            @click="openDrawer(item.name)"
          >
            <span class="w-14 font-heading tabular-nums">{{ fmtTime(item.start_time) }}</span>
            <span class="min-w-0 flex-1"
              ><span class="block truncate font-medium">{{ item.patient_name }}</span
              ><span class="block truncate text-sm text-muted"
                >{{ item.practitioner_name }} · {{ item.service || t('Consultation') }}</span
              ></span
            >
            <span v-if="item.token_number" class="hidden text-sm text-muted sm:inline">#{{ item.token_number }}</span>
            <StatusBadge :status="item.status" />
          </button>
        </template>
      </VirtualList>
    </div>

    <!-- Day / week grid -->
    <div v-else class="ch-card overflow-auto">
      <Empty
        v-if="!columns.length"
        icon="calendar"
        :title="t('No practitioners')"
        :text="t('Add practitioners and schedules to start booking.')"
      />
      <div v-else class="flex min-w-max">
        <div class="sticky left-0 z-10 w-14 shrink-0 border-r border-border bg-surface">
          <div class="h-11 border-b border-border" />
          <div class="relative" :style="{ height: (DAY_END - DAY_START) * PX + 'px' }">
            <span
              v-for="h in hours"
              :key="h"
              class="absolute right-2 -translate-y-2 text-xs tabular-nums text-muted"
              :style="{ top: (h * 60 - DAY_START) * PX + 'px' }"
              >{{ String(h).padStart(2, '0') }}:00</span
            >
          </div>
        </div>
        <div v-for="col in columns" :key="col.key" class="w-56 shrink-0 border-r border-border last:border-r-0">
          <div
            class="sticky top-0 z-10 flex h-11 items-center gap-2 border-b border-border bg-surface px-3 text-sm font-medium"
          >
            <span
              v-if="'color' in col && col.color"
              class="h-2.5 w-2.5 rounded-full"
              :style="{ background: col.color as string }"
              aria-hidden="true"
            />
            <span class="truncate">{{ col.label }}</span>
          </div>
          <div
            class="relative"
            :style="{
              height: (DAY_END - DAY_START) * PX + 'px',
              backgroundImage: 'linear-gradient(to bottom, rgb(var(--c-border) / 0.6) 1px, transparent 1px)',
              backgroundSize: `100% ${60 * PX}px`,
            }"
            @dragover.prevent
            @drop="onDrop($event, col)"
          >
            <div
              v-if="nowTop !== null && col.date === localISO()"
              class="pointer-events-none absolute inset-x-0 z-[5] h-0.5 bg-accent"
              :style="{ top: nowTop + 'px' }"
              aria-hidden="true"
            />
            <button
              v-for="a in itemsFor(col)"
              :key="a.name"
              class="absolute inset-x-1 overflow-hidden rounded-sm border-l-4 bg-primary/10 px-2 py-1 text-left text-xs hover:bg-primary/20 focus:z-10"
              :class="[
                dragging === a.name ? 'opacity-50' : '',
                a.status === 'No Show'
                  ? 'border-danger opacity-60'
                  : a.status === 'Completed'
                    ? 'border-success'
                    : 'border-primary',
              ]"
              :style="blockStyle(a)"
              :draggable="['Scheduled', 'Confirmed'].includes(a.status)"
              :aria-label="`${fmtTime(a.start_time)} ${a.patient_name}, ${t(a.status)}`"
              @dragstart="onDragStart($event, a)"
              @click="openDrawer(a.name)"
            >
              <span class="block truncate font-medium">{{ fmtTime(a.start_time) }} {{ a.patient_name }}</span>
              <span class="block truncate text-muted"
                >{{ t(a.status) }}<template v-if="store.view === 'week'"> · {{ a.practitioner_name }}</template></span
              >
            </button>
          </div>
        </div>
      </div>
    </div>
    <p class="flex items-center gap-2 text-xs text-muted">
      <Icon name="grip" :size="14" />{{
        t('Drag a scheduled appointment to reschedule. Conflicts are checked on the server.')
      }}
    </p>

    <BookingModal
      v-model="booking"
      :practitioners="store.practitioners"
      :date="store.date"
      :practitioner="store.practitioner"
      @booked="store.fetch(session.branch)"
    />
    <AppointmentDrawer v-model="drawer" :name="selected" />
  </div>
</template>
