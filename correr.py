"""Corre cuadernos del proyecto sin abrir VS Code y guarda lo que muestran en la carpeta logs.
Uso:  .venv\\Scripts\\python.exe correr.py 07_prediccion_jornada.ipynb 08_seguimiento.ipynb

Solo corre una ejecución a la vez (candado logs/.corriendo.lock): si una tarea programada arranca
mientras otra sigue trabajando, la segunda se salta sin tocar nada. Las descargas reintentan solas
cuando la página responde con error temporal (ver red.py).
"""
import sys, os, json, io, traceback, contextlib
from datetime import datetime
import matplotlib
matplotlib.use('Agg')
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40); pd.set_option('display.max_rows', 300)

PROY = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROY)
LOGS = os.path.join(PROY, 'logs'); os.makedirs(LOGS, exist_ok=True)
CANDADO = os.path.join(LOGS, '.corriendo.lock')
VENCE_HORAS = 3          # un candado más viejo que esto es de una corrida que murió (apagón, cierre)
OCUPADO = 3              # código de salida cuando ya hay otra corrida


def _proceso_vivo(pid):
    try:
        import psutil
    except ImportError:
        return None      # no se puede saber: se decide solo por la edad del candado
    return psutil.pid_exists(pid)


def tomar_candado(ruta=CANDADO, ahora=None):
    """True si se tomó el candado; False si otra corrida sigue activa."""
    ahora = ahora or datetime.now()
    if os.path.exists(ruta):
        try:
            info = json.load(open(ruta, encoding='utf-8'))
            edad = (ahora - datetime.fromisoformat(info['inicio'])).total_seconds() / 3600
            vivo = _proceso_vivo(int(info['pid']))
        except Exception:
            edad, vivo = VENCE_HORAS + 1, False          # candado ilegible: se trata como vencido
        if edad < VENCE_HORAS and vivo is not False:
            return False
        os.remove(ruta)
    try:
        fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)   # atómico: solo uno lo crea
    except FileExistsError:
        return False
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump({'pid': os.getpid(), 'inicio': ahora.isoformat(timespec='seconds'), 'args': sys.argv[1:]}, f)
    return True


def soltar_candado(ruta=CANDADO):
    try:
        if json.load(open(ruta, encoding='utf-8')).get('pid') == os.getpid():
            os.remove(ruta)
    except (OSError, ValueError):
        pass


def correr(nombre, log):
    import red
    red.activar_reintentos()
    nb = json.load(open(os.path.join(PROY, nombre), encoding='utf-8'))
    ns = {'__name__': '__main__', 'display': lambda x, *a, **k: print(x)}
    for i, c in enumerate(nb['cells']):
        if c['cell_type'] != 'code': continue
        src = ''.join(c['source']) if isinstance(c['source'], list) else c['source']
        src = '\n'.join(l for l in src.splitlines() if not l.strip().startswith(('%', '!')))
        print(f'\n----- {nombre} | celda {i} -----', file=log, flush=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            exec(src, ns)
        log.write(buf.getvalue()); log.flush()

if __name__ == '__main__':
    cuadernos = sys.argv[1:] or ['07_prediccion_jornada.ipynb', '08_seguimiento.ipynb']
    if not tomar_candado():
        print(f'Otra corrida sigue en curso ({CANDADO}); esta se salta.')
        sys.exit(OCUPADO)
    ruta = os.path.join(LOGS, f'{datetime.now():%Y-%m-%d_%H%M}.txt')
    ok = True
    try:
        with open(ruta, 'w', encoding='utf-8') as log:
            for nb in cuadernos:
                print(f'Corriendo {nb}...')
                try:
                    correr(nb, log)
                    print(f'  listo')
                except SystemExit as e:
                    ok = False
                    print(f'  se detuvo: {e}'); log.write(f'\nSE DETUVO: {e}\n')
                except Exception:
                    ok = False; err = traceback.format_exc()
                    print(f'  ERROR (detalle en {ruta})'); log.write('\nERROR:\n' + err)
    finally:
        soltar_candado()
    print(f'Registro de esta corrida: {ruta}')
    sys.exit(0 if ok else 1)
