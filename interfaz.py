"""Datos para la interfaz (documento maestro, sección 11 y Bloque 5).

Funciones sin Streamlit, para poder probarlas:
- ``validacion_seleccion`` / ``metodo`` / ``fuente``: columnas de "Estadísticas por mercado".
- ``enriquecer``: agrega esas columnas a la tabla de prueba_diaria.all_markets.
- ``validacion_1x2``: estado del 1X2 en el backtest, por liga, frente a la frecuencia histórica.
- ``historial_reciente``: últimos resultados de un equipo, antes de una fecha.
- ``centro_control``: indicadores del Centro de control.
- ``sin_informacion``: partidos o selecciones con muestra insuficiente.
"""
import glob
import json
import os
from datetime import datetime

import numpy as np
import pandas as pd

import mercados as MK

MUESTRA_MINIMA = 10          # partidos por condición (local en casa / visitante fuera) para no alertar
NOMBRE_ESTADO = {'validado': 'Validado', 'marginal': 'Marginal (mejora < 1 %)',
                 'no supera la frecuencia histórica': 'No supera la frecuencia histórica',
                 'sin datos suficientes': 'Sin datos suficientes'}

# ------------------------------------------------------------------ estadísticas por mercado
METODO = {
    'conteo': 'XGBoost (Poisson) + promedio reciente de ambos equipos, 50/50; probabilidad por binomial negativa',
    'equipo': 'XGBoost (Poisson) por equipo con ajuste de localía; probabilidad por binomial negativa',
    'marcador': 'Matriz de marcadores: modelo de goles + Dixon-Coles (simulación Monte Carlo)',
    'doble': 'Suma exacta de dos resultados del 1X2 (misma matriz de marcadores)',
}
FUENTE = {
    'goles': 'Football-Data y ESPN (resultados)',
    'otros': 'ESPN (estadísticas del partido) y Football-Data',
    'historico': 'Football-Data, temporadas desde 2022 (misma liga, antes de la predicción)',
}


def metodo(mercado):
    if mercado in ('1X2', 'ambos_marcan'):
        return METODO['marcador']
    if mercado == 'doble_oportunidad':
        return METODO['doble']
    if mercado in ('corners_local', 'corners_visita'):
        return METODO['equipo']
    return METODO['conteo']


def fuente(mercado):
    return FUENTE['goles'] if mercado in ('goles', '1X2', 'doble_oportunidad', 'ambos_marcan') else FUENTE['otros']


def _clave(linea):
    return None if linea is None or pd.isna(linea) else f'{float(linea):g}'


def validacion_seleccion(cfg, liga, mercado, linea, val_1x2=None):
    """Estado de validación de una selección en su liga (si hay) o en total, en español."""
    cfg = cfg or {}
    if mercado in ('1X2', 'doble_oportunidad'):
        estado = (val_1x2 or {}).get(liga) or (val_1x2 or {}).get('total')
        if not estado:
            return 'Sin validación registrada'
        txt = NOMBRE_ESTADO.get(estado, estado)
        return txt + (' (derivado del 1X2)' if mercado == 'doble_oportunidad' else '')
    clave_m = 'ambos_marcan' if mercado == 'ambos_marcan' else mercado
    ln = '0.5' if mercado == 'ambos_marcan' else _clave(linea)
    por_liga = cfg.get('validacion_liga', {}).get(liga, {}).get(clave_m, {}).get(ln)
    total = cfg.get('validacion', {}).get(clave_m, {}).get(ln, {})
    estado = por_liga or (total.get('estado') if isinstance(total, dict) else total)
    if not estado:
        return 'Sin validación registrada'
    return NOMBRE_ESTADO.get(estado, estado) + ('' if por_liga or not liga else ' (todas las ligas)')


def validacion_1x2(backtest):
    """{liga: estado, 'total': estado} del 1X2 en el backtest frente a la frecuencia histórica."""
    import validacion as V
    if backtest is None or not len(backtest):
        return {}
    largo = V.largo_1x2_backtest(backtest)
    if largo.empty:
        return {}
    out = {}
    for por in ((), ('liga',)):
        for _, f in V.metricas_1x2(largo, por=por).iterrows():
            out[f.get('liga', 'total') if por else 'total'] = MK.estado_validacion(f['log_loss'], f['log_loss_frecuencia'], f['partidos'])
    return out


