"""Corre cuadernos del proyecto sin abrir VS Code y guarda lo que muestran en la carpeta logs.
Uso:  .venv\\Scripts\\python.exe correr.py 07_prediccion_jornada.ipynb 08_seguimiento.ipynb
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

def correr(nombre, log):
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
    ruta = os.path.join(LOGS, f'{datetime.now():%Y-%m-%d_%H%M}.txt')
    ok = True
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
    print(f'Registro de esta corrida: {ruta}')
    sys.exit(0 if ok else 1)
