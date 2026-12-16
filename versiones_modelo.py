"""Versiones del modelo de producción: candidato, aprobación, historial y vuelta atrás.

El reentrenamiento ya no reemplaza el modelo activo directamente (documento maestro, sección 14):

1. El cuaderno 06 entrena en ``modelos_candidato/`` (con ``MODELO_SALIDA_MODELOS``).
2. ``decidir()`` compara el backtest del candidato con el del modelo activo, sobre los mismos
   partidos (mismo día, local y visitante) y con log loss de todas las líneas de cada mercado.
3. Si el candidato cumple el criterio, ``promover()`` guarda el activo en ``modelos_versiones/``
   y activa el candidato. Si no, el activo sigue igual.
4. Cada decisión queda en ``modelos_versiones/registro.csv``. ``revertir()`` vuelve a una versión guardada.

Criterio (ver ``CRITERIO``):
- Si cambió el MÉTODO (variables, parámetros, líneas o el código de los cuadernos 05/06), el
  candidato debe MEJORAR el log loss total al menos ``mejora_minima`` y ningún mercado puede
  empeorar más de ``tolerancia_mercado``.
- Si el método es el mismo y solo hay datos nuevos, basta con NO EMPEORAR: el total no puede
  empeorar más de ``tolerancia_total`` ni ningún mercado más de ``tolerancia_mercado``.
  (Un backtest por temporadas casi no cambia con unas semanas de datos nuevos; exigir mejora
  dejaría el modelo congelado y sin aprender de los partidos recientes.)
- AMPLIACIÓN: si cambió el método sin mejorar lo que ya había, pero tampoco lo empeora, y el
  candidato agrega mercados o líneas nuevas, se aprueba si cada línea nueva quedó 'validado' o
  'marginal' en su propio backtest (``config['validacion']``, contra la frecuencia histórica) y al
  menos una quedó 'validado'.
- Siempre se rechaza con menos de ``partidos_minimos`` partidos en común, o si al candidato le
  falta algún mercado o línea que el activo sí tiene.

Una persona puede aprobar a mano un candidato rechazado (por ejemplo, una corrección de fuga de
información que no mejora el log loss pero hace el método más honesto). Queda registrado con su motivo.

Uso desde la terminal:
    python versiones_modelo.py --listar
    python versiones_modelo.py --aprobar-candidato "Corrige fuga de informacion en priors de jugadores"
    python versiones_modelo.py --revertir 2026-12-16_1344
"""
import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

COL_TZ = timezone(timedelta(hours=-5))
CRITERIO = {'mejora_minima': 0.001, 'tolerancia_total': 0.001, 'tolerancia_mercado': 0.005, 'partidos_minimos': 300}
ARCHIVO_BACKTEST = 'backtest_eventos.csv'
ARCHIVO_VERSION = 'version.json'
CUADERNOS_METODO = ('05_variables.ipynb', '06_modelos_eventos.ipynb')


def rutas(proy):
    return {'activo': os.path.join(proy, 'modelos'), 'candidato': os.path.join(proy, 'modelos_candidato'),
            'versiones': os.path.join(proy, 'modelos_versiones'), 'datos': os.path.join(proy, 'datos')}


def _codigo_cuaderno(ruta):
    nb = json.load(open(ruta, encoding='utf-8'))
    partes = []
    for c in nb.get('cells', []):
        if c.get('cell_type') == 'code':
            s = c['source']
            partes.append(''.join(s) if isinstance(s, list) else s)
    return '\n'.join(partes).replace('\r', '')


def huella_metodo(config, proy=None):
    """Identifica el método: variables, parámetros, líneas y código de los cuadernos 05 y 06.

    No incluye la dispersión (alfa), que se estima con los datos."""
    base = {k: config.get(k) for k in ('variables', 'params', 'lineas')}
    h = hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode('utf-8'))
    for nombre in CUADERNOS_METODO:
        ruta = os.path.join(proy, nombre) if proy else None
        if ruta and os.path.exists(ruta):
            h.update(_codigo_cuaderno(ruta).encode('utf-8'))
    return h.hexdigest()[:16]


def _logloss(p, y):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def columnas_lineas(bt):
    """{mercado: {linea: columna}} con las probabilidades finales del backtest."""
    out = {}
    for c in bt.columns:
        if c.startswith('final_p_') and '_mas_' in c:
            mercado, linea = c[len('final_p_'):].split('_mas_')
            out.setdefault(mercado, {})[float(linea)] = c
    return out


def _clave(bt):
    return pd.to_datetime(bt['Date']).dt.strftime('%Y-%m-%d') + '|' + bt['local'].astype(str) + '|' + bt['visita'].astype(str)


