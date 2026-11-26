<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import Icon from './Icon.vue'
import { t } from '@/i18n'

const props = withDefaults(defineProps<{ title: string; wide?: boolean; side?: boolean }>(), {})
const open = defineModel<boolean>({ default: false })
const panel = ref<HTMLElement | null>(null)
const id = useId()
let lastFocus: Element | null = null

function close() {
  open.value = false
}
function onKey(e: KeyboardEvent) {
  if (!open.value) return
  if (e.key === 'Escape') close()
  if (e.key === 'Tab' && panel.value) {
    const focusables = panel.value.querySelectorAll<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    )
    if (!focusables.length) return
    const first = focusables[0]
    const last = focusables[focusables.length - 1]
    if (e.shiftKey && document.activeElement === first) {
      last.focus()
      e.preventDefault()
    } else if (!e.shiftKey && document.activeElement === last) {
      first.focus()
      e.preventDefault()
    }
  }
}
watch(open, async (v) => {
  if (v) {
    lastFocus = document.activeElement
    document.addEventListener('keydown', onKey)
    await nextTick()
    panel.value?.querySelector<HTMLElement>('input, select, textarea, button')?.focus()
  } else {
    document.removeEventListener('keydown', onKey)
    ;(lastFocus as HTMLElement | null)?.focus?.()
  }
})
onBeforeUnmount(() => document.removeEventListener('keydown', onKey))
defineExpose({ close, props })
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-50 flex"
      :class="side ? 'justify-end' : 'items-end justify-center sm:items-center'"
    >
      <div class="absolute inset-0 bg-text/40" aria-hidden="true" @click="close" />
      <section
        ref="panel"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="id"
        class="relative flex max-h-[92vh] w-full flex-col overflow-hidden border border-border bg-surface shadow-pop"
        :class="
          side ? 'h-full max-h-none max-w-xl' : ['rounded-t-lg sm:rounded-lg', wide ? 'sm:max-w-4xl' : 'sm:max-w-lg']
        "
      >
        <header class="flex items-center justify-between gap-4 border-b border-border px-5 py-4">
          <h2 :id="id" class="text-lg">{{ title }}</h2>
          <button class="rounded-sm p-2 text-muted hover:text-text" :aria-label="t('Close')" @click="close">
            <Icon name="x" />
          </button>
        </header>
        <div class="flex-1 overflow-y-auto px-5 py-4"><slot /></div>
        <footer v-if="$slots.footer" class="flex flex-wrap justify-end gap-2 border-t border-border px-5 py-3">
          <slot name="footer" />
        </footer>
      </section>
    </div>
  </Teleport>
</template>
