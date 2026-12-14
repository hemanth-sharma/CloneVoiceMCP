#!/usr/bin/env python3
"""Concurrency behavior: N simultaneous clone submissions against a live API.

The load test most candidates skip. Reports rejections (429), queue depth
after the burst, and time-to-complete per job with p50/p95.

Usage:
  python benchmarks/concurrency.py --n 16 --url http://127.0.0.1:8000
"""

import argparse
import concurrent.futures
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=16)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    client = httpx.Client(timeout=30)
    if client.get(f"{base}/healthz").status_code != 200:
        print(f"no API at {base}; start one with: make run")
        return 1

    from tests.fakes import speech_wav_bytes

    sample = speech_wav_bytes(3.0)
    response = client.post(
        f"{base}/v1/profiles",
        files={"file": ("bench.wav", sample, "audio/wav")},
        data={"consent": "true"},
    )
    if response.status_code != 201:
        print("profile upload failed:", response.text)
        return 1

    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.n) as pool:
        futures = [
            pool.submit(
                client.post,
                f"{base}/v1/clones",
                json={"text": f"concurrent load test sentence number {i}"},
                headers={"Idempotency-Key": f"bench-{time.time()}-{i}"},
            )
            for i in range(args.n)
        ]
        submissions = [f.result() for f in futures]
    submit_s = time.perf_counter() - started

    accepted = [r for r in submissions if r.status_code == 202]
    rejected = [r for r in submissions if r.status_code == 429]
    other = [r for r in submissions if r.status_code not in (202, 429)]
    depth = client.get(f"{base}/readyz").json().get("queue_depth")

    completion_times = []
    failed_jobs = 0
    for r in accepted:
        job_id = r.json()["job_id"]
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 120:
            job = client.get(f"{base}/v1/jobs/{job_id}").json()
            if job["status"] in ("succeeded", "failed"):
                if job["status"] == "failed":
                    failed_jobs += 1
                completion_times.append(time.perf_counter() - t0)
                break
            time.sleep(0.1)

    def pct(values: list[float], p: int) -> float:
        if not values:
            return float("nan")
        ordered = sorted(values)
        idx = min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))
        return ordered[idx]

    print(f"submissions:        {args.n}")
    print(f"accepted (202):     {len(accepted)}")
    print(f"rejected  (429):    {len(rejected)}")
    if other:
        print(f"unexpected:         {len(other)} -> {[r.status_code for r in other]}")
    print(f"burst submit wall:  {submit_s:.2f}s")
    print(f"queue depth after:  {depth}")
    if completion_times:
        print(
            f"time-to-complete:   p50 {pct(completion_times, 50):.2f}s  "
            f"p95 {pct(completion_times, 95):.2f}s  (n={len(completion_times)})"
        )
    print(f"jobs failed:        {failed_jobs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