def comparar(bt_activo, bt_candidato):
    """Log loss por mercado (promedio de sus líneas) del activo y del candidato en los partidos comunes."""
    a, c = bt_activo.copy(), bt_candidato.copy()
    a['_k'], c['_k'] = _clave(a), _clave(c)
    a, c = a.drop_duplicates('_k').set_index('_k'), c.drop_duplicates('_k').set_index('_k')
    comunes = a.index.intersection(c.index)
    la, lc = columnas_lineas(a), columnas_lineas(c)
    faltantes = [f'{m} {ln}' for m, ls in la.items() for ln in ls if ln not in lc.get(m, {})]
    filas = []
    for mercado, ls in la.items():
        va, vc = [], []
        for ln, col in ls.items():
            if ln not in lc.get(mercado, {}):
                continue
            real = f'real_{mercado}_total'
            d = pd.DataFrame({'pa': a.loc[comunes, col], 'pc': c.loc[comunes, lc[mercado][ln]],
                              'r': a.loc[comunes, real]}).dropna()
            if d.empty:
                continue
            y = (d['r'] > ln).astype(int)
            va.append(_logloss(d['pa'], y)); vc.append(_logloss(d['pc'], y))
        if va:
            filas.append({'mercado': mercado, 'activo': float(np.mean(va)), 'candidato': float(np.mean(vc))})
    t = pd.DataFrame(filas, columns=['mercado', 'activo', 'candidato'])
    if len(t):
        t['cambio_relativo'] = (t['candidato'] - t['activo']) / t['activo']   # negativo = mejora
    return t, len(comunes), faltantes


ESTADOS_ACEPTABLES = ('validado', 'marginal')


def lineas_nuevas(bt_activo, bt_candidato):
    """Líneas (mercado, línea) que trae el candidato y el activo no tiene."""
    la, lc = columnas_lineas(bt_activo), columnas_lineas(bt_candidato)
    return [(m, ln) for m, ls in lc.items() for ln in ls if ln not in la.get(m, {})]


def revisar_ampliacion(nuevas, validacion):
    """¿Las líneas nuevas están respaldadas por su propio backtest?

    Devuelve (ok, detalle). Cada línea nueva debe traer su estado en config['validacion'] y ser
    'validado' o 'marginal' (la marginal se muestra con advertencia); al menos una debe ser 'validado'.
    Sin información de validación no se aprueba nada automáticamente."""
    if not nuevas:
        return False, 'no agrega líneas nuevas'
    if not validacion:
        return False, 'las líneas nuevas no traen validación en config.json'
    estados = {(m, ln): (validacion.get(m) or {}).get(str(ln), {}).get('estado') for m, ln in nuevas}
    malas = [f'{m} {ln} ({e or "sin validación"})' for (m, ln), e in estados.items() if e not in ESTADOS_ACEPTABLES]
    if malas:
        return False, 'líneas nuevas sin respaldo: ' + ', '.join(malas)
    n_val = sum(e == 'validado' for e in estados.values())
    if n_val == 0:
        return False, 'ninguna línea nueva queda validada'
    n_marg = len(estados) - n_val
    marg = f', {n_marg} marginal' + ('es' if n_marg > 1 else '') if n_marg else ''
    return True, f'{len(estados)} líneas nuevas ({n_val} validadas{marg})'


def decidir(bt_activo, bt_candidato, mismo_metodo, criterio=None, validacion_candidato=None):
    """Devuelve (aprobado, motivo, tabla).

    validacion_candidato: config['validacion'] del candidato, con el estado de cada línea en su backtest.
    Se usa para aprobar una AMPLIACIÓN: método nuevo que no empeora lo que ya había y agrega mercados
    o líneas validadas contra la frecuencia histórica."""
    cr = {**CRITERIO, **(criterio or {})}
    t, n, faltantes = comparar(bt_activo, bt_candidato)
    if faltantes:
        return False, f'Al candidato le faltan líneas que el activo tiene: {", ".join(faltantes)}', t
    if n < cr['partidos_minimos'] or t.empty:
        return False, f'Muestra insuficiente: {n} partidos en común (mínimo {cr["partidos_minimos"]})', t
    total = (t['candidato'].mean() - t['activo'].mean()) / t['activo'].mean()
    peor = t.loc[t['cambio_relativo'].idxmax()]
    if peor['cambio_relativo'] > cr['tolerancia_mercado']:
        return False, (f'{peor["mercado"]} empeora {peor["cambio_relativo"]:+.2%} '
                       f'(máximo permitido {cr["tolerancia_mercado"]:+.2%})'), t
    if mismo_metodo:
        if total > cr['tolerancia_total']:
            return False, f'Mismo método con datos nuevos, pero el total empeora {total:+.2%}', t
        return True, f'Mismo método con datos nuevos; no empeora (total {total:+.2%}, {n} partidos)', t
    if total <= -cr['mejora_minima']:
        return True, f'Cambió el método y mejora: total {total:+.2%} en {n} partidos', t
    # Ampliación de mercados: lo que ya existía no empeora y lo nuevo está validado en su backtest
    if total <= cr['tolerancia_total']:
        ok, detalle = revisar_ampliacion(lineas_nuevas(bt_activo, bt_candidato), validacion_candidato)
        if ok:
            return True, (f'Ampliación de mercados: las líneas existentes no empeoran (total {total:+.2%}, '
                          f'{n} partidos) y agrega {detalle}'), t
        sin_mejora = f'Cambió el método y no hay mejora verificable: total {total:+.2%} (se exige {-cr["mejora_minima"]:+.2%} o mejor)'
        return False, sin_mejora + ('' if detalle == 'no agrega líneas nuevas' else f'; ampliación rechazada: {detalle}'), t
    return False, f'Cambió el método y el total empeora {total:+.2%}', t


