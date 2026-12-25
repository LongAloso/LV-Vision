import { ref } from 'vue';

type Theme = 'light' | 'dark';
const key = 'lv-vision-theme';
const saved = localStorage.getItem(key);
/** Dark is the look of the product; light is there for whoever switches to it. */
export const theme = ref<Theme>(saved === 'light' ? 'light' : 'dark');

function apply() { document.documentElement.dataset.theme = theme.value; }
apply();

export function toggleTheme(): void {
  theme.value = theme.value === 'dark' ? 'light' : 'dark';
  localStorage.setItem(key, theme.value);
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (still || !document.startViewTransition) apply(); else document.startViewTransition(apply);
}
