#!/usr/bin/env python3
"""Strip dm-verity (avb=/avb_keys=/verify) flags from Android fstab files.

A ported super partition is not signed by the device's vbmeta_system, so any
`avb=` flag makes first-stage mount build a dm-verity table whose digest does
not match, and the boot stalls. Dropping the flags mounts the partitions
unverified instead.
"""
import os
import re
import sys

DROP = re.compile(r"^(avb$|avb_keys=|avb=|verify$|verify=)")


def patch_line(line: str) -> str:
    body = line.rstrip("\r\n")
    eol = line[len(body):]
    stripped = body.strip()
    if not stripped or stripped.startswith("#"):
        return line
    fields = re.split(r"[ \t]+", stripped)
    if len(fields) < 5:
        return line
    flags = [f for f in fields[4].split(",") if f and not DROP.match(f)]
    fields[4] = ",".join(flags)
    return "\t".join(fields) + eol


def main(paths):
    changed = 0
    for path in paths:
        for root, _dirs, files in os.walk(path):
            for name in files:
                if "fstab" not in name:
                    continue
                full = os.path.join(root, name)
                try:
                    with open(full, "r", errors="replace") as fh:
                        lines = fh.readlines()
                except OSError:
                    continue
                out = [patch_line(l) for l in lines]
                if out != lines:
                    with open(full, "w") as fh:
                        fh.writelines(out)
                    changed += 1
                    print("patched", full, flush=True)
    print("fstab files patched:", changed)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: patch_fstab.py <dir> [dir...]")
    main(sys.argv[1:])
