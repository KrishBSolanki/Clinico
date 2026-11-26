<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { get, M } from '@/api/client'
import { Kpi, Skeleton } from '@/components/Bits'
import StatusBadge from '@/components/StatusBadge.vue'
import { useRealtime } from '@/composables/useRealtime'
import { useSession } from '@/stores/session'
import { useUI } from '@/stores/ui'
import { fmtTime, localISO, type Appointment } from '@/stores/appointments'
import { t } from '@/i18n'

const session = useSession()
const ui = useUI()
const data = ref<any>(null)
const upcoming = ref<Appointment[]>([])
const utilisation = ref<any[]>([])
const loading = ref(true)
const range = ref<'today' | 'week' | 'month'>('today')

const dates = computed(() => {
  const end = new Date()
  const start = new Date()
  if (range.value === 'week') start.setDate(start.getDate() - 6)
  if (range.value === 'month') start.setDate(start.getDate() - 29)
  return [localISO(start), localISO(end)]
})

async function load() {
  loading.value = !data.value
  try {
    const [summary, list] = await Promise.all([
      get(M.reports('dashboard_summary'), {
        from_date: dates.value[0],
        to_date: dates.value[1],
        branch: session.branch || undefined,
      }),
      get<Appointment[]>(M.appt('today'), { branch: session.branch || undefined }),
    ])
    data.value = summary
    upcoming.value = list.filter((a) => !['Completed', 'Cancelled', 'No Show'].includes(a.status)).slice(0, 12)
    if (ui.config.widgets.some((w) => w.widget === 'utilisation')) {
      utilisation.value = await get(M.reports('utilisation'), {
        from_date: dates.value[0],
        to_date: dates.value[1],
      }).catch(() => [])
    }
  } finally {
    loading.value = false
  }
}
onMounted(load)
useRealtime('clinic_appointment_update', load)
useRealtime('clinic_queue_update', load)

const money = (n: number) =>
  new Intl.NumberFormat(session.boot?.lang || 'en-IN', {
    style: 'currency',
    currency: session.boot?.currency || 'INR',
    maximumFractionDigits: 0,
  }).format(n || 0)

const cols = computed(() => Math.min(Math.max(ui.config.layout?.dashboard_columns || 3, 1), 6))
const widgets = computed(() => ui.config.widgets.filter((w) => w.enabled))
const WIDGET_SPAN: Record<number, string> = {
  1: 'lg:col-span-1',
  2: 'lg:col-span-2',
  3: 'lg:col-span-3',
  4: 'lg:col-span-4',
}
const ROW_SPAN: Record<number, string> = { 1: 'lg:row-span-1', 2: 'lg:row-span-2', 3: 'lg:row-span-3' }
const GRID: Record<number, string> = {
  1: 'lg:grid-cols-1',
  2: 'lg:grid-cols-2',
  3: 'lg:grid-cols-3',
  4: 'lg:grid-cols-4',
  5: 'lg:grid-cols-5',
  6: 'lg:grid-cols-6',
}
const greeting = computed(() => {
  const h = new Date().getHours()
  return h < 12 ? t('Good morning') : h < 17 ? t('Good afternoon') : t('Good evening')
})
const RANGES = ['today', 'week', 'month'] as const
function setRange(r: (typeof RANGES)[number]) {
  range.value = r
  load()
}
</script>