def _ahora():
    return datetime.now(COL_TZ).strftime('%Y-%m-%d_%H%M')


def leer_version(carpeta):
    ruta = os.path.join(carpeta, ARCHIVO_VERSION)
    return json.load(open(ruta, encoding='utf-8')) if os.path.exists(ruta) else {}


def _copiar_carpeta(origen, destino):
    os.makedirs(destino, exist_ok=True)
    for f in os.listdir(origen):
        if os.path.isfile(os.path.join(origen, f)):
            shutil.copy2(os.path.join(origen, f), os.path.join(destino, f))


def _registrar(r, fila):
    os.makedirs(r['versiones'], exist_ok=True)
    ruta = os.path.join(r['versiones'], 'registro.csv')
    df = pd.DataFrame([fila])
    if os.path.exists(ruta):
        df = pd.concat([pd.read_csv(ruta), df], ignore_index=True)
    df.to_csv(ruta, index=False)


def guardar_activo(proy, etiqueta=None):
    """Copia el modelo activo (con su backtest) a modelos_versiones/<etiqueta>/ y devuelve la ruta."""
    r = rutas(proy)
    etiqueta = etiqueta or leer_version(r['activo']).get('version') or f'previo_{_ahora()}'
    destino = os.path.join(r['versiones'], etiqueta)
    if os.path.exists(destino):
        destino = f'{destino}_{_ahora()}'
    _copiar_carpeta(r['activo'], destino)
    bt_datos = os.path.join(r['datos'], ARCHIVO_BACKTEST)
    if not os.path.exists(os.path.join(destino, ARCHIVO_BACKTEST)) and os.path.exists(bt_datos):
        shutil.copy2(bt_datos, os.path.join(destino, ARCHIVO_BACKTEST))
    return destino


def _backtest_activo(r):
    for ruta in (os.path.join(r['activo'], ARCHIVO_BACKTEST), os.path.join(r['datos'], ARCHIVO_BACKTEST)):
        if os.path.exists(ruta):
            return pd.read_csv(ruta)
    return None


def evaluar_candidato(proy, criterio=None, promover_si_aprueba=True):
    """Compara el candidato con el activo, decide, registra y (si aprueba) lo activa."""
    r = rutas(proy)
    cfg_c = json.load(open(os.path.join(r['candidato'], 'config.json'), encoding='utf-8'))
    cfg_a_ruta = os.path.join(r['activo'], 'config.json')
    cfg_a = json.load(open(cfg_a_ruta, encoding='utf-8')) if os.path.exists(cfg_a_ruta) else {}
    huella_c = huella_metodo(cfg_c, proy)
    huella_a = leer_version(r['activo']).get('metodo')
    if huella_a:
        mismo = huella_a == huella_c
    else:
        # Activo anterior a este sistema (sin version.json): no se sabe con qué código se entrenó,
        # así que solo se compara la configuración (variables, parámetros y líneas).
        mismo = bool(cfg_a) and huella_metodo(cfg_a, None) == huella_metodo(cfg_c, None)
    bt_a = _backtest_activo(r)
    bt_c = pd.read_csv(os.path.join(r['candidato'], ARCHIVO_BACKTEST))
    version = _ahora()
    if bt_a is None:
        aprobado, motivo, tabla = True, 'No había modelo activo con backtest: se activa el primero', pd.DataFrame()
    else:
        aprobado, motivo, tabla = decidir(bt_a, bt_c, bool(mismo), criterio, cfg_c.get('validacion'))
    resumen = {'version': version, 'metodo': huella_c, 'mismo_metodo': bool(mismo), 'motivo': motivo,
               'metricas': tabla.round(5).to_dict('records') if len(tabla) else []}
    if aprobado and promover_si_aprueba:
        promover(proy, resumen)
    _registrar(r, {'fecha': version, 'decision': 'aprobado' if aprobado else 'rechazado', 'motivo': motivo,
                   'mismo_metodo': bool(mismo), 'metodo': huella_c,
                   'logloss_activo': round(float(tabla['activo'].mean()), 5) if len(tabla) else np.nan,
                   'logloss_candidato': round(float(tabla['candidato'].mean()), 5) if len(tabla) else np.nan,
                   'version_activa': leer_version(r['activo']).get('version', '')})
    return aprobado, motivo, tabla


