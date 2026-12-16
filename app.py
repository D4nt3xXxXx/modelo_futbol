"""Modelo de futbol: interfaz grafica.
Se abre con abrir_app.bat (doble clic). Corre en tu computador y se ve en el navegador.
"""
import os, sys, json, glob, subprocess, time, io
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt
from scipy.stats import nbinom, poisson

PROY = os.environ.get('MODELO_PROY', os.path.dirname(os.path.abspath(__file__)))
if PROY not in sys.path: sys.path.insert(0, PROY)
import mercados as MK
import interfaz as I
import prueba_diaria as PD
DATOS = os.path.join(PROY, 'datos'); PRED = os.path.join(PROY, 'predicciones')
MODELOS = os.path.join(PROY, 'modelos'); LOGS = os.path.join(PROY, 'logs')
REGISTRO = os.path.join(PRED, 'registro_apuestas.xlsx')
COL_TZ = timezone(timedelta(hours=-5))
# Mercados de la sección 12 (mercados.py); el modelo activo puede traer menos (se usa lo que haya en config.json)
MERCADOS = list(MK.OBJETIVOS)
ORIGINALES = ['goles', 'corners', 'amarillas', 'faltas']        # columnas que se muestran por defecto en las tablas
NOMBRE = {y: MK.nombre(y) for y in MERCADOS}
CORTO = {'goles': 'Goles', 'corners': 'Córners', 'amarillas': 'Amarillas', 'rojas': 'Rojas', 'faltas': 'Faltas',
         'tiros': 'Remates', 'a_puerta': 'Al arco'}
LINEAS_DEF = MK.LINEAS
USUARIO = ['cuota_casa', 'monto', 'casa', 'nota']
RCOLS = ['r_goles_local', 'r_goles_visita'] + [f'r_{y}' for y in MERCADOS if y != 'goles']
MANUAL = os.path.join(PRED, 'resultados_manuales.csv')
LINEA_PRINCIPAL = MK.LINEA_PRINCIPAL
ETIQ_REGISTRO = {'monto': 'Unidades (simuladas)', 'ganancia': 'Resultado (unidades)', 'cuota_casa': 'Cuota anotada',
                 'cuota_justa': 'Cuota teórica (1/prob.)', 'prob_modelo': 'Probabilidad del modelo', 'valor_esperado': 'Valor esperado',
                 'hay_valor': '¿Valor?', 'casa': 'Casa / fuente de la cuota', 'nota': 'Nota', 'fecha': 'Fecha', 'liga': 'Competición',
                 'partido': 'Partido', 'mercado': 'Mercado', 'linea': 'Línea', 'lado': 'Lado', 'resultado': 'Resultado'}

