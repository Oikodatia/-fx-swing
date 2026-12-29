"""Protege las señales: el repo es público, así que lo abierto se guarda cifrado en data/privado.enc.

  python -m fx.privado abrir    antes de scan.py: descifra y deja los archivos completos en data/
  python -m fx.privado cerrar   antes de guardar: cifra los completos y deja públicos solo los ya cerrados

La llave es aleatoria. Va en data/llave.enc, cifrada con una clave derivada del token del bot, y el worker guarda
una copia: si cambias el token, se recupera del worker y se vuelve a cifrar sola.
Para editar a mano un archivo protegido no basta cambiar el .json público: manda el que está dentro de privado.enc.
"""
import base64
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

DATA = Path(__file__).resolve().parent.parent / "data"
BUNDLE, WRAPPED = DATA / "privado.enc", DATA / "llave.enc"
FILES = ("alerts.json", "setups_log.json", "setups_state.json", "status.json", "journal.json", "observacion.json")


def _token():
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    if not token:
        raise RuntimeError("falta TELEGRAM_TOKEN")
    return token


def _wrap_key():
    return hashlib.sha256(f"llave|{_token()}".encode()).digest()


def seal(key: bytes, data: bytes) -> str:
    iv = os.urandom(12)
    return base64.b64encode(iv + AESGCM(key).encrypt(iv, data, None)).decode()


def unseal(key: bytes, text: str) -> bytes:
    raw = base64.b64decode(text)
    return AESGCM(key).decrypt(raw[:12], raw[12:], None)


def _worker_key(candidate: bytes) -> bytes:
    """Guarda la llave en el worker si aún no tiene; devuelve siempre la que el worker conserva."""
    url = os.environ.get("WORKER_URL", "").strip().rstrip("/")
    auth = hashlib.sha256(f"botones-fx|{_token()}".encode()).hexdigest()
    for k in range(3):
        try:
            r = requests.post(f"{url}/llave", json={"llave": base64.b64encode(candidate).decode()},
                              headers={"Authorization": f"Bearer {auth}"}, timeout=20)
            r.raise_for_status()
            key = base64.b64decode(r.json()["llave"])
            if len(key) == 32:
                return key
        except Exception as exc:
            print(f"[privado] worker: {type(exc).__name__}")
        time.sleep(3 * (k + 1))
    raise RuntimeError("no se pudo obtener la llave")


def get_key() -> bytes:
    if WRAPPED.exists():
        try:
            return unseal(_wrap_key(), WRAPPED.read_text())
        except Exception:
            print("[privado] el token cambió: se recupera la llave del worker")
    key = _worker_key(os.urandom(32))
    if BUNDLE.exists():
        unseal(key, BUNDLE.read_text())  # si no abre, se detiene antes de tocar nada
    WRAPPED.write_text(seal(_wrap_key(), key))
    return key


def _load(name, default):
    try:
        return json.loads((DATA / name).read_text())
    except FileNotFoundError:
        return default


def public_view(name, content, now=None):
    """Lo que sí puede ser público: señales y operaciones ya cerradas."""
    if name in ("status.json", "setups_state.json"):
        return {}
    if name == "alerts.json":  # las bloqueadas no llevan resultado: se publican cuando ya son viejas
        limit = (now or datetime.now(timezone.utc)) - timedelta(days=10)
        return [a for a in content if a.get("resultado") or (a.get("bloqueada") and datetime.fromisoformat(a["time"]) < limit)]
    return [a for a in content if a.get("resultado")]


def abrir():
    key = get_key()
    if unseal(key, seal(key, b"ok")) != b"ok":
        raise RuntimeError("el cifrado no funciona")
    if not BUNDLE.exists():
        print("[privado] primera vez: se usan los archivos públicos")
        return
    for name, content in json.loads(unseal(key, BUNDLE.read_text())).items():
        if name in FILES:
            (DATA / name).write_text(json.dumps(content, indent=2, ensure_ascii=False))
    print("[privado] abierto")


def cerrar():
    key = get_key()
    full = {n: _load(n, {} if n in ("status.json", "setups_state.json") else []) for n in FILES}
    text = json.dumps(full, ensure_ascii=False).encode()
    if not BUNDLE.exists() or unseal(key, BUNDLE.read_text()) != text:
        BUNDLE.write_text(seal(key, text))
    if unseal(key, BUNDLE.read_text()) != text:
        raise RuntimeError("el cifrado no coincide")
    for name, content in full.items():
        (DATA / name).write_text(json.dumps(public_view(name, content), indent=2, ensure_ascii=False))
    print("[privado] cerrado")


if __name__ == "__main__":
    {"abrir": abrir, "cerrar": cerrar}[sys.argv[1]]()
