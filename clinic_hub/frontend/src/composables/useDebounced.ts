import { onBeforeUnmount, ref, watch, type Ref } from 'vue'

export function useDebounced<T>(source: Ref<T>, ms = 150): Ref<T> {
  const out = ref(source.value) as Ref<T>
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(source, (v) => {
    clearTimeout(timer)
    timer = setTimeout(() => (out.value = v), ms)
  })
  onBeforeUnmount(() => clearTimeout(timer))
  return out
}
