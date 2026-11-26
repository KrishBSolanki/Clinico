<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Btn from '@/components/Btn.vue'
import Field from '@/components/Field.vue'
import Modal from '@/components/Modal.vue'
import { Empty, Segmented } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { useRealtime } from '@/composables/useRealtime'
import { t } from '@/i18n'

interface Invoice {
  name: string
  customer_name: string
  clinic_patient: string
  clinic_appointment?: string
  posting_date: string
  grand_total: number
  outstanding_amount: number
  status: string
  docstatus: number
  is_return: number
}

const session = useSession()
const toast = useToast()
const tab = ref('outstanding')
const invoices = ref<Invoice[]>([])
const payouts = ref<any[]>([])
const modes = ref<string[]>([])
const loading = ref(true)
const paying = ref<Invoice | null>(null)
const amount = ref<number>(0)
const mode = ref('Cash')
const reference = ref('')
const busy = ref(false)

const money = (n: number) =>
  new Intl.NumberFormat(undefined, { style: 'currency', currency: session.boot?.currency || 'INR' }).format(n || 0)

async function load() {
  loading.value = true
  try {
    if (tab.value === 'payouts') payouts.value = await get(M.billing('list_payouts'))
    else
      invoices.value = await get<Invoice[]>(M.billing('list_invoices'), {
        outstanding_only: tab.value === 'outstanding' ? 1 : 0,
        limit: 300,
      })
  } catch (e) {
    toast.error(e)
  } finally {
    loading.value = false
  }
}
onMounted(async () => {
  await load()
  modes.value = await get<string[]>(M.billing('modes_of_payment')).catch(() => ['Cash'])
})
watch(tab, load)
useRealtime('clinic_appointment_update', load)

