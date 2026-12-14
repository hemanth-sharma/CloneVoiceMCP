"""Convert domain entities to API schemas in one place."""

from voicemcp.api.schemas import JobErrorOut, JobOut, ProfileOut
from voicemcp.domain.models import CloneJob, VoiceProfile


def profile_out(profile: VoiceProfile) -> ProfileOut:
    return ProfileOut(
        id=profile.id,
        created_at=profile.created_at,
        sample_duration_s=profile.sample_duration_s,
        consent_confirmed=profile.consent_confirmed,
        active=profile.active,
    )


def job_out(job: CloneJob) -> JobOut:
    error = None
    if job.error_code:
        error = JobErrorOut(code=job.error_code, message=job.error_message or "")
    return JobOut(
        id=job.id,
        status=job.status.value,
        attempts=job.attempts,
        created_at=job.created_at,
        updated_at=job.updated_at,
        error=error,
        audio_url=f"/v1/audio/{job.audio_id}" if job.audio_id else None,
    )
