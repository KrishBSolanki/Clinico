<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Btn from '@/components/Btn.vue'
import Field from '@/components/Field.vue'
import { Empty } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { addDays, localISO } from '@/stores/appointments'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

const toast = useToast()
const reports = ref<{ name: string }[]>([])
const active = ref('')
const from = ref(addDays(localISO(), -30))
const to = ref(localISO())
const groupBy = ref('Practitioner')
const result = ref<{ columns: any[]; result: any[] } | null>(null)
const loading = ref(false)

onMounted(async () => {
  reports.value = await get(M.reports('list_reports')).catch(() => [])
  if (reports.value.length) active.value = reports.value[0].name
})

const filters = computed(() => ({
  date: to.value,
  from_date: from.value,
  to_date: to.value,
  group_by: groupBy.value,
}))

async function run() {
  if (!active.value) return
  loading.value = true
  try {
    result.value = await get(M.reports('run'), { report: active.value, filters: filters.value })
  } catch (e) {
    toast.error(e)
  } finally {
    loading.value = false
  }
}
async function exportCsv() {
  try {
    await post(M.reports('export'), { report: active.value, filters: filters.value })
    toast.success(t('Export queued. You will be notified in Desk when the file is ready.'))
  } catch (e) {
    toast.error(e)
  }
}
const cols = computed(() =>
  (result.value?.columns || []).map((c: any) => (typeof c === 'string' ? { fieldname: c, label: c } : c)),
)
function cell(row: any, col: any) {
  const v = Array.isArray(row) ? row[cols.value.indexOf(col)] : row[col.fieldname]
  if (typeof v === 'number') return new Intl.NumberFormat().format(v)
  return v ?? ''
}
function choose(name: string) {
  active.value = name
  result.value = null
}
</script>

<template>
  <div class="grid gap-5 lg:grid-cols-[16rem_minmax(0,1fr)]">
    <nav class="ch-card h-fit p-2" :aria-label="t('Reports')">
      <h1 class="px-2 py-2 text-lg">{{ t('Reports') }}</h1>
      <p v-if="!reports.length" class="px-2 text-sm text-muted">{{ t('No reports available for your role.') }}</p>
      <button
        v-for="r in reports"
        :key="r.name"
        class="block w-full rounded-sm px-3 py-2 text-left text-sm"
        :class="active === r.name ? 'bg-primary/10 font-medium text-primary' : 'hover:bg-text/5'"
        :aria-current="active === r.name ? 'true' : undefined"
        @click="choose(r.name)"
      >
        {{ t(r.name.replace('Clinic ', '')) }}
      </button>
    </nav>
    <section class="space-y-4">
      <div class="ch-card flex flex-wrap items-end gap-3 p-4">
        <Field v-model="from" type="date" :label="t('From')" />
        <Field v-model="to" type="date" :label="t('To')" />
        <Field
          v-if="active === 'Clinic Revenue Analysis'"
          v-model="groupBy"
          as="select"
          :label="t('Group by')"
          :options="['Practitioner', 'Service', 'Department']"
        />
        <Btn variant="primary" :loading="loading" :disabled="!active" @click="run">{{ t('Run') }}</Btn>
        <Btn icon="download" :disabled="!active" @click="exportCsv">{{ t('Export CSV') }}</Btn>
      </div>
      <div class="ch-card overflow-x-auto">
        <Empty v-if="!result" icon="chart" :title="t('Choose filters and run the report')" />
        <Empty v-else-if="!result.result?.length" icon="chart" :title="t('No rows for these filters')" />
        <table v-else class="ch-table">
          <thead>
            <tr>
              <th v-for="c in cols" :key="c.fieldname">{{ t(c.label) }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, i) in result.result" :key="i">
              <td v-for="c in cols" :key="c.fieldname" class="tabular-nums">{{ cell(row, c) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
