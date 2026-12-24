/** A short bell made by the browser itself, so there is no sound file to load. */
import { ref } from 'vue';

const key = 'lv-vision-bell';
export const bellOn = ref(localStorage.getItem(key) !== 'off');
/** Browsers stay silent until someone has clicked or typed on the page. */
export const bellBlocked = ref(true);
let audio: AudioContext | null = null;
/** `click`, not `pointerdown`: the band gets shorter once sound works, and that would move a button away mid-press. */
const firstUse = ['click', 'keydown'];

function unlock() {
  audio ||= new AudioContext();
  audio.resume().then(() => {
    bellBlocked.value = audio!.state !== 'running';
    if (!bellBlocked.value) for (const name of firstUse) document.removeEventListener(name, unlock, true);
  }).catch(() => undefined);
}
export function listenForFirstClick(): void {
  if (bellBlocked.value) for (const name of firstUse) document.addEventListener(name, unlock, true);
}

export function toggleBell(): void {
  bellOn.value = !bellOn.value;
  localStorage.setItem(key, bellOn.value ? 'on' : 'off');
  if (bellOn.value) { unlock(); window.setTimeout(ring, 150); }
}

export function ring(): void {
  if (!bellOn.value || !audio || audio.state !== 'running') return;
  for (const [after, pitch] of [[0, 880], [.28, 660], [.56, 880]]) {
    const at = audio.currentTime + after;
    const tone = audio.createOscillator(); const volume = audio.createGain();
    tone.frequency.value = pitch;
    volume.gain.setValueAtTime(.0001, at);
    volume.gain.exponentialRampToValueAtTime(.35, at + .02);
    volume.gain.exponentialRampToValueAtTime(.0001, at + .5);
    tone.connect(volume).connect(audio.destination);
    tone.start(at); tone.stop(at + .52);
  }
}
