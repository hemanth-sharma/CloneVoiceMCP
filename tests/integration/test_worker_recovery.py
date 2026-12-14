"""Worker failure and recovery: retries, backoff, lease reaping.

Everything runs on fake clocks - no test sleeps, and the "worker died"
story is simulated by claiming a job and abandoning its lease.
"""

import threading
import time

from tests.fakes import FakeClock, FakeMonotonic, make_profile, speech_wav_bytes
from voicemcp.adapters.queue.inprocess import InProcessJobQueue
from voicemcp.adapters.repo.memory_repo import (
    MemoryJobRepository,
    MemoryMetaStore,
    MemoryProfileRepository,
)
from voicemcp.adapters.storage.local_fs import LocalAudioStore
from voicemcp.adapters.tts.fake import FakeEngine
from voicemcp.domain.models import CloneJob, JobStatus
from voicemcp.domain.state import transition
from voicemcp.services.job_runner import JobRunner
from voicemcp.services.job_worker import run_worker_loop


class FlakyEngine:
    name = "flaky"

    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0

    def synthesize(self, text, sample_wav):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("transient failure")
        return FakeEngine().synthesize(text, sample_wav)


class ExplodingEngine:
    name = "exploding"

    def __init__(self) -> None:
        self.calls = 0

    def synthesize(self, text, sample_wav):
        self.calls += 1
        raise RuntimeError("model exploded")


def build_wired(tmp_path, *, engine=None, max_attempts=3, backoff_base=2.0):
    """Full stack like build_container, but with controllable clocks."""
    clock = FakeClock()
    mono = FakeMonotonic()
    store = LocalAudioStore(tmp_path / "audio")
    profiles = MemoryProfileRepository()
    jobs = MemoryJobRepository()
    meta = MemoryMetaStore()
    queue = InProcessJobQueue(max_size=8, clock=mono)
    runner = JobRunner(
        jobs,
        profiles,
        engine or FakeEngine(),
        store,
        meta,
        clock,
        queue,
        synth_timeout_s=30.0,
        max_attempts=max_attempts,
        backoff_base_s=backoff_base,
    )
    return clock, mono, store, profiles, jobs, meta, queue, runner


def submit_job(jobs, profiles, queue, store, text="hello") -> str:
    sample_key = store.save(speech_wav_bytes(2.0))
    profiles.add(make_profile(profile_id="p1", sample_key=sample_key))
    job = CloneJob(id="job-1", profile_id="p1", text=text)
    jobs.add(job)
    queue.enqueue(job.id)
    return job.id


def test_retry_with_backoff_then_success(tmp_path) -> None:
    _, mono, store, _, _, _, queue, runner = build_wired(tmp_path, max_attempts=3)
    flaky = FlakyEngine(fail_times=1)
    runner.engine = flaky

    job_id = submit_job(runner._jobs, runner._profiles, queue, store)

    # the loop contract: dequeue, process, ack
    assert queue.dequeue(lease_s=10.0) == job_id
    assert runner.process_one(job_id) is True
    queue.ack(job_id)
    job = runner._jobs.get(job_id)
    assert job.status is JobStatus.QUEUED  # scheduled for another attempt
    assert job.attempts == 1
    assert job.error_code == "ENGINE_FAILED"
    assert queue.depth == 1  # waiting out the backoff delay

    mono.advance(2.0)  # first backoff = base 2.0 * 2^0
    assert queue.dequeue(lease_s=10.0) == job_id
    assert runner.process_one(job_id) is True
    queue.ack(job_id)
    job = runner._jobs.get(job_id)
    assert job.status is JobStatus.SUCCEEDED
    assert flaky.calls == 2


def test_retries_exhausted_marks_failed(tmp_path) -> None:
    _, mono, store, _, _, _, queue, runner = build_wired(tmp_path, max_attempts=2)
    engine = ExplodingEngine()
    runner.engine = engine

    job_id = submit_job(runner._jobs, runner._profiles, queue, store)

    assert queue.dequeue(lease_s=10.0) == job_id
    runner.process_one(job_id)  # attempt 1 -> requeued with backoff
    queue.ack(job_id)
    assert runner._jobs.get(job_id).status is JobStatus.QUEUED

    mono.advance(2.0)
    assert queue.dequeue(lease_s=10.0) == job_id
    runner.process_one(job_id)  # attempt 2 -> attempts exhausted
    queue.ack(job_id)

    job = runner._jobs.get(job_id)
    assert job.status is JobStatus.FAILED
    assert job.attempts == 2
    assert engine.calls == 2
    assert job.audio_id is None


def test_worker_skips_already_claimed_job(tmp_path) -> None:
    """At-least-once delivery: worker B must not re-run a RUNNING job."""
    _, _, store, _, _, _, queue, runner = build_wired(tmp_path)
    job_id = submit_job(runner._jobs, runner._profiles, queue, store)

    # worker A claims it and persists RUNNING
    assert queue.dequeue(lease_s=10.0) == job_id
    job = runner._jobs.get(job_id)
    transition(job, JobStatus.RUNNING)
    runner._jobs.save(job)

    # worker B (or a duplicate delivery) must not run it again
    assert runner.process_one(job_id) is False
    assert runner._jobs.get(job_id).status is JobStatus.RUNNING


def test_crashed_worker_job_is_recovered(tmp_path) -> None:
    """Worker claims a job and dies before doing any work. Once the lease
    expires, the reaper puts it back and the loop completes it."""
    _, mono, store, _, jobs, _, queue, runner = build_wired(tmp_path)
    job_id = submit_job(jobs, runner._profiles, queue, store)

    # worker A claims the job and starts it, then "crashes" (no ack)
    assert queue.dequeue(lease_s=5.0) == job_id
    job = jobs.get(job_id)
    transition(job, JobStatus.RUNNING)
    jobs.save(job)

    # time passes, the lease expires
    mono.advance(6.0)

    # worker B starts: the loop reaps, flips RUNNING back to QUEUED and
    # runs the job to completion
    stop = threading.Event()
    worker = threading.Thread(
        target=run_worker_loop,
        args=(runner, queue, jobs, stop),
        kwargs={"lease_s": 5.0, "poll_s": 0.05},
        daemon=True,
    )
    worker.start()
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if jobs.get(job_id).status is JobStatus.SUCCEEDED:
                break
            time.sleep(0.02)
        assert jobs.get(job_id).status is JobStatus.SUCCEEDED
    finally:
        stop.set()
        worker.join(timeout=2)


def test_failed_job_leaves_no_audio_behind(tmp_path) -> None:
    _, _, store, _, jobs, _, queue, runner = build_wired(tmp_path, max_attempts=1)
    runner.engine = ExplodingEngine()
    job_id = submit_job(jobs, runner._profiles, queue, store)

    assert queue.dequeue(lease_s=10.0) == job_id
    runner.process_one(job_id)
    queue.ack(job_id)
    assert jobs.get(job_id).status is JobStatus.FAILED
    # only the profile sample sits in the store; no generated clip
    sample = runner._profiles.get(jobs.get(job_id).profile_id)
    names = {p.name for p in (tmp_path / "audio").glob("*.wav")}
    assert names == {sample.sample_key}
