/** Short messages after an action, and the one confirmation dialog of the app. */
import { ref } from 'vue';
import { errorText } from './api/http';

export interface Toast { id: number; tone: 'ok' | 'critical'; text: string }
export const toasts = ref<Toast[]>([]);
let nextId = 1;
export function dismissToast(id: number): void { toasts.value = toasts.value.filter(item => item.id !== id); }
export function toast(text: string, tone: Toast['tone'] = 'ok'): void {
  const id = nextId++;
  toasts.value.push({ id, tone, text });
  window.setTimeout(() => dismissToast(id), tone === 'ok' ? 4000 : 9000);
}
export const toastError = (cause: unknown) => toast(errorText(cause), 'critical');

export interface Confirmation { title: string; body: string; action: string }
export const confirmation = ref<(Confirmation & { resolve: (yes: boolean) => void }) | null>(null);
export function confirmDanger(options: Confirmation): Promise<boolean> {
  return new Promise(resolve => {
    confirmation.value = { ...options, resolve: yes => { confirmation.value = null; resolve(yes); } };
  });
}
