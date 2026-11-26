<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Btn from '@/components/Btn.vue'
import Modal from '@/components/Modal.vue'
import VirtualList from '@/components/VirtualList.vue'
import PatientForm from '@/components/PatientForm.vue'
import { Empty } from '@/components/Bits'
import { get, M, post } from '@/api/client'
import { useDebounced } from '@/composables/useDebounced'
import { useShortcuts } from '@/composables/useRealtime'
import { useSession } from '@/stores/session'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

interface Row {
  name: string
  full_name: string
  mobile?: string
  gender?: string
  age?: string
  status: string
}

const router = useRouter()
const session = useSession()
const toast = useToast()
const rows = ref<Row[]>([])
const query = ref('')
const debounced = useDebounced(query, 200)
const status = ref('Active')
const loading = ref(true)
const creating = ref(false)
const saving = ref(false)
const draft = ref<Record<string, any>>({})

async function load() {
  loading.value = true
  try {
    const res = await get<{ rows: Row[] }>(M.patients('list_patients'), {
      query: debounced.value || undefined,
      status: status.value || undefined,
      limit: 500,
    })
    rows.value = res.rows
  } catch (e) {
    toast.error(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
watch([debounced, status], load)
useShortcuts({ n: () => openNew() })

function openNew() {
  draft.value = { consent_data_use: 1 }
  creating.value = true
}
async function create() {
  saving.value = true
  try {
    const p = await post(M.patients('create_patient'), { data: draft.value })
    toast.success(t('Patient {0} registered', p.name))
    creating.value = false
    router.push(`/patients/${p.name}`)
  } catch (e) {
    toast.error(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-xl">{{ t('Patients') }}</h1>
      <Btn v-if="session.hasRole('Receptionist')" variant="primary" icon="plus" @click="openNew">{{
        t('New Patient')
      }}</Btn>
    </div>
    <div class="ch-card flex flex-wrap gap-2 p-2">
      <input
        v-model="query"
        type="search"
        class="ch-input h-10 flex-1"
        :placeholder="t('Filter by name, mobile or ID')"
        :aria-label="t('Filter patients')"
      />
      <select v-model="status" class="ch-input h-10 w-40" :aria-label="t('Status')">
        <option value="">{{ t('All') }}</option>
        <option value="Active">{{ t('Active') }}</option>
        <option value="Disabled">{{ t('Disabled') }}</option>
      </select>
    </div>
    <div class="ch-card overflow-hidden">
      <div v-if="loading" class="space-y-2 p-4"><div v-for="i in 8" :key="i" class="ch-skeleton h-10" /></div>
      <Empty v-else-if="!rows.length" icon="users" :title="t('No patients found')" />
      <VirtualList v-else :items="rows" :row-height="58" class="h-[68vh]" :label="t('Patients')">
        <template #default="{ item }">
          <RouterLink
            :to="`/patients/${item.name}`"
            class="flex h-full items-center gap-4 border-b border-border/70 px-4 hover:bg-primary/5"
          >
            <span
              class="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-secondary/15 text-sm font-medium"
              aria-hidden="true"
              >{{ item.full_name[0] }}</span
            >
            <span class="min-w-0 flex-1"
              ><span class="block truncate font-medium">{{ item.full_name }}</span
              ><span class="block text-xs text-muted">{{ item.name }}</span></span
            >
            <span class="hidden w-32 text-sm tabular-nums text-muted sm:block">{{ item.mobile }}</span>
            <span class="hidden w-24 text-sm text-muted md:block">{{ item.gender }} {{ item.age }}</span>
            <span v-if="item.status === 'Disabled'" class="text-xs text-danger">{{ t('Disabled') }}</span>
          </RouterLink>
        </template>
      </VirtualList>
    </div>

    <Modal v-model="creating" :title="t('New Patient')" wide>
      <PatientForm v-model="draft" can-edit-id />
      <template #footer>
        <Btn variant="ghost" @click="creating = false">{{ t('Cancel') }}</Btn>
        <Btn variant="primary" :loading="saving" :disabled="!draft.first_name || !draft.mobile" @click="create">{{
          t('Register')
        }}</Btn>
      </template>
    </Modal>
  </div>
</template>