def promover(proy, resumen):
    """Guarda el activo en el historial y copia el candidato a modelos/ (con su backtest)."""
    r = rutas(proy)
    if os.path.isdir(r['activo']) and os.listdir(r['activo']):
        guardar_activo(proy)
    os.makedirs(r['activo'], exist_ok=True)
    for f in os.listdir(r['activo']):
        p = os.path.join(r['activo'], f)
        if os.path.isfile(p):
            os.remove(p)
    _copiar_carpeta(r['candidato'], r['activo'])
    json.dump({**resumen, 'activado': _ahora()}, open(os.path.join(r['activo'], ARCHIVO_VERSION), 'w', encoding='utf-8'),
              indent=1, ensure_ascii=False)
    shutil.copy2(os.path.join(r['candidato'], ARCHIVO_BACKTEST), os.path.join(r['datos'], ARCHIVO_BACKTEST))


def aprobar_manual(proy, motivo):
    """Activa el candidato actual aunque no haya cumplido el criterio automático."""
    if not motivo or not motivo.strip():
        raise ValueError('Para aprobar a mano hay que escribir el motivo.')
    r = rutas(proy)
    if not os.path.exists(os.path.join(r['candidato'], 'config.json')):
        raise FileNotFoundError('No hay candidato en modelos_candidato/: primero hay que reentrenar.')
    cfg_c = json.load(open(os.path.join(r['candidato'], 'config.json'), encoding='utf-8'))
    version = _ahora()
    promover(proy, {'version': version, 'metodo': huella_metodo(cfg_c, proy), 'motivo': f'Aprobación manual: {motivo}'})
    _registrar(r, {'fecha': version, 'decision': 'aprobado_manual', 'motivo': motivo, 'version_activa': version})


def listar(proy):
    r = rutas(proy)
    if not os.path.isdir(r['versiones']):
        return []
    return sorted(d for d in os.listdir(r['versiones']) if os.path.isdir(os.path.join(r['versiones'], d)))


def revertir(proy, etiqueta):
    """Vuelve a una versión guardada. El activo actual se guarda antes en el historial."""
    r = rutas(proy)
    origen = os.path.join(r['versiones'], etiqueta)
    if not os.path.isdir(origen):
        raise FileNotFoundError(f'No existe la versión {etiqueta}. Disponibles: {", ".join(listar(proy)) or "ninguna"}')
    guardar_activo(proy)
    for f in os.listdir(r['activo']):
        p = os.path.join(r['activo'], f)
        if os.path.isfile(p):
            os.remove(p)
    _copiar_carpeta(origen, r['activo'])
    if os.path.exists(os.path.join(origen, ARCHIVO_BACKTEST)):
        shutil.copy2(os.path.join(origen, ARCHIVO_BACKTEST), os.path.join(r['datos'], ARCHIVO_BACKTEST))
    _registrar(r, {'fecha': _ahora(), 'decision': 'revertido', 'motivo': f'Vuelta manual a {etiqueta}',
                   'version_activa': etiqueta})


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Versiones del modelo de producción')
    ap.add_argument('--proyecto', default=os.environ.get('MODELO_PROY', os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument('--listar', action='store_true', help='muestra las versiones guardadas')
    ap.add_argument('--revertir', metavar='VERSION', help='vuelve a una versión guardada')
    ap.add_argument('--aprobar-candidato', metavar='MOTIVO', help='activa el candidato rechazado, con el motivo')
    a = ap.parse_args()
    if a.aprobar_candidato:
        aprobar_manual(a.proyecto, a.aprobar_candidato)
        print('Candidato activado a mano. Motivo:', a.aprobar_candidato)
    elif a.revertir:
        revertir(a.proyecto, a.revertir)
        print(f'Modelo activo: {a.revertir}')
    else:
        v = leer_version(rutas(a.proyecto)['activo'])
        print('Activo:', v.get('version', 'sin version.json (anterior a este sistema)'))
        print('Guardadas:', ', '.join(listar(a.proyecto)) or 'ninguna')
