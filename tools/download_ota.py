#!/usr/bin/env python3
"""Download a full OPPO/realme ColorOS OTA package, resumable and multi-threaded."""
import argparse
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oplus_ota


class UrlHolder:
    def __init__(self, gate_url):
        self.gate_url = gate_url
        self.lock = threading.Lock()
        self.url = None
        self.expires = 0

    def refresh(self):
        with self.lock:
            new = oplus_ota.resolve_gate(self.gate_url)
            q = urllib.parse.urlparse(new).query
            exp = int(urllib.parse.parse_qs(q).get("Expires", ["0"])[0])
            self.url = new
            self.expires = exp
            return new

    def get(self):
        with self.lock:
            if self.url and time.time() < self.expires - 30:
                return self.url
        return self.refresh()


def fetch_range(url, headers, start, end):
    req = urllib.request.Request(url, headers={**headers, "Range": f"bytes={start}-{end}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
        if r.status not in (200, 206):
            raise RuntimeError(f"HTTP {r.status}")
        return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="RMX5060")
    ap.add_argument("--branch", default="F")
    ap.add_argument("--rui", type=int, default=8)
    ap.add_argument("--out", default="coloros17.zip")
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--chunk-mb", type=int, default=64)
    args = ap.parse_args()

    ota = oplus_ota.query(args.model, f"{args.model}_11.{args.branch}.00_0001_100000000000", args.rui)
    if "components" not in ota:
        print(json.dumps(ota, ensure_ascii=False, indent=2))
        raise SystemExit("OTA query failed")
    comp = oplus_ota.pick_component(ota)
    pkt = comp["componentPackets"]
    gate = pkt.get("manualUrl") or pkt["url"]
    size = int(pkt["size"])
    md5 = pkt.get("md5", "").strip().lower()
    meta = {
        "model": args.model,
        "otaVersion": ota.get("otaVersion"),
        "versionName": ota.get("versionName"),
        "realOsVersion": ota.get("realOsVersion"),
        "realAndroidVersion": ota.get("realAndroidVersion"),
        "securityPatch": ota.get("securityPatch"),
        "size": size,
        "md5": md5,
        "gate": gate,
        "component": comp.get("componentName"),
        "componentVersion": comp.get("componentVersion"),
        "vabInfo": pkt.get("vabInfo"),
    }
    Path(args.out + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"version={meta['versionName']} os={meta['realOsVersion']} android={meta['realAndroidVersion']} size={size}")
    holder = UrlHolder(gate)
    url = holder.get()
    print("resolved CDN URL; expires in", holder.expires - int(time.time()), "s")
    chunk = args.chunk_mb * 1024 * 1024
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Probe size with a range request if needed; size is already known.
    parts = Path(str(out) + ".parts")
    parts.mkdir(exist_ok=True)
    chunks = [(i, i * chunk, min(size - 1, (i + 1) * chunk - 1)) for i in range((size + chunk - 1) // chunk)]
    print("chunks", len(chunks))

    def dl(item):
        idx, start, end = item
        p = parts / f"{idx:05d}"
        want = end - start + 1
        if p.exists() and p.stat().st_size == want:
            return idx, "cached"
        for attempt in range(8):
            try:
                u = holder.get()
                data = fetch_range(u, oplus_ota.DOWNLOAD_HEADERS, start, end)
                if len(data) != want:
                    raise RuntimeError(f"short read {len(data)} != {want}")
                p.write_bytes(data)
                return idx, "ok"
            except Exception as e:
                print(f"chunk {idx} attempt {attempt} failed: {e}", flush=True)
                time.sleep(2 + attempt * 2)
        raise RuntimeError(f"chunk {idx} failed")

    with ThreadPoolExecutor(max_workers=args.threads) as ex:
        futs = [ex.submit(dl, c) for c in chunks]
        done = 0
        for f in as_completed(futs):
            f.result()
            done += 1
            if done % 10 == 0 or done == len(chunks):
                print(f"chunks {done}/{len(chunks)}", flush=True)
    h = hashlib.md5()
    with open(out, "wb") as w:
        for i in range(len(chunks)):
            b = (parts / f"{i:05d}").read_bytes()
            h.update(b)
            w.write(b)
    print("assembled", out, out.stat().st_size, "md5", h.hexdigest())
    if md5 and h.hexdigest() != md5:
        raise SystemExit(f"md5 mismatch: got {h.hexdigest()} want {md5}")
    print("MD5 OK")


if __name__ == "__main__":
    main()
