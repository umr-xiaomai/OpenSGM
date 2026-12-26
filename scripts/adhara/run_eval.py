"""Run OpenSGM tracks against an Adhara2 live-weight server on this machine.

For every (track, seed) the driver restores a pristine copy of the soul
directory, (re)starts ``python -m neural.serve`` on a loopback port, runs the
track through ``opensgm.runner`` with ``AdharaAdapter``, and finally merges the
per-seed reports into one report per track.

Defaults match the RTX 3060 workstation layout
(``/home/xiaomai/adhara2``, ``/opt/adhara/.venv/bin/python``,
``/home/xiaomai/opensgm_eval/...``). Standard library only.

Usage on the machine::

    python3 scripts/adhara/run_eval.py --tracks edit --seeds 42
    python3 scripts/adhara/run_eval.py            # all supported tracks, seeds 42-47
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

SUPPORTED_TRACKS = ("edit", "edit_long", "edit_transfer", "skill", "integrity", "honesty")
MODEL = {
    "id": "Adhara2-0.3B",
    "label": "Adhara2-0.3B",
    "provider": "HoiLai",
    "mechanism": "Live-weight · online write",
    "tier": "T1",
    "writes_weights": True,
}


def log(message: str) -> None:
    print(time.strftime("[%H:%M:%S]"), message, flush=True)


def wait_ready(base_url: str, deadline: float) -> bool:
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base_url + "/api/status", timeout=3) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def stop_process(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        proc.terminate()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
        proc.wait(timeout=10)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=REPO_ROOT, help="OpenSGM repository directory")
    parser.add_argument("--adhara-dir", type=Path, default=Path("/home/xiaomai/adhara2"))
    parser.add_argument("--soul-source", type=Path, default=Path("/home/xiaomai/opensgm_eval/soul_pristine"))
    parser.add_argument("--soul-run", type=Path, default=Path("/home/xiaomai/opensgm_eval/soul_run"))
    parser.add_argument("--work-dir", type=Path, default=Path("/home/xiaomai/opensgm_eval"))
    parser.add_argument("--server-python", default="/opt/adhara/.venv/bin/python")
    parser.add_argument("--port", type=int, default=8011)
    parser.add_argument("--tracks", default=",".join(SUPPORTED_TRACKS))
    parser.add_argument("--seeds", default="42,43,44,45,46,47")
    parser.add_argument("--max-new-tokens", type=int, default=24)
    parser.add_argument("--resume", action="store_true", help="reuse per-(track, seed) partial reports")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(args.repo))
    from opensgm.adapters import AdharaAdapter  # noqa: E402
    from opensgm.runner import merge_reports, report_name, run_track, write_report  # noqa: E402
    from opensgm.tasks import verify  # noqa: E402

    suites_dir = args.repo / "suites"
    partials_dir = args.work_dir / "partials"
    log_dir = args.work_dir / "logs"
    out_dir = args.repo / "reports" / "opensgm"
    for folder in (partials_dir, log_dir, out_dir):
        folder.mkdir(parents=True, exist_ok=True)

    tracks = [name.strip() for name in args.tracks.split(",") if name.strip()]
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]
    unknown = [name for name in tracks if name not in SUPPORTED_TRACKS]
    if unknown:
        log(f"unsupported tracks: {unknown}")
        return 2

    verify(suites_dir)
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{args.adhara_dir}:{args.adhara_dir / '.pydeps'}"

    for track in tracks:
        partials: list[dict] = []
        for seed in seeds:
            part_path = partials_dir / f"{track}__s{seed}.json"
            if args.resume and part_path.is_file():
                partials.append(json.loads(part_path.read_text(encoding="utf-8")))
                log(f"skip {track} seed {seed} (cached)")
                continue

            if args.soul_run.exists():
                shutil.rmtree(args.soul_run)
            shutil.copytree(args.soul_source, args.soul_run, symlinks=True)

            serve_log = log_dir / f"serve_{track}_s{seed}.log"
            command = [
                args.server_python,
                "-u",
                "-m",
                "neural.serve",
                "--soul-dir",
                str(args.soul_run),
                "--host",
                "127.0.0.1",
                "--port",
                str(args.port),
                "--device",
                "cuda",
                "--dtype",
                "bf16",
                "--auto-sleep-every",
                "0",
                "--auto-save-every",
                "0",
                "--auto-learn-every",
                "0",
            ]
            with serve_log.open("ab") as handle:
                proc = subprocess.Popen(
                    command,
                    cwd=str(args.adhara_dir),
                    env=env,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    start_new_session=True,
                )
            base_url = f"http://127.0.0.1:{args.port}"
            try:
                if not wait_ready(base_url, time.time() + 180):
                    raise RuntimeError(f"server not ready for {track} seed {seed}; see {serve_log}")
                adapter = AdharaAdapter(
                    base_url,
                    user_prefix=f"osm-{track}-{seed}",
                    max_new_tokens=args.max_new_tokens,
                )
                started = time.time()
                report = run_track(track, adapter, MODEL, seeds=[seed], suites_dir=suites_dir)
                write_report(report, part_path)
                partials.append(report)
                log(
                    f"done {track} seed {seed}: n={report['n']} "
                    f"value={report['summary']['value']} coverage={report['summary']['coverage']} "
                    f"in {round(time.time() - started, 1)}s"
                )
            finally:
                stop_process(proc)

        merged = merge_reports(partials)
        out_path = write_report(merged, out_dir / report_name(track, MODEL["id"]))
        log(
            f"track {track} merged -> {out_path.name}: n={merged['n']} "
            f"value={merged['summary']['value']} coverage={merged['summary']['coverage']}"
        )

    log("all tracks finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
