<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Modal from './Modal.vue'
import Btn from './Btn.vue'
import Field from './Field.vue'
import PatientPicker, { type PatientHit } from './PatientPicker.vue'
import { ApiError, get, M, post } from '@/api/client'
import { localISO, type Appointment, type Practitioner } from '@/stores/appointments'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

interface Slot {
  date: string
  start: string
  end: string
  available: boolean
  booked: number
  capacity: number
}

const props = defineProps<{ practitioners: Practitioner[]; date?: string; practitioner?: string; walkIn?: boolean }>()
const open = defineModel<boolean>({ default: false })
const emit = defineEmits<{ booked: [Appointment] }>()
const toast = useToast()

const patient = ref<PatientHit | null>(null)
const prac = ref('')
const service = ref('')
const day = ref(localISO())
const time = ref('')
const mode = ref('In Clinic')
const reason = ref('')
const slots = ref<Slot[]>([])
const services = ref<Array<{ name: string; service_type: string }>>([])
const loadingSlots = ref(false)
const saving = ref(false)

watch(open, async (v) => {
  if (!v) return
  prac.value = props.practitioner || props.practitioners[0]?.name || ''
  day.value = props.date || localISO()
  time.value = ''
  patient.value = null
  reason.value = ''
  mode.value = props.walkIn ? 'Walk-in' : 'In Clinic'
  if (!services.value.length) {
    try {
      services.value = (await get(M.pub('catalog'))).services
    } catch {
      services.value = []
    }
  }
})

watch([prac, day, open], async () => {
  if (!open.value || !prac.value || props.walkIn) return
  loadingSlots.value = true
  try {
    slots.value = await get<Slot[]>(M.appt('get_slots'), { practitioner: prac.value, from_date: day.value })
  } catch (e) {
    toast.error(e)
    slots.value = []
  } finally {
    loadingSlots.value = false
  }
})

const canSave = computed(() => !!patient.value && !!prac.value && (props.walkIn || !!time.value))

async function save() {
  if (!canSave.value) return
  saving.value = true
  try {
    const method = props.walkIn ? 'walk_in' : 'book'
    const appt = await post<Appointment>(M.appt(method), {
      patient: patient.value!.name,
      practitioner: prac.value,
      service: service.value || undefined,
      appointment_date: day.value,
      start_time: time.value || undefined,
      mode: props.walkIn ? undefined : mode.value,
      reason: reason.value || undefined,
    })
    toast.success(props.walkIn ? t('Walk-in added with token {0}', appt.token_number) : t('Appointment booked'))
    emit('booked', appt)
    open.value = false
  } catch (e) {
    toast.error(e)
    if (e instanceof ApiError && e.code === 'SLOT_CONFLICT') {
      time.value = ''
      slots.value = await get<Slot[]>(M.appt('get_slots'), { practitioner: prac.value, from_date: day.value })
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal v-model="open" :title="walkIn ? t('New walk-in') : t('Book appointment')" wide>
    <form class="grid gap-4 md:grid-cols-2" @submit.prevent="save">
      <div class="md:col-span-2">
        <PatientPicker v-if="!patient" :label="t('Patient')" autofocus @select="patient = $event" />
        <div v-else class="flex items-center justify-between rounded border border-primary/40 bg-primary/5 px-3 py-2">
          <div>
            <p class="font-medium">{{ patient.full_name }}</p>
            <p class="text-sm text-muted">{{ patient.name }} · {{ patient.mobile }}</p>
          </div>
          <Btn size="sm" variant="ghost" @click="patient = null">{{ t('Change') }}</Btn>
        </div>
      </div>
      <Field
        v-model="prac"
        as="select"
        :label="t('Practitioner')"
        required
        :options="practitioners.map((p) => ({ value: p.name, label: p.practitioner_name }))"
      />
      <Field
        v-model="service"
        as="select"
        :label="t('Service')"
        :placeholder="t('Default')"
        :options="services.map((s) => ({ value: s.name, label: s.name }))"
      />
      <template v-if="!walkIn">
        <Field v-model="day" type="date" :label="t('Date')" required />
        <Field
          v-model="mode"
          as="select"
          :label="t('Mode')"
          :options="[
            { value: 'In Clinic', label: t('In Clinic') },
            { value: 'Video', label: t('Video') },
          ]"
        />
        <fieldset class="md:col-span-2">
          <legend class="ch-label">{{ t('Available times') }}</legend>
          <div v-if="loadingSlots" class="grid grid-cols-4 gap-2 sm:grid-cols-8">
            <div v-for="i in 16" :key="i" class="ch-skeleton h-10" />
          </div>
          <p v-else-if="!slots.length" class="text-sm text-muted">{{ t('No working hours on this day') }}</p>
          <div
            v-else
            class="grid grid-cols-4 gap-2 sm:grid-cols-8"
            role="radiogroup"
            :aria-label="t('Available times')"
          >
            <button
              v-for="s in slots"
              :key="s.start"
              type="button"
              role="radio"
              :aria-checked="time === s.start"
              :disabled="!s.available"
              class="h-10 rounded-sm border text-sm tabular-nums transition-colors disabled:cursor-not-allowed disabled:opacity-40"
              :class="
                time === s.start ? 'border-primary bg-primary text-on-primary' : 'border-border hover:border-primary'
              "
              :title="s.booked ? t('{0} of {1} booked', s.booked, s.capacity) : ''"
              @click="time = s.start"
            >
              {{ s.start }}
            </button>
          </div>
        </fieldset>
      </template>
      <Field v-model="reason" as="textarea" class="md:col-span-2" :label="t('Reason for visit')" :rows="2" />
    </form>
    <template #footer>
      <Btn variant="ghost" @click="open = false">{{ t('Cancel') }}</Btn>
      <Btn variant="primary" :disabled="!canSave" :loading="saving" @click="save">{{
        walkIn ? t('Add to queue') : t('Book')
      }}</Btn>
    </template>
  </Modal>
</template>
