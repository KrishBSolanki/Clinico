<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Btn from '@/components/Btn.vue'
import Field from '@/components/Field.vue'
import { Empty } from '@/components/Bits'
import { ApiError, get, M, post } from '@/api/client'
import { addDays, localISO } from '@/stores/appointments'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { useUI } from '@/stores/ui'
import { t } from '@/i18n'

const ui = useUI()
const session = useSession()
const toast = useToast()
const catalog = ref<{ practitioners: any[]; services: any[] } | null>(null)
const practitioner = ref('')
const service = ref('')
const day = ref(addDays(localISO(), 1))
const slots = ref<Array<{ date: string; start: string }>>([])
const time = ref('')
const form = ref({
  first_name: '',
  last_name: '',
  mobile: '',
  dob: '',
  email: '',
  reason: '',
  consent: false,
  consent_sms: true,
  consent_email: false,
})
const done = ref<any>(null)
const busy = ref(false)
const unavailable = ref(false)

onMounted(async () => {
  try {
    catalog.value = await get(M.pub('catalog'))
  } catch (e) {
    unavailable.value = e instanceof ApiError && e.code === 'FEATURE_DISABLED'
    if (!unavailable.value) toast.error(e)
  }
})
watch([practitioner, day], async () => {
  time.value = ''
  slots.value = practitioner.value
    ? await get(M.pub('slots'), { practitioner: practitioner.value, from_date: day.value }).catch(() => [])
    : []
})
const ready = computed(
  () => practitioner.value && time.value && form.value.first_name && form.value.mobile && form.value.consent,
)

async function book() {
  busy.value = true
  try {
    done.value = await post(M.pub('book'), {
      practitioner: practitioner.value,
      service: service.value || undefined,
      appointment_date: day.value,
      start_time: time.value,
      ...form.value,
      consent: form.value.consent ? 1 : 0,
      consent_sms: form.value.consent_sms ? 1 : 0,
      consent_email: form.value.consent_email ? 1 : 0,
    })
  } catch (e) {
    toast.error(e)
    if (e instanceof ApiError && e.code === 'SLOT_CONFLICT') {
      time.value = ''
      slots.value = await get(M.pub('slots'), { practitioner: practitioner.value, from_date: day.value }).catch(
        () => [],
      )
    }
  } finally {
    busy.value = false
  }
}
const hero = computed(() => ui.config.branding?.hero_image)
</script>

<template>
  <div class="min-h-screen bg-background">
    <header class="relative overflow-hidden border-b border-border bg-surface">
      <img v-if="hero" :src="hero" alt="" class="absolute inset-0 h-full w-full object-cover opacity-20" />
      <div class="relative mx-auto max-w-3xl px-4 py-10">
        <p class="text-sm uppercase tracking-widest text-primary">{{ ui.clinicName }}</p>
        <h1 class="mt-1 text-2xl">{{ t('Book an appointment') }}</h1>
        <p class="mt-2 text-muted">
          {{ t('Choose a doctor and a time. You will get a confirmation by SMS or email.') }}
        </p>
        <a
          v-if="!session.isGuest && session.boot?.is_portal"
          href="/clinic/portal"
          class="mt-3 inline-block text-sm text-primary underline"
          >{{ t('Go to my portal') }}</a
        >
      </div>
    </header>
    <main class="mx-auto max-w-3xl px-4 py-8">
      <Empty
        v-if="unavailable"
        icon="calendar"
        :title="t('Online booking is not available')"
        :text="t('Please call the clinic to book.')"
      />
      <section v-else-if="done" class="ch-card p-8 text-center" role="status">
        <p class="font-heading text-2xl">{{ t('You are booked') }}</p>
        <p class="mt-2 text-lg">{{ done.date }} · {{ done.time }} · {{ done.practitioner }}</p>
        <p class="mt-2 text-sm text-muted">{{ t('Reference {0}. Please arrive 10 minutes early.', done.reference) }}</p>
      </section>
      <form v-else class="space-y-6" @submit.prevent="book">
        <section class="ch-card grid gap-4 p-5 sm:grid-cols-2">
          <h2 class="text-lg sm:col-span-2">1 · {{ t('Doctor and time') }}</h2>
          <Field
            v-model="practitioner"
            as="select"
            :label="t('Doctor')"
            :placeholder="t('Choose…')"
            required
            :options="
              (catalog?.practitioners || []).map((p) => ({
                value: p.name,
                label: `${p.practitioner_name}${p.department ? ' · ' + p.department : ''}`,
              }))
            "
          />
          <Field
            v-model="service"
            as="select"
            :label="t('Service')"
            :placeholder="t('Consultation')"
            :options="(catalog?.services || []).map((s) => ({ value: s.name, label: s.name }))"
          />
          <Field v-model="day" type="date" :label="t('Date')" required />
          <fieldset class="sm:col-span-2">
            <legend class="ch-label">{{ t('Time') }}</legend>
            <p v-if="practitioner && !slots.length" class="text-sm text-muted">
              {{ t('No free times on this day. Try another date.') }}
            </p>
            <div class="grid grid-cols-4 gap-2 sm:grid-cols-6" role="radiogroup" :aria-label="t('Time')">
              <button
                v-for="s in slots"
                :key="s.start"
                type="button"
                role="radio"
                :aria-checked="time === s.start"
                class="h-11 rounded-sm border text-sm tabular-nums"
                :class="
                  time === s.start
                    ? 'border-primary bg-primary text-on-primary'
                    : 'border-border bg-surface hover:border-primary'
                "
                @click="time = s.start"
              >
                {{ s.start }}
              </button>
            </div>
          </fieldset>
        </section>
        <section class="ch-card grid gap-4 p-5 sm:grid-cols-2">
          <h2 class="text-lg sm:col-span-2">2 · {{ t('Your details') }}</h2>
          <Field v-model="form.first_name" :label="t('First name')" required />
          <Field v-model="form.last_name" :label="t('Last name')" />
          <Field v-model="form.mobile" type="tel" :label="t('Mobile')" required />
          <Field
            v-model="form.dob"
            type="date"
            :label="t('Date of birth')"
            :hint="t('Helps us find your existing record')"
          />
          <Field v-model="form.email" type="email" class="sm:col-span-2" :label="t('Email')" />
          <Field v-model="form.reason" as="textarea" class="sm:col-span-2" :rows="2" :label="t('Reason for visit')" />
          <div class="space-y-2 text-sm sm:col-span-2">
            <label class="flex items-start gap-2"
              ><input v-model="form.consent" type="checkbox" class="mt-1 h-4 w-4" required /><span>{{
                t(
                  'I consent to the clinic processing my personal and health data to provide care (Digital Personal Data Protection Act, 2023).',
                )
              }}</span></label
            >
            <label class="flex items-center gap-2"
              ><input v-model="form.consent_sms" type="checkbox" class="h-4 w-4" />{{
                t('Send me SMS reminders')
              }}</label
            >
            <label class="flex items-center gap-2"
              ><input v-model="form.consent_email" type="checkbox" class="h-4 w-4" />{{ t('Send me emails') }}</label
            >
          </div>
        </section>
        <Btn type="submit" variant="primary" class="w-full" :disabled="!ready" :loading="busy">{{
          t('Confirm booking')
        }}</Btn>
      </form>
    </main>
  </div>
</template>