def enriquecer(d, cfg, val_1x2=None, liga_de=None):
    """Agrega Fuente, Método, Estado de validación y Muestra suficiente a prueba_diaria.all_markets()."""
    if d is None or d.empty:
        return d
    d = d.copy()
    liga = d['event_id'].map(liga_de) if liga_de is not None else d.get('liga', pd.Series('', index=d.index))
    d['fuente'] = d['mercado'].map(fuente)
    d['fuente_historico'] = FUENTE['historico']
    d['metodo'] = d['mercado'].map(metodo)
    d['validacion'] = [validacion_seleccion(cfg, lg, m, ln, val_1x2) for lg, m, ln in zip(liga, d['mercado'], d['linea'])]
    d['muestra_suficiente'] = (d['n_local'] >= MUESTRA_MINIMA) & (d['n_visita'] >= MUESTRA_MINIMA)
    return d


def sin_informacion(d, minimo=MUESTRA_MINIMA):
    """Partidos con selecciones sin muestra histórica suficiente: partido -> texto del aviso."""
    if d is None or d.empty:
        return {}
    avisos = {}
    for (eid, partido), g in d.groupby(['event_id', 'partido']):
        nl, nv = int(g['n_local'].max()), int(g['n_visita'].max())
        partes = []
        if nl < minimo:
            partes.append(f'el local tiene {nl} partidos en casa en la muestra')
        if nv < minimo:
            partes.append(f'el visitante tiene {nv} partidos fuera en la muestra')
        if partes:
            avisos[eid] = f'{partido}: ' + ' y '.join(partes) + f' (mínimo {minimo}); las frecuencias históricas son poco confiables.'
    return avisos


# ------------------------------------------------------------------ historial reciente
def historial_reciente(partidos, equipo, antes, n=5):
    """Últimos n partidos jugados por ``equipo`` (nombre ESPN) antes de ``antes``.

    Devuelve DataFrame con fecha, condición (Local/Visitante), rival, marcador y resultado (G/E/P)."""
    if partidos is None or partidos.empty:
        return pd.DataFrame()
    p = partidos.dropna(subset=['goles_local', 'goles_visita'])
    p = p[(p['fecha_utc'] < antes) & ((p['local'] == equipo) | (p['visita'] == equipo))]
    p = p.sort_values('fecha_utc').tail(n).iloc[::-1]
    filas = []
    for _, r in p.iterrows():
        casa = r['local'] == equipo
        gf, gc = (r['goles_local'], r['goles_visita']) if casa else (r['goles_visita'], r['goles_local'])
        filas.append({'fecha': r['fecha_utc'], 'condicion': 'Local' if casa else 'Visitante', 'rival': r['visita'] if casa else r['local'],
                      'competicion': r.get('liga', ''), 'marcador': f'{int(gf)}-{int(gc)}',
                      'resultado': 'G' if gf > gc else ('E' if gf == gc else 'P')})
    return pd.DataFrame(filas)


def racha(df):
    """'G G E P G' a partir de historial_reciente."""
    return ' '.join(df['resultado']) if df is not None and len(df) else '—'


# ------------------------------------------------------------------ centro de control
def _mtime(ruta):
    return datetime.fromtimestamp(os.path.getmtime(ruta)) if os.path.exists(ruta) else None


def _leer(ruta, **kw):
    try:
        return pd.read_csv(ruta, low_memory=False, **kw)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return None


