/** Takes still pictures out of a video file, inside the browser. */
const LONGEST_SIDE = 1920; const PATIENCE = 20000;
const UNREADABLE = 'Trình duyệt không đọc được video này. Hãy đổi sang MP4 (H.264) rồi thử lại.';
export interface OpenVideo { duration: number; shot: (time: number) => Promise<Blob>; close: () => void }

function event(video: HTMLVideoElement, name: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const finish = (error?: Error) => {
      window.clearTimeout(timer); video.removeEventListener(name, good); video.removeEventListener('error', bad);
      if (error) reject(error); else resolve();
    };
    const good = () => finish(); const bad = () => finish(new Error(UNREADABLE));
    const timer = window.setTimeout(bad, PATIENCE);
    video.addEventListener(name, good); video.addEventListener('error', bad);
  });
}

export async function openVideo(file: File): Promise<OpenVideo> {
  const video = document.createElement('video'); const url = URL.createObjectURL(file);
  const close = () => { video.removeAttribute('src'); video.load(); URL.revokeObjectURL(url); };
  video.muted = true; video.preload = 'auto'; video.playsInline = true;
  const loaded = event(video, 'loadeddata');
  video.src = url;
  try {
    await loaded;
    if (!video.videoWidth || !Number.isFinite(video.duration)) throw new Error(UNREADABLE);
  } catch (error) { close(); throw error; }
  const canvas = document.createElement('canvas');
  const scale = Math.min(1, LONGEST_SIDE / Math.max(video.videoWidth, video.videoHeight));
  canvas.width = Math.round(video.videoWidth * scale); canvas.height = Math.round(video.videoHeight * scale);
  const brush = canvas.getContext('2d')!;
  return {
    duration: video.duration, close,
    async shot(time) {
      if (Math.abs(video.currentTime - time) > .001) {
        const there = event(video, 'seeked');
        video.currentTime = time;
        await there;
      }
      brush.drawImage(video, 0, 0, canvas.width, canvas.height);
      return await new Promise((resolve, reject) => canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error(UNREADABLE)), 'image/jpeg', .95));
    },
  };
}
