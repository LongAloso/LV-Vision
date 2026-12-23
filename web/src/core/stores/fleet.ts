/** One shared copy of the cameras and their live state, polled while any screen needs it. */
import { computed, ref } from 'vue';
import { errorText, http } from '../api/http';
import type { Camera, Page, Scenario } from '../api/types';
import { problemText, retryText } from '../cameraProblems';

export type CameraState = 'live' | 'connecting' | 'unreachable' | 'stopped' | 'unknown';
interface Stream {
  cameraId: string; running: boolean; connected: boolean; framesReceived?: number;
  problem?: string | null; retryInSec?: number | null;
}

/** A camera that opens but sends no picture has no failure reason; after this long it counts as unreachable. */
const CONNECT_TIMEOUT_MS = 15000;
const POLL_MS = 2000;

export const cameras = ref<Camera[]>([]);
export const scenarios = ref<Scenario[]>([]);
export const fleetLoaded = ref(false);
export const fleetError = ref('');
const streams = ref<Stream[] | null>(null);
const waitingSince = ref<Record<string, number>>({});
const now = ref(Date.now());

export const stateLabels: Record<CameraState, { text: string; tone: 'ok' | 'warning' | 'critical' | 'muted' }> = {
  live: { text: 'Đang giám sát', tone: 'ok' },
  connecting: { text: 'Đang kết nối', tone: 'warning' },
  unreachable: { text: 'Không kết nối được', tone: 'critical' },
  stopped: { text: 'Đang dừng', tone: 'critical' },
  unknown: { text: 'Chưa rõ tình trạng', tone: 'muted' },
};

export function cameraState(cameraId: string): CameraState {
  if (!streams.value) return 'unknown';
  const stream = streams.value.find(item => item.cameraId === cameraId);
  if (!stream?.running) return 'stopped';
  if (stream.connected) return 'live';
  if (stream.problem) return 'unreachable';
  return now.value - (waitingSince.value[cameraId] ?? now.value) > CONNECT_TIMEOUT_MS ? 'unreachable' : 'connecting';
}
/** Why there is no picture and when the next try is; only meaningful while the state is 'unreachable'. */
export function cameraProblem(cameraId: string) {
  const stream = streams.value?.find(item => item.cameraId === cameraId);
  return { ...problemText(stream?.problem), retry: retryText(stream?.retryInSec) };
}
export const isRunning = (cameraId: string) =>
  !!streams.value?.some(item => item.cameraId === cameraId && item.running);
export const activeZones = (cameraId: string) =>
  scenarios.value.filter(item => item.cameraId === cameraId && item.enabled);
/** The state as shown to people: a camera with a picture but no active zone cannot raise alerts. */
export const cameraStatus = (cameraId: string) => {
  const state = cameraState(cameraId);
  if (state === 'unreachable') return { text: cameraProblem(cameraId).label, tone: 'critical' as const };
  return state === 'live' && !activeZones(cameraId).length ? { text: 'Có hình, chưa có vùng', tone: 'warning' as const } : stateLabels[state];
};
export const detectorDown = computed(() => fleetLoaded.value && streams.value === null);
/** Cameras that can really raise an alert: a picture is arriving and at least one zone is on. */
export const watchedCount = computed(() => cameras.value
  .filter(item => cameraState(item.id) === 'live' && activeZones(item.id).length).length);
export const stoppedCameras = computed(() => cameras.value.filter(item => cameraState(item.id) === 'stopped'));

export async function loadFleet(): Promise<void> {
  try {
    const [cameraResult, scenarioResult, streamResult] = await Promise.all([
      http.get<Page<Camera>>('/cameraservice/cameras?pageSize=100'),
      http.get<Page<Scenario>>('/cameraservice/scenarios?pageSize=100'),
      http.get<{ items: Stream[] }>('/detect/sitting/streams').catch(() => null),
    ]);
    cameras.value = cameraResult.data.items;
    scenarios.value = scenarioResult.data.items;
    streams.value = streamResult?.data.items ?? null;
    now.value = Date.now();
    const waiting: Record<string, number> = {};
    for (const stream of streams.value || []) {
      if (stream.running && !stream.connected) waiting[stream.cameraId] = waitingSince.value[stream.cameraId] ?? now.value;
    }
    waitingSince.value = waiting;
    fleetError.value = '';
  } catch (cause) {
    fleetError.value = errorText(cause);
  } finally {
    fleetLoaded.value = true;
  }
}

export async function startCamera(cameraId: string): Promise<void> {
  await http.post('/detect/sitting/streams/start', { cameraId });
  delete waitingSince.value[cameraId];
  await loadFleet();
}
export async function stopCamera(cameraId: string): Promise<void> {
  await http.post('/detect/sitting/streams/stop', { cameraId });
  await loadFleet();
}

let timer: number | null = null;
export function startFleetPolling(): void {
  if (timer) return;
  const poll = async () => {
    if (!document.hidden) await loadFleet();
    if (timer) timer = window.setTimeout(poll, POLL_MS);
  };
  timer = window.setTimeout(poll, 0);
}
export function stopFleetPolling(): void {
  if (timer) window.clearTimeout(timer);
  timer = null;
}
