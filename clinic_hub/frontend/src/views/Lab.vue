<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Btn from '@/components/Btn.vue'
import Modal from '@/components/Modal.vue'
import { Empty, Segmented } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

const route = useRoute()
const session = useSession()
const toast = useToast()
const status = ref('Ordered')
const orders = ref<any[]>([])
const loading = ref(true)
const result = ref<any | null>(null)
const values = ref<Record<string, string>>({})
const busy = ref('')

async function load() {
  loading.value = true
  try {
    orders.value = await get(M.lab('list_orders'), { status: status.value || undefined })
  } catch (e) {
    toast.error(e)
  } finally {
    loading.value = false
  }
}
onMounted(async () => {
  await load()
  if (route.query.result) openResult(String(route.query.result))
})
watch(status, load)

async function collect(order: string) {
  busy.value = order
  try {
    await post(M.lab('collect_sample'), { order })
    toast.success(t('Sample collected'))
    await load()
  } catch (e) {
    toast.error(e)
  } finally {
    busy.value = ''
  }
}
async function enter(order: string, test: any) {
  try {
    const r = test.result
      ? await get(M.lab('get_result'), { name: test.result })
      : await post(M.lab('start_result'), { order, test_template: test.test_template })
    showResult(r)
  } catch (e) {
    toast.error(e)
  }
}
async function openResult(name: string) {
  showResult(await get(M.lab('get_result'), { name }))
}
function showResult(r: any) {
  result.value = r
  values.value = Object.fromEntries(r.result_items.map((i: any) => [i.parameter, i.value || '']))
}
async function saveResult(verify = false) {
  try {
    let r = await post(M.lab('save_result'), {
      name: result.value.name,
      values: values.value,
      remarks: result.value.remarks,
      modified: result.value.modified,
    })
    if (verify) r = await post(M.lab('verify'), { name: r.name })
    showResult(r)
    toast.success(verify ? t('Result verified and released to patient') : t('Saved'))
    await load()
  } catch (e) {
    toast.error(e)
  }
}
async function bill(order: string) {
  try {
    const res = await post(M.lab('bill'), { order })
    toast.success(t('Invoice {0}', res.sales_invoice || '—'))
    await load()
  } catch (e) {
    toast.error(e)
  }
}
const FLAG: Record<string, string> = {
  Low: 'text-info',
  High: 'text-danger',
  Abnormal: 'text-danger',
  Normal: 'text-success',
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-xl">{{ t('Lab') }}</h1>
      <Segmented
        v-model="status"
        :label="t('Status')"
        :options="['Ordered', 'Sample Collected', 'In Progress', 'Completed'].map((s) => ({ value: s, label: t(s) }))"
      />
    </div>
    <div class="ch-card">
      <div v-if="loading" class="space-y-2 p-4"><div v-for="i in 5" :key="i" class="ch-skeleton h-10" /></div>
      <Empty v-else-if="!orders.length" icon="flask" :title="t('No orders here')" />
      <ul v-else class="divide-y divide-border/70">
        <li v-for="o in orders" :key="o.name" class="flex flex-wrap items-center gap-3 px-4 py-3">
          <div class="min-w-0 flex-1">
            <p class="font-medium">
              {{ o.patient_name }} <span class="text-sm text-muted">· {{ o.name }} · {{ o.order_date }}</span>
            </p>
            <div class="mt-1 flex flex-wrap gap-2">
              <button
                v-for="tst in o.tests"
                :key="tst.test_template"
                class="rounded-full border border-border px-2.5 py-0.5 text-xs hover:border-primary"
                :disabled="!session.hasRole('Lab Technician')"
                @click="enter(o.name, tst)"
              >
                {{ tst.test_template }}<span v-if="tst.result" class="ml-1 text-success">●</span>
              </button>
            </div>
          </div>
          <span class="text-sm text-muted">{{ t('Sample') }}: {{ t(o.sample_status) }}</span>
          <Btn
            v-if="o.sample_status === 'Pending' && session.hasRole('Lab Technician')"
            size="sm"
            :loading="busy === o.name"
            @click="collect(o.name)"
            >{{ t('Collect sample') }}</Btn
          >
          <Btn v-if="!o.sales_invoice" size="sm" variant="ghost" icon="billing" @click="bill(o.name)">{{
            t('Bill')
          }}</Btn>
        </li>
      </ul>
    </div>

    <Modal
      :model-value="!!result"
      :title="t('Result · {0}', result?.test_template || '')"
      wide
      @update:model-value="(v: boolean) => !v && (result = null)"
    >
      <template v-if="result">
        <p class="mb-3 text-sm text-muted">{{ result.patient_name }} · {{ result.name }} · {{ t(result.status) }}</p>
        <table class="ch-table">
          <thead>
            <tr>
              <th>{{ t('Parameter') }}</th>
              <th>{{ t('Value') }}</th>
              <th>{{ t('Unit') }}</th>
              <th>{{ t('Reference') }}</th>
              <th>{{ t('Flag') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in result.result_items" :key="item.parameter">
              <td>{{ item.parameter }}</td>
              <td>
                <input
                  v-model="values[item.parameter]"
                  class="ch-input h-9 w-32"
                  :disabled="result.status === 'Verified'"
                  :aria-label="item.parameter"
                />
              </td>
              <td>{{ item.uom }}</td>
              <td class="text-muted">
                {{
                  item.normal_text ||
                  (item.normal_min || item.normal_max ? `${item.normal_min} – ${item.normal_max}` : '—')
                }}
              </td>
              <td :class="FLAG[item.flag]" class="font-medium">{{ item.flag ? t(item.flag) : '' }}</td>
            </tr>
          </tbody>
        </table>
        <textarea
          v-model="result.remarks"
          class="ch-input mt-3 py-2"
          rows="2"
          :placeholder="t('Remarks')"
          :aria-label="t('Remarks')"
          :disabled="result.status === 'Verified'"
        />
      </template>
      <template #footer>
        <a
          v-if="result?.status === 'Verified'"
          :href="`/api/method/clinic_hub.api.encounters.download_pdf?kind=lab_report&name=${encodeURIComponent(result.name)}`"
          class="inline-flex items-center rounded-sm border border-border px-3 text-sm"
          :style="{ minHeight: 'var(--touch)' }"
          >{{ t('Download PDF') }}</a
        >
        <template v-else>
          <Btn @click="saveResult(false)">{{ t('Save') }}</Btn>
          <Btn variant="primary" @click="saveResult(true)">{{ t('Verify & release') }}</Btn>
        </template>
      </template>
    </Modal>
  </div>
</template>
