#!/usr/bin/env python3
"""Extract selected entries from a remote (HTTP) zip using range requests.

The lmi MIUI package is ~4.7 GB; we only need boot.img, dtbo.img, vbmeta.img and
the vendor/odm payload blobs, so downloading the whole package is wasteful.
"""
import argparse
import io
import sys
import time
import urllib.request
import zipfile

CHUNK = 8 << 20
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"


class RemoteFile(io.RawIOBase):
    def __init__(self, url):
        self.url = url
        self.pos = 0
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA, "Referer": "https://www.miui.com/"})
        with urllib.request.urlopen(req, timeout=60) as r:
            self.size = int(r.headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if n < 0 or n > self.size - self.pos:
            n = self.size - self.pos
        if n <= 0:
            return b""
        req = urllib.request.Request(
            self.url,
            headers={"User-Agent": UA, "Referer": "https://www.miui.com/",
                     "Range": f"bytes={self.pos}-{self.pos + n - 1}"},
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if len(data) != n:
            raise RuntimeError(f"short range read at {self.pos}: {len(data)} != {n}")
        self.pos += len(data)
        return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("outdir")
    ap.add_argument("entries", nargs="+")
    args = ap.parse_args()

    remote = RemoteFile(args.url)
    print(f"remote size {remote.size}", flush=True)
    z = zipfile.ZipFile(remote)
    names = set(z.namelist())
    missing = [e for e in args.entries if e not in names]
    if missing:
        print("missing entries:", missing, file=sys.stderr)
        print("available:", sorted(n for n in names if n.endswith((".img", ".br", ".list"))), file=sys.stderr)
        return 1
    import os
    os.makedirs(args.outdir, exist_ok=True)
    for e in args.entries:
        info = z.getinfo(e)
        dest = os.path.join(args.outdir, e.replace("/", "_"))
        t0 = time.time()
        with z.open(e) as src, open(dest, "wb") as dst:
            total = 0
            while True:
                b = src.read(CHUNK)
                if not b:
                    break
                dst.write(b)
                total += len(b)
                if total // (64 << 20) % 8 == 0:
                    print(f"  {e}: {total >> 20} MiB", flush=True)
        print(f"{e} -> {dest} {total} bytes in {time.time() - t0:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