<template>
  <div class="mx-auto max-w-7xl space-y-6">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <p class="text-sm text-muted">
          {{ new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }) }}
        </p>
        <h1 class="text-2xl">{{ greeting }}, {{ (session.boot?.full_name || '').split(' ')[0] }}</h1>
      </div>
      <div
        class="inline-flex rounded-sm border border-border bg-surface p-0.5"
        role="radiogroup"
        :aria-label="t('Range')"
      >
        <button
          v-for="r in RANGES"
          :key="r"
          role="radio"
          :aria-checked="range === r"
          class="rounded-sm px-3 py-1.5 text-sm font-medium"
          :class="range === r ? 'bg-primary text-on-primary' : 'text-muted hover:text-text'"
          @click="setRange(r)"
        >
          {{ t(r === 'today' ? 'Today' : r === 'week' ? '7 days' : '30 days') }}
        </button>
      </div>
    </div>

    <div v-if="loading" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <div v-for="i in 6" :key="i" class="ch-card p-5"><Skeleton /></div>
    </div>

    <div v-else class="grid auto-rows-[minmax(8.5rem,auto)] grid-cols-1 gap-4 sm:grid-cols-2" :class="GRID[cols]">
      <section
        v-for="w in widgets"
        :key="w.widget"
        class="ch-card p-5"
        :class="[WIDGET_SPAN[Math.min(w.width, cols)], ROW_SPAN[w.height]]"
        :aria-label="t(w.widget.replace(/_/g, ' '))"
      >
        <Kpi
          v-if="w.widget === 'appointments_today'"
          :label="t('Appointments today')"
          :value="data?.appointments_today?.total ?? 0"
          icon="calendar"
        >
          <div class="mt-auto flex flex-wrap gap-1.5">
            <span v-for="(n, s) in data?.appointments_today?.by_status" :key="s" class="text-xs text-muted"
              >{{ t(String(s)) }} {{ n }} ·</span
            >
          </div>
        </Kpi>
        <Kpi
          v-else-if="w.widget === 'queue'"
          :label="t('Queue now')"
          :value="data?.queue?.Waiting ?? 0"
          :hint="t('waiting')"
          icon="door"
          tone="accent"
        >
          <dl class="mt-2 grid grid-cols-3 gap-2 text-center text-sm">
            <div v-for="s in ['Called', 'In Room', 'Done']" :key="s" class="rounded-sm bg-background py-2">
              <dt class="text-xs text-muted">{{ t(s) }}</dt>
              <dd class="font-heading text-lg tabular-nums">{{ data?.queue?.[s] ?? 0 }}</dd>
            </div>
          </dl>
        </Kpi>
        <Kpi
          v-else-if="w.widget === 'revenue'"
          :label="t('Revenue')"
          :value="money(data?.revenue?.net)"
          :hint="t('{0} invoices', data?.revenue?.count ?? 0)"
          icon="billing"
          tone="success"
        />
        <Kpi
          v-else-if="w.widget === 'no_show_rate'"
          :label="t('No-show rate')"
          :value="(data?.no_show_rate?.rate ?? 0) + '%'"
          :hint="t('Cancellations {0}%', data?.no_show_rate?.cancellation_rate ?? 0)"
          icon="alert"
          tone="danger"
        />
        <Kpi
          v-else-if="w.widget === 'outstanding'"
          :label="t('Outstanding')"
          :value="money(data?.outstanding?.amount)"
          icon="billing"
          tone="warning"
        />
        <Kpi
          v-else-if="w.widget === 'low_stock'"
          :label="t('Low stock items')"
          :value="data?.low_stock?.count ?? '–'"
          icon="pill"
          tone="warning"
        />
        <Kpi
          v-else-if="w.widget === 'near_expiry'"
          :label="t('Batches near expiry')"
          :value="data?.near_expiry?.count ?? '–'"
          icon="clock"
          tone="danger"
        />
        <Kpi
          v-else-if="w.widget === 'lab_pending'"
          :label="t('Lab orders pending')"
          :value="data?.lab_pending?.count ?? 0"
          icon="flask"
          tone="info"
        />
        <Kpi
          v-else-if="w.widget === 'new_patients'"
          :label="t('New patients')"
          :value="data?.new_patients?.new ?? 0"
          :hint="t('{0} returning', data?.new_patients?.returning ?? 0)"
          icon="users"
        />
        <div v-else-if="w.widget === 'upcoming'" class="flex h-full flex-col">
          <div class="mb-3 flex items-center justify-between">
            <h2 class="text-lg">{{ t('Up next') }}</h2>
            <RouterLink to="/appointments" class="text-sm text-primary hover:underline">{{
              t('All appointments')
            }}</RouterLink>
          </div>
          <p v-if="!upcoming.length" class="text-sm text-muted">{{ t('Nothing scheduled for the rest of today.') }}</p>
          <ul class="divide-y divide-border/70">
            <li v-for="a in upcoming" :key="a.name" class="flex items-center gap-3 py-2">
              <span class="w-12 font-heading tabular-nums">{{ fmtTime(a.start_time) }}</span>
              <span class="min-w-0 flex-1 truncate"
                ><RouterLink :to="`/patients/${a.patient}`" class="font-medium hover:underline">{{
                  a.patient_name
                }}</RouterLink>
                <span class="text-sm text-muted">· {{ a.practitioner_name }}</span></span
              >
              <StatusBadge :status="a.status" />
            </li>
          </ul>
        </div>
        <div v-else-if="w.widget === 'utilisation'">
          <h2 class="mb-3 text-lg">{{ t('Practitioner utilisation') }}</h2>
          <ul class="space-y-2">
            <li v-for="u in utilisation.slice(0, 6)" :key="u.practitioner" class="text-sm">
              <div class="flex justify-between">
                <span>{{ u.practitioner_name }}</span><span class="tabular-nums text-muted">{{ u.utilisation }}%</span>
              </div>
              <div
                class="mt-1 h-2 rounded-full bg-background"
                role="progressbar"
                :aria-valuenow="u.utilisation"
                aria-valuemin="0"
                aria-valuemax="100"
                :aria-label="u.practitioner_name"
              >
                <div class="h-2 rounded-full bg-primary" :style="{ width: Math.min(u.utilisation, 100) + '%' }" />
              </div>
            </li>
          </ul>
        </div>
      </section>
    </div>
  </div>
</template>
