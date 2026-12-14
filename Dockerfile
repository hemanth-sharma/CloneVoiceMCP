FROM python:3.12-slim

# ffmpeg is the only system dependency the core needs; model weights for
# the [tts] extra are fetched at first synthesis and cached in a volume
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

RUN useradd -m appuser && mkdir -p /data && chown -R appuser /data /app
USER appuser

ENV VOICEMCP_DATA_DIR=/data
EXPOSE 8000

# override command for the worker: python -m voicemcp.worker
CMD ["uvicorn", "voicemcp.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