st.set_page_config(page_title='Modelo de fútbol', page_icon='⚽', layout='wide')
st.markdown("""<style>
.block-container {padding-top: 3.2rem; max-width: 1500px;}
div[data-testid="stMetricValue"] {font-size: 1.55rem;}
.chip {display:inline-block; padding:2px 10px; border-radius:12px; font-size:0.82rem; margin-right:6px;}
.ok {background:#1f6f43; color:white;} .warn {background:#8a6d00; color:white;} .bad {background:#7a1f1f; color:white;}
.small {font-size:0.85rem; opacity:0.8;}
</style>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- utilidades
def leer_csv(ruta, **kw):
    try: return pd.read_csv(ruta, **kw)
    except FileNotFoundError: return None

@st.cache_data(ttl=60)
def config_modelo():
    try: return json.load(open(os.path.join(MODELOS, 'config.json')))
    except FileNotFoundError: return {'alfa': {m: 0.01 for m in MERCADOS}, 'lineas': LINEAS_DEF}

@st.cache_data(ttl=300)
def partidos_espn():
    ep = leer_csv(os.path.join(DATOS, 'espn_partidos.csv'), dtype={'event_id': str})
    if ep is None: return None
    ep['fecha_utc'] = pd.to_datetime(ep['fecha_utc'], utc=True, format='mixed')
    return ep

@st.cache_data(ttl=600)
def validacion_1x2():
    for ruta in (os.path.join(MODELOS, 'backtest_eventos.csv'), os.path.join(DATOS, 'backtest_eventos.csv')):
        bt = leer_csv(ruta, low_memory=False)
        if bt is not None: return I.validacion_1x2(bt)
    return {}

@st.cache_data(ttl=600, show_spinner=False)
def historico_fd(dia):
    return PD.load_history(os.path.join(DATOS, 'partidos_cuotas.csv'), dia)

def estado_linea(liga, y, ln):
    """Estado de validación de una línea en la liga del partido (o en total)."""
    return I.validacion_seleccion(config_modelo(), liga, y, ln)

def mercados_activos():
    """Mercados que trae el modelo activo, en el orden de la sección 12."""
    lin = config_modelo().get('lineas', LINEAS_DEF)
    return [y for y in MERCADOS if y in lin]

@st.cache_data(ttl=30)
def historial():
    h = leer_csv(os.path.join(PRED, 'historial_predicciones.csv'), dtype={'event_id': str})
    if h is None or h.empty: return None
    h = h[h['event_id'] != 'event_id'].copy()
    for c in h.columns:
        if c.startswith(('p_',) + tuple(f'{y}_' for y in MERCADOS)) and not c.endswith('_rango'):
            h[c] = pd.to_numeric(h[c], errors='coerce')
    h['fecha_utc'] = pd.to_datetime(h['fecha_utc'], utc=True, format='mixed')
    h['generado_dt'] = pd.to_datetime(h['generado'], format='%Y-%m-%d_%H%M').dt.tz_localize(COL_TZ).dt.tz_convert('UTC')
    if 'competicion' not in h: h['competicion'] = h['liga']
    h['competicion'] = h['competicion'].fillna(h['liga'])
    h['partido'] = h['local'] + ' vs ' + h['visita']
    h['hora_col'] = h['fecha_utc'].dt.tz_convert(COL_TZ)
    return h

@st.cache_data(ttl=30)
def archivo():
    """Una fila por partido: la ultima prediccion hecha antes del pitazo + el resultado real."""
    h = historial()
    if h is None: return None
    a = h[h['generado_dt'] < h['fecha_utc']].sort_values('generado_dt').groupby('event_id').tail(1).set_index('event_id')
    real = pd.DataFrame(np.nan, index=a.index, columns=RCOLS)
    ep = leer_csv(os.path.join(DATOS, 'espn_partidos.csv'), dtype={'event_id': str})
    eq = leer_csv(os.path.join(DATOS, 'espn_equipos.csv'), dtype={'event_id': str})
    if ep is not None and eq is not None:
        aggs = {f'r_{y}': (col, 'sum') for y, col in MK.ESPN.items() if col in eq}
        tot = eq.groupby('event_id').agg(**aggs, completas=('stats_completas', 'min') if 'stats_completas' in eq else ('wonCorners', 'size'))
        e = ep.drop_duplicates('event_id').set_index('event_id')[['goles_local', 'goles_visita']].rename(
            columns={'goles_local': 'r_goles_local', 'goles_visita': 'r_goles_visita'}).join(tot)
        if 'stats_completas' in eq: e.loc[e['completas'] == 0, list(aggs)] = np.nan
        real.update(e[[c for c in RCOLS if c in e]].apply(pd.to_numeric, errors='coerce'))
    for ruta in [os.path.join(PRED, 'predicciones_y_resultados.csv'), os.path.join(DATOS, 'resultados_copas.csv'), MANUAL]:
        x = leer_csv(ruta, dtype={'event_id': str})        # despues de ESPN: seguimiento (copas, Football-Data) y a mano
        if x is not None and len(x):
            real.update(x.drop_duplicates('event_id', keep='last').set_index('event_id')[[c for c in RCOLS if c in x]].apply(pd.to_numeric, errors='coerce'))
    a = a.join(real)
    a['r_goles'] = a['r_goles_local'] + a['r_goles_visita']
    ahora = pd.Timestamp.now(tz='UTC')
    a['estado'] = np.where(a['r_goles'].notna(), 'Jugado',
                           np.where(a['fecha_utc'] + pd.Timedelta(hours=2.5) < ahora, 'Esperando resultado', 'Pendiente'))
    a['pronostico_1x2'] = a[['p_local', 'p_empate', 'p_visita']].idxmax(axis=1).str[2:]
    r1x2 = np.select([a['r_goles_local'] > a['r_goles_visita'], a['r_goles_local'] == a['r_goles_visita']], ['local', 'empate'], 'visita')
    a['resultado_1x2'] = np.where(a['estado'] == 'Jugado', r1x2, '')
    a['acierto_1x2'] = np.where(a['estado'] == 'Jugado', (a['pronostico_1x2'] == a['resultado_1x2']).astype(float), np.nan)
    for y, ln in LINEA_PRINCIPAL.items():
        col = f'p_{y}_mas_{ln}'
        if col in a:
            a[f'acierto_{y}'] = np.where(a[f'r_{y}'].notna() & a[col].notna(), ((a[col] >= .5) == (a[f'r_{y}'] > ln)).astype(float), np.nan)
    return a

def prob_linea(r, mercado, linea, lado):
    """Probabilidad del modelo para cualquier linea (mas/menos), 1X2 o ambos marcan."""
    cfg = config_modelo(); alfa = cfg['alfa']
    mercado = str(mercado).lower(); lado = str(lado).lower()
    try:                                                    # línea calculada por el cuaderno 7: se usa tal cual
        guardada = r.get(f'p_{mercado}_mas_{float(linea):g}')
    except (TypeError, ValueError):
        guardada = None
    if guardada is not None and pd.notna(guardada):
        return float(guardada if lado.startswith('m') and lado != 'menos' else 1 - guardada)
    if mercado in ('corners_local', 'corners_visita'):     # córners de un equipo: dispersión por equipo
        mu = max(float(r[mercado]), 0.05); ln = float(linea)
        p = float(MK.p_mas_de(mu, ln, cfg.get('alfa_equipo', {}).get('corners', alfa.get('corners'))))
        return p if lado.startswith('m') and lado != 'menos' else 1 - p
    if mercado in MERCADOS:
        mu = max(float(r[f'{mercado}_total']), 0.05); a = alfa.get(mercado, 0.0); ln = float(linea)
        if a > 1e-4: rr = 1 / a; p = nbinom.sf(np.floor(ln), rr, rr / (rr + mu))
        else: p = poisson.sf(np.floor(ln), mu)
        return float(p if lado.startswith('m') and lado != 'menos' else 1 - p)
    if mercado == '1x2': return float({'local': r['p_local'], 'empate': r['p_empate'], 'visita': r['p_visita']}[lado])
    if mercado == 'ambos_marcan': return float(r['p_ambos_marcan'] if lado in ('si', 'sí') else 1 - r['p_ambos_marcan'])
    return np.nan

fecha_es = I.fecha_es

def chip(texto, clase): return f'<span class="chip {clase}">{texto}</span>'

def ultimo_log():
    logs = sorted(glob.glob(os.path.join(LOGS, '*.txt')))
    return logs[-1] if logs else None

def guardar_registro(df):
    import almacen     # escritura atómica: si algo falla, el Excel anterior queda intacto
    almacen.escribir_atomico(lambda tmp: _escribir_registro(df, tmp), REGISTRO)

def _escribir_registro(df, ruta):
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import PatternFill, Font
    with pd.ExcelWriter(ruta, engine='openpyxl') as w:
        df.to_excel(w, index=False, sheet_name='registro')
        ws = w.sheets['registro']; ws.freeze_panes = 'E2'; ws.auto_filter.ref = ws.dimensions
        anchos = {'event_id': 11, 'fecha': 17, 'liga': 15, 'partido': 34, 'mercado': 13, 'linea': 7, 'lado': 8, 'nota': 30}
        amarillo = PatternFill('solid', fgColor='FFF2CC')
        for i, col in enumerate(df.columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = anchos.get(col, 12)
            ws.cell(1, i).font = Font(bold=True)
            if col in USUARIO: ws.cell(1, i).fill = amarillo

def resumen_ejecucion(inicio):
    """Despues de correr: porcentaje de acierto de esta ejecucion y cambio frente a la anterior."""
    ruta = os.path.join(PRED, 'historial_metricas.csv')
    if not os.path.exists(ruta) or os.path.getmtime(ruta) < inicio: return
    hm = pd.read_csv(ruta)
    partes = []
    for c, n in [('real_acierto_eventos', 'Acierto real'), ('real_acierto_1x2', '1X2 real'), ('bt_acierto_eventos', 'Backtest')]:
        if c not in hm or pd.isna(hm[c].iloc[-1]): continue
        txt = f'{n}: **{hm[c].iloc[-1]:.1%}**'
        if len(hm) > 1 and pd.notna(hm[c].iloc[-2]): txt += f' ({(hm[c].iloc[-1] - hm[c].iloc[-2]) * 100:+.1f} pts)'
        partes.append(txt)
    if partes: st.success('Esta ejecución · ' + ' · '.join(partes) + '  \nDetalle en la pestaña Seguimiento.')

def correr(cuadernos, entorno=None, titulo=''):
    """Corre cuadernos con correr.py y muestra el avance."""
    env = dict(os.environ); env.update(entorno or {}); inicio = time.time()
    with st.status(titulo, expanded=True) as estado:
        proc = subprocess.Popen([sys.executable, os.path.join(PROY, 'correr.py')] + cuadernos, cwd=PROY, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for linea in proc.stdout:
            if linea.strip(): st.write(linea.strip())
        proc.wait()
        if proc.returncode == 0: estado.update(label=f'{titulo}: listo', state='complete', expanded=False)
        else: estado.update(label=f'{titulo}: hubo un error (mira el registro)', state='error')
    st.cache_data.clear()
    resumen_ejecucion(inicio)

# ---------------------------------------------------------------- barra lateral: ejecuciones
import navegacion
navegacion.barra()
with st.sidebar:
    st.header('⚽ Modelo de fútbol')
    st.caption('Premier League · LaLiga · Ligue 1 · copas y supercopas')
    st.subheader('Ejecutar')
    if st.button('🔄 Actualizar y predecir', width='stretch', type='primary',
                 help='Baja resultados nuevos, predice los próximos 7 días y actualiza el seguimiento (~5 min).'):
        correr(['07_prediccion_jornada.ipynb', '08_seguimiento.ipynb'], titulo='Actualizando y prediciendo')
    if st.button('🧠 Reentrenar modelos', width='stretch',
                 help='Recalcula variables y reentrena con los partidos nuevos (~10 min). El modelo nuevo solo reemplaza al actual si mejora.'):
        correr(['08_seguimiento.ipynb', '07_prediccion_jornada.ipynb'], {'MODELO_REENTRENAR': '1'}, titulo='Reentrenando')
    with st.expander('Más opciones'):
        if st.button('📊 Solo seguimiento', width='stretch'):
            correr(['08_seguimiento.ipynb'], titulo='Seguimiento')
        if st.button('🏗️ Reconstruir todo (~15-40 min)', width='stretch'):
            correr(['01_base_de_datos.ipynb', '04_descarga_espn.ipynb', '05_variables.ipynb', '06_modelos_eventos.ipynb',
                    '07_prediccion_jornada.ipynb', '08_seguimiento.ipynb'], titulo='Reconstruyendo todo')
    log = ultimo_log()
    st.divider()
    if log:
        t = datetime.fromtimestamp(os.path.getmtime(log))
        st.markdown(f'<span class="small">Última ejecución: {fecha_es(t)} ({I.hace(t)})</span>', unsafe_allow_html=True)
        with st.expander('Ver registro de la última ejecución'):
            txt = open(log, encoding='utf-8', errors='replace').read()
            st.code(txt[-6000:] if len(txt) > 6000 else txt, language=None)
    st.markdown('<span class="small">Automático: predicción cada 3 h desde las 2:00 a. m. · seguimiento 11:00 p. m. · '
                'auditoría y respaldo 11:40 p. m. · reentrenamiento lunes 3:30 a. m. Si el computador estaba apagado, '
                'corre al encenderlo. Estado en el Centro de control.</span>', unsafe_allow_html=True)
    if st.button('↻ Recargar datos', width='stretch'): st.cache_data.clear(); st.rerun()

h = historial()
st.title("Centro de análisis de fútbol")
st.caption("1. Revisa el estado · 2. Analiza partidos y mercados · 3. Comprueba los resultados")
a,b,c,d=st.columns(4)
a.page_link("pages/00_Centro_de_control.py",label="Centro de control",icon="🛰️")
b.page_link("pages/04_Centro_prepartido.py",label="Contexto prepartido",icon="📋")
c.page_link("pages/03_Prueba_diaria.py",label="Estadísticas por mercado",icon="📊")
d.page_link("pages/05_Validacion_del_modelo.py",label="Validación del modelo",icon="✅")
seccion=st.radio("Vista",["Próximos partidos","Predicciones y resultados","Seguimiento","El modelo","Registro virtual"],horizontal=True,label_visibility="collapsed")

# ---------------------------------------------------------------- 1. proximos partidos
def muestra_equipos(prox):
    """Partidos de liga del local en casa y del visitante fuera en la base de ESPN (para avisar si son pocos)."""
    ep = partidos_espn()
    if ep is None: return pd.Series(np.nan, index=prox.index), pd.Series(np.nan, index=prox.index)
    jug = ep.dropna(subset=['goles_local'])
    casa, fuera = jug['local'].value_counts(), jug['visita'].value_counts()
    return prox['local'].map(casa).fillna(0), prox['visita'].map(fuera).fillna(0)

if seccion=="Próximos partidos":
    if h is None:
        st.info('Todavía no hay predicciones. Dale **Actualizar y predecir** en la barra de la izquierda.')
    else:
        ahora = pd.Timestamp.now(tz='UTC')
        ult = h.sort_values('generado_dt').groupby('event_id').tail(1)
        prox = ult[ult['fecha_utc'] > ahora - pd.Timedelta(hours=2)].sort_values('fecha_utc')
        if prox.empty:
            st.info('No hay partidos próximos en las predicciones guardadas. Dale **Actualizar y predecir**. '
                    'Si acabas de hacerlo, puede que no haya partidos en los próximos 7 días (pausa de liga).')
        else:
            gen = prox['generado_dt'].max().tz_convert(COL_TZ)
            c1, c2, c3 = st.columns([2, 2, 1.6])
            comps = c1.multiselect('Competición', sorted(prox['competicion'].unique()), placeholder='Todas')
            prox['dia'] = prox['hora_col'].map(lambda t: fecha_es(t, False))
            dias = list(dict.fromkeys(prox.sort_values('fecha_utc')['dia']))
            dias_sel = c2.multiselect('Día', dias, placeholder='Todos')
            equipo = c3.text_input('Equipo', placeholder='Ej: Arsenal')
            v = prox.copy()
            if comps: v = v[v['competicion'].isin(comps)]
            if dias_sel: v = v[v['dia'].isin(dias_sel)]
            if equipo: v = v[v['partido'].str.contains(equipo, case=False, na=False)]
            n_casa, n_fuera = muestra_equipos(v)
            escasos = (n_casa < I.MUESTRA_MINIMA) | (n_fuera < I.MUESTRA_MINIMA)
            escasos_id = dict(zip(v['event_id'], escasos))
            st.markdown(f'<span class="small">Predicción generada: {fecha_es(gen)} ({I.hace(gen.tz_localize(None))}) · '
                        f'{int((v["titulares"] == "confirmadas").sum())} de {len(v)} con titulares confirmadas · '
                        f'probabilidades estimadas por el modelo, no garantizadas</span>', unsafe_allow_html=True)
            if v.empty:
                st.info('Ningún partido cumple los filtros.')
            else:
                esp = {CORTO[y]: v[f'{y}_total'] for y in ['goles', 'corners', 'amarillas', 'faltas', 'tiros'] if f'{y}_total' in v}
                tabla = pd.DataFrame({
                    'Hora (COL)': v['hora_col'].map(fecha_es), 'Competición': v['competicion'],
                    'Partido': np.where(escasos, '⚠️ ', '') + v['partido'],
                    '1 %': v['p_local'] * 100, 'X %': v['p_empate'] * 100, '2 %': v['p_visita'] * 100, **esp})
                pct = st.column_config.NumberColumn(format='%.0f%%', width=52)
                num = st.column_config.NumberColumn(format='%.1f', width=66)
                st.dataframe(tabla, hide_index=True, width='stretch', height=min(38 * (len(tabla) + 1), 520),
                             column_config={**{c: pct for c in tabla.columns if c.endswith('%')}, **{c: num for c in esp},
                                            'Hora (COL)': st.column_config.TextColumn(width=140),
                                            'Competición': st.column_config.TextColumn(width=115),
                                            'Partido': st.column_config.TextColumn(width=250)})
                st.caption('1 / X / 2 = probabilidad de que gane el local, empate o gane el visitante. Goles, Córners, Amarillas, Faltas y '
                           'Remates = cantidad **esperada** en el partido (90 minutos). Las probabilidades de cada línea están en el detalle. '
                           f'⚠️ = el local tiene menos de {I.MUESTRA_MINIMA} partidos en casa o el visitante menos de {I.MUESTRA_MINIMA} fuera en la base: '
                           'las estimaciones se apoyan en poca información.')
                c_csv, c_xl, _ = st.columns([1, 1, 3])
                c_csv.download_button('⬇️ CSV', tabla.to_csv(index=False).encode('utf-8-sig'), 'proximos_partidos.csv', 'text/csv', width='stretch')
                c_xl.download_button('⬇️ Excel', data=(lambda b: (tabla.to_excel(b, index=False, sheet_name='proximos'), b.getvalue())[1])(io.BytesIO()),
                                     file_name='proximos_partidos.xlsx', width='stretch',
                                     mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

                st.subheader('Detalle del partido')
                vi = v.set_index('event_id')
                elegido = st.selectbox('Partido', v['event_id'], format_func=lambda e: f"{vi.loc[e, 'partido']}  ·  "
                                       f"{fecha_es(vi.loc[e, 'hora_col'])}  ·  {vi.loc[e, 'competicion']}")
                if elegido:
                    r = vi.loc[elegido]
                    liga = r['liga']
                    chips = chip('Titulares ' + r['titulares'], 'ok' if r['titulares'] == 'confirmadas' else 'warn')
                    arb = r.get('arbitro', 'sin confirmar')
                    chips += chip('Árbitro: ' + (str(arb) if pd.notna(arb) else 'sin confirmar'), 'ok' if pd.notna(arb) and arb != 'sin confirmar' else 'warn')
                    if 'copa' in str(r['competicion']).lower() or 'cup' in str(r['competicion']).lower() or 'shield' in str(r['competicion']).lower():
                        chips += chip('Copa: los equipos suelen rotar', 'warn')
                    if escasos_id.get(elegido, False):
                        chips += chip('Poca información histórica de un equipo', 'warn')
                    st.markdown(chips, unsafe_allow_html=True)
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric(f"Gana {r['local']}", f"{r['p_local']:.0%}"); m2.metric('Empate', f"{r['p_empate']:.0%}")
                    m3.metric(f"Gana {r['visita']}", f"{r['p_visita']:.0%}"); m4.metric('Ambos marcan', f"{r['p_ambos_marcan']:.0%}")
                    st.markdown(f"<span class='small'>Marcadores más probables: {r['marcadores_probables']} · "
                                f"Resultado 1X2: {I.validacion_seleccion(config_modelo(), liga, '1X2', None, validacion_1x2())} en el backtest</span>",
                                unsafe_allow_html=True)

                    # historial reciente de cada equipo
                    ep = partidos_espn()
                    hcols = st.columns(2)
                    for col, eq_, cond in ((hcols[0], r['local'], 'local'), (hcols[1], r['visita'], 'visitante')):
                        hr = I.historial_reciente(ep, eq_, r['fecha_utc'])
                        with col:
                            st.markdown(f"**{eq_}** · últimos partidos: {I.racha(hr)}")
                            if len(hr):
                                hr['Fecha'] = hr['fecha'].dt.tz_convert(COL_TZ).map(
                                    lambda t: fecha_es(t, False) + (f' {t.year}' if (r['fecha_utc'] - t).days > 150 else ''))
                                st.dataframe(hr.rename(columns={'condicion': 'Condición', 'rival': 'Rival', 'competicion': 'Competición',
                                                                'marcador': 'Marcador', 'resultado': 'G/E/P'})[
                                    ['Fecha', 'Condición', 'Rival', 'Competición', 'Marcador', 'G/E/P']], hide_index=True, width='stretch')
                            else:
                                st.caption('Sin partidos anteriores en la base.')

                    # probabilidades por línea (más y menos), todas las del modelo activo
                    cfg = config_modelo()
                    bloques = [(y, f'{y}_total', NOMBRE[y], cfg.get('lineas', LINEAS_DEF)[y]) for y in mercados_activos()]
                    for y, lns in cfg.get('lineas_equipo', {}).items():
                        for lado in ('local', 'visita'):
                            if f'{y}_{lado}' in r: bloques.append((f'{y}_{lado}', f'{y}_{lado}', MK.nombre(y, lado), lns))
                    sel_m = st.multiselect('Mercados', [b[0] for b in bloques], format_func=lambda k: dict((b[0], b[2]) for b in bloques)[k],
                                           placeholder='Todos los mercados')
                    bloques = [b for b in bloques if not sel_m or b[0] in sel_m]
                    sin_dato = [b[2] for b in bloques if pd.isna(r.get(b[1]))]
                    bloques = [b for b in bloques if pd.notna(r.get(b[1]))]
                    if sin_dato:
                        st.info('Esta predicción se hizo con una versión anterior del modelo y no trae: ' + ', '.join(sin_dato) +
                                '. Aparecerán en la próxima actualización.')
                    for fila in range(0, len(bloques), 3):
                        cols = st.columns(3)
                        for col, (y, col_esp, titulo, lineas) in zip(cols, bloques[fila:fila + 3]):
                            with col:
                                st.markdown(f"**{titulo}**")
                                detalle = (f"<span class='small'>(local {r[f'{y}_local']:.1f} · visita {r[f'{y}_visita']:.1f})</span>"
                                           if f'{y}_local' in r and y in MERCADOS else '')
                                rango = r.get(f'{y}_rango')
                                st.markdown(f"Esperado **{r[col_esp]:.1f}** {detalle}" +
                                            (f"<br><span class='small'>Rango probable: {rango}</span>" if pd.notna(rango) else ''), unsafe_allow_html=True)
                                lin = pd.DataFrame([{'Línea': f'{ln:g}', 'Más': prob_linea(r, y, ln, 'mas'), 'Menos': prob_linea(r, y, ln, 'menos'),
                                                     'Validación': estado_linea(liga, y, ln)} for ln in lineas])
                                lin['Línea'] = [l + ('' if v_.startswith('Validado') else ' ⚠') for l, v_ in zip(lin['Línea'], lin['Validación'])]
                                largo = lin.melt(['Línea', 'Validación'], value_vars=['Más', 'Menos'], var_name='Lado', value_name='p')
                                ch = alt.Chart(largo).mark_bar().encode(
                                    y=alt.Y('Línea:N', sort=None, title=None, axis=alt.Axis(labelOverlap=False)),
                                    x=alt.X('p:Q', stack='normalize', axis=alt.Axis(format='%', title=None, tickCount=5)),
                                    color=alt.Color('Lado:N', scale=alt.Scale(domain=['Más', 'Menos'], range=['#2e86de', '#a4b0be']), legend=None),
                                    tooltip=['Línea', 'Lado', alt.Tooltip('p:Q', format='.0%'), 'Validación']).properties(height=36 * len(lin))
                                txt_mas = alt.Chart(lin).mark_text(align='left', dx=4, color='white').encode(
                                    y=alt.Y('Línea:N', sort=None), x=alt.value(0), text=alt.Text('Más:Q', format='.0%'))
                                txt_menos = alt.Chart(lin.assign(uno=1.0)).mark_text(align='right', dx=-4, color='#1e272e').encode(
                                    y=alt.Y('Línea:N', sort=None), x=alt.X('uno:Q'), text=alt.Text('Menos:Q', format='.0%'))
                                st.altair_chart(ch + txt_mas + txt_menos, width='stretch')
                    st.caption('Azul = más de la línea · gris = menos. ⚠ = la línea no está validada en esta liga '
                               '(no mejora al menos 1 % frente a la frecuencia histórica); úsala con cautela.')

                    with st.expander('📋 Estadísticas por mercado de este partido (frecuencias de localía, muestra, fuente y validación)'):
                        hist_fd = historico_fd(r['hora_col'].date())
                        uno = h[(h['event_id'] == elegido)].sort_values('generado_dt').tail(1).copy()
                        uno['generado_utc'] = uno['generado_dt']
                        est = I.enriquecer(PD.all_markets(uno, hist_fd), cfg, validacion_1x2(), {elegido: liga})
                        if est is None or est.empty:
                            st.caption('Sin datos para este partido.')
                        else:
                            if sel_m: est = est[est['mercado'].isin(sel_m + ['1X2', 'doble_oportunidad', 'ambos_marcan'])]
                            mostrar = est[['mercado_nombre', 'seleccion', 'prob_modelo', 'historico_local', 'n_local', 'historico_visita',
                                           'n_visita', 'validacion', 'metodo', 'fuente']]
                            st.dataframe(mostrar, hide_index=True, width='stretch', height=420, column_config={
                                'mercado_nombre': 'Mercado', 'seleccion': st.column_config.TextColumn('Descripción', width='large'),
                                'prob_modelo': st.column_config.NumberColumn('Probabilidad estimada', format='percent'),
                                'historico_local': st.column_config.NumberColumn('Frec. local en casa', format='percent'),
                                'n_local': 'Muestra local', 'historico_visita': st.column_config.NumberColumn('Frec. visitante fuera', format='percent'),
                                'n_visita': 'Muestra visitante', 'validacion': 'Estado de validación', 'metodo': 'Método de estimación',
                                'fuente': 'Fuente'})
                            for aviso in I.sin_informacion(est).values(): st.warning(aviso)
                            st.caption('Frecuencias: partidos de la misma liga desde 2022 anteriores a la predicción (Football-Data). '
                                       'Son descriptivas, no probabilidades del modelo.')

                    st.markdown('##### Calculadora de valor')
                    k1, k2, k3, k4, k5 = st.columns([1.3, 1, 1, 1, 2])
                    opciones = mercados_activos() + [k for k in ('corners_local', 'corners_visita') if k in r] + ['1X2', 'ambos_marcan']
                    nombres_calc = {**NOMBRE, 'corners_local': MK.nombre('corners', 'local'), 'corners_visita': MK.nombre('corners', 'visita'),
                                    '1X2': 'Resultado (1X2)', 'ambos_marcan': 'Ambos marcan'}
                    mk = k1.selectbox('Mercado', opciones, key='calc_m', format_func=lambda x: nombres_calc.get(x, x))
                    if mk not in ('1X2', 'ambos_marcan'):
                        base_m = 'corners' if mk.startswith('corners_') else mk
                        lns = cfg.get('lineas_equipo', {}).get('corners', MK.LINEAS_EQUIPO['corners']) if mk.startswith('corners_') else cfg.get('lineas', LINEAS_DEF)[base_m]
                        ln = k2.number_input('Línea', value=float(lns[len(lns) // 2]), step=1.0, key='calc_l')
                        lado = k3.selectbox('Lado', ['Mas', 'Menos'], key='calc_s', format_func=lambda x: 'Más' if x == 'Mas' else x)
                    elif mk == '1X2':
                        ln = ''; lado = k3.selectbox('Lado', ['Local', 'Empate', 'Visita'], key='calc_s1'); k2.write('')
                    else:
                        ln = ''; lado = k3.selectbox('Lado', ['Si', 'No'], key='calc_s2', format_func=lambda x: 'Sí' if x == 'Si' else x); k2.write('')
                    cuota = k4.number_input('Cuota anotada', min_value=1.01, value=1.90, step=0.05, key='calc_c',
                                            help='La cuota que ves en una casa. Aquí no se consultan cuotas reales.')
                    p = prob_linea(r, mk, ln, lado); ev = p * cuota - 1
                    clase = 'ok' if ev > 0.05 else ('warn' if ev > 0 else 'bad')
                    k5.markdown(f"<br>Modelo: **{p:.1%}** · cuota teórica **{1 / p:.2f}** <span class='small'>(1/prob.; no es una cuota real)</span><br>"
                                + chip(f"Valor esperado {ev:+.1%} · " + ('HAY VALOR' if ev > 0.05 else 'poco valor' if ev > 0 else 'SIN VALOR'), clase),
                                unsafe_allow_html=True)
                    with st.form('agregar', clear_on_submit=True):
                        st.caption('Registro virtual: seguimiento simulado, sin dinero real. Después del partido se marca si acertó.')
                        a1, a2, a3 = st.columns([1, 1, 2])
                        monto = a1.number_input('Unidades simuladas (0 = solo anotar)', min_value=0.0, value=0.0, step=1.0)
                        casa = a2.text_input('Casa / fuente de la cuota')
                        nota = a3.text_input('Nota (opcional)')
                        if st.form_submit_button('➕ Guardar en el registro virtual'):
                            try:
                                reg = pd.read_excel(REGISTRO, dtype={'event_id': str}) if os.path.exists(REGISTRO) else pd.DataFrame()
                                fila = {'event_id': elegido, 'fecha': r['hora_col'].strftime('%Y-%m-%d %H:%M'), 'liga': r['competicion'],
                                        'partido': r['partido'], 'mercado': mk, 'linea': ln, 'lado': lado, 'prob_modelo': round(p, 3),
                                        'cuota_justa': round(1 / p, 2), 'cuota_casa': cuota, 'hay_valor': 'SI' if ev > .05 else ('poco' if ev > 0 else 'NO'),
                                        'valor_esperado': round(ev, 3), 'monto': monto if monto > 0 else np.nan, 'casa': casa, 'resultado': 'Pendiente',
                                        'ganancia': np.nan, 'nota': nota}
                                reg = pd.concat([reg, pd.DataFrame([fila])], ignore_index=True)
                                guardar_registro(reg); st.success('Guardado en el registro virtual.')
                            except PermissionError:
                                st.error('El Excel del registro está abierto en otro programa. Ciérralo y vuelve a intentar.')

# ---------------------------------------------------------------- 2. predicciones y resultados
if seccion=="Predicciones y resultados":
    a = archivo()
    if a is None or a.empty:
        st.info('Aún no hay predicciones guardadas. Dale a "Actualizar y predecir" en el panel de la izquierda.')
    else:
        st.caption('Cada partido guarda la última predicción hecha **antes del pitazo**. El resultado se llena solo después del partido '
                   '(ligas, copas y supercopas) cuando corre el seguimiento; si falta algún dato, lo puedes anotar a mano abajo.')
        jug = a[a['estado'] == 'Jugado']
        pct = lambda x: '—' if pd.isna(x) else f'{x:.0%}'
        m = st.columns(4)
        m[0].metric('Predicciones guardadas', len(a))
        m[1].metric('Con resultado', len(jug))
        m[2].metric('Por jugar / esperando', int((a['estado'] != 'Jugado').sum()))
        m[3].metric('Acierto 1X2 (favorito)', pct(jug['acierto_1x2'].mean()), help=f'{int(jug["acierto_1x2"].notna().sum())} partidos')
        con_dato = [y for y in LINEA_PRINCIPAL if jug.get(f'acierto_{y}', pd.Series(dtype=float)).notna().any()] or ORIGINALES
        m2 = st.columns(len(con_dato))
        for col, y in zip(m2, con_dato):
            s_ = jug.get(f'acierto_{y}', pd.Series(dtype=float))
            col.metric(f'{CORTO[y]} (línea {LINEA_PRINCIPAL[y]:g})', pct(s_.mean()), help=f'Acierto en la línea principal · {int(s_.notna().sum())} partidos con este dato')

        f1, f2, f3, f4 = st.columns([1.1, 2, 1.4, 2.2])
        estado = f1.selectbox('Estado', ['Todos', 'Jugado', 'Esperando resultado', 'Pendiente'])
        comps = f2.multiselect('Competición', sorted(a['competicion'].dropna().unique()), placeholder='Todas')
        buscar = f3.text_input('Buscar equipo', placeholder='Ej: Liverpool')
        disponibles = [y for y in MERCADOS if f'{y}_total' in a and a[f'{y}_total'].notna().any()]
        ver_m = f4.multiselect('Mercados en la tabla', disponibles, default=[y for y in ORIGINALES if y in disponibles],
                               format_func=lambda y: NOMBRE[y], help='Pocos mercados a la vez para que la tabla no quede muy ancha.')
        v = a.copy()
        if estado != 'Todos': v = v[v['estado'] == estado]
        if comps: v = v[v['competicion'].isin(comps)]
        if buscar: v = v[v['partido'].str.contains(buscar, case=False, na=False)]
        v = v.sort_values('fecha_utc', ascending=False)

        def marca(x): return '' if pd.isna(x) else ('✅' if x == 1 else '❌')
        def num_txt(x): return '—' if pd.isna(x) else f'{x:g}'
        def pron(r):
            p = r[f'p_{r["pronostico_1x2"]}']
            txt = {'local': f'Gana {r["local"]}', 'empate': 'Empate', 'visita': f'Gana {r["visita"]}'}[r['pronostico_1x2']]
            return f'{txt} ({p:.0%})'
        tabla = pd.DataFrame({
            'Fecha': v['hora_col'].map(fecha_es), 'Competición': v['competicion'], 'Partido': v['partido'], 'Estado': v['estado'],
            'Pronóstico 1X2': v.apply(pron, axis=1),
            'Resultado': [f'{int(gl)}-{int(gv)}' if pd.notna(gl) and pd.notna(gv) else '—' for gl, gv in zip(v['r_goles_local'], v['r_goles_visita'])],
            '1X2': v['acierto_1x2'].map(marca)}, index=v.index)
        for y in ver_m:
            ln = LINEA_PRINCIPAL[y]; col = f'p_{y}_mas_{ln}'
            tabla[f'{CORTO[y]} esp / real'] = [('—' if pd.isna(e) else f'{e:.1f}') + f' / {num_txt(r_)}' for e, r_ in zip(v[f'{y}_total'], v.get(f'r_{y}', pd.Series(np.nan, index=v.index)))]
            if col in v:
                tabla[f'{CORTO[y]} {ln:g}'] = [(f'{"Más" if p >= .5 else "Menos"} ({max(p, 1 - p):.0%}) {marca(ok)}').strip() if pd.notna(p) else ''
                                            for p, ok in zip(v[col], v.get(f'acierto_{y}', pd.Series(np.nan, index=v.index)))]
        st.dataframe(tabla, hide_index=True, width='stretch', height=min(38 * (len(tabla) + 1) + 4, 600))
        st.caption(f'{len(tabla)} partidos. "esp / real" = lo que esperaba el modelo contra lo que pasó. '
                   'En la línea principal se muestra qué lado prefería el modelo, con qué seguridad, y si acertó.')

        d1, d2, _ = st.columns([1, 1, 3])
        d1.download_button('⬇️ Descargar en Excel', data=(lambda b: (tabla.to_excel(b, index=False, sheet_name='predicciones'), b.getvalue())[1])(io.BytesIO()),
                           file_name='predicciones_y_resultados.xlsx', width='stretch',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        crudo = v.reset_index()[['event_id', 'fecha_utc', 'competicion', 'local', 'visita', 'estado', 'p_local', 'p_empate', 'p_visita']
                                + [f'{y}_total' for y in MERCADOS if f'{y}_total' in v] + [c for c in v.columns if c.startswith('p_') and '_mas_' in c]
                                + [c for c in RCOLS if c in v] + ['acierto_1x2'] + [c for c in v.columns if c.startswith('acierto_') and c != 'acierto_1x2'] + ['generado']]
        d2.download_button('⬇️ Datos completos (CSV)', data=crudo.to_csv(index=False).encode('utf-8-sig'),
                           file_name='predicciones_y_resultados_completo.csv', mime='text/csv', width='stretch')

        with st.expander('✏️ Anotar o corregir un resultado a mano'):
            ahora = pd.Timestamp.now(tz='UTC')
            pas = a[a['fecha_utc'] < ahora].sort_values('fecha_utc', ascending=False)
            if pas.empty:
                st.caption('Todavía no hay partidos jugados con predicción guardada.')
            else:
                st.caption('Úsalo si un partido no trae resultado o estadísticas (pasa a veces en copas). '
                           'Lo que anotes aquí tiene prioridad sobre los datos descargados.')
                eid = st.selectbox('Partido', pas.index, format_func=lambda e: f"{fecha_es(pas.at[e, 'hora_col'], hora=False)} · "
                                   f"{pas.at[e, 'partido']} ({pas.at[e, 'competicion']}) · {pas.at[e, 'estado']}")
                r = pas.loc[eid]
                with st.form(f'manual_{eid}'):
                    campos = [('r_goles_local', f'Goles {r["local"]}'), ('r_goles_visita', f'Goles {r["visita"]}')] + \
                             [(f'r_{y}', f'{CORTO[y]} (total)') for y in MERCADOS if y != 'goles' and f'r_{y}' in r]
                    cols = st.columns(len(campos))
                    vals = {k: c.number_input(lab, min_value=0, step=1, value=None if pd.isna(r[k]) else int(r[k]), placeholder='—')
                            for c, (k, lab) in zip(cols, campos)}
                    if st.form_submit_button('💾 Guardar resultado', type='primary'):
                        man = leer_csv(MANUAL, dtype={'event_id': str})
                        man = pd.DataFrame(columns=['event_id']) if man is None else man[man['event_id'] != eid]
                        fila = {'event_id': eid, 'partido': r['partido'], **vals, 'anotado': datetime.now(COL_TZ).strftime('%Y-%m-%d %H:%M')}
                        pd.concat([man, pd.DataFrame([fila])], ignore_index=True).to_csv(MANUAL, index=False)
                        st.cache_data.clear(); st.success('Resultado guardado.'); st.rerun()

# ---------------------------------------------------------------- 2. registro de apuestas
if seccion=="Registro virtual":
    if not os.path.exists(REGISTRO):
        st.info('Todavía no hay registro virtual. Se crea al correr **Actualizar y predecir**, o al guardar una selección '
                'desde la calculadora del detalle de un partido.')
    else:
        reg = pd.read_excel(REGISTRO, dtype={'event_id': str})
        for c in ['cuota_casa', 'monto', 'prob_modelo', 'ganancia', 'cuota_justa']:
            reg[c] = pd.to_numeric(reg[c].astype(str).str.replace(',', '.'), errors='coerce')
        reg['linea'] = reg['linea'].map(lambda x: '' if pd.isna(x) or str(x).strip() in ('', 'nan') else str(x).replace(',', '.'))
        for c in ['casa', 'nota', 'hay_valor', 'resultado']:
            if c in reg: reg[c] = reg[c].astype(object).where(reg[c].notna(), '').astype(str).replace('nan', '')
        reg['valor_esperado'] = reg['prob_modelo'] * reg['cuota_casa'] - 1
        ap = reg[reg['monto'] > 0]; cerr = ap[ap['resultado'].isin(['Ganada', 'Perdida'])]
        st.info('**Registro virtual: seguimiento simulado, sin dinero real.** Las "unidades" son fichas de prueba para medir si las '
                'selecciones habrían rendido; la cuota teórica (1/probabilidad) no es una cuota real de ninguna casa.')
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric('Selecciones con unidades', len(ap)); c2.metric('Pendientes', int((ap['resultado'] == 'Pendiente').sum()))
        c3.metric('Acierto', f"{(cerr['resultado'] == 'Ganada').mean():.0%}" if len(cerr) else '—')
        gan = cerr['ganancia'].sum() if len(cerr) else 0
        c4.metric('Balance simulado', f"{gan:+,.1f} u")
        c5.metric('Rendimiento simulado', f"{gan / cerr['monto'].sum():+.1%}" if len(cerr) and cerr['monto'].sum() else '—')
        solo = st.radio('Mostrar', ['Partidos pendientes', 'Solo con unidades', 'Todo'], horizontal=True)
        vista = reg if solo == 'Todo' else (reg[reg['monto'] > 0] if solo == 'Solo con unidades' else reg[reg['resultado'].isin(['Pendiente', 'Sin prediccion'])])
        st.caption('Edita las columnas **Cuota anotada, Unidades, Casa y Nota** y dale Guardar. El resultado se marca solo después del partido.')
        NOMBRE_MERCADO = {**NOMBRE, 'corners_local': MK.nombre('corners', 'local'), 'corners_visita': MK.nombre('corners', 'visita'),
                          '1x2': 'Resultado (1X2)', 'ambos_marcan': 'Ambos marcan'}
        LADO = {'mas': 'Más', 'menos': 'Menos', 'si': 'Sí', 'no': 'No', 'local': 'Local', 'empate': 'Empate', 'visita': 'Visitante'}
        def legible(d):
            """Solo para mostrar: nombres en español (el Excel conserva las claves que usa el seguimiento)."""
            d = d.copy()
            d['mercado'] = d['mercado'].map(lambda x: NOMBRE_MERCADO.get(str(x).lower(), x))
            d['lado'] = d['lado'].map(lambda x: LADO.get(str(x).lower(), x))
            return d
        editado = st.data_editor(
            legible(vista), hide_index=True, width='stretch', height=480, key='editor',
            disabled=[c for c in vista.columns if c not in USUARIO],
            column_config={**ETIQ_REGISTRO,
                           'prob_modelo': st.column_config.ProgressColumn(ETIQ_REGISTRO['prob_modelo'], format='%.2f', min_value=0, max_value=1),
                           'valor_esperado': st.column_config.NumberColumn(ETIQ_REGISTRO['valor_esperado'], format='%.3f'),
                           'event_id': None})
        if st.button('💾 Guardar cambios en el registro', type='primary'):
            reg.loc[editado.index, USUARIO] = editado[USUARIO]
            reg['valor_esperado'] = (reg['prob_modelo'] * pd.to_numeric(reg['cuota_casa'], errors='coerce') - 1).round(3)
            reg['hay_valor'] = np.where(reg['valor_esperado'].isna(), '', np.where(reg['valor_esperado'] > .05, 'SI', np.where(reg['valor_esperado'] > 0, 'poco', 'NO')))
            try:
                guardar_registro(reg); st.success('Registro guardado.'); st.cache_data.clear()
            except PermissionError:
                st.error('El Excel del registro está abierto en otro programa. Ciérralo y vuelve a intentar.')
        con_valor = reg[(reg['resultado'] == 'Pendiente') & (reg['valor_esperado'] > 0)].sort_values('valor_esperado', ascending=False)
        if len(con_valor):
            st.subheader('Líneas pendientes con valor (según las cuotas anotadas)')
            st.dataframe(legible(con_valor)[['fecha', 'partido', 'mercado', 'linea', 'lado', 'prob_modelo', 'cuota_justa', 'cuota_casa', 'valor_esperado']],
                         hide_index=True, width='stretch', column_config=ETIQ_REGISTRO)
        if len(cerr):
            c = cerr.sort_values('fecha').assign(n=range(1, len(cerr) + 1)); c['acumulado'] = c['ganancia'].cumsum()
            st.subheader('Balance simulado acumulado')
            st.altair_chart(alt.Chart(c).mark_line(point=True).encode(x=alt.X('n:Q', title='Selección #', axis=alt.Axis(format='d', tickMinStep=1)), y=alt.Y('acumulado:Q', title='Unidades'),
                            tooltip=['partido', 'mercado', 'linea', 'lado', 'cuota_casa', 'resultado', 'ganancia']).properties(height=260),
                            width='stretch')

# ---------------------------------------------------------------- 3. seguimiento
if seccion=="Seguimiento":
    # ---- evolucion del porcentaje de acierto, ejecucion por ejecucion
    st.subheader('Porcentaje de acierto por ejecución')
    hm = leer_csv(os.path.join(PRED, 'historial_metricas.csv'))
    if hm is None or hm.empty:
        st.info('Cada vez que corre el seguimiento (automático o con los botones) se guarda aquí el porcentaje de acierto, '
                'para comparar una ejecución con otra. Todavía no hay ninguna registrada.')
    else:
        hm = hm.reset_index(drop=True)
        hm['etiqueta'] = hm['fecha'] + ' · ' + hm['tipo'].str.capitalize()
        hm['n'] = [f'#{k + 1}' for k in range(len(hm))]
        METR = [('real_acierto_eventos', 'Real: todos los mercados'), ('real_acierto_1x2', 'Real: 1X2')] + \
               [(f'real_acierto_{y}', f'Real: {NOMBRE[y].lower()}') for y in MERCADOS] + \
               [('bt_acierto_eventos', 'Backtest: todos los mercados')] + [(f'bt_acierto_{y}', f'Backtest: {NOMBRE[y].lower()}') for y in MERCADOS]
        METR = [(c, n) for c, n in METR if c in hm]
        i_ult = len(hm) - 1
        opciones = list(range(i_ult - 1, -1, -1))
        c1, c2 = st.columns([2, 3])
        c1.markdown(f'**Última ejecución:** {hm.at[i_ult, "etiqueta"]}  \n'
                    f'Partidos reales evaluados: {int(hm.at[i_ult, "partidos_evaluados"]) if pd.notna(hm.at[i_ult, "partidos_evaluados"]) else 0}')
        j = c2.selectbox('Comparar con', opciones, format_func=lambda k: ('Ejecución anterior · ' if k == i_ult - 1 else '') + hm.at[k, 'etiqueta'],
                         disabled=not opciones, placeholder='Solo hay una ejecución') if opciones else None

        def pts(c, k):
            a, b = hm.at[i_ult, c], (hm.at[k, c] if k is not None else np.nan)
            if pd.isna(a) or pd.isna(b) or abs(a - b) < 0.0005: return None
            return f'{(a - b) * 100:+.1f} pts'
        for fila_m in (METR[:6], METR[6:]):
            if not fila_m: continue
            cols = st.columns(6)
            for col, (c, n) in zip(cols, fila_m):
                v_ = hm.at[i_ult, c]
                col.metric(n, '—' if pd.isna(v_) else f'{v_:.1%}', pts(c, j))
        st.caption('El cambio está en **puntos porcentuales** frente a la ejecución elegida (verde = mejoró; sin flecha = igual). '
                   '"Real" = partidos ya jugados que el modelo predijo antes del pitazo (acierto en todas las líneas de cada mercado). '
                   '"Backtest" = prueba sobre temporadas pasadas: solo cambia cuando se reentrena el modelo.')

        # tabla: cada ejecucion con su cambio frente a la anterior
        tabla_m = pd.DataFrame({'#': hm['n'], 'Ejecución': hm['fecha'], 'Tipo': hm['tipo'].str.capitalize(),
                                'Partidos evaluados': hm.get('partidos_evaluados', pd.Series(np.nan, index=hm.index)).fillna(0).astype(int)})
        for c, n in METR:
            dif = hm[c].diff() * 100
            tabla_m[n] = [('—' if pd.isna(v_) else f'{v_:.1%}') + ('' if pd.isna(d_) or abs(d_) < 0.05 else f' ({d_:+.1f})')
                          for v_, d_ in zip(hm[c], dif)]
        with st.expander(f'Historial de las {len(hm)} ejecuciones (entre paréntesis: cambio en puntos frente a la anterior)'):
            st.dataframe(tabla_m.iloc[::-1], hide_index=True, width='stretch')
        if len(hm) > 1:
            elegir = st.multiselect('Ver en la gráfica', [n for _, n in METR], default=[n for c, n in METR if c in ('real_acierto_eventos', 'bt_acierto_eventos')])
            larga = hm.melt(id_vars=['n', 'etiqueta'], value_vars=[c for c, n in METR if n in elegir], var_name='m', value_name='acierto').dropna()
            larga['Métrica'] = larga['m'].map(dict(METR))
            st.altair_chart(alt.Chart(larga).mark_line(point=True).encode(
                x=alt.X('n:N', sort=None, title='Ejecución', axis=alt.Axis(labelAngle=0)),
                y=alt.Y('acierto:Q', title='Acierto', axis=alt.Axis(format='%'), scale=alt.Scale(zero=False)),
                color=alt.Color('Métrica:N', legend=alt.Legend(orient='bottom', title=None)),
                tooltip=['etiqueta', 'Métrica', alt.Tooltip('acierto:Q', format='.1%')]).properties(height=300), width='stretch')
    st.divider()
    st.subheader('Detalle de los partidos evaluados')
    arch_ = archivo()
    if arch_ is None:
        st.info('Aún no hay datos suficientes para el seguimiento.')
    else:
        ev = arch_[arch_['estado'] == 'Jugado'].rename(columns={'r_goles_local': 'r_gl', 'r_goles_visita': 'r_gv'})
        if ev.empty:
            st.info('Todavía no se ha jugado ningún partido con predicción guardada. Vuelve después de la jornada.')
        else:
            filas = []
            for eid, r in ev.iterrows():
                for y in MERCADOS:
                    for ln in LINEAS_DEF[y]:
                        col = f'p_{y}_mas_{ln}'
                        if col in r and pd.notna(r[col]) and pd.notna(r[f'r_{y}']):
                            filas.append({'mercado': NOMBRE[y], 'p': r[col], 'paso': int(r[f'r_{y}'] > ln)})
            lin = pd.DataFrame(filas)
            lin['acierto'] = ((lin['p'] >= .5) == (lin['paso'] == 1)).astype(int)
            lin['seguro'] = (lin['p'] >= .65) | (lin['p'] <= .35)
            st.metric('Partidos evaluados', len(ev))
            res = lin.groupby('mercado').agg(acierto=('acierto', 'mean'), seguro=('acierto', lambda s: s[lin.loc[s.index, 'seguro']].mean()),
                                             casos_seguros=('seguro', 'sum')).reset_index()
            cols = st.columns(len(res))
            for col, (_, r) in zip(cols, res.iterrows()):
                col.metric(r['mercado'], f"{r['acierto']:.0%}", f"seguro: {r['seguro']:.0%} ({int(r['casos_seguros'])})" if pd.notna(r['seguro']) else None,
                           delta_color='off')
            if len(ev) < 100: st.caption(f'Con {len(ev)} partidos los porcentajes todavía se mueven mucho; desde ~200 son confiables.')
            g1, g2 = st.columns(2)
            lin['franja'] = pd.cut(lin['p'], [0, .2, .35, .5, .65, .8, 1])
            cal = lin.groupby('franja', observed=True).agg(predicho=('p', 'mean'), real=('paso', 'mean'), casos=('paso', 'size')).reset_index(drop=True)
            diag = alt.Chart(pd.DataFrame({'x': [0, 1], 'y': [0, 1]})).mark_line(strokeDash=[4, 4], color='gray').encode(x='x', y='y')
            pts = alt.Chart(cal).mark_line(point=True).encode(x=alt.X('predicho:Q', title='Probabilidad del modelo', scale=alt.Scale(domain=[0, 1])),
                                                            y=alt.Y('real:Q', title='Frecuencia real', scale=alt.Scale(domain=[0, 1])),
                                                            tooltip=['predicho', 'real', 'casos'])
            g1.markdown('**Calibración** (cuanto más cerca de la diagonal, mejor)')
            g1.altair_chart((diag + pts).properties(height=300), width='stretch')
            g2.markdown('**Últimos partidos: esperado vs real**')
            ult_p = ev.sort_values('fecha_utc', ascending=False).head(15)
            g2.dataframe(pd.DataFrame({'Partido': ult_p['partido'], 'Marcador': ult_p['r_gl'].astype(int).astype(str) + '-' + ult_p['r_gv'].astype(int).astype(str),
                                       'Córners (esp/real)': ult_p['corners_total'].round(1).astype(str) + ' / ' + ult_p['r_corners'].map(lambda x: '—' if pd.isna(x) else f'{x:g}'),
                                       'Amarillas': ult_p['amarillas_total'].round(1).astype(str) + ' / ' + ult_p['r_amarillas'].map(lambda x: '—' if pd.isna(x) else f'{x:g}'),
                                       'Faltas': ult_p['faltas_total'].round(1).astype(str) + ' / ' + ult_p['r_faltas'].map(lambda x: '—' if pd.isna(x) else f'{x:g}')}),
                         hide_index=True, width='stretch', height=300)

# ---------------------------------------------------------------- 4. el modelo
if seccion=="El modelo":
    bt = leer_csv(os.path.join(MODELOS, 'backtest_eventos.csv'), low_memory=False)
    if bt is None: bt = leer_csv(os.path.join(DATOS, 'backtest_eventos.csv'), low_memory=False)
    if bt is None:
        st.info('No hay backtest todavía. Dale **Reentrenar modelos** (o corre el cuaderno 6).')
    else:
        cfg = config_modelo()
        def ll(p, y):
            p = np.clip(p, 1e-4, 1 - 1e-4); return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
        bloques = [(y, NOMBRE[y], cfg.get('lineas', LINEAS_DEF)[y]) for y in mercados_activos()]
        for y, lns in cfg.get('lineas_equipo', {}).items():
            bloques += [(f'{y}_{l}', MK.nombre(y, l), lns) for l in ('local', 'visita')]
        f1, f2 = st.columns([3, 2])
        ver = f1.multiselect('Mercados', [b[0] for b in bloques], format_func=lambda k: dict((b[0], b[1]) for b in bloques)[k], placeholder='Todos')
        ligas = sorted(bt['liga'].dropna().unique())
        liga_sel = f2.selectbox('Liga', ['Todas'] + ligas)
        d_bt = bt if liga_sel == 'Todas' else bt[bt['liga'] == liga_sel]
        filas = []
        for y, titulo, lineas in bloques:
            if ver and y not in ver: continue
            for ln in lineas:
                cf, cs, cr = f'final_p_{y}_mas_{ln}', f'simple_p_{y}_mas_{ln}', f'real_{y}_total'
                if not {cf, cs, cr}.issubset(d_bt.columns): continue
                d = d_bt.dropna(subset=[cf, cs, cr])
                if d.empty: continue
                yy = (d[cr] > ln).astype(int); pf = d[cf]
                acc = ((pf >= .5) == (yy == 1)); seg = (pf >= .65) | (pf <= .35)
                filas.append({'Mercado': titulo, 'Línea': f'{ln:g}', 'Pasa en la realidad': f'{yy.mean():.0%}', 'Acierto': acc.mean() * 100,
                              'Acierto cuando está seguro': acc[seg].mean() * 100, 'Casos seguros': f'{seg.mean():.0%}',
                              'Mejora vs modelo simple': f"{(ll(d[cs], yy) - ll(pf, yy)) / ll(d[cs], yy):+.1%}",
                              'Estado de validación': I.validacion_seleccion(cfg, None if liga_sel == 'Todas' else liga_sel, y, ln),
                              'Partidos': len(d)})
        t = pd.DataFrame(filas)
        n_bt = f"{bt['id_partido'].nunique():,}".replace(',', '.')
        st.markdown(f"**Backtest:** {n_bt} partidos desde {pd.to_datetime(bt['Date']).min():%Y}, "
                    f"prediciendo cada jornada solo con lo que se sabía antes.")
        if t.empty:
            st.info('El backtest no tiene esos mercados. Reentrena para generarlos.')
        else:
            st.dataframe(t, hide_index=True, width='stretch', height=min(35 * (len(t) + 1) + 3, 640), column_config={
                'Mercado': st.column_config.TextColumn(width=165), 'Línea': st.column_config.TextColumn(width=50),
                'Pasa en la realidad': st.column_config.TextColumn('Pasa', width=55, help='Frecuencia real de "más de la línea".'),
                'Acierto': st.column_config.ProgressColumn(format='%.0f%%', min_value=0, max_value=100, width=110),
                'Acierto cuando está seguro': st.column_config.ProgressColumn('Acierto si está seguro', format='%.0f%%', min_value=0, max_value=100, width=125),
                'Casos seguros': st.column_config.TextColumn(width=70), 'Mejora vs modelo simple': st.column_config.TextColumn('Mejora vs simple', width=80),
                'Estado de validación': st.column_config.TextColumn(width=190), 'Partidos': st.column_config.NumberColumn(width=70)})
            st.download_button('⬇️ Descargar tabla (CSV)', t.to_csv(index=False).encode('utf-8-sig'), 'backtest_por_linea.csv', 'text/csv')
        st.caption('Acierto = el lado que el modelo considera más probable fue el que pasó. "Seguro" = el modelo le da 65% o más a un lado. '
                   'Validado = mejora al menos 1 % frente a la frecuencia histórica de la línea. '
                   'Recuerda: acertar no basta; solo hay ganancia si la cuota paga más que la cuota teórica.')
        por_liga = bt.groupby('liga').size().rename('Partidos en el backtest').reset_index().rename(columns={'liga': 'Liga'})
        st.dataframe(por_liga, hide_index=True)
        st.page_link('pages/05_Validacion_del_modelo.py', label='Ver calibración, evolución y comparación de modelos', icon='✅')
