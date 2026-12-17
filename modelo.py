"""Comando único del modelo de fútbol (documento maestro, Bloque 7).

En Windows, con doble clic: iniciar.bat (abre la aplicación; la primera vez instala todo).
Desde una terminal en la carpeta del proyecto:  modelo <comando>   (modelo.bat llama a este archivo)

    abrir                 abre la aplicación en el navegador (si ya está abierta, solo abre la pestaña)
    estado                versión del código y del modelo, últimas ejecuciones y respaldos
    diagnostico           revisa Python, paquetes, carpetas, datos, git y tareas programadas
    predecir              actualiza datos y predice (lo mismo que la tarea de cada 3 horas)
    seguimiento           predice y cruza con resultados
    reentrenar            reentrena; el modelo nuevo solo reemplaza al actual si mejora
    cierre                auditoría de integridad y respaldo
    actualizar [--revisar]   trae el código nuevo de GitHub (rama main) sin tocar datos ni modelos
    revertir codigo [ARCHIVO]   vuelve el código a como estaba antes de la última actualización
    revertir modelo [VERSION]   lista las versiones del modelo o vuelve a la indicada
    revertir datos ARCHIVO      restaura datos, predicciones y modelos desde un respaldo
    respaldos             lista los respaldos de datos y de código
    tareas instalar|quitar   tareas programadas de Windows
    pruebas               corre las pruebas automáticas
    evaluar               compara el motor con alternativas (por liga, LightGBM, CatBoost...) y revisa la calidad de los datos (~15 min)
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

PROY = os.path.dirname(os.path.abspath(__file__))
if PROY not in sys.path:
    sys.path.insert(0, PROY)
PY = sys.executable
PUERTO = 8501


def version_codigo():
    try:
        v = open(os.path.join(PROY, 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        v = 'sin número'
    import actualizador as A
    e = A.leer_estado(PROY)
    return v, e


def _app_abierta(puerto):
    try:
        with urllib.request.urlopen(f'http://localhost:{puerto}/_stcore/health', timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _puerto_libre(puerto):
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1', puerto)) != 0


def _aviso_actualizacion():
    """Revisa en segundo plano si hay código nuevo (solo avisa; no cambia nada)."""
    import actualizador as A
    if not A.hay_git() or not os.path.isdir(os.path.join(PROY, A.ESPEJO, '.git')):
        return
    try:
        espejo = A.preparar_espejo(PROY)
        plan = A.planear(PROY, espejo)
        if not plan['al_dia']:
            print(f"\n>>> Hay una actualización disponible ({plan['resumen']}). Para instalarla: actualizar.bat\n")
    except Exception:
        pass


def abrir():
    try:
        import streamlit  # noqa: F401
    except ImportError:
        print('Falta instalar la aplicación. Corre instalar.bat (doble clic).')
        return 1
    if _app_abierta(PUERTO):
        print(f'La aplicación ya está abierta: http://localhost:{PUERTO}')
        webbrowser.open(f'http://localhost:{PUERTO}')
        return 0
    puerto = PUERTO if _puerto_libre(PUERTO) else next(p for p in range(8502, 8600) if _puerto_libre(p))
    threading.Thread(target=_aviso_actualizacion, daemon=True).start()

    def navegador():
        for _ in range(60):
            if _app_abierta(puerto):
                webbrowser.open(f'http://localhost:{puerto}')
                return
            time.sleep(1)
    threading.Thread(target=navegador, daemon=True).start()
    print(f'Abriendo la aplicación en http://localhost:{puerto}  (deja esta ventana abierta; cerrarla apaga la aplicación)')
    return subprocess.call([PY, '-m', 'streamlit', 'run', 'app.py', '--server.port', str(puerto)])


def estado():
    v, e = version_codigo()
    print(f'Código: versión {v}' + (f" · GitHub {e['resumen']} · actualizado {e.get('actualizado', '')[:16]}" if e else
                                    ' · sin registro de actualización (instalado a mano o desde un zip)'))
    try:
        mv = json.load(open(os.path.join(PROY, 'modelos', 'version.json'), encoding='utf-8'))
        print(f"Modelo activo: {mv.get('version')} · {mv.get('motivo', '')[:120]}")
    except (OSError, ValueError):
        print('Modelo activo: sin registro de versión')
    import automatizacion
    print('\nÚltimas ejecuciones automáticas:')
    automatizacion.estado(8)
    import respaldo
    r = respaldo.listar(PROY)
    print(f"\nRespaldos de datos: {len(r)}" + (f' (último: {r[-1]})' if r else ''))
    return 0


def diagnostico():
    ok = True

    def linea(bien, texto, ayuda=''):
        nonlocal ok
        ok &= bien
        print(('  ✓ ' if bien else '  ✗ ') + texto + ('' if bien or not ayuda else f'\n      → {ayuda}'))
    print('Diagnóstico del modelo de fútbol\n')
    linea(sys.version_info[:2] == (3, 12), f'Python {sys.version.split()[0]}', 'Se recomienda Python 3.12 (corre instalar.bat).')
    p = subprocess.run([PY, '-m', 'pip', 'check'], capture_output=True, text=True)
    linea(p.returncode == 0, 'Paquetes compatibles entre sí (pip check)', p.stdout.strip()[:300])
    faltan = []
    for mod in ('pandas', 'numpy', 'scipy', 'sklearn', 'xgboost', 'requests', 'streamlit', 'altair', 'openpyxl'):
        try:
            __import__(mod)
        except ImportError:
            faltan.append(mod)
    linea(not faltan, 'Paquetes principales instalados', 'Faltan: ' + ', '.join(faltan) + '. Corre instalar.bat.')
    for rel, ayuda in (('datos/partidos_cuotas.csv', 'Restaura un respaldo (modelo revertir datos ARCHIVO) o corre reconstruir_todo.bat.'),
                       ('datos/espn_partidos.csv', 'Corre reconstruir_todo.bat.'),
                       ('modelos/config.json', 'Corre reentrenar_semanal.bat.')):
        linea(os.path.exists(os.path.join(PROY, rel)), f'Existe {rel}', ayuda)
    import actualizador as A
    linea(A.hay_git(), 'Git instalado (necesario para actualizar)', 'Instálalo con: winget install Git.Git')
    if os.name == 'nt':
        out = subprocess.run(['schtasks', '/Query', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
        n = sum('\\ModeloFutbol\\' in l for l in out.splitlines())
        linea(n >= 4, f'Tareas programadas instaladas: {n}', 'Corre instalar_tareas.bat.')
    print('\nAuditoría de integridad:')
    import auditoria_integridad as AI
    inf = AI.Auditoria(PROY).correr()
    AI.imprimir(inf)
    ok &= inf['estado'] != AI.GRAVE
    print('\nTodo en orden.' if ok else '\nHay puntos por revisar (marcados con ✗).')
    return 0 if ok else 1


def verificar_codigo():
    """Después de actualizar: compila todo y corre las pruebas si están instaladas."""
    import py_compile
    for raiz, dirs, files in os.walk(PROY):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('respaldos', 'datos', 'research_local', '__pycache__')]
        for f in files:
            if f.endswith('.py'):
                try:
                    py_compile.compile(os.path.join(raiz, f), doraise=True)
                except py_compile.PyCompileError as e:
                    return False, f'Error de sintaxis: {e.msg}'
    for nb in [f for f in os.listdir(PROY) if f.endswith('.ipynb')]:
        try:
            json.load(open(os.path.join(PROY, nb), encoding='utf-8'))
        except ValueError as e:
            return False, f'Cuaderno dañado {nb}: {e}'
    try:
        import pytest  # noqa: F401
    except ImportError:
        return True, 'sintaxis correcta (pruebas no instaladas: pip install -r requirements-dev.txt)'
    if not os.path.isdir(os.path.join(PROY, 'tests')):
        return True, 'sintaxis correcta'
    p = subprocess.run([PY, '-m', 'pytest', '-q', '-x', 'tests'], capture_output=True, text=True, cwd=PROY)
    ultima = (p.stdout.strip().splitlines() or [''])[-1]
    return p.returncode == 0, f'pruebas: {ultima}'


def actualizar(solo_revisar=False):
    import actualizador as A
    if not A.hay_git():
        print('Para actualizar hace falta Git. Instálalo con:  winget install Git.Git   y vuelve a intentar.')
        return 1
    print('Buscando la última versión en GitHub (rama main)...')
    try:
        espejo = A.preparar_espejo(PROY)
    except RuntimeError as e:
        print(f'No se pudo conectar con GitHub: {e}\nRevisa internet y que tu usuario de GitHub tenga acceso al repositorio.')
        return 1
    plan = A.planear(PROY, espejo)
    print(f"Versión en GitHub: {plan['resumen']}")
    if plan['al_dia']:
        print('El código ya está al día.')
        if not plan['actual']:
            A.guardar_estado(PROY, {'commit': plan['nuevo'], 'resumen': plan['resumen'], 'actualizado': time.strftime('%Y-%m-%dT%H:%M:%S')})
        return 0
    print(f"Cambios: {len(plan['actualizados'])} archivos actualizados, {len(plan['nuevos'])} nuevos.")
    for f in plan['actualizados'] + plan['nuevos']:
        print('   ', f)
    if plan['cambios_locales']:
        print('Archivos cambiados a mano en este computador (se guardan en el respaldo de código antes de reemplazarlos):')
        for f in plan['cambios_locales']:
            print('   !', f)
    if plan['eliminados_en_github']:
        print('Eliminados en GitHub (aquí se conservan, no se borra nada): ' + ', '.join(plan['eliminados_en_github']))
    print('Datos, predicciones, modelos, respaldos y registros NO se tocan.')
    if solo_revisar:
        return 0
    import respaldo
    ruta, n, mb = respaldo.crear(PROY)
    print(f'Respaldo de datos antes de actualizar: {os.path.basename(ruta)} ({mb:.0f} MB)')
    zip_codigo = A.aplicar(PROY, espejo, plan)
    print(f'Código actualizado. Respaldo del código anterior: respaldos/{os.path.basename(zip_codigo)}')
    if A.cambio_requisitos(plan):
        print('Instalando paquetes nuevos...')
        reqs = ['-r', 'requirements.txt'] + (['-r', 'requirements-dev.txt'] if os.path.exists('requirements-dev.txt') else [])
        if subprocess.call([PY, '-m', 'pip', 'install', '-q', *reqs]) != 0:
            print('Falló la instalación de paquetes: se revierte la actualización.')
            A.revertir(PROY)
            return 1
    bien, detalle = verificar_codigo()
    if not bien:
        print(f'La verificación falló ({detalle}). Se revierte la actualización para que todo siga funcionando.')
        r = A.revertir(PROY)
        print(f"Código restaurado desde {r['respaldo']}.")
        return 1
    print(f'Verificación: {detalle}')
    if A.cambio_tareas(plan) and os.name == 'nt' and os.path.exists('instalar_tareas.ps1'):
        print('Cambiaron las tareas automáticas: se reinstalan.')
        subprocess.call(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'instalar_tareas.ps1'])
    print('Listo. Si la aplicación estaba abierta, ciérrala y vuelve a abrirla para ver los cambios.')
    return 0


def revertir(args):
    que = args[0] if args else ''
    if que == 'codigo':
        import actualizador as A
        r = A.revertir(PROY, args[1] if len(args) > 1 else None)
        print(f"Código restaurado desde {r['respaldo']} ({len(r['restaurados'])} archivos)."
              + (f" Archivos apartados en respaldos/apartados_al_revertir: {', '.join(r['apartados'])}" if r['apartados'] else ''))
        return 0
    if que == 'modelo':
        if len(args) < 2:
            subprocess.call([PY, 'versiones_modelo.py', '--listar'])
            print('\nPara volver a una versión: modelo revertir modelo VERSION')
            return 0
        return subprocess.call([PY, 'versiones_modelo.py', '--revertir', args[1]])
    if que == 'datos' and len(args) > 1:
        import respaldo
        origen = args[1]
        if os.path.isabs(origen) or os.path.dirname(origen):
            import shutil
            shutil.copy2(origen, os.path.join(PROY, 'respaldos', os.path.basename(origen)))
            origen = os.path.basename(origen)
        print(f'Restaurados {respaldo.restaurar(PROY, origen)} archivos desde {origen}.')
        return 0
    print('Uso: modelo revertir codigo [ARCHIVO] | modelo revertir modelo [VERSION] | modelo revertir datos ARCHIVO')
    return 2


def respaldos():
    import actualizador as A
    import respaldo
    print('Datos (respaldo_*.zip):'); print('\n'.join('  ' + f for f in respaldo.listar(PROY)) or '  ninguno')
    print('Código (codigo_*.zip, uno por actualización):'); print('\n'.join('  ' + f for f in A.respaldos_codigo(PROY)) or '  ninguno')
    return 0


def tareas(args):
    if os.name != 'nt':
        print('Las tareas programadas son de Windows.'); return 1
    if args[:1] == ['instalar']:
        return subprocess.call(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'instalar_tareas.ps1'])
    if args[:1] == ['quitar']:
        return subprocess.call(['powershell', '-NoProfile', '-Command',
                                "Get-ScheduledTask -TaskPath '\\ModeloFutbol\\' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false"])
    print('Uso: modelo tareas instalar | modelo tareas quitar'); return 2


def main(argv):
    os.chdir(PROY)
    if not argv or argv[0] in ('-h', '--help', 'ayuda'):
        print(__doc__); return 0
    cmd, resto = argv[0], argv[1:]
    if cmd in ('predecir', 'prediccion', 'seguimiento', 'reentrenar', 'cierre'):
        import automatizacion
        return automatizacion.ejecutar('prediccion' if cmd == 'predecir' else cmd)
    acciones = {'abrir': abrir, 'estado': estado, 'diagnostico': diagnostico, 'respaldos': respaldos,
                'actualizar': lambda: actualizar('--revisar' in resto), 'revertir': lambda: revertir(resto),
                'tareas': lambda: tareas(resto),
                'pruebas': lambda: subprocess.call([PY, '-m', 'pytest', '-q', 'tests']),
                'evaluar': lambda: subprocess.call([PY, 'calidad_datos.py']) or subprocess.call([PY, 'evaluacion_motor.py'])}
    if cmd not in acciones:
        print(f'Comando desconocido: {cmd}\n'); print(__doc__); return 2
    return acciones[cmd]()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]) or 0)
