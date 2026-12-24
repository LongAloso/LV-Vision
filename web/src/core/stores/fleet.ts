/** One shared copy of the cameras and their live state, polled while any screen needs it. */
import { computed, ref } from 'vue';
import { errorText, http } from '../api/http';
import type { Camera, Page, Scenario } from '../api/types';
import { problemText, retryText } from '../cameraProblems';
import { describeCamera, isWatching, type CameraState } from '../cameraStatus';
import { onDuty } from '../schedule';

interface Stream {
  cameraId: string; running: boolean; connected: boolean; framesReceived?: number;
  problem?: string | null; retryInSec?: number | null;
  /** The picture arrives but shows nothing: covered lens or pitch dark. */
  blind?: boolean;
  /** It looks elsewhere than when its view was learned, so the zones may lie wrong. */
  moved?: boolean;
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
const zonesOnDuty = (cameraId: string) => activeZones(cameraId).filter(item => onDuty(item.schedule, now.value)).length;
/** A picture arrives, but every zone is outside its watching hours: resting on purpose, not a fault. */
export const isResting = (cameraId: string) =>
  cameraState(cameraId) === 'live' && !isBlind(cameraId) && activeZones(cameraId).length > 0 && !zonesOnDuty(cameraId);
export const isBlind = (cameraId: string) =>
  cameraState(cameraId) === 'live' && !!streams.value?.find(item => item.cameraId === cameraId)?.blind;
export const isMoved = (cameraId: string) => cameraState(cameraId) === 'live' && !isBlind(cameraId)
  && activeZones(cameraId).length > 0 && !!streams.value?.find(item => item.cameraId === cameraId)?.moved;
const condition = (cameraId: string) => ({
  state: cameraState(cameraId), zones: activeZones(cameraId).length,
  onDuty: zonesOnDuty(cameraId), blind: isBlind(cameraId), moved: isMoved(cameraId), problem: cameraProblem(cameraId).label });
export const cameraStatus = (cameraId: string) => describeCamera(condition(cameraId));
export const isWatched = (cameraId: string) => isWatching(condition(cameraId));
export const detectorDown = computed(() => fleetLoaded.value && streams.value === null);
export const watchedCount = computed(() => cameras.value.filter(item => isWatched(item.id)).length);
export const restingCount = computed(() => cameras.value.filter(item => isResting(item.id)).length);
export const stoppedCameras = computed(() => cameras.value.filter(item => cameraState(item.id) === 'stopped'));

export async function loadFleet(): Promise<void> {
  try {
    const [cameraResult, scenarioResult, streamResult] = await Promise.all([
      http.get<Page<Camera>>('/cameraservice/cameras?pageSize=100'),
      http.get<Page<Scenario>>('/cameraservice/scenarios?pageSize=100'),
      http.get<{ items: Stream[] }>('/detect/pose/streams').catch(() => null),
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
  await http.post('/detect/pose/streams/start', { cameraId });
  delete waitingSince.value[cameraId];
  await loadFleet();
}
export async function stopCamera(cameraId: string): Promise<void> {
  await http.post('/detect/pose/streams/stop', { cameraId });
  await loadFleet();
}

export async function acceptView(cameraId: string): Promise<void> {
  await http.post(`/detect/pose/streams/${cameraId}/accept-view`);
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
