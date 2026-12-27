"""All tunables come from environment variables (VOICEMCP_*) or .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VOICEMCP_", env_file=".env", extra="ignore")

    # sample handling
    sample_seconds: int = 20
    min_sample_seconds: float = 1.0
    max_upload_mb: int = 25
    # validation thresholds (tuned on the labeled clips, see benchmarks)
    min_speech_seconds: float = 2.0
    speech_ratio_threshold: float = 0.25
    speech_dbfs_threshold: float = -45.0
    speaker_similarity_threshold: float = 0.68
    ffmpeg_timeout_seconds: float = 30.0
    # cloning
    max_text_chars: int = 2000
    synth_timeout_seconds: float = 120.0
    # jobs
    queue_size: int = 64
    lease_seconds: float = 300.0
    max_attempts: int = 3
    backoff_base_seconds: float = 2.0
    retry_after_seconds: int = 5
    # storage / privacy
    data_dir: Path = Path("data")
    ttl_days: int = 7
    cleanup_interval_seconds: float = 600.0
    # adapters: fake is the default everywhere so the system runs without
    # models; real implementations arrive in their own slices
    engine: str = "fake"  # fake | pocket | chatterbox (needs the [tts] extra)
    validator: str = "fake"  # fake | auto (energy VAD, silero when installed)
    media_processor: str = "fake"  # fake | ffmpeg
    repo: str = "sqlite"  # sqlite | memory
    redis_url: str | None = None  # set to swap the queue port to redis
    # api
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = []
    log_level: str = "INFO"
    rate_limit_per_minute: int = 60  # 0 disables; token bucket per client IP
    # mcp server
    mcp_api_url: str = "http://127.0.0.1:8000"
    mcp_poll_timeout_s: float = 120.0
    mcp_state_path: Path | None = None  # default: ~/.voicemcp/state.json
    # worker
    inline_worker: bool = True  # dev convenience; compose runs a separate one
    worker_poll_seconds: float = 0.2

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024
