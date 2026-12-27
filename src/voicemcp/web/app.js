// Glue between the UI and the API. State lives here: idle -> recording ->
// validating -> ready -> generating -> done/error.
import { ApiClientError, getJson, newIdempotencyKey, pollJob, submitClone, uploadProfile } from "/api.js";
import { Recorder } from "/recorder.js";
import { BarVisualizer } from "/visualizer.js";

const $ = (id) => document.getElementById(id);

const els = {
  apiStatus: $("api-status"),
  recordBtn: $("record-btn"),
  quickPlayBtn: $("quick-play-btn"),
  countdown: $("record-countdown"),
  bars: $("bars"),
  fileInput: $("file-input"),
  samplePreview: $("sample-preview"),
  sampleSource: $("sample-source"),
  sampleName: $("sample-name"),
  sampleSize: $("sample-size"),
  samplePlayer: $("sample-player"),
  consent: $("consent"),
  useSampleBtn: $("use-sample-btn"),
  validationResult: $("validation-result"),
  speakErrors: $("speak-errors"),
  textInput: $("text-input"),
  charCount: $("char-count"),
  generateBtn: $("generate-btn"),
  jobProgress: $("job-progress"),
  playerBox: $("player-box"),
  player: $("player"),
  downloadLink: $("download-link"),
  copyConfig: $("copy-config"),
  requestId: $("request-id"),
};

const SAMPLE_SECONDS = 20;
const MAX_TEXT_CHARS = 2000;

const visualizer = new BarVisualizer(els.bars);
let recorder = null;
let pendingFile = null; // File object chosen or recorded
let sampleUrl = null;   // Object URL for preview & quick playback
let lastJobKey = null;

// ---------- helpers ----------

function setResult(kind, text) {
  els.validationResult.className = `result ${kind}`;
  els.validationResult.textContent = text;
}

function speak(text) {
  if (!els.speakErrors.checked || !("speechSynthesis" in window) || !text) return;
  const utterance = new SpeechSynthesisUtterance(text);
  speechSynthesis.speak(utterance);
}

function showError(err) {
  if (err instanceof ApiClientError) {
    setResult("error", `${err.code}: ${err.message}`);
    speak(err.spokenMessage);
    if (err.requestId) els.requestId.textContent = `request ${err.requestId}`;
  } else {
    setResult("error", err.message);
  }
}

async function checkApiHealth() {
  try {
    await getJson("/healthz");
    els.apiStatus.className = "status-dot ok";
  } catch {
    els.apiStatus.className = "status-dot bad";
  }
}

function updateGenerateEnabled() {
  els.generateBtn.disabled = !els.consent.checked || els.textInput.value.trim().length === 0;
}

function setPendingSample(file, sourceLabel) {
  if (sampleUrl) {
    URL.revokeObjectURL(sampleUrl);
    sampleUrl = null;
  }

  pendingFile = file;
  els.samplePlayer.pause();

  if (!file) {
    els.samplePreview.classList.add("hidden");
    els.samplePlayer.removeAttribute("src");
    els.quickPlayBtn.classList.add("hidden");
    els.useSampleBtn.disabled = true;
    return;
  }

  sampleUrl = URL.createObjectURL(file);
  els.sampleSource.textContent = sourceLabel;
  els.sampleName.textContent = file.name;
  els.sampleSize.textContent = `${Math.max(1, Math.round(file.size / 1024))} KB`;
  els.samplePlayer.src = sampleUrl;
  els.samplePreview.classList.remove("hidden");

  els.quickPlayBtn.textContent = "Play";
  els.quickPlayBtn.classList.remove("hidden");
  els.useSampleBtn.disabled = !els.consent.checked;
}

// ---------- step 1: sample ----------

