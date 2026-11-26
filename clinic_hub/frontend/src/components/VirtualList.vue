<script setup lang="ts" generic="T">
// Fixed-row-height virtual list: renders only visible rows (plus overscan).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(defineProps<{ items: T[]; rowHeight?: number; overscan?: number; label?: string }>(), {
  rowHeight: 56,
  overscan: 8,
})
const el = ref<HTMLElement | null>(null)
const scrollTop = ref(0)
const height = ref(600)
let ro: ResizeObserver | null = null

onMounted(() => {
  if (!el.value) return
  height.value = el.value.clientHeight || 600
  if (typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(() => (height.value = el.value?.clientHeight || 600))
    ro.observe(el.value)
  }
})
onBeforeUnmount(() => ro?.disconnect())

const start = computed(() => Math.max(0, Math.floor(scrollTop.value / props.rowHeight) - props.overscan))
const end = computed(() =>
  Math.min(props.items.length, Math.ceil((scrollTop.value + height.value) / props.rowHeight) + props.overscan),
)
const visible = computed(() =>
  props.items.slice(start.value, end.value).map((item, i) => ({ item, index: start.value + i })),
)
</script>

<template>
  <div
    ref="el"
    class="relative overflow-y-auto"
    role="list"
    :aria-label="label"
    :aria-rowcount="items.length"
    @scroll="scrollTop = ($event.target as HTMLElement).scrollTop"
  >
    <div :style="{ height: items.length * rowHeight + 'px' }" class="relative">
      <div
        v-for="row in visible"
        :key="row.index"
        role="listitem"
        class="absolute inset-x-0"
        :style="{ top: row.index * rowHeight + 'px', height: rowHeight + 'px' }"
      >
        <slot :item="row.item" :index="row.index" />
      </div>
    </div>
  </div>
</template>
