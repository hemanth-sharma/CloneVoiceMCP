// One module for every API call; the error envelope is unwrapped here so
// callers only deal with {code, message, spokenMessage, requestId}.
export class ApiClientError extends Error {
  constructor({ code, message, spokenMessage, requestId, status }) {
    super(message);
    this.code = code;
    this.spokenMessage = spokenMessage;
    this.requestId = requestId;
    this.status = status;
  }
}

async function unwrap(response) {
  const requestId = response.headers.get("x-request-id") || "";
  let body = null;
  try {
    body = await response.json();
  } catch {
    /* non-JSON error body; fall through to the generic branch */
  }
  if (!response.ok) {
    const err = (body && body.error) || {};
    throw new ApiClientError({
      code: err.code || "HTTP_ERROR",
      message: err.message || `request failed (${response.status})`,
      spokenMessage: err.spoken_message,
      requestId,
      status: response.status,
    });
  }
  return { body, requestId };
}

export async function getJson(path) {
  return unwrap(await fetch(path)).then((r) => r.body);
}

export async function uploadProfile(file, consent) {
  const form = new FormData();
  form.append("file", file);
  form.append("consent", consent ? "true" : "false");
  const response = await fetch("/v1/profiles", { method: "POST", body: form });
  return unwrap(response);
}

export async function submitClone(text, idempotencyKey) {
  const response = await fetch("/v1/clones", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify({ text }),
  });
  return unwrap(response);
}

export function pollJob(jobId, { intervalMs = 600, timeoutMs = 180000 } = {}) {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const tick = async () => {
      try {
        const { body } = await unwrap(await fetch(`/v1/jobs/${jobId}`));
        if (body.status === "succeeded") return resolve(body);
        if (body.status === "failed") {
          return reject(
            new ApiClientError({
              code: body.error ? body.error.code : "ENGINE_FAILED",
              message: body.error ? body.error.message : "generation failed",
              requestId: "",
              status: 0,
            })
          );
        }
        if (Date.now() - started > timeoutMs) {
          return reject(new Error("timed out waiting for the job"));
        }
        setTimeout(tick, intervalMs);
      } catch (err) {
        reject(err);
      }
    };
    tick();
  });
}

// per-page random key; retries of the same text within one page session
// dedupe server-side
export function newIdempotencyKey() {
  return crypto.randomUUID();
}
