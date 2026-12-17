"""Escritura segura de archivos del proyecto (documento maestro, Bloque 6).

- ``escribir_atomico``: escribe en un archivo temporal y lo cambia de una sola vez por el definitivo.
  Si el proceso se corta (apagón, error), el archivo anterior queda intacto, nunca a medio escribir.
- ``agregar_historial``: agrega predicciones al historial SIN borrar ni cambiar las anteriores.
  Si cambian las columnas (mercados nuevos), guarda primero una copia del historial y verifica que
  el archivo nuevo tenga todas las filas viejas más las nuevas antes de reemplazarlo.
- ``ruta_libre``: un nombre de archivo que no pisa uno existente.
"""
import os
import shutil
from datetime import datetime

import pandas as pd


def escribir_atomico(escribir, ruta):
    """escribir(ruta_temporal) crea el archivo; luego reemplaza ``ruta`` de una sola vez."""
    carpeta = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carpeta, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(ruta))
    tmp = os.path.join(carpeta, f'.{base}.tmp{os.getpid()}{ext}')
    try:
        escribir(tmp)
        os.replace(tmp, ruta)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def csv_atomico(df, ruta, **kwargs):
    escribir_atomico(lambda t: df.to_csv(t, **kwargs), ruta)


def ruta_libre(ruta):
    """Si ``ruta`` ya existe, devuelve ruta_2, ruta_3, ... para no sobrescribir nada."""
    if not os.path.exists(ruta):
        return ruta
    base, ext = os.path.splitext(ruta)
    n = 2
    while os.path.exists(f'{base}_{n}{ext}'):
        n += 1
    return f'{base}_{n}{ext}'


def agregar_historial(nuevo, ruta, indice='event_id', carpeta_respaldo=None):
    """Agrega ``nuevo`` (índice = event_id) al historial de predicciones sin perder filas anteriores."""
    nuevo = nuevo.copy()
    nuevo.index = nuevo.index.astype(str)
    nuevo.index.name = indice
    if not os.path.exists(ruta):
        csv_atomico(nuevo, ruta)
        return len(nuevo)
    cols = list(pd.read_csv(ruta, nrows=0).columns)
    if cols == [indice] + list(nuevo.columns):
        with open(ruta, 'rb') as f:                      # el archivo debe terminar en salto de línea
            f.seek(0, os.SEEK_END)
            if f.tell():
                f.seek(-1, os.SEEK_END)
                falta_salto = f.read(1) not in (b'\n', b'\r')
        with open(ruta, 'a', encoding='utf-8', newline='') as f:
            if f.tell() and falta_salto:
                f.write('\n')
            nuevo.to_csv(f, header=False)
        return len(nuevo)
    # Cambiaron las columnas: se reescribe todo, con copia previa y verificación de filas
    viejo = pd.read_csv(ruta, dtype={indice: str}, low_memory=False).set_index(indice)
    if carpeta_respaldo:
        os.makedirs(carpeta_respaldo, exist_ok=True)
        shutil.copy2(ruta, ruta_libre(os.path.join(carpeta_respaldo,
                                                   f'historial_antes_de_columnas_{datetime.now():%Y-%m-%d_%H%M}.csv')))
    combinado = pd.concat([viejo, nuevo])
    if len(combinado) != len(viejo) + len(nuevo):
        raise RuntimeError('El historial combinado no tiene todas las filas: no se reemplaza')
    combinado.index.name = indice
    csv_atomico(combinado, ruta)
    if len(pd.read_csv(ruta, usecols=[0])) != len(combinado):
        raise RuntimeError('El historial escrito no tiene las filas esperadas')
    return len(nuevo)
