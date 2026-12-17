"""Actualización del código desde GitHub sin tocar los datos (documento maestro, Bloque 7).

El repositorio también guarda una copia de datos, modelos y predicciones, pero en cada computador esos
archivos cambian solos (tareas automáticas). Por eso la actualización trae SOLO el código: nunca
reemplaza nada de las carpetas protegidas (datos, predicciones, modelos, respaldos, logs...).

Cómo funciona:
1. Mantiene una copia del repositorio en ``.actualizaciones/repo`` (no toca la carpeta del proyecto).
2. Compara los archivos de código de la rama ``main`` con los del proyecto.
3. Antes de cambiar algo guarda los archivos actuales en ``respaldos/codigo_*.zip`` (para revertir).
4. Escribe los archivos nuevos. Nunca borra archivos: si en GitHub se eliminó uno, solo lo informa.
5. Anota la versión instalada en ``version_instalada.json``.

Si un archivo de código se cambió a mano en este computador (distinto de la versión instalada antes),
se marca como "cambio local": se guarda en el respaldo y se informa antes de reemplazarlo.
"""
import hashlib
import json
import os
import subprocess
import zipfile
from datetime import datetime

REPO_URL = 'https://github.com/D4nt3xXxXx/modelo_futbol.git'
RAMA = 'main'
ESPEJO = os.path.join('.actualizaciones', 'repo')
ESTADO = 'version_instalada.json'
PROTEGIDOS = ('datos/', 'predicciones/', 'modelos/', 'modelos_versiones/', 'modelos_candidato/', 'respaldos/', 'logs/',
              '.venv/', '.actualizaciones/', 'research_local/', 'laboratorio_resultados/', '.git/')
PROTEGIDOS_ARCHIVOS = (ESTADO, '.env')


def protegido(ruta):
    r = ruta.replace('\\', '/')
    return r.startswith(PROTEGIDOS) or r in PROTEGIDOS_ARCHIVOS


def git(*args, cwd=None, binario=False):
    p = subprocess.run(['git', *args], cwd=cwd, capture_output=True, timeout=600)
    if p.returncode != 0:
        raise RuntimeError(f'git {" ".join(args)}: {p.stderr.decode("utf-8", "replace").strip()}')
    return p.stdout if binario else p.stdout.decode('utf-8', 'replace').strip()


def hay_git():
    try:
        git('--version')
        return True
    except (OSError, RuntimeError):
        return False


