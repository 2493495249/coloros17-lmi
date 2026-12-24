#!/usr/bin/env python3
"""Minimal Android update payload extractor (full OTA only).

Extracts selected partitions from a payload.bin without needing Go binaries.
Handles REPLACE (raw), REPLACE_XZ, REPLACE_BZ and ZSTD operations.
"""
import argparse
import bz2
import lzma
import os
import shutil
import struct
import subprocess
import sys


def read_varint(buf, pos):
    val = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7


def parse_fields(buf):
    """Yield (field_number, wire_type, value)."""
    pos = 0
    n = len(buf)
    while pos < n:
        key, pos = read_varint(buf, pos)
        field = key >> 3
        wire = key & 7
        if wire == 0:
            val, pos = read_varint(buf, pos)
        elif wire == 1:
            val = buf[pos:pos + 8]
            pos += 8
        elif wire == 2:
            ln, pos = read_varint(buf, pos)
            val = buf[pos:pos + ln]
            pos += ln
        elif wire == 5:
            val = buf[pos:pos + 4]
            pos += 4
        else:
            raise ValueError(f"wire {wire}")
        yield field, wire, val


def parse_extent(buf):
    start = num = 0
    for f, w, v in parse_fields(buf):
        if f == 1:
            start = v
        elif f == 2:
            num = v
    return start, num


def parse_operation(buf):
    op = {"type": 0, "src": [], "dst": [], "data_offset": 0, "data_length": 0}
    for f, w, v in parse_fields(buf):
        if f == 1:
            op["type"] = v
        elif f == 2:
            op["src"].append(parse_extent(v))
        elif f == 4:
            op["dst"].append(parse_extent(v))
        elif f == 7:
            op["data_offset"] = v
        elif f == 8:
            op["data_length"] = v
    return op


def parse_partition(buf):
    name = ""
    ops = []
    for f, w, v in parse_fields(buf):
        if f == 1:
            name = v.decode()
        elif f == 8:
            ops.append(parse_operation(v))
    return name, ops


def parse_manifest(buf):
    parts = {}
    block_size = 4096
    for f, w, v in parse_fields(buf):
        if f == 3:
            block_size = v
        elif f == 13:
            name, ops = parse_partition(v)
            parts.setdefault(name, []).extend(ops)
    return block_size, parts


def decompress(op_type, data):
    if op_type == 0:
        return data
    if op_type == 8:
        return lzma.decompress(data)
    if op_type == 1:
        return bz2.decompress(data)
    if op_type == 14:
        p = subprocess.run(["zstd", "-d", "-c"], input=data, stdout=subprocess.PIPE, check=True)
        return p.stdout
    raise ValueError(f"unsupported op type {op_type}")


def extract(payload_path, outdir, wanted):
    with open(payload_path, "rb") as f:
        magic = f.read(4)
        if magic != b"CrAU":
            raise SystemExit("not a payload.bin")
        version, manifest_size, sig_size = struct.unpack(">QQI", f.read(20))
        manifest = f.read(manifest_size)
        f.seek(sig_size, 1)
        data_base = f.tell()
        block_size, parts = parse_manifest(manifest)
        print("payload version", version, "block", block_size, "partitions", len(parts), flush=True)
        os.makedirs(outdir, exist_ok=True)
        names = list(parts) if wanted == ["all"] else wanted
        for name in names:
            if name not in parts:
                print("  missing", name, file=sys.stderr)
                continue
            ops = parts[name]
            end_block = 0
            for op in ops:
                for s, n in op["dst"]:
                    end_block = max(end_block, s + n)
            out_path = os.path.join(outdir, name + ".img")
            tmp = out_path + ".tmp"
            with open(tmp, "wb") as out:
                out.truncate(end_block * block_size)
                for idx, op in enumerate(ops):
                    if op["type"] in (6, 7):
                        continue
                    f.seek(data_base + op["data_offset"])
                    raw = f.read(op["data_length"])
                    data = decompress(op["type"], raw)
                    pos = 0
                    for s, n in op["dst"]:
                        ln = n * block_size
                        chunk = data[pos:pos + ln]
                        out.seek(s * block_size)
                        out.write(chunk)
                        pos += ln
                    if idx % 50 == 0:
                        print(f"  {name} op {idx}/{len(ops)}", flush=True)
            os.replace(tmp, out_path)
            print("  wrote", out_path, os.path.getsize(out_path), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("payload")
    ap.add_argument("outdir")
    ap.add_argument("partitions", nargs="*", default=["all"])
    args = ap.parse_args()
    extract(args.payload, args.outdir, args.partitions or ["all"])
