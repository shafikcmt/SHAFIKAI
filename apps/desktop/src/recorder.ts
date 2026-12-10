/** Push-to-talk recording. Tap to start, tap to stop; stops by itself after MAX_SECONDS.
 * The microphone is released as soon as recording stops. */
export const MAX_SECONDS = 60;

export function recorderType(): string | undefined {
  const types = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  return types.find((type) => typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(type));
}

export interface Recording {
  stop: () => void;
}

export async function startRecording(
  onDone: (audio: Uint8Array, durationMs: number) => void,
  onTick: (seconds: number) => void,
): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const type = recorderType();
  const recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
  const chunks: Blob[] = [];
  const started = performance.now();
  const timer = window.setInterval(() => {
    const seconds = Math.floor((performance.now() - started) / 1000);
    onTick(seconds);
    if (seconds >= MAX_SECONDS) stop();
  }, 250);
  recorder.ondataavailable = (e) => {
    if (e.data.size > 0) chunks.push(e.data);
  };
  recorder.onstop = async () => {
    window.clearInterval(timer);
    stream.getTracks().forEach((track) => track.stop());
    const blob = new Blob(chunks, { type: recorder.mimeType });
    onDone(new Uint8Array(await blob.arrayBuffer()), performance.now() - started);
  };
  function stop() {
    if (recorder.state !== "inactive") recorder.stop();
  }
  recorder.start();
  return { stop };
}
