// Jumping bars driven by the mic's frequency data.
export class BarVisualizer {
  constructor(canvas, { bars = 24, accent = "#4f46e5", idle = "#d1d5db" } = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.bars = bars;
    this.accent = accent;
    this.idle = idle;
    this.analyser = null;
    this.levels = new Array(bars).fill(0);
    this.raf = null;
    this.draw();
  }

  attach(analyser) {
    this.analyser = analyser;
    const loop = () => {
      this.readLevels();
      this.draw();
      this.raf = requestAnimationFrame(loop);
    };
    loop();
  }

  detach() {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = null;
    this.analyser = null;
    this.levels.fill(0);
    this.draw();
  }

  readLevels() {
    if (!this.analyser) return;
    const data = new Uint8Array(this.analyser.frequencyBinCount);
    this.analyser.getByteFrequencyData(data);
    const step = Math.max(1, Math.floor(data.length / this.bars));
    for (let i = 0; i < this.bars; i++) {
      let sum = 0;
      for (let j = 0; j < step; j++) sum += data[i * step + j] || 0;
      this.levels[i] = sum / step / 255;
    }
  }

  draw() {
    const { ctx, canvas } = this;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const gap = 3;
    const barWidth = (canvas.width - gap * (this.bars - 1)) / this.bars;
    for (let i = 0; i < this.bars; i++) {
      const height = Math.max(3, this.levels[i] * canvas.height);
      const x = i * (barWidth + gap);
      const y = canvas.height - height;
      ctx.fillStyle = this.analyser ? this.accent : this.idle;
      ctx.beginPath();
      ctx.roundRect(x, y, barWidth, height, 2);
      ctx.fill();
    }
  }
}
