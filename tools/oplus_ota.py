#!/usr/bin/env python3
"""Query and resolve OPPO/realme ColorOS full OTA firmware.

Ported protocol logic from R0rt1z2/realme-ota and suddenBook/OPlus_firmware_download.
"""
import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.PublicKey import RSA

SERVERS = {
    "CN": {
        "url": "https://component-otapc-cn.allawntech.com/update/v3",
        "pub": "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEApXYGXQpNL7gmMzzvajHa"
               "oZIHQQvBc2cOEhJc7/tsaO4sT0unoQnwQKfNQCuv7qC1Nu32eCLuewe9LSYhDXr9"
               "KSBWjOcCFXVXteLO9WCaAh5hwnUoP/5/Wz0jJwBA+yqs3AaGLA9wJ0+B2lB1vLE4"
               "FZNE7exUfwUc03fJxHG9nCLKjIZlrnAAHjRCd8mpnADwfkCEIPIGhnwq7pdkbamZ"
               "coZfZud1+fPsELviB9u447C6bKnTU4AaMcR9Y2/uI6TJUTcgyCp+ilgU0JxemrSI"
               "PFk3jbCbzamQ6Shkw/jDRzYoXpBRg/2QDkbq+j3ljInu0RHDfOeXf3VBfHSnQ66H"
               "CwIDAQAB",
        "neg": "1615879139745",
        "nv": "10010111",
        "region": "CN",
        "language": "zh-CN",
    },
    "GL": {
        "url": "https://component-otapc-sg.allawnos.com/update/v3",
        "pub": "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAkA980wxi+eTGcFDiw2I6"
               "RrUeO4jL/Aj3Yw4dNuW7tYt+O1sRTHgrzxPD9SrOqzz7G0KgoSfdFHe3JVLPN+U1"
               "waK+T0HfLusVJshDaMrMiQFDUiKajb+QKr+bXQhVofH74fjat+oRJ8vjXARSpFk4"
               "/41x5j1Bt/2bHoqtdGPcUizZ4whMwzap+hzVlZgs7BNfepo24PWPRujsN3uopl+8"
               "u4HFpQDlQl7GdqDYDj2zNOHdFQI2UpSf0aIeKCKOpSKF72KDEESpJVQsqO4nxMwE"
               "i2jMujQeCHyTCjBZ+W35RzwT9+0pyZv8FB3c7FYY9FdF/+lvfax5mvFEBd9jO+dp"
               "MQIDAQAB",
        "neg": "1615895993238",
        "nv": "00011011",
        "region": "GL",
        "language": "en-EN",
    },
}
DEFAULT_IMEI = "000000000000000"
DOWNLOAD_HEADERS = {
    "userId": "oplus-ota|16001011",
    "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "*/*",
}


def _b64(x):
    return base64.b64encode(x).decode()


def query(model, ota_version, rui_version=8, region="CN", beta=False):
    s = SERVERS[region]
    android = f"Android{10 + rui_version - 1}.0"
    coloros = f"ColorOS{11 + rui_version - 2}"
    prefix = "_".join(ota_version.split("_")[:2])
    device_id = hashlib.sha256(DEFAULT_IMEI.encode()).hexdigest().upper()
    now = int(time.time() * 1000)
    body = {
        "language": s["language"], "romVersion": prefix, "otaVersion": ota_version,
        "androidVersion": android, "colorOSVersion": coloros, "model": model,
        "productName": model, "operator": "unknown", "uRegion": s["region"],
        "trackRegion": s["region"], "imei": DEFAULT_IMEI, "imei1": DEFAULT_IMEI,
        "mode": "1" if beta else "0", "registrationId": "unknown",
        "deviceId": device_id, "version": "3", "type": "1", "otaPrefix": prefix,
        "isRealme": "1" if model.startswith("RMX") else "0", "time": str(now),
        "canCheckSelf": "0",
    }
    plain = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    key = os.urandom(32)
    iv = os.urandom(16)
    cipher = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=iv).encrypt(plain.encode())
    cipher_iv = json.dumps({"cipher": _b64(cipher), "iv": _b64(iv)}, separators=(",", ":"))
    outer = json.dumps({"params": cipher_iv}, separators=(",", ":"))
    rsa = RSA.import_key(base64.b64decode(s["pub"]))
    protected = base64.b64encode(PKCS1_OAEP.new(rsa).encrypt(_b64(key).encode())).decode()
    pk_obj = json.dumps({"SCENE_1": {
        "protectedKey": protected,
        "version": str(now + 86400000),
        "negotiationVersion": s["neg"],
    }}, separators=(",", ":"))
    headers = {
        "language": s["language"], "romVersion": prefix, "otaVersion": ota_version,
        "androidVersion": android, "colorOSVersion": coloros, "model": model,
        "infVersion": "1", "operator": "unknown", "nvCarrier": s["nv"],
        "uRegion": s["region"], "trackRegion": s["region"], "imei": DEFAULT_IMEI,
        "imei1": DEFAULT_IMEI, "deviceId": device_id, "mode": "client_auto",
        "channel": "pc", "version": "2", "Accept": "application/json",
        "Content-Type": "application/json", "User-Agent": "NULL",
        "protectedKey": pk_obj,
    }
    req = urllib.request.Request(s["url"], data=outer.encode(), headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=40).read().decode()
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "body": e.read().decode(errors="replace")[:1000]}
    except Exception as e:
        return {"error": str(e)}
    env = json.loads(resp)
    if str(env.get("responseCode", 200)) != "200":
        return {"responseCode": env.get("responseCode"), "errMsg": env.get("errMsg")}
    payload = env.get("body")
    if not payload:
        return {"envelope": env}
    p = json.loads(payload)
    plain2 = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=base64.b64decode(p["iv"])).decrypt(
        base64.b64decode(p["cipher"]))
    return json.loads(plain2.decode())


def resolve_gate(gate_url):
    """Follow an OPPO downloadCheck gate with the stock-updater userId header."""
    hdrs = dict(DOWNLOAD_HEADERS)
    hdrs["Accept"] = "*/*"
    req = urllib.request.Request(gate_url, headers=hdrs, method="GET")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    try:
        resp = opener.open(req, timeout=30)
        body = resp.read().decode(errors="replace")
        if resp.status in (301, 302, 303, 307, 308):
            return resp.headers.get("Location")
        # Some gates return the JSON body with a URL.
        try:
            obj = json.loads(body)
            for k in ("url", "downloadUrl", "manualUrl", "path"):
                if obj.get(k):
                    return obj[k]
        except Exception:
            pass
        raise RuntimeError(f"gate returned HTTP {resp.status}: {body[:200]}")
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location")
        if loc:
            return loc
        raise RuntimeError(f"gate HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")


def pick_component(ota, prefer_components=("my_manifest",)):
    for c in ota.get("components", []):
        if c.get("componentName") in prefer_components:
            return c
    if ota.get("components"):
        return ota["components"][0]
    raise RuntimeError("no components in OTA response")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: oplus_ota.py <model> [branch] [rui]")
    model = sys.argv[1]
    branch = sys.argv[2] if len(sys.argv) > 2 else "F"
    rui = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    ota = query(model, f"{model}_11.{branch}.00_0001_100000000000", rui)
    print(json.dumps(ota, ensure_ascii=False, indent=2))
