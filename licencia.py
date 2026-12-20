"""
licencia.py - Sistema de claves Pro para Crosshair Lab (validacion con Gumroad).

Uso rapido:
    import licencia
    licencia.puede_usar("overlay")          # True solo si hay licencia Pro valida
    ok, msg = licencia.activar("CLAVE")     # al introducir la clave el usuario
    licencia.desactivar()                   # quitar la licencia de este equipo
"""

import hashlib
import hmac
import json
import os
import platform
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

# ===================== CONFIGURACION =====================
GUMROAD_PRODUCT_ID = "PEGA_AQUI_EL_PRODUCT_ID"   # lo ves en Gumroad > Content > License key
PRO_PARA_TODOS = True         # True = todas las funciones libres (sin cobrar). False = exige clave Pro
MAX_ACTIVACIONES = 3          # equipos permitidos por clave
REVALIDAR_CADA_DIAS = 7       # cada cuanto se vuelve a comprobar online
DIAS_SIN_INTERNET = 30        # cuanto tiempo vale la licencia sin poder comprobar online
_SECRETO = "cambia-este-texto-por-uno-largo-y-aleatorio-123xyz"
MAX_PERFILES_FREE = 3
FUNCIONES_PRO = {"overlay", "atajos", "export_png", "perfiles_ilimitados"}
# ==========================================================

VERIFY_URL = "https://api.gumroad.com/v2/licenses/verify"
_TIMEOUT = 6
_cache = {"pro": None}


# ---------- almacenamiento local ----------
def _carpeta():
    base = os.environ.get("CROSSHAIR_LAB_DIR")
    if not base:
        raiz = os.environ.get("APPDATA") or os.path.expanduser("~")
        base = os.path.join(raiz, "CrosshairLab")
    os.makedirs(base, exist_ok=True)
    return base


def _ruta():
    return os.path.join(_carpeta(), "license.json")


def _machine_id():
    crudo = "%s-%s" % (uuid.getnode(), platform.node())
    return hashlib.sha256(crudo.encode()).hexdigest()[:32]


def _firma(clave, machine, ts):
    msg = ("%s|%s|%s" % (clave, machine, int(ts))).encode()
    return hmac.new(_SECRETO.encode(), msg, hashlib.sha256).hexdigest()


def _guardar(clave, ts=None):
    ts = int(ts or time.time())
    datos = {
        "clave": clave,
        "machine": _machine_id(),
        "verificado_en": ts,
        "firma": _firma(clave, _machine_id(), ts),
    }
    with open(_ruta(), "w", encoding="utf-8") as f:
        json.dump(datos, f)


def _cargar():
    """Devuelve el dict guardado solo si la firma y el equipo coinciden."""
    try:
        with open(_ruta(), "r", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("machine") != _machine_id():
            return None
        esperada = _firma(d["clave"], d["machine"], d["verificado_en"])
        if not hmac.compare_digest(esperada, d.get("firma", "")):
            return None
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ---------- consulta a Gumroad ----------
def _consultar(clave, incrementar):
    """Llama a Gumroad. Devuelve el JSON. Lanza ConnectionError si no hay red."""
    cuerpo = urllib.parse.urlencode({
        "product_id": GUMROAD_PRODUCT_ID,
        "license_key": clave,
        "increment_uses_count": "true" if incrementar else "false",
    }).encode()
    req = urllib.request.Request(VERIFY_URL, data=cuerpo, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:  # clave inexistente: Gumroad responde JSON con el mensaje
            try:
                return json.loads(e.read().decode("utf-8"))
            except ValueError:
                return {"success": False, "message": "Clave no valida."}
        raise ConnectionError("Gumroad respondio %s" % e.code)
    except (urllib.error.URLError, OSError, ValueError):
        raise ConnectionError("Sin conexion")


def _compra_valida(data):
    """True si la clave existe y la compra no fue reembolsada ni disputada."""
    if not data.get("success"):
        return False
    p = data.get("purchase") or {}
    if p.get("refunded") or p.get("chargebacked"):
        return False
    if p.get("disputed") and not p.get("dispute_won"):
        return False
    return True


# ---------- API publica ----------
def activar(clave):
    """Activa Pro en este equipo. Devuelve (ok, mensaje)."""
    clave = (clave or "").strip()
    if not clave:
        return False, "Escribe tu clave."
    if GUMROAD_PRODUCT_ID.startswith("PEGA_AQUI"):
        return False, "Falta configurar GUMROAD_PRODUCT_ID en licencia.py."

    guardada = _cargar()
    ya_activa_aqui = bool(guardada and guardada["clave"] == clave)

    try:
        data = _consultar(clave, incrementar=False)
        if not _compra_valida(data):
            msg = data.get("message") or "Clave no valida o compra reembolsada."
            return False, msg
        if not ya_activa_aqui:
            if int(data.get("uses", 0)) >= MAX_ACTIVACIONES:
                return False, "Esta clave ya se uso en %d equipos." % MAX_ACTIVACIONES
            data = _consultar(clave, incrementar=True)
            if not _compra_valida(data):
                return False, data.get("message") or "Clave no valida."
    except ConnectionError:
        return False, "No hay conexion a internet. Reintenta para activar."

    _guardar(clave)
    _cache["pro"] = True
    return True, "Pro activado. Gracias por tu compra."


def desactivar():
    """Quita la licencia de este equipo."""
    try:
        os.remove(_ruta())
    except OSError:
        pass
    _cache["pro"] = False


def es_pro(forzar=False):
    """True si este equipo tiene una licencia Pro vigente."""
    if PRO_PARA_TODOS:
        return True
    if _cache["pro"] is not None and not forzar:
        return _cache["pro"]

    d = _cargar()
    if not d:
        _cache["pro"] = False
        return False

    edad_dias = (time.time() - d["verificado_en"]) / 86400.0

    if edad_dias >= REVALIDAR_CADA_DIAS:
        try:
            data = _consultar(d["clave"], incrementar=False)
            if _compra_valida(data):
                _guardar(d["clave"])           # renueva la fecha de verificacion
            else:
                desactivar()                    # reembolsada o revocada
                return False
        except ConnectionError:
            if edad_dias >= DIAS_SIN_INTERNET:  # demasiado tiempo sin comprobar
                _cache["pro"] = False
                return False

    _cache["pro"] = True
    return True


def puede_usar(funcion):
    """Las funciones gratis siempre True; las Pro solo con licencia."""
    if funcion not in FUNCIONES_PRO:
        return True
    return es_pro()


def puede_guardar_perfil(perfiles_actuales):
    """El plan gratis permite MAX_PERFILES_FREE perfiles; Pro, ilimitados."""
    return es_pro() or perfiles_actuales < MAX_PERFILES_FREE
