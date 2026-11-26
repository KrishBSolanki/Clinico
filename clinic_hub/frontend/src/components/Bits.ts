/* eslint-disable vue/one-component-per-file */
// Small presentational components defined with render functions (no template compile cost).
import { defineComponent, h, type PropType } from 'vue'
import Icon from './Icon.vue'

const TONES: Record<string, string> = {
  primary: 'text-primary',
  accent: 'text-accent',
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
  info: 'text-info',
}

export const Skeleton = defineComponent({
  name: 'Skeleton',
  props: { lines: { type: Number, default: 3 }, height: { type: String, default: '0.9rem' } },
  setup(props) {
    return () =>
      h(
        'div',
        { class: 'space-y-2', 'aria-hidden': 'true' },
        Array.from({ length: props.lines }, (_, i) =>
          h('div', { class: 'ch-skeleton', style: { height: props.height, width: `${92 - ((i * 17) % 40)}%` } }),
        ),
      )
  },
})

export const Empty = defineComponent({
  name: 'Empty',
  props: { icon: { type: String, default: 'search' }, title: { type: String, required: true }, text: String },
  setup(props, { slots }) {
    return () =>
      h('div', { class: 'flex flex-col items-center justify-center gap-2 px-6 py-12 text-center' }, [
        h('div', { class: 'rounded-full bg-primary/10 p-3 text-primary' }, [h(Icon, { name: props.icon, size: 22 })]),
        h('p', { class: 'font-heading text-lg' }, props.title),
        props.text ? h('p', { class: 'max-w-sm text-sm text-muted' }, props.text) : null,
        slots.default?.(),
      ])
  },
})

export const Segmented = defineComponent({
  name: 'Segmented',
  props: {
    modelValue: { type: String, required: true },
    options: { type: Array as PropType<Array<{ value: string; label: string }>>, required: true },
    label: { type: String, default: '' },
  },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h(
        'div',
        {
          role: 'radiogroup',
          'aria-label': props.label,
          class: 'inline-flex rounded-sm border border-border bg-surface p-0.5',
        },
        props.options.map((o) =>
          h(
            'button',
            {
              type: 'button',
              role: 'radio',
              'aria-checked': props.modelValue === o.value,
              class: [
                'rounded-sm px-3 py-1.5 text-sm font-medium transition-colors',
                props.modelValue === o.value ? 'bg-primary text-on-primary' : 'text-muted hover:text-text',
              ],
              onClick: () => emit('update:modelValue', o.value),
            },
            o.label,
          ),
        ),
      )
  },
})

export const Kpi = defineComponent({
  name: 'Kpi',
  props: {
    label: { type: String, required: true },
    value: { type: [String, Number], default: '–' },
    hint: String,
    icon: String,
    tone: { type: String, default: 'primary' },
  },
  setup(props, { slots }) {
    return () =>
      h('div', { class: 'flex h-full flex-col gap-2' }, [
        h('div', { class: 'flex items-center justify-between text-muted' }, [
          h('span', { class: 'text-xs font-medium uppercase tracking-wide' }, props.label),
          props.icon ? h('span', { class: TONES[props.tone] || TONES.primary }, [h(Icon, { name: props.icon })]) : null,
        ]),
        h('div', { class: 'font-heading text-2xl tabular-nums' }, String(props.value)),
        props.hint ? h('div', { class: 'text-sm text-muted' }, props.hint) : null,
        slots.default?.(),
      ])
  },
})
