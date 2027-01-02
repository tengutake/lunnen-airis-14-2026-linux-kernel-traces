#!/usr/bin/env python3
"""Minimal reproducer for HDA codec in_pm resume self-deadlock.

SPDX-License-Identifier: GPL-2.0-only

Runs 4 threads issuing read-only HDA_IOCTL_VERB_WRITE (GET_PIN_SENSE)
on /dev/snd/hwC*D* across sysfs codec driver unbind/rebind cycles.
Requires root (CAP_SYS_RAWIO for hwdep verb ioctl and sysfs unbind/bind).
"""

from __future__ import annotations

import argparse
import array
import fcntl
import os
import sys
import threading
import time
from pathlib import Path

HDA_IOCTL_VERB_WRITE = 0xC0084811


def poll_suspended(status_path: Path, timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if status_path.read_text(encoding="utf-8").strip() == "suspended":
            return True
        time.sleep(0.02)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hwdep", default="/dev/snd/hwC1D0")
    ap.add_argument("--codec", default="hdaudioC1D0")
    ap.add_argument("--driver", default="snd_hda_codec_conexant")
    ap.add_argument("--verb", type=lambda s: int(s, 0), default=0x160F0900)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--cycles", type=int, default=20)
    ap.add_argument("--autosuspend-ms", type=int, default=50)
    ap.add_argument("--hammer-ms", type=int, default=150)
    args = ap.parse_args()

    dev_dir = Path("/sys/bus/hdaudio/devices") / args.codec
    drv_dir = Path("/sys/bus/hdaudio/drivers") / args.driver
    status_path = dev_dir / "power/runtime_status"
    usage_path = dev_dir / "power/runtime_usage"

    (dev_dir / "power/autosuspend_delay_ms").write_text(f"{args.autosuspend_ms}\n")
    (dev_dir / "power/control").write_text("auto\n")

    fd = os.open(args.hwdep, os.O_RDWR)
    run_evt, stop_evt = threading.Event(), threading.Event()

    def hammer() -> None:
        buf = array.array("I", [args.verb, 0])
        while not stop_evt.is_set():
            if not run_evt.wait(timeout=0.05):
                continue
            while run_evt.is_set() and not stop_evt.is_set():
                buf[0], buf[1] = args.verb, 0
                try:
                    fcntl.ioctl(fd, HDA_IOCTL_VERB_WRITE, buf, True)
                except OSError:
                    pass

    for _ in range(args.threads):
        threading.Thread(target=hammer, daemon=True).start()

    try:
        for cycle in range(1, args.cycles + 1):
            run_evt.clear()
            (dev_dir / "power/control").write_text("auto\n")
            poll_suspended(status_path, 2.0)
            (drv_dir / "unbind").write_text(args.codec)
            run_evt.set()
            (drv_dir / "bind").write_text(args.codec)
            time.sleep(args.hammer_ms / 1000.0)
            run_evt.clear()
            st = status_path.read_text(encoding="utf-8").strip()
            us = usage_path.read_text(encoding="utf-8").strip()
            sys.stderr.write(f"cycle {cycle}: runtime_status={st} runtime_usage={us}\n")
            if st == "resuming":
                time.sleep(2.0)
                if status_path.read_text(encoding="utf-8").strip() == "resuming":
                    sys.stderr.write("DEADLOCK: stuck in runtime_status=resuming\n")
                    return 1
    finally:
        stop_evt.set()
        run_evt.clear()
        os.close(fd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
