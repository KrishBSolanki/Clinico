<script setup lang="ts">
import { computed } from 'vue'
import { useUI } from '@/stores/ui'
import { badgeStyle } from '@/theme/engine'
import { t } from '@/i18n'

const props = defineProps<{ status: string }>()
const ui = useUI()
const style = computed(() => badgeStyle(ui.config, props.status))
</script>

<template>
  <span class="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium" :style="style">
    <span class="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />{{ t(status) }}
  </span>
</template>
