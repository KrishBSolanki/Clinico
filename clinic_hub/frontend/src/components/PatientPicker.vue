<script setup lang="ts">
// Accessible combobox over patients.search (server-side permissions apply).
import { ref, useId, watch } from 'vue'
import { get, M } from '@/api/client'
import { useDebounced } from '@/composables/useDebounced'
import { t } from '@/i18n'

export interface PatientHit {
  name: string
  full_name: string
  mobile?: string
  age?: string
  gender?: string
  status?: string
}

const props = withDefaults(defineProps<{ label?: string; autofocus?: boolean; placeholder?: string }>(), {})
const emit = defineEmits<{ select: [PatientHit] }>()
const query = ref('')
const debounced = useDebounced(query, 120)
const hits = ref<PatientHit[]>([])
const active = ref(-1)
const open = ref(false)
const busy = ref(false)
const id = useId()
let controller: AbortController | null = null

watch(debounced, async (q) => {
  controller?.abort()
  if (q.trim().length < 2) {
    hits.value = []
    open.value = false
    return
  }
  controller = new AbortController()
  busy.value = true
  try {
    hits.value = await get<PatientHit[]>(M.patients('search'), { query: q.trim(), limit: 12 }, controller.signal)
    open.value = true
    active.value = hits.value.length ? 0 : -1
  } catch {
    /* aborted or failed */
  } finally {
    busy.value = false
  }
})

function choose(hit: PatientHit) {
  emit('select', hit)
  query.value = ''
  hits.value = []
  open.value = false
}
function closeSoon() {
  setTimeout(() => (open.value = false), 150)
}
function onKey(e: KeyboardEvent) {
  if (!open.value) return
  if (e.key === 'ArrowDown') active.value = Math.min(hits.value.length - 1, active.value + 1)
  else if (e.key === 'ArrowUp') active.value = Math.max(0, active.value - 1)
  else if (e.key === 'Enter' && hits.value[active.value]) choose(hits.value[active.value])
  else if (e.key === 'Escape') open.value = false
  else return
  e.preventDefault()
}
defineExpose({ props })
</script>

<template>
  <div class="relative">
    <label v-if="label" :for="id" class="ch-label">{{ label }}</label>
    <input
      :id="id"
      v-model="query"
      type="search"
      role="combobox"
      :aria-expanded="open"
      :aria-controls="id + '-list'"
      :aria-activedescendant="active >= 0 ? `${id}-opt-${active}` : undefined"
      aria-autocomplete="list"
      class="ch-input"
      :placeholder="placeholder || t('Search name, mobile or ID')"
      :autofocus="autofocus"
      autocomplete="off"
      @keydown="onKey"
      @blur="closeSoon"
    />
    <ul
      v-if="open"
      :id="id + '-list'"
      role="listbox"
      class="absolute z-40 mt-1 max-h-72 w-full overflow-y-auto rounded border border-border bg-surface py-1 shadow-pop"
    >
      <li v-if="!hits.length" class="px-3 py-2 text-sm text-muted">{{ busy ? t('Searching…') : t('No matches') }}</li>
      <li
        v-for="(h, i) in hits"
        :id="`${id}-opt-${i}`"
        :key="h.name"
        role="option"
        :aria-selected="i === active"
        class="flex cursor-pointer items-center justify-between gap-3 px-3 py-2"
        :class="i === active ? 'bg-primary/10' : 'hover:bg-text/5'"
        @mousedown.prevent="choose(h)"
        @mouseenter="active = i"
      >
        <span>
          <span class="font-medium">{{ h.full_name }}</span>
          <span class="ml-2 text-xs text-muted">{{ h.name }}</span>
        </span>
        <span class="text-sm text-muted tabular-nums">{{ h.mobile }} {{ h.age ? '· ' + h.age : '' }}</span>
      </li>
    </ul>
  </div>
</template>
