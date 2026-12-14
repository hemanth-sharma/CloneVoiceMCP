// Microphone capture with an auto-stop countdown. Keeps all media stream
// handling in one place so app.js stays readable.
export class Recorder {
  constructor({ seconds, onTick, onError, onStopped }) {
    this.seconds = seconds;
    this.onTick = onTick;
    this.onError = onError;
    this.onStopped = onStopped;
    this.stream = null;
    this.recorder = null;
    this.chunks = [];
    this.timer = null;
    this.analyser = null;
  }

  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const context = new AudioContext();
    const source = context.createMediaStreamSource(this.stream);
    this.analyser = context.createAnalyser();
    this.analyser.fftSize = 64;
    source.connect(this.analyser);
    this.audioContext = context;

    this.recorder = new MediaRecorder(this.stream);
    this.chunks = [];
    this.recorder.ondataavailable = (e) => this.chunks.push(e.data);
    this.recorder.onstop = () => {
      if (this.onStopped) this.onStopped(this.blob);
    };
    this.recorder.start();

    let remaining = this.seconds;
    const announce = () => {
      if (this.onTick) this.onTick(remaining, this.analyser);
      remaining -= 1;
      if (remaining < 0) {
        this.stop();
      } else {
        this.timer = setTimeout(announce, 1000);
      }
    };
    announce();
  }

  stop() {
    clearTimeout(this.timer);
    if (this.recorder && this.recorder.state !== "inactive") {
      this.recorder.stop();
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
    }
    if (this.audioContext) {
      this.audioContext.close();
    }
    this.stream = null;
    this.analyser = null;
  }

  get blob() {
    if (this.chunks.length === 0) return null;
    return new Blob(this.chunks, { type: this.chunks[0].type || "audio/webm" });
  }
}
