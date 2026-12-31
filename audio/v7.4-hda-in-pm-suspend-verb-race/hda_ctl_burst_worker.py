#!/usr/bin/env python3
"""Unprivileged ALSA control element burst worker.

SPDX-License-Identifier: GPL-2.0-only
"""

from __future__ import annotations

import argparse
import ctypes
import fcntl
import json
import os
import sys
import time
from typing import Any

__all__ = ("main",)

SNDRV_CTL_ELEM_IFACE_MIXER = 2
SNDRV_CTL_ELEM_TYPE_INTEGER = 2
SNDRV_CTL_ELEM_ID_NAME_MAXLEN = 44
SNDRV_CTL_IOCTL_ELEM_INFO = 0xC1105511
SNDRV_CTL_IOCTL_ELEM_READ = 0xC4C85512
SNDRV_CTL_IOCTL_ELEM_WRITE = 0xC4C85513
DEFAULT_DEVICE = "/dev/snd/controlC1"
DEFAULT_CONTROL_NAME = "Internal Mic Boost Volume"
MAX_CHANNELS = 128
EXIT_OK, EXIT_FAIL = 0, 1


class SndCtlElemId(ctypes.Structure):
    numid: int
    iface: int
    device: int
    subdevice: int
    name: ctypes.Array[ctypes.c_ubyte]
    index: int
    _fields_ = (
        ("numid", ctypes.c_uint),
        ("iface", ctypes.c_int),
        ("device", ctypes.c_uint),
        ("subdevice", ctypes.c_uint),
        ("name", ctypes.c_ubyte * SNDRV_CTL_ELEM_ID_NAME_MAXLEN),
        ("index", ctypes.c_uint),
    )


class SndCtlElemInfoInteger(ctypes.Structure):
    min: int
    max: int
    step: int
    _fields_ = (
        ("min", ctypes.c_long),
        ("max", ctypes.c_long),
        ("step", ctypes.c_long),
    )


class SndCtlElemInfoValue(ctypes.Union):
    integer: SndCtlElemInfoInteger
    reserved: ctypes.Array[ctypes.c_ubyte]
    _fields_ = (
        ("integer", SndCtlElemInfoInteger),
        ("reserved", ctypes.c_ubyte * 128),
    )


class SndCtlElemInfo(ctypes.Structure):
    id: SndCtlElemId
    type: int
    access: int
    count: int
    owner: int
    value: SndCtlElemInfoValue
    reserved: ctypes.Array[ctypes.c_ubyte]
    _fields_ = (
        ("id", SndCtlElemId),
        ("type", ctypes.c_int),
        ("access", ctypes.c_uint),
        ("count", ctypes.c_uint),
        ("owner", ctypes.c_int),
        ("value", SndCtlElemInfoValue),
        ("reserved", ctypes.c_ubyte * 64),
    )


class SndCtlElemValueInteger(ctypes.Union):
    value: list[int]
    value_ptr: int
    _fields_ = (
        ("value", ctypes.c_long * 128),
        ("value_ptr", ctypes.c_void_p),
    )


class SndCtlElemValueInteger64(ctypes.Union):
    value: list[int]
    value_ptr: int
    _fields_ = (
        ("value", ctypes.c_longlong * 64),
        ("value_ptr", ctypes.c_void_p),
    )


class SndCtlElemValueEnumerated(ctypes.Union):
    item: list[int]
    item_ptr: int
    _fields_ = (
        ("item", ctypes.c_uint * 128),
        ("item_ptr", ctypes.c_void_p),
    )


class SndCtlElemValueBytes(ctypes.Union):
    data: ctypes.Array[ctypes.c_ubyte]
    data_ptr: int
    _fields_ = (
        ("data", ctypes.c_ubyte * 512),
        ("data_ptr", ctypes.c_void_p),
    )


class SndCtlElemValueUnion(ctypes.Union):
    integer: SndCtlElemValueInteger
    integer64: SndCtlElemValueInteger64
    enumerated: SndCtlElemValueEnumerated
    bytes: SndCtlElemValueBytes
    _fields_ = (
        ("integer", SndCtlElemValueInteger),
        ("integer64", SndCtlElemValueInteger64),
        ("enumerated", SndCtlElemValueEnumerated),
        ("bytes", SndCtlElemValueBytes),
    )


class SndCtlElemValue(ctypes.Structure):
    id: SndCtlElemId
    indirect: int
    value: SndCtlElemValueUnion
    reserved: ctypes.Array[ctypes.c_ubyte]
    _fields_ = (
        ("id", SndCtlElemId),
        ("indirect", ctypes.c_uint, 1),
        ("value", SndCtlElemValueUnion),
        ("reserved", ctypes.c_ubyte * 128),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default=DEFAULT_DEVICE)
    parser.add_argument("--control-name", default=DEFAULT_CONTROL_NAME)
    return parser


