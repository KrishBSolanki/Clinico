<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Btn from '@/components/Btn.vue'
import Field from '@/components/Field.vue'
import { ApiError, get, M, post } from '@/api/client'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

interface Df {
  fieldname: string
  fieldtype: string
  label?: string
  options?: string
  description?: string
}

const toast = useToast()
const fields = ref<Df[]>([])
const values = ref<Record<string, any>>({})
const canWrite = ref(false)
const saving = ref(false)

async function load() {
  const res = await get(M.settings('get_settings'))
  fields.value = res.fields
  values.value = res.values
  canWrite.value = res.can_write
}
onMounted(() => load().catch((e) => toast.error(e)))

// Group fields under the section breaks defined in the doctype.
const sections = computed(() => {
  const out: Array<{ label: string; fields: Df[] }> = []
  for (const df of fields.value) {
    if (df.fieldtype === 'Section Break') out.push({ label: df.label || '', fields: [] })
    else if (df.fieldtype !== 'Column Break') {
      if (!out.length) out.push({ label: '', fields: [] })
      out[out.length - 1].fields.push(df)
    }
  }
  return out.filter((s) => s.fields.length)
})

async function save() {
  saving.value = true
  try {
    const { modified, ...data } = values.value
    const res = await post(M.settings('save_settings'), { data, modified })
    values.value = res.values
    toast.success(t('Settings saved'))
  } catch (e) {
    toast.error(e)
    if (e instanceof ApiError && e.code === 'STALE_DOCUMENT') await load()
  } finally {
    saving.value = false
  }
}
const inputType = (df: Df) =>
  ({ Int: 'number', Float: 'number', Currency: 'number', Time: 'time', Date: 'date' })[df.fieldtype] || 'text'
</script>

<template>
  <div class="mx-auto max-w-5xl space-y-5">
    <div class="flex items-center justify-between">
      <h1 class="text-xl">{{ t('Clinic Settings') }}</h1>
      <div class="flex gap-2">
        <a
          href="/app/clinic-settings"
          class="inline-flex items-center rounded-sm px-3 text-sm text-primary hover:underline"
          >{{ t('Open in Desk') }}</a
        >
        <Btn v-if="canWrite" variant="primary" :loading="saving" @click="save">{{ t('Save') }}</Btn>
      </div>
    </div>
    <section v-for="s in sections" :key="s.label" class="ch-card p-5">
      <h2 class="mb-4 text-lg">{{ t(s.label || 'General') }}</h2>
      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <template v-for="df in s.fields" :key="df.fieldname">
          <label v-if="df.fieldtype === 'Check'" class="flex items-center gap-2 text-sm">
            <input
              v-model="values[df.fieldname]"
              type="checkbox"
              :true-value="1"
              :false-value="0"
              :disabled="!canWrite"
              class="h-4 w-4"
            />{{ t(df.label || df.fieldname) }}
          </label>
          <Field
            v-else-if="df.fieldtype === 'Select'"
            v-model="values[df.fieldname]"
            as="select"
            :label="t(df.label || df.fieldname)"
            :options="(df.options || '').split('\n').filter(Boolean)"
            :disabled="!canWrite"
            :hint="df.description"
          />
          <Field
            v-else
            v-model="values[df.fieldname]"
            :type="inputType(df)"
            :label="t(df.label || df.fieldname)"
            :disabled="!canWrite"
            :hint="df.fieldtype === 'Link' ? t('{0} name', df.options) : df.description"
          />
        </template>
      </div>
    </section>
  </div>
</template>
