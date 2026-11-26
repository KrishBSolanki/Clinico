<script setup lang="ts">
import Icon from './Icon.vue'

withDefaults(
  defineProps<{
    variant?: 'primary' | 'ghost' | 'outline' | 'danger' | 'quiet'
    size?: 'sm' | 'md'
    icon?: string
    loading?: boolean
    disabled?: boolean
    type?: 'button' | 'submit'
    label?: string
  }>(),
  { variant: 'outline', size: 'md', type: 'button' },
)
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
    :aria-label="label"
    class="inline-flex select-none items-center justify-center gap-2 whitespace-nowrap rounded-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50"
    :class="[
      size === 'sm' ? 'h-8 px-2.5 text-sm' : 'px-3.5 text-base',
      {
        'bg-primary text-on-primary hover:bg-primary/90': variant === 'primary',
        'border border-border bg-surface text-text hover:border-primary/50 hover:bg-primary/5': variant === 'outline',
        'text-text hover:bg-text/5': variant === 'ghost',
        'text-muted hover:text-text': variant === 'quiet',
        'bg-danger text-on-danger hover:bg-danger/90': variant === 'danger',
      },
    ]"
    :style="size === 'md' ? { minHeight: 'var(--touch)' } : undefined"
  >
    <span
      v-if="loading"
      class="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"
      aria-hidden="true"
    />
    <Icon v-else-if="icon" :name="icon" :size="size === 'sm' ? 15 : 17" />
    <slot />
  </button>
</template>
