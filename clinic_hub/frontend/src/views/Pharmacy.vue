<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Btn from '@/components/Btn.vue'
import Modal from '@/components/Modal.vue'
import { Empty } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

const toast = useToast()
const pending = ref<any[]>([])
const alerts = ref<{ low_stock: any[]; near_expiry: any[] }>({ low_stock: [], near_expiry: [] })
const loading = ref(true)
const current = ref<any | null>(null)
const lines = ref<any[]>([])
const busy = ref(false)

async function load() {
  loading.value = true
  try {
    ;[pending.value, alerts.value] = await Promise.all([
      get(M.pharmacy('pending_prescriptions')),
      get(M.pharmacy('alerts')),
    ])
  } catch (e) {
    toast.error(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)

async function openDispense(enc: any) {
  current.value = enc
  lines.value = await Promise.all(
    enc.items
      .filter((i: any) => i.drug_item)
      .map(async (i: any) => ({
        prescription_row: i.name,
        item_code: i.drug_item,
        label: i.drug_name,
        qty: Math.max((i.quantity || 1) - (i.dispensed_qty || 0), 1),
        batch_no: '',
        batches: await get(M.pharmacy('batches'), { item_code: i.drug_item }).catch(() => []),
      })),
  )
}
async function dispense() {
  busy.value = true
  try {
    const res = await post(M.pharmacy('create_dispense'), {
      encounter: current.value.name,
      patient: current.value.patient,
      items: lines.value.map((l) => ({
        item_code: l.item_code,
        qty: l.qty,
        batch_no: l.batch_no || undefined,
        prescription_row: l.prescription_row,
      })),
    })
    toast.success(t('Dispensed · {0}', res.stock_document))
    current.value = null
    await load()
  } catch (e) {
    toast.error(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="space-y-5">
    <h1 class="text-xl">{{ t('Pharmacy') }}</h1>
    <div class="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <section class="ch-card" :aria-label="t('Prescriptions to dispense')">
        <h2 class="border-b border-border p-4 text-lg">{{ t('Prescriptions to dispense') }}</h2>
        <div v-if="loading" class="space-y-2 p-4"><div v-for="i in 5" :key="i" class="ch-skeleton h-10" /></div>
        <Empty v-else-if="!pending.length" icon="pill" :title="t('All prescriptions dispensed')" />
        <ul v-else class="divide-y divide-border/70">
          <li v-for="e in pending" :key="e.name" class="flex flex-wrap items-center gap-3 px-4 py-3">
            <div class="min-w-0 flex-1">
              <p class="font-medium">
                {{ e.patient_name }}
                <span class="text-sm text-muted">· {{ e.practitioner_name }} · {{ e.encounter_date }}</span>
              </p>
              <p class="truncate text-sm text-muted">
                {{ e.items.map((i: any) => `${i.drug_name} ${i.dosage || ''} ${i.frequency || ''}`).join(' · ') }}
              </p>
            </div>
            <Btn variant="primary" @click="openDispense(e)">{{ t('Dispense') }}</Btn>
          </li>
        </ul>
      </section>
      <section class="space-y-4">
        <div class="ch-card p-4">
          <h2 class="mb-2 text-lg">{{ t('Low stock') }}</h2>
          <p v-if="!alerts.low_stock.length" class="text-sm text-muted">{{ t('Stock levels are healthy.') }}</p>
          <ul class="space-y-1 text-sm">
            <li
              v-for="s in alerts.low_stock.slice(0, 12)"
              :key="s.item_code + s.warehouse"
              class="flex justify-between"
            >
              <span>{{ s.item_code }}</span><span class="tabular-nums text-warning">{{ s.actual_qty }}</span>
            </li>
          </ul>
        </div>
        <div class="ch-card p-4">
          <h2 class="mb-2 text-lg">{{ t('Expiring soon') }}</h2>
          <p v-if="!alerts.near_expiry.length" class="text-sm text-muted">{{ t('No batches expiring soon.') }}</p>
          <ul class="space-y-1 text-sm">
            <li v-for="b in alerts.near_expiry.slice(0, 12)" :key="b.name" class="flex justify-between">
              <span>{{ b.item }} · {{ b.name }}</span
              ><span class="tabular-nums text-danger">{{ b.expiry_date }}</span>
            </li>
          </ul>
        </div>
      </section>
    </div>

    <Modal
      :model-value="!!current"
      :title="t('Dispense · {0}', current?.patient_name || '')"
      wide
      @update:model-value="(v: boolean) => !v && (current = null)"
    >
      <p v-if="!lines.length" class="text-sm text-muted">
        {{ t('These prescriptions are not linked to stock items. Dispense them from Desk.') }}
      </p>
      <table v-else class="ch-table">
        <thead>
          <tr>
            <th>{{ t('Item') }}</th>
            <th>{{ t('Batch') }}</th>
            <th>{{ t('Qty') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in lines" :key="l.prescription_row">
            <td>
              {{ l.label }}<span class="block text-xs text-muted">{{ l.item_code }}</span>
            </td>
            <td>
              <select v-model="l.batch_no" class="ch-input h-9" :aria-label="t('Batch for {0}', l.label)">
                <option value="">{{ t('No batch') }}</option>
                <option v-for="b in l.batches" :key="b.name" :value="b.name" :disabled="b.expired">
                  {{ b.name }} · {{ b.expiry_date || '—' }} · {{ b.batch_qty
                  }}{{ b.expired ? ' · ' + t('expired') : '' }}
                </option>
              </select>
            </td>
            <td>
              <input
                v-model.number="l.qty"
                type="number"
                min="1"
                class="ch-input h-9 w-24"
                :aria-label="t('Quantity')"
              />
            </td>
          </tr>
        </tbody>
      </table>
      <template #footer>
        <Btn variant="ghost" @click="current = null">{{ t('Cancel') }}</Btn>
        <Btn variant="primary" :loading="busy" :disabled="!lines.length" @click="dispense">{{
          t('Dispense and post stock')
        }}</Btn>
      </template>
    </Modal>
  </div>
</template>
