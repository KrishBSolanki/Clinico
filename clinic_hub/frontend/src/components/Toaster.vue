<script setup lang="ts">
import Icon from './Icon.vue'
import { useToast } from '@/stores/toast'
import { t } from '@/i18n'

const toast = useToast()
const ICON: Record<string, string> = { info: 'bolt', success: 'check', warning: 'alert', danger: 'alert' }
const TONE: Record<string, string> = {
  info: 'border-info/40',
  success: 'border-success/40',
  warning: 'border-warning/40',
  danger: 'border-danger/50',
}
const ICON_TONE: Record<string, string> = {
  info: 'text-info',
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
}
</script>

<template>
  <div
    class="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
    aria-live="polite"
    role="status"
  >
    <div
      v-for="item in toast.items"
      :key="item.id"
      class="pointer-events-auto flex items-start gap-3 rounded border bg-surface px-4 py-3 shadow-pop"
      :class="TONE[item.kind]"
    >
      <span :class="ICON_TONE[item.kind]" class="mt-0.5"><Icon :name="ICON[item.kind]" /></span>
      <p class="flex-1 whitespace-pre-line text-sm">{{ item.text }}</p>
      <button class="text-muted hover:text-text" :aria-label="t('Dismiss')" @click="toast.dismiss(item.id)">
        <Icon name="x" :size="16" />
      </button>
    </div>
  </div>
</template>