function openPay(inv: Invoice) {
  paying.value = inv
  amount.value = inv.outstanding_amount
  reference.value = ''
}
async function pay() {
  if (!paying.value) return
  busy.value = true
  try {
    await post(M.billing('collect_payment'), {
      invoice: paying.value.name,
      amount: amount.value,
      mode_of_payment: mode.value,
      reference_no: reference.value || undefined,
    })
    toast.success(t('Payment recorded'))
    paying.value = null
    await load()
  } catch (e) {
    toast.error(e)
  } finally {
    busy.value = false
  }
}
async function runPayouts() {
  try {
    const created = await post<string[]>(M.billing('calculate_payouts'))
    toast.success(t('{0} payout entries calculated', created.length))
    await load()
  } catch (e) {
    toast.error(e)
  }
}
async function postPayout(name: string) {
  try {
    await post(M.billing('post_payout'), { name })
    toast.success(t('Posted to accounts'))
    await load()
  } catch (e) {
    toast.error(e)
  }
}
const total = computed(() => invoices.value.reduce((s, i) => s + (i.outstanding_amount || 0), 0))
const tabs = computed(() => [
  { value: 'outstanding', label: t('Outstanding') },
  { value: 'all', label: t('All invoices') },
  ...(session.hasRole('Clinic Accountant') ? [{ value: 'payouts', label: t('Payouts') }] : []),
])
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-xl">{{ t('Billing') }}</h1>
      <Segmented v-model="tab" :label="t('Billing views')" :options="tabs" />
    </div>

    <div v-if="tab !== 'payouts'" class="ch-card overflow-hidden">
      <div class="flex items-center justify-between border-b border-border px-4 py-3">
        <span class="text-sm text-muted">{{ t('{0} invoices', invoices.length) }}</span>
        <span class="font-heading text-lg">{{ t('Outstanding') }}: {{ money(total) }}</span>
      </div>
      <div v-if="loading" class="space-y-2 p-4"><div v-for="i in 6" :key="i" class="ch-skeleton h-9" /></div>
      <Empty v-else-if="!invoices.length" icon="billing" :title="t('Nothing outstanding')" />
      <div v-else class="overflow-x-auto">
        <table class="ch-table">
          <thead>
            <tr>
              <th>{{ t('Invoice') }}</th>
              <th>{{ t('Patient') }}</th>
              <th>{{ t('Date') }}</th>
              <th class="text-right">{{ t('Total') }}</th>
              <th class="text-right">{{ t('Outstanding') }}</th>
              <th>{{ t('Status') }}</th>
              <th>
                <span class="ch-sr">{{ t('Actions') }}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="inv in invoices" :key="inv.name">
              <td>
                <a
                  :href="`/printview?doctype=Sales%20Invoice&name=${encodeURIComponent(inv.name)}`"
                  target="_blank"
                  rel="noopener"
                  class="text-primary hover:underline"
                  >{{ inv.name }}</a
                >
              </td>
              <td>
                <RouterLink :to="`/patients/${inv.clinic_patient}`" class="hover:underline">{{
                  inv.customer_name
                }}</RouterLink>
              </td>
              <td class="tabular-nums">{{ inv.posting_date }}</td>
              <td class="text-right tabular-nums">{{ money(inv.grand_total) }}</td>
              <td class="text-right tabular-nums" :class="inv.outstanding_amount > 0 ? 'font-medium text-warning' : ''">
                {{ money(inv.outstanding_amount) }}
              </td>
              <td>{{ inv.docstatus === 0 ? t('Draft') : t(inv.status) }}</td>
              <td>
                <Btn
                  v-if="inv.outstanding_amount > 0 && !inv.is_return"
                  size="sm"
                  variant="primary"
                  @click="openPay(inv)"
                  >{{ t('Collect') }}</Btn
                >
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else class="ch-card overflow-hidden">
      <div class="flex items-center justify-between border-b border-border px-4 py-3">
        <span class="text-sm text-muted">{{
          t('Practitioner payouts are calculated nightly from paid, completed visits.')
        }}</span>
        <Btn size="sm" icon="refresh" @click="runPayouts">{{ t('Calculate now') }}</Btn>
      </div>
      <Empty v-if="!payouts.length" icon="billing" :title="t('No payout entries yet')" />
      <table v-else class="ch-table">
        <thead>
          <tr>
            <th>{{ t('Entry') }}</th>
            <th>{{ t('Practitioner') }}</th>
            <th>{{ t('Period') }}</th>
            <th class="text-right">{{ t('Amount') }}</th>
            <th>{{ t('Status') }}</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in payouts" :key="p.name">
            <td>{{ p.name }}</td>
            <td>{{ p.practitioner }}</td>
            <td>{{ p.from_date }} – {{ p.to_date }}</td>
            <td class="text-right tabular-nums">{{ money(p.total_amount) }}</td>
            <td>
              {{ t(p.status) }}
              <span v-if="p.posted_name" class="text-xs text-muted">{{ p.posted_doctype }} {{ p.posted_name }}</span>
            </td>
            <td>
              <Btn v-if="p.status === 'Calculated'" size="sm" @click="postPayout(p.name)">{{ t('Post') }}</Btn>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Modal
      :model-value="!!paying"
      :title="t('Collect payment · {0}', paying?.name || '')"
      @update:model-value="(v: boolean) => !v && (paying = null)"
    >
      <form class="space-y-4" @submit.prevent="pay">
        <p class="text-sm text-muted">
          {{ paying?.customer_name }} · {{ t('Outstanding') }} {{ money(paying?.outstanding_amount || 0) }}
        </p>
        <Field v-model.number="amount" type="number" :label="t('Amount')" required />
        <Field v-model="mode" as="select" :label="t('Mode of payment')" :options="modes" />
        <Field v-model="reference" :label="t('Reference (UPI / card)')" />
      </form>
      <template #footer>
        <Btn variant="ghost" @click="paying = null">{{ t('Cancel') }}</Btn>
        <Btn variant="primary" :loading="busy" :disabled="!amount || amount <= 0" @click="pay">{{
          t('Record payment')
        }}</Btn>
      </template>
    </Modal>
  </div>
</template>
