import { ref } from 'vue'

export interface Toast {
  id: number
  title: string
  lines: string[]
  tone: 'info' | 'success' | 'warning' | 'error'
}

const toasts = ref<Toast[]>([])
let nextId = 1

/** 右下角會自己消失的提示視窗。 */
export function useToast() {
  function dismiss(id: number) {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  function show(title: string, lines: string[] = [], tone: Toast['tone'] = 'info', timeoutMs = 4000) {
    const id = nextId++
    toasts.value = [...toasts.value, { id, title, lines, tone }]
    window.setTimeout(() => dismiss(id), timeoutMs)
  }

  return { toasts, show, dismiss }
}
