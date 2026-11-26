<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Btn from '@/components/Btn.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { Empty } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { fmtTime, localISO } from '@/stores/appointments'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { useUI } from '@/stores/ui'
import { t } from '@/i18n'

const session = useSession()
const ui = useUI()
const toast = useToast()
const appointments = ref<any[]>([])
const results = ref<any[]>([])
const loading = ref(true)
const rating = ref<Record<string, number>>({})

async function load() {
  loading.value = true
  try {
    ;[appointments.value, results.value] = await Promise.all([get(M.pub('my_appointments')), get(M.pub('my_results'))])
  } catch (e) {
    toast.error(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)

const upcoming = computed(() =>
  appointments.value.filter((a) => a.appointment_date >= localISO() && ['Scheduled', 'Confirmed'].includes(a.status)),
)
const past = computed(() => appointments.value.filter((a) => !upcoming.value.includes(a)))

async function cancel(name: string) {
  if (!window.confirm(t('Cancel this appointment?'))) return
  try {
    await post(M.pub('portal_cancel'), { name })
    toast.success(t('Appointment cancelled'))
    await load()
  } catch (e) {
    toast.error(e)
  }
}
async function feedback(name: string) {
  try {
    await post(M.pub('submit_feedback'), { appointment: name, rating: (rating.value[name] || 0) / 5 })
    toast.success(t('Thank you for your feedback'))
  } catch (e) {
    toast.error(e)
  }
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <header class="border-b border-border bg-surface">
      <div class="mx-auto flex max-w-4xl items-center justify-between px-4 py-4">
        <span class="font-heading text-lg">{{ ui.clinicName }}</span>
        <div class="flex items-center gap-3 text-sm">
          <span class="text-muted">{{ session.boot?.full_name }}</span>
          <a href="/?cmd=web_logout" class="text-primary hover:underline">{{ t('Log out') }}</a>
        </div>
      </div>
    </header>
    <main class="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <h1 class="text-2xl">{{ t('My clinic') }}</h1>
        <RouterLink
          to="/book"
          class="inline-flex items-center rounded-sm bg-primary px-4 font-medium text-on-primary"
          :style="{ minHeight: 'var(--touch)' }"
          >{{ t('Book appointment') }}</RouterLink
        >
      </div>
      <div v-if="loading" class="space-y-3"><div v-for="i in 4" :key="i" class="ch-skeleton h-14" /></div>
      <template v-else>
        <section class="ch-card p-5">
          <h2 class="mb-3 text-lg">{{ t('Upcoming') }}</h2>
          <Empty v-if="!upcoming.length" icon="calendar" :title="t('No upcoming appointments')" />
          <ul class="divide-y divide-border/70">
            <li v-for="a in upcoming" :key="a.name" class="flex flex-wrap items-center gap-3 py-3">
              <div class="min-w-0 flex-1">
                <p class="font-medium">{{ a.appointment_date }} · {{ fmtTime(a.start_time) }}</p>
                <p class="text-sm text-muted">{{ a.practitioner_name }}</p>
              </div>
              <a
                v-if="a.video_link"
                :href="a.video_link"
                target="_blank"
                rel="noopener"
                class="text-sm text-primary underline"
                >{{ t('Join video') }}</a
              >
              <StatusBadge :status="a.status" />
              <Btn size="sm" variant="ghost" @click="cancel(a.name)">{{ t('Cancel') }}</Btn>
            </li>
          </ul>
        </section>
        <section class="ch-card p-5">
          <h2 class="mb-3 text-lg">{{ t('Lab results') }}</h2>
          <Empty v-if="!results.length" icon="flask" :title="t('No results yet')" />
          <ul class="divide-y divide-border/70">
            <li v-for="r in results" :key="r.name" class="flex items-center justify-between py-3">
              <span
                ><span class="font-medium">{{ r.test_template }}</span>
                <span class="text-sm text-muted">{{ (r.verified_on || '').slice(0, 10) }}</span></span
              >
              <a
                :href="`/api/method/clinic_hub.api.encounters.download_pdf?kind=lab_report&name=${encodeURIComponent(r.name)}`"
                class="text-sm text-primary underline"
                >{{ t('Download') }}</a
              >
            </li>
          </ul>
        </section>
        <section class="ch-card p-5">
          <h2 class="mb-3 text-lg">{{ t('Past visits') }}</h2>
          <ul class="divide-y divide-border/70">
            <li v-for="a in past" :key="a.name" class="flex flex-wrap items-center gap-3 py-3">
              <div class="min-w-0 flex-1">
                <p class="font-medium">{{ a.appointment_date }} · {{ a.practitioner_name }}</p>
                <p v-if="a.outstanding_amount" class="text-sm text-warning">{{ t('Due {0}', a.outstanding_amount) }}</p>
              </div>
              <StatusBadge :status="a.status" />
              <div
                v-if="a.status === 'Completed'"
                class="flex items-center gap-1"
                role="radiogroup"
                :aria-label="t('Rate this visit')"
              >
                <button
                  v-for="n in 5"
                  :key="n"
                  type="button"
                  role="radio"
                  :aria-checked="rating[a.name] === n"
                  :aria-label="t('{0} stars', n)"
                  class="text-lg"
                  :class="(rating[a.name] || 0) >= n ? 'text-warning' : 'text-border'"
                  @click="rating[a.name] = n"
                >
                  ★
                </button>
                <Btn v-if="rating[a.name]" size="sm" variant="ghost" @click="feedback(a.name)">{{ t('Send') }}</Btn>
              </div>
            </li>
          </ul>
        </section>
      </template>
    </main>
  </div>
</template>
