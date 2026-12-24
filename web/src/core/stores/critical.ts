/** Critical alerts nobody has looked at in this browser yet, and the bell that goes with them. */
import { computed, ref, watch } from 'vue';
import { http } from '../api/http';
import type { Alert, Page } from '../api/types';
import { session } from '../auth/session';
import { remember, waiting, withUpdate } from '../criticalAlerts';
import { ring } from '../sound';
import { liveAlert, liveAlertTick } from '../websocket/live';

const POLL_MS = 60000;
/** A fall may come while nobody is at the desk, so the bell repeats, but not all night. */
const RING_EVERY_MS = 20000;
const RINGS = 6;

const alerts = ref<Alert[]>([]);
const now = ref(Date.now());
const seenKey = () => `lv-vision-seen-${session.user?.userId || ''}`;
const seen = ref<string[]>([]);
export const criticalWaiting = computed(() => waiting(alerts.value, seen.value, now.value));

function readSeen() {
  try { seen.value = JSON.parse(localStorage.getItem(seenKey()) || '[]'); } catch { seen.value = []; }
}
export function markSeen(id: string): void {
  readSeen();  // another tab may have added some
  seen.value = remember(seen.value, id);
  localStorage.setItem(seenKey(), JSON.stringify(seen.value));
}

async function load() {
  try { alerts.value = (await http.get<Page<Alert>>('/alertservice/alerts?severity=CRITICAL&status=NEW&pageSize=100')).data.items; }
  catch { /* keep what is known; the next poll tries again */ }
  now.value = Date.now();
}

let ringing = 0; let left = 0;
function startRinging() {
  left = RINGS;
  window.clearInterval(ringing);
  const once = () => { if (left-- > 0 && criticalWaiting.value.length) ring(); else window.clearInterval(ringing); };
  once(); ringing = window.setInterval(once, RING_EVERY_MS);
}

let stop: (() => void) | null = null;
export function startCritical(): void {
  if (stop) return;
  readSeen(); load();
  const timer = window.setInterval(load, POLL_MS);
  const live = watch(liveAlertTick, () => { if (liveAlert.value) { alerts.value = withUpdate(alerts.value, liveAlert.value); now.value = Date.now(); } });
  /** Rings for an alert that was not waiting before, also one found after a reload or a lost connection. */
  const news = watch(() => criticalWaiting.value.map(item => item.id), (ids, before = []) => { if (ids.some(id => !before.includes(id))) startRinging(); });
  const otherTab = (event: StorageEvent) => { if (event.key === seenKey()) readSeen(); };
  window.addEventListener('storage', otherTab);
  stop = () => { window.clearInterval(timer); window.clearInterval(ringing); live(); news(); window.removeEventListener('storage', otherTab); alerts.value = []; stop = null; };
}
export const stopCritical = () => stop?.();