def _emit(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _name_bytes(name: str) -> bytes:
    raw = name.encode("utf-8")
    if not raw or len(raw) > SNDRV_CTL_ELEM_ID_NAME_MAXLEN - 1:
        raise ValueError(f"invalid control name length: {len(raw)}")
    return raw


def _lookup_control(fd: int, name: str) -> tuple[SndCtlElemId, dict[str, int]]:
    info = SndCtlElemInfo()
    info.id.iface = SNDRV_CTL_ELEM_IFACE_MIXER
    for idx, byte in enumerate(_name_bytes(name)):
        info.id.name[idx] = byte
    buf = bytearray(bytes(info))
    fcntl.ioctl(fd, SNDRV_CTL_IOCTL_ELEM_INFO, buf)
    result = SndCtlElemInfo.from_buffer_copy(bytes(buf))
    if result.type != SNDRV_CTL_ELEM_TYPE_INTEGER:
        raise ValueError(f"control type {result.type} is not INTEGER")
    count = int(result.count)
    if count < 1 or count > MAX_CHANNELS:
        raise ValueError(f"invalid control count: {count}")
    min_val = int(result.value.integer.min)
    max_val = int(result.value.integer.max)
    step = int(result.value.integer.step)
    if max_val <= min_val:
        raise ValueError(f"invalid range: min={min_val} max={max_val}")
    elem_id = SndCtlElemId.from_buffer_copy(bytes(result.id))
    if elem_id.numid == 0:
        raise ValueError("control lookup returned numid=0")
    meta = {
        "count": count,
        "min": min_val,
        "max": max_val,
        "step": step if step > 0 else 1,
    }
    return elem_id, meta


def _read_values(fd: int, elem_id: SndCtlElemId, count: int) -> list[int]:
    value = SndCtlElemValue()
    value.id = elem_id
    buf = bytearray(bytes(value))
    fcntl.ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, buf)
    result = SndCtlElemValue.from_buffer_copy(bytes(buf))
    return [int(result.value.integer.value[i]) for i in range(count)]


def _write_values(fd: int, elem_id: SndCtlElemId, vals: list[int]) -> None:
    value = SndCtlElemValue()
    value.id = elem_id
    for idx, val in enumerate(vals):
        value.value.integer.value[idx] = val
    buf = bytearray(bytes(value))
    fcntl.ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, buf)


def _alternate_values(
    orig: list[int], min_val: int, max_val: int, step: int
) -> list[int]:
    alt: list[int] = []
    for val in orig:
        if val < min_val or val > max_val:
            raise ValueError(f"original value {val} out of range")
        candidate = val + step if val + step <= max_val else val - step
        if candidate < min_val or candidate > max_val:
            raise ValueError(f"alternate value {candidate} out of range")
        alt.append(candidate)
    if alt == orig:
        raise ValueError("alternate values equal original values")
    return alt


def _burst(
    fd: int,
    elem_id: SndCtlElemId,
    orig_vals: list[int],
    alt_vals: list[int],
    duration_ms: int,
) -> dict[str, Any]:
    ops = 0
    errors = 0
    last_error: str | None = None
    use_alt = True
    deadline = time.monotonic() + duration_ms / 1000.0
    while time.monotonic() < deadline:
        vals = alt_vals if use_alt else orig_vals
        try:
            _write_values(fd, elem_id, vals)
            ops += 1
            use_alt = not use_alt
        except OSError as exc:
            errors += 1
            last_error = str(exc)
    return {"ops": ops, "errors": errors, "last_error": last_error}


def _prepare(
    fd: int, control_name: str
) -> tuple[SndCtlElemId, list[int], list[int]]:
    elem_id, meta = _lookup_control(fd, control_name)
    orig_vals = _read_values(fd, elem_id, meta["count"])
    alt_vals = _alternate_values(
        orig_vals, meta["min"], meta["max"], meta["step"]
    )
    return elem_id, orig_vals, alt_vals


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        fd = os.open(args.device, os.O_RDWR)
    except OSError as exc:
        _emit(f"ERR {exc}")
        return EXIT_FAIL
    elem_id: SndCtlElemId | None = None
    orig_vals: list[int] | None = None
    try:
        try:
            elem_id, orig_vals, alt_vals = _prepare(fd, args.control_name)
        except (OSError, ValueError) as exc:
            _emit(f"ERR {exc}")
            return EXIT_FAIL
        _emit("READY")
        for raw in sys.stdin:
            line = raw.strip()
            if line == "QUIT":
                break
            if not line.startswith("BURST "):
                _emit(f"ERR unknown command: {line}")
                continue
            try:
                duration_ms = int(line.split()[1])
            except (IndexError, ValueError) as exc:
                _emit(f"ERR invalid BURST: {exc}")
                continue
            _emit(
                json.dumps(
                    _burst(fd, elem_id, orig_vals, alt_vals, duration_ms)
                )
            )
    finally:
        if elem_id is not None and orig_vals is not None:
            try:
                _write_values(fd, elem_id, orig_vals)
            except OSError as exc:
                _emit(f"ERR restore failed: {exc}")
        os.close(fd)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
