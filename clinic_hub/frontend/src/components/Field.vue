<script setup lang="ts">
import { computed, useId } from 'vue'

const props = withDefaults(
  defineProps<{
    label?: string
    type?: string
    as?: 'input' | 'select' | 'textarea'
    options?: Array<string | { value: string; label: string }>
    placeholder?: string
    hint?: string
    error?: string
    required?: boolean
    disabled?: boolean
    rows?: number
  }>(),
  { type: 'text', as: 'input', rows: 3 },
)
const model = defineModel<any>()
const id = useId()
const opts = computed(() => (props.options || []).map((o) => (typeof o === 'string' ? { value: o, label: o } : o)))
</script>

<template>
  <div>
    <label v-if="label" :for="id" class="ch-label"
      >{{ label }}<span v-if="required" class="text-danger" aria-hidden="true"> *</span></label
    >
    <select
      v-if="as === 'select'"
      :id="id"
      v-model="model"
      class="ch-input"
      :required="required"
      :disabled="disabled"
      :aria-invalid="!!error || undefined"
    >
      <option v-if="placeholder" value="">{{ placeholder }}</option>
      <option v-for="o in opts" :key="o.value" :value="o.value">{{ o.label }}</option>
    </select>
    <textarea
      v-else-if="as === 'textarea'"
      :id="id"
      v-model="model"
      :rows="rows"
      class="ch-input py-2"
      :placeholder="placeholder"
      :required="required"
      :disabled="disabled"
      :aria-invalid="!!error || undefined"
    />
    <input
      v-else
      :id="id"
      v-model="model"
      :type="type"
      class="ch-input"
      :placeholder="placeholder"
      :required="required"
      :disabled="disabled"
      :aria-invalid="!!error || undefined"
      :aria-describedby="hint || error ? id + '-hint' : undefined"
    />
    <p v-if="error || hint" :id="id + '-hint'" class="mt-1 text-xs" :class="error ? 'text-danger' : 'text-muted'">
      {{ error || hint }}
    </p>
  </div>
</template>
