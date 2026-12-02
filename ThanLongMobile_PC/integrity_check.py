"""integrity_check.py — kiểm tra toàn vẹn gói build trước khi chạy tool.

Cơ chế:
    - Bản build có file ``integrity.json`` (manifest + chữ ký Ed25519).
    - Public key nhúng ngay trong module này (giữa 2 marker bên dưới), do
      build_tools/sign_manifest.py ghi vào lúc ký.
    - Khi chạy bản frozen: verify chữ ký, rồi hash lại từng file trong
      manifest. Sai 1 byte của exe/pyz/assets → từ chối chạy.

Chạy source (python main.py) thì bỏ qua — chỉ áp dụng cho bản đóng gói.

Kiểm tra tay:
    python integrity_check.py --root dist/GoldTLM
"""

import base64
import hashlib
import json
import os
import sys

APP_DIR_NAME = "GoldTLM"
MANIFEST_NAME = "integrity.json"

# >>> INTEGRITY_PUBKEY
_PUBLIC_KEY_PEM = """-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEA4IXpmZvQCRdflLm8IkqBBPrRlO4+b8ZcZoaodifvJ4Q=
-----END PUBLIC KEY-----
"""
# <<< INTEGRITY_PUBKEY

_CACHE = None


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical(manifest):
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _safe_join(root, rel):
    """Chặn path traversal: chỉ nhận đường dẫn tương đối nằm trong root."""
    if not rel or os.path.isabs(rel):
        return None
    norm = os.path.normpath(rel.replace("/", os.sep))
    if norm.startswith("..") or os.path.splitdrive(norm)[0]:
        return None
    full = os.path.abspath(os.path.join(root, norm))
    if os.path.commonpath([full, os.path.abspath(root)]) != os.path.abspath(root):
        return None
    return full


def _bundle_root():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return None


def get_build_id():
    result = verify_integrity()
    return result.get("build_id") or ""


def verify_integrity(root=None):
    """Trả về dict {ok, reason, build_id, version, bad_files, skipped}."""
    global _CACHE
    cached = root is None
    if _CACHE is not None and cached:
        return _CACHE

    res = {"ok": False, "reason": "", "build_id": "", "version": "",
           "bad_files": [], "skipped": False}

    if root is None:
        if not getattr(sys, "frozen", False):
            res.update(ok=True, skipped=True, reason="dev-mode")
            _CACHE = res
            return res
        root = _bundle_root()
    root = os.path.abspath(root)

    man_path = os.path.join(root, MANIFEST_NAME)
    if not os.path.isfile(man_path):
        res["reason"] = "Thiếu integrity.json"
        return res

    try:
        with open(man_path, encoding="utf-8") as f:
            payload = json.load(f)
        manifest = payload["manifest"]
        signature = base64.b64decode(payload["signature"])
    except Exception as e:
        res["reason"] = f"integrity.json hỏng: {e}"
        return res

    res["build_id"] = str(manifest.get("build_id") or "")
    res["version"] = str(manifest.get("version") or "")

    if not _PUBLIC_KEY_PEM.strip():
        res["reason"] = "Thiếu public key trong build"
        return res

    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )
        pub = serialization.load_pem_public_key(
            _PUBLIC_KEY_PEM.encode("ascii"))
        if not isinstance(pub, Ed25519PublicKey):
            res["reason"] = "Public key sai loại"
            return res
        pub.verify(signature, _canonical(manifest))
    except Exception:
        res["reason"] = "Chữ ký manifest không hợp lệ"
        return res

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        res["reason"] = "Manifest rỗng"
        return res

    for item in files:
        try:
            rel = str(item["path"])
            want = str(item["sha256"]).lower()
        except Exception:
            res["reason"] = "Manifest sai cấu trúc"
            return res
        full = _safe_join(root, rel)
        if full is None:
            res["bad_files"].append(rel)
            continue
        if not os.path.isfile(full):
            res["bad_files"].append(rel)
            continue
        try:
            if _sha256_file(full) != want:
                res["bad_files"].append(rel)
        except Exception:
            res["bad_files"].append(rel)

    if res["bad_files"]:
        res["reason"] = f"{len(res['bad_files'])} file bị sửa/thiếu"
        return res

    res["ok"] = True
    if cached:
        _CACHE = res
    return res


def format_error(res):
    lines = [f"Lý do: {res.get('reason') or 'không xác định'}"]
    if res.get("build_id"):
        lines.append(f"build_id: {res['build_id']}")
    bad = res.get("bad_files") or []
    if bad:
        shown = bad[:8]
        lines.append("File không khớp:")
        lines.extend(f"  • {p}" for p in shown)
        if len(bad) > len(shown):
            lines.append(f"  … và {len(bad) - len(shown)} file khác")
    return "\n".join(lines)


def _main():
    import argparse
    ap = argparse.ArgumentParser(description="Verify gói build")
    ap.add_argument("--root", default=None,
                    help="thư mục build (mặc định: cạnh exe khi frozen)")
    args = ap.parse_args()
    res = verify_integrity(args.root)
    if res["ok"]:
        state = "SKIP (dev)" if res["skipped"] else "OK"
        print(f"[Integrity] {state} build_id={res['build_id']} "
              f"v{res['version']}")
        return 0
    print(f"[Integrity] FAIL\n{format_error(res)}")
    return 1


if __name__ == "__main__":
    sys.exit(_main())
