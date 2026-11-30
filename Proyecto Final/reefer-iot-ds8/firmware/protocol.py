# =============================================================================
#  protocol.py - Gramática de comandos remotos (nube -> dispositivo)
# -----------------------------------------------------------------------------
#  Se aceptan DOS formatos en el tópico .../cmd:
#
#   1) Texto plano (ideal para dashboards):     "comp on"   "vent 45"   "ack"
#   2) JSON (lo que envía el gateway):
#        {"id": "c-123", "cmd": "comp", "args": ["on"], "src": "cloud"}
#        {"id": "c-124", "raw": "profile FARMA", "src": "cli"}
#
#  parse() siempre devuelve (id, comando_canonico, lista_args) o lanza ValueError.
#  Módulo puro: también se prueba en la PC (tests/test_protocol.py).
# =============================================================================

try:
    import ujson as json
except ImportError:
    import json

# alias en español/inglés -> nombre canónico
ALIASES = {
    "comp": "comp", "compresor": "comp", "compressor": "comp",
    "vent": "vent", "compuerta": "vent", "damper": "vent",
    "mode": "mode", "modo": "mode",
    "profile": "profile", "perfil": "profile",
    "sp": "sp", "setpoint": "sp",
    "seal": "seal", "sellar": "seal", "sello": "seal",
    "ack": "ack", "reconocer": "ack", "silenciar": "ack",
    "interval": "interval", "intervalo": "interval",
    "status": "status", "estado": "status", "report": "status",
    "msg": "msg", "mensaje": "msg",
    "reboot": "reboot", "reiniciar": "reboot",
    "offline": "offline", "corte": "offline",
}

# comando -> (min_args, max_args, ayuda)
SPEC = {
    "comp":     (1, 1, "comp on|off        -> compresor manual"),
    "vent":     (1, 1, "vent 0..90         -> compuerta manual (grados)"),
    "mode":     (1, 1, "mode auto|manual   -> modo de control"),
    "profile":  (1, 1, "profile BANANO|FARMA|CONGELADO"),
    "sp":       (1, 1, "sp <grados C>      -> setpoint de temperatura"),
    "seal":     (1, 1, "seal on|off        -> sellar/abrir contenedor"),
    "ack":      (0, 0, "ack                -> reconocer alarmas"),
    "interval": (1, 1, "interval <seg>     -> periodo de telemetria (2..60)"),
    "status":   (0, 0, "status             -> publicar estado inmediato"),
    "msg":      (1, 20, "msg <texto>        -> mostrar texto en el LCD"),
    "reboot":   (0, 0, "reboot             -> reiniciar el Pico W"),
    "offline":  (1, 1, "offline <seg>      -> simular corte de red 5..120 s (demo outbox)"),
}

_ON = ("on", "1", "true", "si", "encender", "abrir")
_OFF = ("off", "0", "false", "no", "apagar", "cerrar")


def parse_bool(token):
    t = str(token).strip().lower()
    if t in _ON:
        return True
    if t in _OFF:
        return False
    raise ValueError("se esperaba on/off, llego: " + str(token))


def _tokens(text):
    return [t for t in str(text).strip().split(" ") if t]


def parse(payload):
    """payload: bytes|str. Devuelve (cmd_id, cmd, args)."""
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode()
    payload = payload.strip()
    if not payload:
        raise ValueError("comando vacio")

    cmd_id = None
    if payload[0] == "{":
        try:
            obj = json.loads(payload)
        except Exception:
            raise ValueError("JSON invalido")
        cmd_id = obj.get("id")
        if "raw" in obj:
            toks = _tokens(obj["raw"])
        else:
            toks = [str(obj.get("cmd", ""))]
            args = obj.get("args", [])
            if not isinstance(args, list):
                args = [args]
            toks += [str(a) for a in args]
    else:
        toks = _tokens(payload)

    if not toks or not toks[0]:
        raise ValueError("comando vacio")
    name = ALIASES.get(toks[0].lower())
    if name is None:
        raise ValueError("comando desconocido: " + toks[0])
    args = toks[1:]
    lo, hi, _ = SPEC[name]
    if len(args) < lo or len(args) > hi:
        raise ValueError("uso: " + SPEC[name][2])
    if name == "msg":
        args = [" ".join(args)]
    return cmd_id, name, args


def help_text():
    return [SPEC[k][2] for k in sorted(SPEC)]
