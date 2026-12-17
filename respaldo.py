"""Respaldo diario de datos, predicciones y modelos (documento maestro, Bloque 6 y sección 14).

Crea respaldos/respaldo_AAAA-MM-DD_HHMM.zip con:
    datos/        (csv y csv.gz: Football-Data, ESPN, variables, backtest)
    predicciones/ (historial, registro de apuestas, métricas, seguimiento)
    modelos/      (modelo activo y su validación)
    modelos_versiones/registro.csv
y comprueba que el zip se pueda leer completo. Conserva los últimos 14 respaldos diarios y uno por
semana de las 8 semanas anteriores. No guarda la caché cruda de ESPN (datos/espn_raw), que se
vuelve a descargar.

Uso:
    python respaldo.py                       # crea un respaldo
    python respaldo.py --listar
    python respaldo.py --restaurar respaldo_2026-12-16_2340.zip
Restaurar primero respalda el estado actual (antes_de_restaurar_*.zip, no se rota), y luego reemplaza solo los archivos que trae el respaldo.
"""
import argparse
import os
import zipfile
from datetime import datetime

CARPETAS = ('datos', 'predicciones', 'modelos')
EXTRAS = ('modelos_versiones/registro.csv',)
EXCLUIR = ('datos/espn_raw', 'datos/referencias_prueba')
DIARIOS, SEMANALES = 14, 8


def _archivos(proy):
    for carpeta in CARPETAS:
        base = os.path.join(proy, carpeta)
        for raiz, dirs, files in os.walk(base):
            rel_raiz = os.path.relpath(raiz, proy).replace(os.sep, '/')
            if any(rel_raiz == e or rel_raiz.startswith(e + '/') for e in EXCLUIR):
                dirs[:] = []
                continue
            for f in files:
                if f.startswith(('.', '~$')) or '.tmp' in f:
                    continue
                yield os.path.join(raiz, f), f'{rel_raiz}/{f}'
    for e in EXTRAS:
        if os.path.exists(os.path.join(proy, e)):
            yield os.path.join(proy, e), e


def crear(proy, destino=None, ahora=None, prefijo='respaldo_'):
    """Crea y verifica un respaldo. Devuelve (ruta, cantidad de archivos, MB)."""
    destino = destino or os.path.join(proy, 'respaldos')
    os.makedirs(destino, exist_ok=True)
    ahora = ahora or datetime.now()
    ruta = os.path.join(destino, f'{prefijo}{ahora:%Y-%m-%d_%H%M}.zip')
    n_ = 2
    while os.path.exists(ruta):                       # nunca pisa un respaldo existente
        ruta = os.path.join(destino, f'{prefijo}{ahora:%Y-%m-%d_%H%M}_{n_}.zip'); n_ += 1
    tmp = ruta + '.parcial'
    n = 0
    with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for origen, nombre in _archivos(proy):
            # los .gz ya vienen comprimidos: se guardan tal cual (más rápido)
            z.write(origen, nombre, compress_type=zipfile.ZIP_STORED if origen.endswith('.gz') else zipfile.ZIP_DEFLATED)
            n += 1
    with zipfile.ZipFile(tmp) as z:
        malo = z.testzip()
        if malo:
            raise RuntimeError(f'El respaldo quedó dañado en {malo}')
    os.replace(tmp, ruta)
    return ruta, n, os.path.getsize(ruta) / 1e6


def listar(proy, destino=None):
    destino = destino or os.path.join(proy, 'respaldos')
    if not os.path.isdir(destino):
        return []
    return sorted(f for f in os.listdir(destino) if f.startswith('respaldo_') and f.endswith('.zip'))


def _fecha(nombre):
    return datetime.strptime(nombre[len('respaldo_'):len('respaldo_') + 15], '%Y-%m-%d_%H%M')


def rotar(proy, destino=None, diarios=DIARIOS, semanales=SEMANALES):
    """Conserva el último respaldo de cada uno de los ``diarios`` días más recientes y uno por semana
    (el último de la semana) de las ``semanales`` semanas anteriores. Devuelve los borrados."""
    destino = destino or os.path.join(proy, 'respaldos')
    todos = sorted(listar(proy, destino), key=_fecha, reverse=True)
    por_dia = {}
    for f in todos:                                   # el más reciente de cada día
        por_dia.setdefault(_fecha(f).date(), f)
    dias = sorted(por_dia, reverse=True)
    conservar = {por_dia[d] for d in dias[:diarios]}
    por_semana = {}
    for d in dias[diarios:]:                          # el más reciente de cada semana anterior
        por_semana.setdefault(d.isocalendar()[:2], por_dia[d])
    conservar |= {por_semana[s_] for s_ in sorted(por_semana, reverse=True)[:semanales]}
    borrados = [f for f in todos if f not in conservar]
    for f in borrados:
        os.remove(os.path.join(destino, f))
    return borrados


def restaurar(proy, nombre, destino=None):
    """Vuelve al estado de un respaldo. Antes respalda el estado actual."""
    destino = destino or os.path.join(proy, 'respaldos')
    ruta = os.path.join(destino, nombre)
    if not os.path.exists(ruta):
        raise FileNotFoundError(f'No existe {nombre}. Disponibles: {", ".join(listar(proy, destino)) or "ninguno"}')
    crear(proy, destino, datetime.now(), prefijo='antes_de_restaurar_')
    with zipfile.ZipFile(ruta) as z:
        for info in z.infolist():
            final = os.path.normpath(os.path.join(proy, info.filename))
            if not final.startswith(os.path.normpath(proy) + os.sep):
                raise RuntimeError(f'Ruta inválida en el respaldo: {info.filename}')
            os.makedirs(os.path.dirname(final), exist_ok=True)
            tmp = final + '.restaurando'
            with z.open(info) as src, open(tmp, 'wb') as dst:
                dst.write(src.read())
            os.replace(tmp, final)
    return len(z.infolist())


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Respaldos del modelo de fútbol')
    ap.add_argument('--proyecto', default=os.environ.get('MODELO_PROY', os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument('--listar', action='store_true')
    ap.add_argument('--restaurar', metavar='ARCHIVO')
    a = ap.parse_args()
    if a.listar:
        print('\n'.join(listar(a.proyecto)) or 'No hay respaldos.')
    elif a.restaurar:
        print(f'Restaurados {restaurar(a.proyecto, a.restaurar)} archivos desde {a.restaurar}')
    else:
        ruta, n, mb = crear(a.proyecto)
        borrados = rotar(a.proyecto)
        print(f'Respaldo: {ruta} ({n} archivos, {mb:.1f} MB, verificado)' + (f' · borrados {len(borrados)} antiguos' if borrados else ''))
