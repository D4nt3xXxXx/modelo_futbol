"""Reintentos ante errores de conexión (documento maestro, Bloque 6).

``activar_reintentos()`` hace que TODA conexión con ``requests`` (``requests.get``, ``requests.Session``,
y por lo tanto las descargas de ESPN, Football-Data, API-Football y The Odds API) reintente sola
cuando falla la conexión, se corta la lectura o el servidor responde 429/500/502/503/504:
3 reintentos con espera creciente (1.5, 3 y 6 s; respeta ``Retry-After``). Así una página caída
retrasa cada descarga unos 10 s, no minutos.

``correr.py`` la activa antes de correr cualquier cuaderno. Desde Jupyter basta con:
    import red; red.activar_reintentos()

``leer_csv(url)`` descarga un CSV con esos reintentos (``pandas.read_csv(url)`` usa urllib y no los tendría).
"""
import io

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

REINTENTOS = 3
FACTOR = 1.5
ESTADOS = (429, 500, 502, 503, 504)
_ACTIVO = {'hecho': False}


def politica(reintentos=REINTENTOS, factor=FACTOR):
    return Retry(total=reintentos, connect=reintentos, read=reintentos, status=reintentos, backoff_factor=factor,
                 status_forcelist=ESTADOS, allowed_methods=frozenset({'GET', 'HEAD'}), respect_retry_after_header=True,
                 raise_on_status=False)


def activar_reintentos(reintentos=REINTENTOS, factor=FACTOR):
    """Todo HTTPAdapter creado desde ahora (sesiones nuevas y requests.get) usa la política de reintentos.

    Si el código ya pasa su propio ``max_retries``, se respeta."""
    if _ACTIVO['hecho']:
        return
    original = HTTPAdapter.__init__

    def __init__(self, *args, **kwargs):
        if not args and kwargs.get('max_retries', 0) in (0, None):
            kwargs['max_retries'] = politica(reintentos, factor)
        original(self, *args, **kwargs)

    HTTPAdapter.__init__ = __init__
    _ACTIVO['hecho'] = True


def leer_csv(url, timeout=(15, 60), **kwargs):
    """pandas.read_csv de una URL, pero con los reintentos de requests."""
    import pandas as pd
    activar_reintentos()
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return pd.read_csv(io.BytesIO(r.content), **kwargs)
