"""Configuración compartida: lee SUPABASE_URL y SUPABASE_KEY del archivo .env."""

import os

CARPETA = os.path.dirname(os.path.abspath(__file__))


def cargar_env(ruta=os.path.join(CARPETA, ".env")):
    """Lee un archivo .env sencillo (CLAVE=valor) y lo pasa a os.environ."""
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip().strip('"'))


cargar_env()

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise SystemExit("Falta SUPABASE_URL o SUPABASE_KEY. Copia env.ejemplo como .env (en la consola: copy env.ejemplo .env).")

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": "Bearer " + SUPABASE_KEY,
    "Content-Type": "application/json",
}
