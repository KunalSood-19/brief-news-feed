import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ToastTone = 'info' | 'success' | 'error'

export interface Toast {
  id: number
  message: string
  tone: ToastTone
}

let nextId = 1
const timers = new Map<number, ReturnType<typeof setTimeout>>()

export const useToastStore = defineStore('toast', () => {
  const items = ref<Toast[]>([])

  function remove(id: number) {
    items.value = items.value.filter((item) => item.id !== id)
    const timer = timers.get(id)
    if (timer) {
      clearTimeout(timer)
      timers.delete(id)
    }
  }

  function push(message: string, tone: ToastTone = 'info') {
    const id = nextId++
    items.value.push({ id, message, tone })
    timers.set(
      id,
      setTimeout(() => remove(id), 4800),
    )
    return id
  }

  function success(message: string) {
    return push(message, 'success')
  }

  function error(message: string) {
    return push(message, 'error')
  }

  return { items, push, success, error, remove }
})
