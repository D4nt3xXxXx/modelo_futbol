"""Centro de control: estado del sistema de un vistazo (documento maestro, sección 11)."""
import os
import subprocess
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

PROY = os.environ.get('MODELO_PROY', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROY not in sys.path:
    sys.path.insert(0, PROY)
import interfaz as I  # noqa: E402

st.set_page_config(page_title='Centro de control', page_icon='🛰️', layout='wide')
import navegacion; navegacion.barra()  # noqa: E402
st.markdown("""<style>.block-container {padding-top: 3.2rem; max-width: 1400px;}
div[data-testid="stMetricValue"] {font-size: 1.45rem;}</style>""", unsafe_allow_html=True)

HORARIO = {'prediccion': ('Predicción', 'cada 3 h desde las 2:00 a. m.'),
           'seguimiento': ('Seguimiento', 'todos los días 11:00 p. m.'),
           'cierre': ('Auditoría y respaldo', 'todos los días 11:40 p. m.'),
           'reentrenar': ('Reentrenamiento', 'lunes 3:30 a. m.')}
ESTADO_TAREA = {'ok': '✅ Correcta', 'error': '❌ Con error', 'saltada': '⏭️ Saltada (otra seguía corriendo)'}


@st.cache_data(ttl=60, show_spinner='Revisando el estado del sistema...')
def cargar(_marca):
    return I.centro_control(PROY)


def tareas_windows():
    """Tareas instaladas en el Programador de tareas (solo Windows)."""
    if os.name != 'nt':
        return None
    try:
        out = subprocess.run(['schtasks', '/Query', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=15).stdout
    except Exception:
        return None
    return [l.split('","')[0].strip('"') for l in out.splitlines() if '\\ModeloFutbol\\' in l]


st.title('🛰️ Centro de control')
c_tit, c_btn = st.columns([5, 1])
c_tit.caption('Estado de los datos, el modelo y las tareas automáticas. Se actualiza solo cada minuto.')
if c_btn.button('↻ Revisar ahora', width='stretch'):
    st.cache_data.clear()
r = cargar(datetime.now().strftime('%Y%m%d%H%M'))
ahora = datetime.now()

# ---------------------------------------------------------------- indicadores principales
m = st.columns(5)
m[0].metric('Última predicción', I.hace(r['ultima_prediccion'], ahora), help=I.fecha_es(r['ultima_prediccion']))
nd = r['partidos_disponibles']
m[1].metric('Partidos disponibles (7 días)', '—' if nd is None else nd, help='Partidos del calendario de ESPN en los próximos 7 días.')
m[2].metric('Partidos procesados', '—' if nd is None else r['partidos_procesados'], help='Con predicción guardada.')
m[3].metric('Partidos pendientes', '—' if nd is None else r['partidos_pendientes'],
            help='En el calendario pero sin predicción (equipos sin historial suficiente o aún sin procesar).')
m[4].metric('Modelos activos', r['modelos_activos'], help='Un XGBoost por mercado (por equipo y total) más Dixon-Coles para el resultado.')
m = st.columns(5)
m[0].metric('Versión del motor', r['version_motor'], help=r['motivo_version'] or None)
m[1].metric('Mercados · líneas', f"{r['mercados']} · {r['lineas']}")
m[2].metric('Líneas validadas', f"{r['lineas_validadas']} de {r['lineas_evaluadas']}" if r['lineas_evaluadas'] else '—',
            help='Mejoran al menos 1 % frente a la frecuencia histórica en el backtest.')
m[3].metric('Cobertura de estadísticas', '—' if r['cobertura'] is None else f"{r['cobertura']:.0%}",
            help=f"Partidos de la temporada {r.get('cobertura_temporada', '')} con estadísticas completas de ESPN.")
m[4].metric('Último respaldo', I.hace(r['ultimo_respaldo'], ahora), help=f"{r['respaldos']} respaldos guardados")
st.caption(f"Versión del código: {r['version_codigo']} · Versión del dataset: {r['dataset']}")

# ---------------------------------------------------------------- alertas
st.subheader('Alertas')
if not r['alertas']:
    st.success('Sin alertas: datos, modelo y tareas en orden.')
for nivel, texto in r['alertas']:
    (st.error if nivel == 'grave' else st.warning)(texto)

# ---------------------------------------------------------------- fuentes y tareas
c1, c2 = st.columns(2)
with c1:
    st.subheader('Fuentes de información')
    f = r['fuentes'].copy()
    icono = {'ok': '✅ Al día', 'desactualizada': '⚠️ Desactualizada', 'sin datos': '❌ Sin datos',
             'configurada': '✅ Clave configurada', 'sin clave': '— Sin clave (opcional)'}
    f['Estado'] = f['Estado'].map(icono).fillna(f['Estado'])
    f['Último partido'] = f['Último partido'].map(lambda t: I.fecha_es(t, hora=False) if t is not None and pd.notna(t) else '—')
    f['Actualizado'] = f['Actualizado'].map(lambda t: I.hace(t, ahora) if t is not None and pd.notna(t) else '—')
    st.dataframe(f, hide_index=True, width='stretch')
    st.caption('Las claves de API se leen de variables de entorno; nunca se guardan en el proyecto.')
with c2:
    st.subheader('Tareas automáticas')
    t = r['tareas']
    filas = []
    for clave, (nombre, horario) in HORARIO.items():
        if clave in t.index:
            x = t.loc[clave]
            inicio = pd.Timestamp(x['inicio'])
            filas.append({'Tarea': nombre, 'Horario': horario, 'Última vez': f"{I.fecha_es(inicio)} ({I.hace(inicio, ahora)})",
                          'Resultado': ESTADO_TAREA.get(x['estado'], x['estado']), 'Duración': f"{int(x['segundos']) // 60} min {int(x['segundos']) % 60} s"})
        else:
            filas.append({'Tarea': nombre, 'Horario': horario, 'Última vez': 'todavía no ha corrido', 'Resultado': '—', 'Duración': '—'})
    st.dataframe(pd.DataFrame(filas), hide_index=True, width='stretch')
    inst = tareas_windows()
    if inst is not None:
        if inst:
            st.caption(f'Instaladas en Windows: {len(inst)} tareas en la carpeta ModeloFutbol.')
        else:
            st.warning('Las tareas automáticas no están instaladas. Corre **instalar_tareas.bat** (doble clic) una vez.')
    st.caption('Si el computador estaba apagado a la hora, la tarea corre al encenderlo.')

# ---------------------------------------------------------------- pendientes, auditoría y respaldos
if r['partidos_pendientes']:
    with st.expander(f"Partidos sin predicción ({r['partidos_pendientes']})"):
        p = r['pendientes'].copy()
        p['Fecha (Colombia)'] = p['fecha_utc'].dt.tz_convert('America/Bogota').map(I.fecha_es)
        st.dataframe(p.rename(columns={'liga': 'Competición', 'local': 'Local', 'visita': 'Visitante'})[
            ['Fecha (Colombia)', 'Competición', 'Local', 'Visitante']], hide_index=True, width='stretch')
        st.caption('Suelen ser partidos con un equipo sin historial en nuestras ligas (copas o recién ascendidos) '
                   'o que se agregaron al calendario después de la última predicción.')
aud = r['auditoria']
with st.expander('Última auditoría de integridad' + (f" · {aud['fecha']} · {aud['estado'].upper()}" if aud else ' · todavía no se ha corrido')):
    if aud:
        icono = {'ok': '✅', 'aviso': '⚠️', 'grave': '❌'}
        st.dataframe(pd.DataFrame([{'': icono[i['nivel']], 'Revisión': i['tema'], 'Detalle': i['detalle']} for i in aud['items']]),
                     hide_index=True, width='stretch')
    else:
        st.caption('Corre cierre_diario.bat o espera a la tarea de las 11:40 p. m.')
st.caption(f"Respaldos: {r['respaldos']} en la carpeta respaldos (se conservan 14 diarios y 8 semanales). "
           'Para volver a uno: `python respaldo.py --listar` y `python respaldo.py --restaurar ARCHIVO`.')