els.recordBtn.addEventListener("click", async () => {
  if (recorder) {
    recorder.stop();
    return;
  }
  try {
    els.samplePlayer.pause();
    recorder = new Recorder({
      seconds: SAMPLE_SECONDS,
      onTick: (remaining) => {
        if (remaining >= 0) {
          els.countdown.textContent = `${remaining}s`;
        }
      },
      onStopped: (blob) => {
        resetRecorderUi();
        if (blob) {
          const ext = blob.type.includes("mp4") ? "m4a" : "webm";
          const file = new File([blob], `recording.${ext}`, { type: blob.type });
          setPendingSample(file, "Recorded");
          setResult(
            "pending",
            `Recorded ${file.name}. Listen to it above, tick consent, then click Use this sample.`
          );
        }
        recorder = null;
      },
    });
    els.recordBtn.textContent = "Stop";
    els.recordBtn.classList.add("recording");
    await recorder.start();
    visualizer.attach(recorder.analyser);
  } catch (err) {
    showError(new Error(`microphone unavailable: ${err.message}`));
    resetRecorderUi();
    recorder = null;
  }
});

els.quickPlayBtn.addEventListener("click", () => {
  if (!sampleUrl) return;
  if (els.samplePlayer.paused) {
    els.samplePlayer.play().catch(() => {});
  } else {
    els.samplePlayer.pause();
  }
});

els.samplePlayer.addEventListener("play", () => {
  els.quickPlayBtn.textContent = "Pause";
});

els.samplePlayer.addEventListener("pause", () => {
  els.quickPlayBtn.textContent = "Play";
});

els.samplePlayer.addEventListener("ended", () => {
  els.quickPlayBtn.textContent = "Play";
});

function resetRecorderUi() {
  els.recordBtn.textContent = "Record";
  els.recordBtn.classList.remove("recording");
  els.countdown.textContent = "";
  visualizer.detach();
}

els.fileInput.addEventListener("change", () => {
  const file = els.fileInput.files[0] || null;
  if (!file) return;
  setPendingSample(file, "File");
  setResult("pending", `Selected ${file.name}. Preview it above, tick consent, then click Use this sample.`);
});

els.consent.addEventListener("change", () => {
  els.useSampleBtn.disabled = !pendingFile || !els.consent.checked;
  updateGenerateEnabled();
});

els.useSampleBtn.addEventListener("click", async () => {
  if (!pendingFile) return;
  setResult("pending", "Validating sample...");
  try {
    const { body } = await uploadProfile(pendingFile, els.consent.checked);
    setResult(
      "ok",
      `Sample accepted (${body.sample_duration_s.toFixed(1)}s). Profile ${body.id.slice(0, 8)} is active - go to step 2.`
    );
    els.useSampleBtn.disabled = true;
  } catch (err) {
    showError(err);
  }
});

// ---------- step 2: text ----------

els.textInput.addEventListener("input", () => {
  const len = Math.min(els.textInput.value.length, MAX_TEXT_CHARS);
  els.charCount.textContent = String(len);
  updateGenerateEnabled();
});

// ---------- step 3: generate ----------

els.generateBtn.addEventListener("click", async () => {
  const text = els.textInput.value.trim();
  if (!text) return;
  els.generateBtn.disabled = true;
  els.jobProgress.textContent = "Submitting...";
  els.playerBox.classList.add("hidden");
  lastJobKey = newIdempotencyKey();

  try {
    const { body: submitted } = await submitClone(text, lastJobKey);
    if (submitted.replayed) {
      els.jobProgress.textContent = "Reusing the earlier request for this text.";
    } else {
      els.jobProgress.textContent = "Queued - waiting for the worker...";
    }
    const job = await pollJob(submitted.job_id);
    const audioUrl = job.audio_url;
    els.player.src = audioUrl;
    els.downloadLink.href = `${audioUrl}?download=true`;
    els.playerBox.classList.remove("hidden");
    els.jobProgress.textContent = "Done.";
    els.player.play().catch(() => {
      /* autoplay may be blocked; the controls are right there */
    });
  } catch (err) {
    showError(err);
    els.jobProgress.textContent = "";
  } finally {
    updateGenerateEnabled();
  }
});

// ---------- mcp setup ----------

els.copyConfig.addEventListener("click", async () => {
  const config = $("mcp-config").textContent;
  try {
    await navigator.clipboard.writeText(config);
    els.copyConfig.textContent = "Copied";
    setTimeout(() => {
      els.copyConfig.textContent = "Copy config";
    }, 1500);
  } catch {
    els.copyConfig.textContent = "Copy failed - select it manually";
  }
});

// ---------- boot ----------

checkApiHealth();
setInterval(checkApiHealth, 15000);
updateGenerateEnabled();
