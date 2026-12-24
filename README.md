# ColorOS 17 for Redmi K30 Pro / POCO F2 Pro (lmi)

Experimental ColorOS 17 (Android 17) porting workspace for **lmi** (SM8250, Xiaomi's 4.19 kernel family).

## Pipeline

Three GitHub Actions workflows, run in order:

### 1. `fetch-coloros17.yml` — donor system

Queries OPPO/realme's OTA service (`tools/oplus_ota.py`, the same encrypted
`update/v3` protocol `realme-ota` uses), resolves the anti-leech `downloadCheck`
gate with the stock updater's `userId: oplus-ota|…` header, and downloads the
full ColorOS package multi-threaded with re-signed URLs (`tools/download_ota.py`).
It then unpacks `payload.bin` with `payload-dumper-go` and publishes the splits
as a release.

- Donor: **RMX5060** — `ColorOS 17.0.0.105(CN01)`, Android 17, security patch 2026-10
- Size: 9,101,385,126 bytes, MD5 `31dd365cc21d1ac908d1bb1fa3402001`
- Release: `coloros17-RMX5060-20261224` (5 parts × ~1.8 GB + `PORT-SOURCE.txt`, `images.list`, `images.sha256`)

> **OPPO K12s (PLD110) was requested first, but it has no ColorOS 17 full OTA yet**
> (`PLD110_11.C.57` is still ColorOS 16.0.5.1300 / Android 16). RMX5060 is the
> lowest-end device currently receiving ColorOS 17 whose package is retrievable.

### 2. `fetch-lmi-base.yml` — lmi side

The MIUI fastboot-URL for lmi only serves a *recovery* ROM (`.new.dat.br` +
`transfer.list`, 4.66 GB). Instead of downloading all of it, `tools/fetch_zip_entries.py`
reads the remote zip's central directory over HTTP Range requests and pulls only
`boot.img`, `firmware-update/dtbo.img`, `firmware-update/vbmeta.img`,
`vendor.new.dat.br`, `odm.new.dat.br` and their transfer lists (~1 GB). Then
`brotli` + `tools/sdat2img.py` turn them into raw ext4 images.

- Source: `miui_LMI_V13.0.6.0.SJKCNXM` (Android 12)
- Release: `lmi-miui13-base` — `boot.img`, `dtbo.img`, `vbmeta.img`, `vendor.img` (1.72 GB), `odm.img` (128 MB), `lmi_base.sha256`

### 3. `build-port.yml` — assembly

- Fuzhi kernel (`4.19.325-fuzhi-20261026+`, release `fuzhi-kernel-lmi`)
- MysticGSI `cli.py build … --type auto --no-merge` → separate `system`, `system_ext`, `product`
- Stock lmi boot ramdisk repacked (`magiskboot`) with the Fuzhi `Image` + `dtb`, AVB/verity flags stripped from the fstab, `androidboot.selinux=permissive`
- `super.img` built with `lpmake`:
  `system` + `system_ext` + `product` (donor) and `vendor` + `odm` (lmi), group `qti_dynamic_partitions`
- Release: `coloros17-lmi-port-experimental`

## Flash

```bash
fastboot flash boot boot.img
fastboot flash dtbo dtbo.img
fastboot --disable-verity --disable-verification flash vbmeta vbmeta.img
fastboot flash super super.img
fastboot reboot
```

**Back up boot / dtbo / vbmeta / super first.** This is a cross-vendor port
(Android 17 framework on an Android 12 / 4.19 vendor) — booting is not guaranteed.

## Why the kernel is Xiaomi's 4.19

ColorOS 17's realme 15-class donors run a GKI 6.x kernel, which cannot drive
lmi's SM8250. The Fuzhi 4.19 build is the only lmi kernel with the patches
needed to load an Android 17 system image (EROFS, permissive selinux, newer
binder), so the port keeps lmi's vendor/odm and boot ramdisk and swaps in that
kernel.

## Status

- Donor package: fetched and published ✔
- lmi base images: extracted and published ✔
- Fuzhi kernel: published ✔
- Port build: `build-port.yml` (see Actions)
