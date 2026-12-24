# ColorOS 17 for Redmi K30 Pro / POCO F2 Pro (lmi)

Experimental ColorOS 17 porting workspace for lmi (SM8250, 4.19 Fuzhi kernel).

## Current status

- **OPPO K12s (PLD110)** does not have a ColorOS 17 full OTA on the public OTA server yet (latest is ColorOS 16.0.5.1300).
- The workflow currently downloads **RMX5060** ColorOS 17.0.0.105(CN01), Android 17, as the donor package. RMX5060 is the lowest-end device found whose ColorOS 17 package is publicly retrievable right now.
- Fuzhi kernel for lmi: `4.19.325-fuzhi-20261026+` (from the Skyward lmi image).
- The donor package is split into <2 GB parts and uploaded to a GitHub Release by `.github/workflows/fetch-coloros17.yml`.

## Workflow

Run **Fetch ColorOS 17 and prepare port source** with:

- model: `RMX5060`
- branch: `F`
- rui: `8`

It downloads via the OPPO OTA protocol, extracts `payload.bin`, lists images, publishes a split archive release, and uploads extracted images as an Actions artifact.

## Next stage

Use the extracted ColorOS 17 system images with lmi's vendor/odm and the Fuzhi 4.19 kernel. This is experimental; boot compatibility is not guaranteed.
