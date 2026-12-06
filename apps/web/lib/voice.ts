export const MAX_RECORD_MS = 60_000;

export type Recording = { blob: Blob; durationSeconds: number };

/**
 * Push-to-talk recorder. The microphone is opened only inside start() and every track is stopped
 * inside stop(), so nothing records (and the browser's mic indicator is off) between presses.
 */
export class PushToTalkRecorder {
  private stream: MediaStream | null = null;
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private startedAt = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private finish: ((r: Recording) => void) | null = null;

  get active(): boolean {
    return this.recorder !== null;
  }

  async start(onAutoStop?: (r: Recording) => void): Promise<void> {
    if (this.recorder) return;
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    this.chunks = [];
    const rec = new MediaRecorder(this.stream);
    this.recorder = rec;
    rec.ondataavailable = (e) => e.data.size > 0 && this.chunks.push(e.data);
    rec.onstop = () => {
      const type = rec.mimeType || "audio/webm";
      const blob = new Blob(this.chunks, { type });
      const durationSeconds = (Date.now() - this.startedAt) / 1000;
      this.release();
      this.finish?.({ blob, durationSeconds });
      this.finish = null;
    };
    this.startedAt = Date.now();
    rec.start();
    // Hard cap so a stuck pointer cannot record forever.
    this.timer = setTimeout(() => {
      this.stop().then((r) => r && onAutoStop?.(r));
    }, MAX_RECORD_MS);
  }

  stop(): Promise<Recording | null> {
    const rec = this.recorder;
    if (!rec) return Promise.resolve(null);
    return new Promise((resolve) => {
      this.finish = resolve;
      if (rec.state !== "inactive") rec.stop();
      else {
        this.release();
        resolve(null);
      }
    });
  }

  private release() {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.recorder = null;
  }
}

/** Pick the speech language for a text: Bangla script -> "bn", else "en". */
export function detectLanguage(text: string): "bn" | "en" {
  return /[ঀ-৿]/.test(text) ? "bn" : "en";
}

export function formatMinutes(seconds: number): string {
  return (seconds / 60).toFixed(1);
}
