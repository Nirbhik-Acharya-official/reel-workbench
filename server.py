"""Resource-limited rendering, throughput probe and resumable serial batch exports."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ENTRY = Path(__file__).resolve().with_name("reel.py")
GIB = 1024**3
MEMORY = 2 * GIB
LOCK = Path.home() / ".cache/reel-workbench/server.lock"


def windows_job():
    """Apply limits before starting any worker. Descendants inherit the job."""
    import ctypes as ct
    from ctypes import wintypes as win

    class Basic(ct.Structure):
        _fields_ = [
            ("process_time", ct.c_int64), ("job_time", ct.c_int64), ("flags", win.DWORD),
            ("min_ws", ct.c_size_t), ("max_ws", ct.c_size_t), ("active", win.DWORD),
            ("affinity", ct.c_size_t), ("priority", win.DWORD), ("scheduling", win.DWORD),
        ]

    class Extended(ct.Structure):
        _fields_ = [
            ("basic", Basic), ("io", ct.c_uint64 * 6), ("process_memory", ct.c_size_t),
            ("job_memory", ct.c_size_t), ("peak_process", ct.c_size_t), ("peak_job", ct.c_size_t),
        ]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = win.HANDLE
    kernel.SetInformationJobObject.argtypes = [win.HANDLE, ct.c_int, win.LPVOID, win.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [win.HANDLE, win.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ct.WinError(ct.get_last_error())
    limits = Extended()
    limits.basic.flags = 0x200 | 0x2000  # JOB_MEMORY, KILL_ON_JOB_CLOSE
    limits.job_memory = MEMORY
    rate = (win.DWORD * 2)(0x1 | 0x4, 2500)  # enable hard cap, hundredths of one percent
    for kind, info in ((9, limits), (15, rate)):
        if not kernel.SetInformationJobObject(job, kind, ct.byref(info), ct.sizeof(info)):
            raise ct.WinError(ct.get_last_error())
    if not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
        raise ct.WinError(ct.get_last_error())
    # The controlling process owns this non-inheritable handle until exit.
    return job


def linux_limits(group, root):
    """A limit can be set on the current cgroup or inherited from an ancestor."""
    cpu = memory = swap = False
    while group.is_relative_to(root):
        for name in ("cpu.max", "memory.max", "memory.swap.max"):
            try:
                value = (group / name).read_text().strip()
            except FileNotFoundError:
                continue
            if name == "cpu.max":
                quota, period = value.split()
                cpu |= quota != "max" and 0 < int(quota) <= int(period)
            elif name == "memory.max":
                memory |= value != "max" and 0 < int(value) <= MEMORY
            else:
                swap |= value == "0"
        if group == root:
            break
        group = group.parent
    if not (cpu and memory and swap):
        raise ValueError("The cgroup hierarchy must cap CPU at one logical CPU, RAM at 2 GiB, and swap at zero.")


def linux_scope():
    systemd_run = shutil.which("systemd-run")
    if not systemd_run:
        return None
    scope = [systemd_run, "--user", "--scope", "--quiet", "-p", "CPUQuota=100%",
             "-p", "MemoryMax=2G", "-p", "MemorySwapMax=0"]
    try:
        test = subprocess.run(
            [*scope, sys.executable, "-c", "from server import verify_scope; verify_scope()"],
            cwd=ENTRY.parent, capture_output=True, timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return scope if test.returncode == 0 else None


@contextmanager
def exclusive():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Another server command is running. Use one serial batch per user.") from None
        yield


def eco(width):
    os.environ.update(REEL_ECO="1", REEL_NO_CACHE="1", REEL_WIDTH=str(width),
                      OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                      NUMEXPR_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")


def enter(argv):
    parser = argparse.ArgumentParser(prog="reel-workbench server", description=__doc__,
        epilog="Examples: server benchmark | server batch inbox --output done | server render plan.json --output cut")
    parser.add_argument("--full-hd", action="store_true", help="Render 1080 × 1920 instead of 720 × 1280.")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.command or args.command[0] not in {"benchmark", "batch", "render", "status", "studio", "voice", "validate"}:
        parser.error("Choose benchmark, batch, render, status, studio, voice or validate.")
    eco(1080 if args.full_hd else 720)
    if sys.platform == "linux":
        # Prefer an existing cap. A new scope could move the job out of a tighter parent.
        try:
            verify_scope()
        except (OSError, ValueError):
            scope = linux_scope()
            if not scope:
                raise ValueError(
                    "No capped systemd user scope or inherited cgroup is available. "
                    "Run OpenBot in a capped system service or cgroup v2 container "
                    "(one logical CPU, 2 GiB RAM, zero swap). See the Linux fallback in README.md."
                ) from None
            os.execv(scope[0], [*scope, sys.executable, str(ENTRY), "_limited", *args.command])
    elif os.name == "nt":
        windows_job()
    else:
        raise ValueError("Hard limits need Linux with systemd or Windows 10/11. Use 'benchmark' for an uncapped test.")
    return args.command


def verify_scope():
    if sys.platform != "linux":
        raise ValueError("The systemd scope requires Linux.")
    path = next((row[3:] for row in Path("/proc/self/cgroup").read_text().splitlines()
                 if row.startswith("0::")), None)
    if path is None:
        raise ValueError("This host needs a unified cgroup v2 hierarchy.")
    root = Path("/sys/fs/cgroup").resolve()
    group = (root / path.lstrip("/")).resolve()
    linux_limits(group, root)


def directory_bytes(path):
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file() and not f.is_symlink())


def render_one(plan, destination, timeout):
    from reel import ffmpeg_path
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".job-") as temp:
        stage = Path(temp) / "export"
        command = [sys.executable, str(ENTRY), "render", str(plan), "--motion", "--output", str(stage)]
        subprocess.run(command, check=True, timeout=timeout)
        subprocess.run([ffmpeg_path(), "-v", "error", "-xerror", "-threads", "1", "-i", str(stage / "reel.mp4"),
                        "-map", "0:a:0", "-map", "0:v:0", "-f", "null", "-"], check=True, timeout=timeout)
        timeline = json.loads((stage / "timeline.json").read_text(encoding="utf-8"))
        seconds = sum(item["frames"] for item in timeline["scenes"]) / timeline["fps"]
        wall = time.monotonic() - started
        stats = {"video_seconds": round(seconds, 3), "render_and_decode_seconds": round(wall, 3),
                 "bytes": directory_bytes(stage), "width": int(os.getenv("REEL_WIDTH", "1080")),
                 "estimated_per_day_at_80_percent_uptime": int(86400 * 0.8 / wall)}
        (stage / "render-stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
        if destination.exists():
            raise ValueError(f"Destination already exists: {destination}")
        stage.rename(destination)
    print(destination / "reel.mp4", flush=True)
    print(json.dumps(stats, indent=2), flush=True)
    return stats


def benchmark(args):
    # Always measure uncached synthesis, including model startup.
    eco(1080 if args.full_hd else int(os.environ.get("REEL_WIDTH", "720")))
    if args.runs < 1 or args.runs > 10:
        raise ValueError("Choose 1–10 runs.")
    print("CPU and RAM caps active." if args.limited else "Single-thread settings only. No OS resource cap.", flush=True)
    try:
        with tempfile.TemporaryDirectory() as directory:
            measurements = [render_one(args.plan, Path(directory) / str(i), 1800) for i in range(args.runs)]
    except (subprocess.SubprocessError, OSError) as error:
        raise ValueError(f"Benchmark failed: {error}") from None
    worst = max(item["render_and_decode_seconds"] for item in measurements)
    print(f"Slowest run {worst:.1f}s. 20/day allows 4320s each. 300/day allows 288s each.")
    print("Rendering only. Excludes writing, transfer, review, publishing and platform limits.")


def batch(args):
    if not args.inbox.is_dir() or args.limit < 1 or args.timeout < 1:
        raise ValueError("Provide an inbox directory, positive job limit and timeout.")
    args.output.mkdir(parents=True, exist_ok=True)
    used = directory_bytes(args.output)
    errors = []
    count = skipped = 0
    for plan in sorted(args.inbox.glob("*.json")):
        if count >= args.limit:
            break
        target = args.output / plan.stem
        if target.exists():
            if (target / "render-stats.json").is_file() and (target / "reel.mp4").is_file():
                skipped += 1
                continue
            errors.append(f"{plan.name}: output exists without a completion record.")
            continue
        if shutil.disk_usage(args.output).free < 10 * GIB or used >= 50 * GIB:
            raise ValueError("Batch paused. Keep 10 GiB free and archive exports before the output reaches 50 GiB.")
        count += 1
        try:
            used += render_one(plan.resolve(), target.resolve(), args.timeout)["bytes"]
        except (subprocess.SubprocessError, OSError, ValueError) as error:
            errors.append(f"{plan.name}: {error}")
    print(f"Attempted {count}, skipped {skipped} completed, {len(errors)} errors.")
    if errors:
        raise ValueError("\n".join(errors))


def commands(sub, limited):
    test = sub.add_parser("benchmark", help="Time a complete uncached reel and verify both streams.")
    test.add_argument("plan", type=Path, nargs="?", default=ENTRY.parent / "examples/head-start.json")
    test.add_argument("--full-hd", action="store_true")
    test.add_argument("--runs", type=int, default=1)
    test.set_defaults(handler=benchmark, limited=limited)
    jobs = sub.add_parser("batch", help="Render a directory of approved plans sequentially. Resumable by filename.")
    jobs.add_argument("inbox", type=Path)
    jobs.add_argument("--output", type=Path, required=True)
    jobs.add_argument("--limit", type=int, default=300)
    jobs.add_argument("--timeout", type=int, default=1800)
    jobs.set_defaults(handler=batch)
    sub.add_parser("server", help="Wrap a command with CPU and RAM limits. See server --help.")

