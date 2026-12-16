"""Punto de entrada único para las tareas programadas (documento maestro, sección 14).

    python automatizacion.py prediccion    # cada 3 horas: actualiza datos y predice (07)
    python automatizacion.py seguimiento   # 23:00: predice y cruza con resultados (07 y 08)
    python automatizacion.py cierre        # 23:40: auditoría de integridad y respaldo diario
    python automatizacion.py reentrenar    # lunes 03:30: reentrena, compara y aprueba o rechaza (08 y 07)
    python automatizacion.py --estado      # últimas ejecuciones

Cada ejecución queda en logs/automatizacion.csv (inicio, tarea, estado, duración, detalle), que la
interfaz y la auditoría pueden leer. Si otra ejecución sigue activa, la nueva se salta (estado
"saltada") en lugar de pisarla.
"""
import csv
import os
import subprocess
import sys
import time
from datetime import datetime

PROY = os.path.dirname(os.path.abspath(__file__))
REGISTRO = os.path.join(PROY, 'logs', 'automatizacion.csv')
CAMPOS = ['inicio', 'tarea', 'estado', 'segundos', 'detalle']
PY = sys.executable

TAREAS = {
    'prediccion':  {'cuadernos': ['07_prediccion_jornada.ipynb']},
    'seguimiento': {'cuadernos': ['07_prediccion_jornada.ipynb', '08_seguimiento.ipynb']},
    'reentrenar':  {'cuadernos': ['08_seguimiento.ipynb', '07_prediccion_jornada.ipynb'], 'env': {'MODELO_REENTRENAR': '1'}},
    'cierre':      {'scripts': [['auditoria_integridad.py'], ['respaldo.py']]},
}


def anotar(fila, ruta=None):
    ruta = ruta or REGISTRO
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    nuevo = not os.path.exists(ruta)
    with open(ruta, 'a', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if nuevo:
            w.writeheader()
        w.writerow(fila)


def _correr(cmd, env=None):
    entorno = {**os.environ, **(env or {}), 'PYTHONIOENCODING': 'utf-8'}
    p = subprocess.run(cmd, cwd=PROY, env=entorno, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(p.stdout, end='')
    if p.stderr.strip():
        print(p.stderr, end='', file=sys.stderr)
    ultima = next((l.strip() for l in reversed(p.stdout.splitlines()) if l.strip()), '')
    return p.returncode, ultima


def ejecutar(nombre):
    t = TAREAS[nombre]
    inicio, t0 = datetime.now(), time.time()
    codigos, detalles = [], []
    if 'cuadernos' in t:
        c, d = _correr([PY, 'correr.py', *t['cuadernos']], t.get('env'))
        codigos.append(c); detalles.append(d)
    for script in t.get('scripts', []):
        c, d = _correr([PY, *script])      # la auditoría no impide el respaldo, ni al revés
        codigos.append(c); detalles.append(d)
    if any(c not in (0, 3) for c in codigos):
        estado = 'error'
    elif all(c == 3 for c in codigos):
        estado = 'saltada'
    else:
        estado = 'ok'
    anotar({'inicio': inicio.strftime('%Y-%m-%d %H:%M:%S'), 'tarea': nombre, 'estado': estado,
            'segundos': round(time.time() - t0), 'detalle': ' | '.join(d for d in detalles if d)[:300]})
    return 0 if estado in ('ok', 'saltada') else 1


def estado(n=15):
    if not os.path.exists(REGISTRO):
        print('Todavía no hay ejecuciones automáticas registradas.'); return
    filas = list(csv.DictReader(open(REGISTRO, encoding='utf-8')))[-n:]
    for f in filas:
        print(f"{f['inicio']}  {f['tarea']:<12} {f['estado']:<8} {f['segundos']:>5}s  {f['detalle'][:90]}")


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in (*TAREAS, '--estado'):
        print(__doc__); sys.exit(2)
    if sys.argv[1] == '--estado':
        estado(); sys.exit(0)
    sys.exit(ejecutar(sys.argv[1]))