def leer_estado(proy):
    try:
        return json.load(open(os.path.join(proy, ESTADO), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def guardar_estado(proy, estado):
    tmp = os.path.join(proy, ESTADO + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(proy, ESTADO))


def preparar_espejo(proy, url=REPO_URL, rama=RAMA):
    """Clona (la primera vez) o trae lo último de GitHub en la copia espejo. Devuelve su carpeta."""
    espejo = os.path.join(proy, ESPEJO)
    if not os.path.isdir(os.path.join(espejo, '.git')):
        os.makedirs(os.path.dirname(espejo), exist_ok=True)
        git('clone', '--no-checkout', '--branch', rama, url, espejo)
    else:
        git('remote', 'set-url', 'origin', url, cwd=espejo)
        git('fetch', '--prune', 'origin', rama, cwd=espejo)
    return espejo


def _blob(espejo, commit, ruta):
    try:
        return git('show', f'{commit}:{ruta}', cwd=espejo, binario=True)
    except RuntimeError:
        return None


def _hash(b):
    return hashlib.sha1(b).hexdigest() if b is not None else None


def planear(proy, espejo, rama=RAMA):
    """Qué cambiaría al actualizar: archivos nuevos, actualizados, con cambio local y eliminados en GitHub."""
    nuevo = git('rev-parse', f'origin/{rama}', cwd=espejo)
    base = leer_estado(proy).get('commit')
    if base:
        try:
            git('cat-file', '-e', f'{base}^{{commit}}', cwd=espejo)
        except RuntimeError:
            base = None                       # versión desconocida (por ejemplo, instalada desde un zip)
    archivos = [f for f in git('ls-tree', '-r', '--name-only', nuevo, cwd=espejo).splitlines() if not protegido(f)]
    plan = {'actual': base, 'nuevo': nuevo, 'nuevos': [], 'actualizados': [], 'cambios_locales': [], 'eliminados_en_github': [],
            'resumen': git('log', '-1', '--format=%h %ad %s', '--date=short', nuevo, cwd=espejo)}
    for f in archivos:
        ruta = os.path.join(proy, f)
        nuevo_b = _blob(espejo, nuevo, f)
        if not os.path.exists(ruta):
            plan['nuevos'].append(f)
            continue
        local = open(ruta, 'rb').read()
        if _hash(local) == _hash(nuevo_b) or local.replace(b'\r\n', b'\n') == (nuevo_b or b'').replace(b'\r\n', b'\n'):
            continue
        if base:
            base_b = _blob(espejo, base, f)
            if base_b is not None and _hash(base_b) != _hash(local) and base_b.replace(b'\r\n', b'\n') != local.replace(b'\r\n', b'\n'):
                plan['cambios_locales'].append(f)
        plan['actualizados'].append(f)
    if base:
        antes = {f for f in git('ls-tree', '-r', '--name-only', base, cwd=espejo).splitlines() if not protegido(f)}
        plan['eliminados_en_github'] = sorted(f for f in antes - set(archivos) if os.path.exists(os.path.join(proy, f)))
    plan['al_dia'] = not plan['nuevos'] and not plan['actualizados']
    return plan


def aplicar(proy, espejo, plan, ahora=None):
    """Guarda respaldo de lo que se reemplaza y escribe la versión nueva. Devuelve la ruta del respaldo."""
    ahora = ahora or datetime.now()
    carpeta = os.path.join(proy, 'respaldos')
    os.makedirs(carpeta, exist_ok=True)
    zip_ruta = os.path.join(carpeta, f'codigo_{ahora:%Y-%m-%d_%H%M%S}_{plan["nuevo"][:7]}.zip')
    manifiesto = {'version_anterior': plan['actual'], 'version_nueva': plan['nuevo'], 'creados': plan['nuevos'],
                  'reemplazados': plan['actualizados'], 'fecha': ahora.isoformat(timespec='seconds'),
                  'estado_anterior': leer_estado(proy)}
    with zipfile.ZipFile(zip_ruta, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in plan['actualizados']:
            z.write(os.path.join(proy, f), f)
        z.writestr('_manifiesto.json', json.dumps(manifiesto, ensure_ascii=False, indent=1))
    for f in plan['nuevos'] + plan['actualizados']:
        destino = os.path.join(proy, f)
        os.makedirs(os.path.dirname(destino) or proy, exist_ok=True)
        tmp = destino + '.actualizando'
        with open(tmp, 'wb') as out:
            out.write(_blob(espejo, plan['nuevo'], f))
        os.replace(tmp, destino)
    guardar_estado(proy, {'commit': plan['nuevo'], 'resumen': plan['resumen'], 'actualizado': ahora.isoformat(timespec='seconds'),
                          'respaldo_codigo': os.path.basename(zip_ruta), 'anterior': plan['actual']})
    return zip_ruta


def respaldos_codigo(proy):
    carpeta = os.path.join(proy, 'respaldos')
    if not os.path.isdir(carpeta):
        return []
    return sorted(f for f in os.listdir(carpeta) if f.startswith('codigo_') and f.endswith('.zip'))


def revertir(proy, nombre=None):
    """Vuelve el código al estado anterior a una actualización (la última si no se indica)."""
    disponibles = respaldos_codigo(proy)
    if not disponibles:
        raise FileNotFoundError('No hay respaldos de código (respaldos/codigo_*.zip).')
    nombre = nombre or disponibles[-1]
    ruta = os.path.join(proy, 'respaldos', nombre)
    with zipfile.ZipFile(ruta) as z:
        man = json.loads(z.read('_manifiesto.json'))
        for info in z.infolist():
            if info.filename == '_manifiesto.json':
                continue
            destino = os.path.normpath(os.path.join(proy, info.filename))
            if not destino.startswith(os.path.normpath(proy) + os.sep) or protegido(info.filename):
                raise RuntimeError(f'Ruta inválida en el respaldo: {info.filename}')
            tmp = destino + '.revirtiendo'
            with open(tmp, 'wb') as out:
                out.write(z.read(info))
            os.replace(tmp, destino)
    # los archivos que trajo la actualización se apartan (no se borran)
    apartados = []
    for f in man['creados']:
        ruta_f = os.path.join(proy, f)
        if os.path.exists(ruta_f) and not protegido(f):
            dest = os.path.join(proy, 'respaldos', 'apartados_al_revertir', f)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.replace(ruta_f, dest)
            apartados.append(f)
    if man.get('estado_anterior'):
        guardar_estado(proy, man['estado_anterior'])
    elif os.path.exists(os.path.join(proy, ESTADO)):
        os.remove(os.path.join(proy, ESTADO))
    return {'respaldo': nombre, 'restaurados': man['reemplazados'], 'apartados': apartados, 'version': man['version_anterior']}


def cambio_requisitos(plan):
    return any(f.startswith('requirements') and f.endswith('.txt') for f in plan['nuevos'] + plan['actualizados'])


def cambio_tareas(plan):
    return any(f in ('instalar_tareas.ps1', 'automatizacion.py') for f in plan['nuevos'] + plan['actualizados'])
