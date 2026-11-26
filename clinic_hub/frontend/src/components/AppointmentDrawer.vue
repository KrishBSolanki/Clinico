<script setup lang="ts">
import { ref, watch } from 'vue'
import Modal from './Modal.vue'
import Btn from './Btn.vue'
import Field from './Field.vue'
import StatusBadge from './StatusBadge.vue'
import { get, M } from '@/api/client'
import { fmtTime, useAppointments, type Appointment } from '@/stores/appointments'
import { useToast } from '@/stores/toast'
import { useUI } from '@/stores/ui'
import { t } from '@/i18n'

const props = defineProps<{ name: string | null }>()
const open = defineModel<boolean>({ default: false })
const store = useAppointments()
const toast = useToast()
const ui = useUI()
const appt = ref<(Appointment & Record<string, any>) | null>(null)
const busy = ref('')
const reason = ref('')

watch(
  () => [open.value, props.name],
  async () => {
    if (!open.value || !props.name) return
    appt.value = null
    appt.value = await get(M.appt('get_appointment'), { name: props.name }).catch((e) => {
      toast.error(e)
      return null
    })
  },
  { immediate: true },
)

const ACTION_VARIANT: Record<string, 'primary' | 'outline' | 'danger'> = {
  Confirm: 'outline',
  'Check In': 'primary',
  'Start Consultation': 'primary',
  Complete: 'primary',
  Cancel: 'danger',
  'Mark No Show': 'outline',
  Reopen: 'outline',
}

async function run(action: string) {
  if (!appt.value) return
  if (action === 'Cancel' && !reason.value.trim()) {
    toast.push(t('Enter a cancellation reason'), 'warning')
    return
  }
  busy.value = action
  try {
    appt.value = await store.act(appt.value.name, action, action === 'Cancel' ? reason.value : undefined)
    toast.success(t('{0}: done', t(action)))
  } catch (e) {
    toast.error(e)
    appt.value = await get(M.appt('get_appointment'), { name: appt.value!.name })
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <Modal v-model="open" :title="appt ? appt.patient_name : t('Appointment')" side>
    <div v-if="!appt" class="space-y-3"><div v-for="i in 6" :key="i" class="ch-skeleton h-8" /></div>
    <div v-else class="space-y-5">
      <div class="flex items-center justify-between">
        <StatusBadge :status="appt.status" />
        <span class="text-sm text-muted">{{ appt.name }}</span>
      </div>
      <dl class="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <div>
          <dt class="ch-label">{{ t('When') }}</dt>
          <dd>{{ appt.appointment_date }} · {{ fmtTime(appt.start_time) }}–{{ fmtTime(appt.end_time || '') }}</dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Practitioner') }}</dt>
          <dd>{{ appt.practitioner_name }}</dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Service') }}</dt>
          <dd>{{ appt.service || '—' }}</dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Room') }}</dt>
          <dd>{{ appt.room || '—' }}</dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Mode') }}</dt>
          <dd>{{ t(appt.mode || 'In Clinic') }}</dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Token') }}</dt>
          <dd>{{ appt.token_number || '—' }}</dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Fee') }}</dt>
          <dd>
            {{ appt.fee_amount ?? '—' }}
            <span v-if="appt.is_follow_up" class="text-xs text-success">{{ t('follow-up') }}</span>
          </dd>
        </div>
        <div>
          <dt class="ch-label">{{ t('Invoice') }}</dt>
          <dd>
            {{ appt.sales_invoice || '—' }} <span class="text-muted">{{ appt.invoice_status }}</span>
          </dd>
        </div>
        <div v-if="appt.outstanding_amount" class="col-span-2">
          <dt class="ch-label">{{ t('Outstanding') }}</dt>
          <dd class="font-medium text-warning">{{ appt.outstanding_amount }}</dd>
        </div>
        <div v-if="appt.reason" class="col-span-2">
          <dt class="ch-label">{{ t('Reason') }}</dt>
          <dd>{{ appt.reason }}</dd>
        </div>
        <div v-if="appt.video_link" class="col-span-2">
          <dt class="ch-label">{{ t('Video') }}</dt>
          <dd>
            <a :href="appt.video_link" target="_blank" rel="noopener" class="text-primary underline">{{
              t('Join video call')
            }}</a>
          </dd>
        </div>
      </dl>
      <div v-if="appt.allowed_actions?.includes('Cancel')">
        <Field v-model="reason" :label="t('Cancellation reason')" :placeholder="t('Required to cancel')" />
      </div>
      <div v-if="appt.reschedule_history?.length">
        <h3 class="ch-label">{{ t('Reschedule history') }}</h3>
        <ul class="space-y-1 text-sm text-muted">
          <li v-for="h in appt.reschedule_history" :key="h.name">
            {{ h.from_date }} {{ fmtTime(h.from_time || '') }} → {{ h.to_date }} {{ fmtTime(h.to_time || '') }}
          </li>
        </ul>
      </div>
      <div class="flex gap-2">
        <RouterLink :to="`/patients/${appt.patient}`" class="text-sm text-primary hover:underline">{{
          t('Open patient')
        }}</RouterLink>
        <RouterLink
          v-if="appt.encounter"
          :to="`/consult/${appt.encounter}`"
          class="text-sm text-primary hover:underline"
          >{{ t('Open consultation') }}</RouterLink
        >
      </div>
    </div>
    <template #footer>
      <template v-for="a in appt?.allowed_actions || []" :key="a">
        <Btn
          v-if="!ui.isHidden('action', a)"
          :variant="ACTION_VARIANT[a] || 'outline'"
          :loading="busy === a"
          @click="run(a)"
          >{{ t(a) }}</Btn
        >
      </template>
    </template>
  </Modal>
</template>