def centro_control(proy, ahora=None, dias=7):
    """Indicadores del Centro de control. ``ahora``: datetime local (Colombia) sin zona."""
    ahora = ahora or datetime.now()
    datos, pred, modelos, logs = (os.path.join(proy, c) for c in ('datos', 'predicciones', 'modelos', 'logs'))
    r = {'alertas': []}

    # --- partidos: disponibles (calendario de ESPN), procesados (con predicción) y pendientes
    ahora_utc = pd.Timestamp(ahora).tz_localize('America/Bogota').tz_convert('UTC')
    prox = _leer(os.path.join(datos, 'espn_proximos.csv'), dtype={'event_id': str})
    hist = _leer(os.path.join(pred, 'historial_predicciones.csv'), dtype={'event_id': str})
    if prox is not None and len(prox):
        prox['fecha_utc'] = pd.to_datetime(prox['fecha_utc'], utc=True, format='mixed')
        prox = prox[(prox['fecha_utc'] > ahora_utc) & (prox['fecha_utc'] <= ahora_utc + pd.Timedelta(days=dias))]
    con_pred = set()
    if hist is not None and len(hist):
        hist = hist[hist['event_id'] != 'event_id']
        con_pred = set(hist['event_id'])
    if prox is not None:
        procesados = prox['event_id'].isin(con_pred)
        r['partidos_disponibles'] = int(len(prox))
        r['partidos_procesados'] = int(procesados.sum())
        r['partidos_pendientes'] = int((~procesados).sum())
        r['pendientes'] = prox.loc[~procesados, ['fecha_utc', 'liga', 'local', 'visita']].sort_values('fecha_utc')
    else:
        r.update(partidos_disponibles=None, partidos_procesados=None, partidos_pendientes=None, pendientes=pd.DataFrame())

    # --- última actualización
    preds = sorted(glob.glob(os.path.join(pred, 'pred_*.csv')), key=os.path.getmtime)
    r['ultima_prediccion'] = _mtime(preds[-1]) if preds else None
    r['ultima_descarga'] = _mtime(os.path.join(datos, 'espn_partidos.csv'))
    if r['ultima_prediccion'] is None:
        r['alertas'].append(('grave', 'Todavía no hay predicciones. Corre "Actualizar y predecir".'))
    elif (ahora - r['ultima_prediccion']).total_seconds() > 30 * 3600:
        r['alertas'].append(('aviso', f'La última predicción tiene {(ahora - r["ultima_prediccion"]).days} día(s). '
                                      'Revisa que las tareas automáticas estén corriendo.'))

    # --- fuentes
    fuentes = []
    ep = _leer(os.path.join(datos, 'espn_partidos.csv'))
    if ep is not None and len(ep):
        ult = pd.to_datetime(ep['fecha_utc'], utc=True, format='mixed').max()
        fuentes.append({'Fuente': 'ESPN (resultados y estadísticas)', 'Estado': 'ok', 'Último partido': ult, 'Actualizado': r['ultima_descarga']})
    else:
        fuentes.append({'Fuente': 'ESPN (resultados y estadísticas)', 'Estado': 'sin datos', 'Último partido': None, 'Actualizado': None})
    fd = _leer(os.path.join(datos, 'partidos_cuotas.csv'))
    if fd is not None and len(fd):
        fechas = pd.to_datetime(fd['Date'].astype(str), dayfirst=True, format='mixed', errors='coerce')
        fuentes.append({'Fuente': 'Football-Data (resultados y cuotas de cierre)', 'Estado': 'ok', 'Último partido': fechas.max(),
                        'Actualizado': _mtime(os.path.join(datos, 'partidos_cuotas.csv'))})
    else:
        fuentes.append({'Fuente': 'Football-Data (resultados y cuotas de cierre)', 'Estado': 'sin datos', 'Último partido': None, 'Actualizado': None})
    for nombre, var in (('API-Football (árbitros, opcional)', 'API_FOOTBALL_KEY'), ('The Odds API (cuotas, opcional)', 'ODDS_API_KEY')):
        fuentes.append({'Fuente': nombre, 'Estado': 'configurada' if os.environ.get(var) else 'sin clave',
                        'Último partido': None, 'Actualizado': None})
    for f in fuentes:
        if f['Estado'] == 'ok' and f['Último partido'] is not None:
            ult = pd.Timestamp(f['Último partido'])
            ult = ult.tz_convert(None) if ult.tzinfo else ult
            if (pd.Timestamp(ahora) - ult).days > 10:
                f['Estado'] = 'desactualizada'
                r['alertas'].append(('aviso', f'{f["Fuente"]}: el último partido es de hace {(pd.Timestamp(ahora) - ult).days} días '
                                              '(normal en pausas de liga).'))
    r['fuentes'] = pd.DataFrame(fuentes)

    # --- dataset
    var = os.path.join(datos, 'variables_eventos.csv.gz')
    if os.path.exists(var):
        n = len(pd.read_csv(var, usecols=['Date']))
        r['dataset'] = f'{n:,} filas de equipo-partido · generado {_mtime(var):%Y-%m-%d %H:%M}'.replace(',', '.')
    else:
        r['dataset'] = 'sin generar'
    # cobertura de estadísticas en la temporada actual
    eq = _leer(os.path.join(datos, 'espn_equipos.csv'), dtype={'event_id': str})
    if ep is not None and eq is not None and 'stats_completas' in eq:
        temp = ep['temporada'].max()
        ids = set(ep.loc[ep['temporada'] == temp, 'event_id'].astype(str))
        sub = eq[eq['event_id'].isin(ids)]
        r['cobertura'] = float(sub.groupby('event_id')['stats_completas'].min().mean()) if len(sub) else None
        r['cobertura_temporada'] = temp
        if r['cobertura'] is not None and r['cobertura'] < 0.9:
            r['alertas'].append(('aviso', f'Solo el {r["cobertura"]:.0%} de los partidos de {temp} tiene estadísticas completas.'))
    else:
        r['cobertura'] = None

    # --- modelo activo
    cfg = {}
    if os.path.exists(os.path.join(modelos, 'config.json')):
        cfg = json.load(open(os.path.join(modelos, 'config.json'), encoding='utf-8'))
    v = {}
    if os.path.exists(os.path.join(modelos, 'version.json')):
        v = json.load(open(os.path.join(modelos, 'version.json'), encoding='utf-8'))
    archivos = glob.glob(os.path.join(modelos, 'xgb_*.json'))
    r['modelos_activos'] = len(archivos) + (1 if cfg else 0)    # XGBoost por mercado (equipo y total) + Dixon-Coles
    r['mercados'] = len(cfg.get('lineas', {}))
    r['lineas'] = sum(len(x) for x in cfg.get('lineas', {}).values()) + 2 * sum(len(x) for x in cfg.get('lineas_equipo', {}).values())
    try:
        r['version_codigo'] = open(os.path.join(proy, 'VERSION'), encoding='utf-8').read().strip()
    except OSError:
        r['version_codigo'] = '—'
    try:
        inst = json.load(open(os.path.join(proy, 'version_instalada.json'), encoding='utf-8'))
        r['version_codigo'] += f" · GitHub {inst.get('resumen', '')[:60]}"
    except (OSError, ValueError):
        pass
    r['version_motor'] = v.get('version') or ('anterior al registro de versiones' if cfg else 'sin modelo')
    r['motivo_version'] = v.get('motivo', '')
    estados = [e.get('estado') for m in cfg.get('validacion', {}).values() for e in m.values() if isinstance(e, dict)]
    r['lineas_validadas'] = sum(e == 'validado' for e in estados)
    r['lineas_evaluadas'] = len(estados)
    no_ok = [f'{MK.nombre(m) if m in MK.MERCADOS else m} {ln}' for m, ls in cfg.get('validacion', {}).items()
             for ln, e in ls.items() if isinstance(e, dict) and e.get('estado') not in ('validado', 'marginal')]
    if no_ok:
        r['alertas'].append(('aviso', 'Líneas que no superan la frecuencia histórica: ' + ', '.join(no_ok)))
    if not cfg:
        r['alertas'].append(('grave', 'No hay modelo activo (modelos/config.json). Corre "Reentrenar modelos".'))

    # --- automatización, auditoría y respaldos
    auto = _leer(os.path.join(logs, 'automatizacion.csv'))
    r['tareas'] = auto.groupby('tarea').tail(1).set_index('tarea') if auto is not None and len(auto) else pd.DataFrame()
    if len(r['tareas']) and (r['tareas']['estado'] == 'error').any():
        r['alertas'].append(('aviso', 'Alguna tarea automática terminó con error: ' +
                             ', '.join(r['tareas'].index[r['tareas']['estado'] == 'error'])))
    auds = sorted(glob.glob(os.path.join(logs, 'auditoria_*.json')))
    r['auditoria'] = json.load(open(auds[-1], encoding='utf-8')) if auds else None
    if r['auditoria']:
        for i in r['auditoria']['items']:
            if i['nivel'] == 'grave':
                r['alertas'].append(('grave', f'Auditoría: {i["tema"]}: {i["detalle"]}'))
    resp = sorted(glob.glob(os.path.join(proy, 'respaldos', 'respaldo_*.zip')))
    r['respaldos'] = len(resp)
    r['ultimo_respaldo'] = _mtime(resp[-1]) if resp else None
    return r


# ------------------------------------------------------------------ fechas en español
DIAS_ES = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom']
MESES_ES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']


def fecha_es(t, hora=True):
    """'mié 16 dic 6:40 p. m.' (la hora tal como viene; convertir antes a Colombia si hace falta)."""
    if t is None or pd.isna(t):
        return '—'
    t = pd.Timestamp(t)
    base = f'{DIAS_ES[t.weekday()]} {t.day} {MESES_ES[t.month - 1]}'
    if not hora:
        return base
    return base + ' ' + t.strftime('%I:%M %p').lstrip('0').replace('AM', 'a. m.').replace('PM', 'p. m.')


def hace(t, ahora=None):
    """'hace 3 h', 'hace 2 días'."""
    if t is None or pd.isna(t):
        return 'nunca'
    s = ((ahora or datetime.now()) - pd.Timestamp(t).to_pydatetime().replace(tzinfo=None)).total_seconds()
    if s < 90:
        return 'hace un momento'
    if s < 3600:
        return f'hace {s / 60:.0f} min'
    if s < 48 * 3600:
        return f'hace {s / 3600:.0f} h'
    return f'hace {s / 86400:.0f} días'
