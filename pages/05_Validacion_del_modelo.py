"""Validación del modelo de producción (documento maestro, Bloque 8)."""
import json
import os
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import mercados as MK
import validacion as V

st.set_page_config(page_title="Validación del modelo", page_icon="📏", layout="wide")
import navegacion; navegacion.barra()  # noqa: E402
st.title("Validación del modelo")
st.caption("BACKTEST CRONOLÓGICO · PREDICCIONES REALES ANTES DEL PARTIDO · COMPARACIÓN CON MODELOS BÁSICOS")


def nombre_mercado(k):
    if k.endswith(('_local', '_visita')) and k.rsplit('_', 1)[0] in MK.MERCADOS:
        y, lado = k.rsplit('_', 1)
        return MK.nombre(y, lado)
    return MK.nombre(k) if k in MK.MERCADOS else k


ORDEN = list(MK.MERCADOS)


def orden_mercado(k):
    base, lado = (k.rsplit('_', 1) + [''])[:2] if k.endswith(('_local', '_visita')) else (k, '')
    return (ORDEN.index(base) if base in ORDEN else 99, lado)


def en_porcentaje(t, cols):
    """Pasa columnas de proporción a puntos porcentuales con un decimal (formato uniforme en las tablas)."""
    t = t.copy()
    for c in cols:
        if c in t:
            t[c] = t[c] * 100
    return t


def pct(x, signo=False):
    if x is None or not np.isfinite(x):
        return "—"
    return f"{x:+.1%}" if signo else f"{x:.1%}"


@st.cache_data(show_spinner="Leyendo el backtest…", ttl=300)
def cargar_backtest(ruta, mtime):
    bt = pd.read_csv(ruta)
    return V.largo_backtest(bt, 'final'), V.largo_backtest(bt, 'simple'), bt


@st.cache_data(show_spinner=False, ttl=300)
def cargar_real(ruta, mtime):
    return V.largo_predicciones(pd.read_csv(ruta, dtype={'event_id': str}))


@st.cache_data(show_spinner="Calculando métricas…", ttl=300)
def tabla(final, simple, por):
    return V.metricas(final, por=por, d_simple=simple)


versiones = V.versiones_guardadas(str(ROOT))
if 'activo' not in versiones:
    st.warning("Todavía no hay backtest del modelo. Corre el reentrenamiento (cuaderno 06) desde la página principal.")
    st.stop()
ruta_bt = versiones['activo']
final, simple, bt = cargar_backtest(ruta_bt, os.path.getmtime(ruta_bt))
ruta_real = ROOT / 'predicciones' / 'predicciones_y_resultados.csv'
real = cargar_real(str(ruta_real), os.path.getmtime(ruta_real)) if ruta_real.exists() else pd.DataFrame()
version = {}
if (ROOT / 'modelos' / 'version.json').exists():
    version = json.loads((ROOT / 'modelos' / 'version.json').read_text(encoding='utf-8'))

# ---------------------------------------------------------------- resumen
por_linea = tabla(final, simple, ('mercado', 'linea'))
global_ = tabla(final, simple, ())
det = V.deterioro(real, final) if len(real) else {'estado': 'sin datos', 'partidos': 0}
estados = por_linea['estado'].value_counts()
a, b, c, d, e = st.columns(5)
a.metric("Líneas validadas", f"{estados.get('validado', 0)} de {len(por_linea)}",
         help="Mejoran al menos 1% el log loss de la frecuencia histórica de la línea, con 300 partidos o más.")
b.metric("Acierto (backtest)", pct(global_['acierto'].iloc[0]), help="Lado con probabilidad ≥ 50%, todas las líneas.")
c.metric("Mejora vs frecuencia", pct(global_['mejora_vs_frecuencia'].iloc[0], True), help="Log loss del modelo frente a la frecuencia histórica.")
d.metric("Mejora vs modelo simple", pct(global_['mejora_vs_simple'].iloc[0], True), help="Log loss frente a los promedios de los últimos 20 partidos.")
e.metric("Calibración (ECE)", f"{global_['ece'].iloc[0]:.3f}", help="Diferencia media entre la probabilidad dicha y lo que pasó. Menor es mejor.")
texto_det = {'deterioro': ('error', '⚠️ Deterioro: con partidos nuevos el modelo rinde peor que en su backtest.'),
             'en línea con el backtest': ('success', '✅ Con partidos nuevos el modelo rinde como en su backtest.'),
             'mejor que el backtest': ('success', '✅ Con partidos nuevos el modelo rinde mejor que en su backtest.'),
             'muestra insuficiente': ('info', 'ℹ️ Todavía hay pocos partidos reales para medir deterioro (mínimo 50).'),
             'sin datos': ('info', 'ℹ️ Aún no hay partidos jugados con predicción guardada antes del pitazo.')}
tipo, msg = texto_det.get(det['estado'], ('info', det['estado']))
if det['partidos']:
    lo, hi = det['intervalo']
    msg += f" {det['partidos']} partidos reales · log loss {pct(det['diferencia'], True)} frente al backtest (intervalo 90%: {pct(lo, True)} a {pct(hi, True)})."
getattr(st, tipo)(msg)
fechas = pd.to_datetime(bt['Date'])
st.caption(f"Modelo activo: {version.get('version', 'anterior al sistema de versiones')} · backtest de {len(bt):,} partidos "
           f"({fechas.min():%d/%m/%Y} a {fechas.max():%d/%m/%Y}), cada temporada predicha con modelos entrenados solo con las anteriores.")

vista = st.radio("Vista", ["Por mercado y línea", "Calibración", "Evolución y deterioro", "Comparar modelos"], horizontal=True,
                 label_visibility="collapsed")

# ---------------------------------------------------------------- por mercado y línea
if vista == "Por mercado y línea":
    ligas = ["Todas"] + sorted(final['liga'].dropna().unique())
    mercados_disp = sorted(final['mercado'].unique(), key=orden_mercado)
    f1, f2, f3 = st.columns([1, 3, 1.4])
    liga = f1.selectbox("Liga", ligas)
    elegidos = f2.multiselect("Mercados", mercados_disp, default=mercados_disp, format_func=nombre_mercado)
    agrupar = f3.radio("Detalle", ["Por línea", "Por mercado"], horizontal=True)
    fx, sx = final, simple
    if liga != "Todas":
        fx, sx = final[final['liga'] == liga], simple[simple['liga'] == liga]
    fx, sx = fx[fx['mercado'].isin(elegidos)], sx[sx['mercado'].isin(elegidos)]
    if fx.empty:
        st.info("Elige al menos un mercado.")
        st.stop()
    por = ('mercado', 'linea') if agrupar == "Por línea" else ('mercado',)
    t = tabla(fx, sx, por).copy()
    t = t.iloc[sorted(range(len(t)), key=lambda i: (orden_mercado(t['mercado'].iloc[i]), t['linea'].iloc[i] if 'linea' in t else 0))]
    t = en_porcentaje(t, ['frecuencia_real', 'acierto', 'mejora_vs_frecuencia', 'mejora_vs_simple'])
    t.insert(0, 'Mercado', t.pop('mercado').map(nombre_mercado))
    mae = V.error_cantidades(bt[bt['liga'] == liga] if liga != "Todas" else bt)
    if agrupar == "Por mercado" and len(mae):
        m_final = mae['mae']['final'].rename(index=nombre_mercado)
        t['Error medio (cantidad)'] = t['Mercado'].map(m_final)
    cols = {'Mercado': st.column_config.TextColumn("Mercado", width="medium"),
            'linea': st.column_config.NumberColumn("Línea", format="%.1f", width="small"),
            'partidos': st.column_config.NumberColumn("Partidos", format="%d", width="small"),
            'frecuencia_real': st.column_config.NumberColumn("Pasó MÁS", format="%.1f%%", width="small",
                                                             help="Porcentaje de partidos que superaron la línea"),
            'acierto': st.column_config.NumberColumn("Acierto", format="%.1f%%", width="small"),
            'brier': st.column_config.NumberColumn("Brier", format="%.3f", width="small"),
            'log_loss': st.column_config.NumberColumn("Log loss", format="%.3f", width="small"),
            'mejora_vs_frecuencia': st.column_config.NumberColumn("vs frecuencia", format="%+.1f%%",
                                                                  help="Mejora del log loss frente a la frecuencia histórica"),
            'mejora_vs_simple': st.column_config.NumberColumn("vs simple", format="%+.1f%%", width="small",
                                                              help="Mejora del log loss frente al modelo simple"),
            'ece': st.column_config.NumberColumn("ECE", format="%.3f", width="small", help="Error de calibración (menor es mejor)"),
            'estado': st.column_config.TextColumn("Estado", width="medium"),
            'Error medio (cantidad)': st.column_config.NumberColumn("Error medio", format="%.2f", width="small",
                                                                    help="Diferencia absoluta media entre la cantidad esperada y la real")}
    mostrar = [c for c in ['Mercado', 'linea', 'partidos', 'frecuencia_real', 'acierto', 'brier', 'log_loss',
                           'mejora_vs_frecuencia', 'mejora_vs_simple', 'ece', 'estado', 'Error medio (cantidad)'] if c in t]
    if agrupar == "Por mercado":
        mostrar.remove('estado')
    st.dataframe(t[mostrar], hide_index=True, width='stretch', column_config=cols,
                 height=min(38 * (len(t) + 1) + 4, 700))
    st.caption("Acierto: el lado con probabilidad ≥ 50% coincidió con lo que pasó. Brier y log loss: menor es mejor. "
               "Frecuencia histórica: la proporción de partidos anteriores de la liga que pasaron la línea. "
               "Estado: validado (mejora ≥ 1% sobre la frecuencia), marginal (mejora < 1%), o no supera la frecuencia.")
    # Resultado (1X2): tres resultados, se mide aparte (acierto = resultado más probable)
    r_bt = V.largo_1x2_backtest(bt[bt['liga'] == liga] if liga != "Todas" else bt)
    if len(r_bt):
        st.subheader("Resultado (1X2)")
        filas_1x2 = [V.metricas_1x2(r_bt, por=('liga',) if liga == "Todas" else ())]
        mk = V.largo_1x2_backtest(bt[bt['liga'] == liga] if liga != "Todas" else bt, 'mercado')
        t1 = filas_1x2[0]
        if liga != "Todas":
            t1.insert(0, 'liga', liga)
        t1.insert(0, 'Modelo', 'Producción')
        if len(mk):
            comun = mk[['fecha', 'local', 'visita']].merge(r_bt[['fecha', 'local', 'visita']])
            tm = V.metricas_1x2(mk.merge(comun), por=('liga',) if liga == "Todas" else ())
            tp_ = V.metricas_1x2(r_bt.merge(comun), por=('liga',) if liga == "Todas" else ())
            if liga != "Todas":
                tm.insert(0, 'liga', liga); tp_.insert(0, 'liga', liga)
            tm.insert(0, 'Modelo', 'Casas de apuestas (cierre)'); tp_.insert(0, 'Modelo', 'Producción')
            t1 = pd.concat([tp_, tm], ignore_index=True).sort_values(['liga', 'Modelo'], ascending=[True, False])
        t1 = en_porcentaje(t1, ['acierto', 'local_real', 'empate_real', 'visita_real', 'mejora_vs_frecuencia'])
        st.dataframe(t1[['Modelo', 'liga', 'partidos', 'acierto', 'brier', 'log_loss', 'mejora_vs_frecuencia', 'ece']],
                     hide_index=True, width='stretch', column_config={
                         'liga': 'Liga', 'partidos': st.column_config.NumberColumn("Partidos", format="%d"),
                         'acierto': st.column_config.NumberColumn("Acierto", format="%.1f%%"),
                         'brier': st.column_config.NumberColumn("Brier", format="%.3f"),
                         'log_loss': st.column_config.NumberColumn("Log loss", format="%.4f"),
                         'mejora_vs_frecuencia': st.column_config.NumberColumn("vs frecuencia", format="%+.1f%%"),
                         'ece': st.column_config.NumberColumn("ECE", format="%.3f")})
        st.caption("Acierto: el resultado más probable fue el que pasó. Las casas de apuestas al cierre son la referencia más exigente: "
                   "con su margen quitado, son el mejor pronóstico público disponible.")
    if len(mae):
        with st.expander("Error en las cantidades esperadas (goles, córners, tarjetas, faltas, remates)"):
            m = mae.copy()
            m.index = [nombre_mercado(i) for i in m.index]
            m.columns = [f"{'Error medio' if a == 'mae' else 'Sesgo'} · {dict(final='final', simple='simple', pred='XGBoost')[b]}" for a, b in m.columns]
            st.dataframe(m, width='stretch')
            st.caption("Sesgo positivo: el modelo espera más de lo que pasa. Error medio: diferencia absoluta promedio por partido.")

# ---------------------------------------------------------------- calibración
elif vista == "Calibración":
    f1, f2, f3 = st.columns(3)
    mercados_disp = sorted(final['mercado'].unique())
    m_sel = f1.selectbox("Mercado", ["Todos"] + mercados_disp, format_func=lambda k: "Todos" if k == "Todos" else nombre_mercado(k))
    lineas = sorted(final.loc[final['mercado'] == m_sel, 'linea'].unique()) if m_sel != "Todos" else []
    l_sel = f2.selectbox("Línea", ["Todas"] + lineas, format_func=lambda x: x if x == "Todas" else f"{x:g}")
    liga = f3.selectbox("Liga", ["Todas"] + sorted(final['liga'].dropna().unique()), key="liga_cal")
    d = final
    if m_sel != "Todos":
        d = d[d['mercado'] == m_sel]
    if l_sel != "Todas":
        d = d[d['linea'] == l_sel]
    if liga != "Todas":
        d = d[d['liga'] == liga]
    cal = V.calibracion(d)
    base = alt.Chart(pd.DataFrame({'x': [0, 1], 'y': [0, 1]})).mark_line(strokeDash=[4, 4], color='#888').encode(x='x', y='y')
    banda = alt.Chart(cal).mark_rule(strokeWidth=2, opacity=.5).encode(
        x=alt.X('prob_media:Q', scale=alt.Scale(domain=[0, 1])), y='frecuencia_min:Q', y2='frecuencia_max:Q')
    puntos = alt.Chart(cal).mark_circle(color='#2e86de').encode(
        x=alt.X('prob_media:Q', title='Probabilidad que dio el modelo', axis=alt.Axis(format='%'), scale=alt.Scale(domain=[0, 1])),
        y=alt.Y('frecuencia_real:Q', title='Frecuencia con que pasó', axis=alt.Axis(format='%'), scale=alt.Scale(domain=[0, 1])),
        size=alt.Size('partidos:Q', legend=None, scale=alt.Scale(range=[30, 400])),
        tooltip=[alt.Tooltip('prob_media:Q', title='Prob. media', format='.1%'), alt.Tooltip('frecuencia_real:Q', title='Pasó', format='.1%'),
                 alt.Tooltip('partidos:Q', title='Casos')])
    st.altair_chart((base + banda + puntos).properties(height=420), width='stretch')
    t = V.metricas(d, por=())
    st.caption(f"{len(d):,} predicciones · ECE {t['ece'].iloc[0]:.3f}. Cada punto es un tramo de probabilidad; si cae sobre la diagonal, "
               "el modelo está bien calibrado. La raya vertical es el intervalo de 90%: si la diagonal la cruza, el desvío puede ser azar.")

# ---------------------------------------------------------------- evolución y deterioro
elif vista == "Evolución y deterioro":
    st.subheader("Backtest por temporada")
    t = tabla(final, simple, ('temporada',))
    t = t[t['temporada'].notna()]
    g1, g2 = st.columns(2)
    eje_x = alt.X('temporada:N', title=None, axis=alt.Axis(labelAngle=0))
    g1.altair_chart(alt.Chart(t).mark_line(point=True, color='#2e86de').encode(
        x=eje_x, y=alt.Y('acierto:Q', title='Acierto (todas las líneas)', axis=alt.Axis(format='%'), scale=alt.Scale(zero=False)),
        tooltip=['temporada', alt.Tooltip('acierto:Q', format='.1%'), alt.Tooltip('partidos:Q', title='Predicciones')]).properties(height=280),
        width='stretch')
    graf = t.melt(id_vars='temporada', value_vars=['mejora_vs_frecuencia', 'mejora_vs_simple'], var_name='m', value_name='v')
    graf['Frente a'] = graf['m'].map({'mejora_vs_frecuencia': 'la frecuencia histórica', 'mejora_vs_simple': 'el modelo simple'})
    cero = alt.Chart(pd.DataFrame({'v': [0]})).mark_rule(color='#888', strokeDash=[4, 4]).encode(y='v:Q')
    g2.altair_chart((cero + alt.Chart(graf).mark_line(point=True).encode(
        x=eje_x, y=alt.Y('v:Q', title='Mejora del log loss', axis=alt.Axis(format='%')),
        color=alt.Color('Frente a:N', legend=alt.Legend(orient='bottom')),
        tooltip=['temporada', 'Frente a', alt.Tooltip('v:Q', format='+.1%')])).properties(height=280), width='stretch')
    st.caption("En la primera temporada de prueba la frecuencia histórica arranca sin historia (50%), así que su mejora sale más alta.")
    st.subheader("Partidos reales frente al backtest")
    if not det['partidos']:
        st.info("Aún no hay partidos jugados con predicción guardada antes del pitazo. Se llena solo con el seguimiento diario.")
    else:
        getattr(st, tipo)(msg)
        pm = det['por_mercado'].copy()
        pm = en_porcentaje(pm, ['diferencia'])
        pm.insert(0, 'Mercado', pm.pop('mercado').map(nombre_mercado))
        st.dataframe(pm, hide_index=True, width='stretch', column_config={
            'partidos': st.column_config.NumberColumn("Partidos", format="%d"),
            'log_loss_real': st.column_config.NumberColumn("Log loss real", format="%.4f"),
            'log_loss_backtest': st.column_config.NumberColumn("Log loss del backtest", format="%.4f"),
            'diferencia': st.column_config.NumberColumn("Diferencia", format="%+.1f%%")})
        st.caption("Diferencia positiva: con partidos nuevos el modelo se equivoca más que en su backtest. "
                   "La alerta solo se activa si todo el intervalo de 90% es positivo y hay al menos 50 partidos.")
    hm = ROOT / 'predicciones' / 'historial_metricas.csv'
    if hm.exists():
        h = pd.read_csv(hm)
        if 'deterioro' in h:
            with st.expander("Deterioro en cada ejecución"):
                st.dataframe(h[['fecha', 'tipo'] + [c for c in ('partidos_evaluados', 'deterioro', 'deterioro_diferencia') if c in h]].iloc[::-1],
                             hide_index=True, width='stretch')

# ---------------------------------------------------------------- comparar modelos
else:
    st.caption("Todos los modelos se comparan en los MISMOS partidos, mercados y líneas; si no, la comparación no es justa.")
    opciones = {}
    for nombre, ruta in versiones.items():
        opciones[f"Producción · {nombre}"] = ('bt', ruta)
    runs = ROOT / 'laboratorio_resultados'
    if runs.is_dir():
        for run in sorted(p for p in runs.iterdir() if (p / 'predicciones_congeladas.csv').exists()):
            man = json.loads((run / 'manifiesto.json').read_text(encoding='utf-8')) if (run / 'manifiesto.json').exists() else {}
            v = man.get('version_motor', '?')
            for variante in (('mercados_v3',) if v == 'v3' else ()) + ('mezcla',):
                opciones[f"Laboratorio {v.upper()} · {run.name} · {variante}"] = ('lab', str(run), variante)
    if len(opciones) < 2:
        st.info("Hace falta al menos otra versión guardada (modelos_versiones/) o una corrida del laboratorio para comparar.")
        st.stop()
    elegidos = st.multiselect("Modelos a comparar", list(opciones), default=list(opciones)[:2])
    if len(elegidos) < 2:
        st.stop()

    @st.cache_data(show_spinner="Cargando modelos…", ttl=300)
    def cargar(op):
        if op[0] == 'bt':
            return V.largo_backtest(pd.read_csv(op[1]), 'final')
        return V.largo_laboratorio(op[1], op[2])
    largos = {k: cargar(opciones[k]) for k in elegidos}
    por = st.radio("Detalle", ["Por mercado", "Por línea"], horizontal=True)
    t, n = V.comparar_modelos(largos, por=('mercado',) if por == "Por mercado" else ('mercado', 'linea'))
    if n:
        t['_o'] = t['mercado'].map(orden_mercado)
        t = t.sort_values(['_o'] + (['linea'] if 'linea' in t else []) + ['modelo']).drop(columns='_o')
    if not n:
        st.warning("Estos modelos no tienen partidos, mercados y líneas en común.")
        st.stop()
    st.write(f"**{n:,} partidos en común.**")
    t = en_porcentaje(t, ['acierto'])
    t.insert(1, 'Mercado', t.pop('mercado').map(nombre_mercado))
    st.dataframe(t[[c for c in ['modelo', 'Mercado', 'linea', 'partidos', 'acierto', 'brier', 'log_loss', 'ece'] if c in t]],
                 hide_index=True, width='stretch', column_config={
                     'modelo': 'Modelo', 'linea': st.column_config.NumberColumn("Línea", format="%.1f"),
                     'partidos': st.column_config.NumberColumn("Predicciones", format="%d"),
                     'acierto': st.column_config.NumberColumn("Acierto", format="%.1f%%"),
                     'brier': st.column_config.NumberColumn("Brier", format="%.4f"),
                     'log_loss': st.column_config.NumberColumn("Log loss", format="%.4f"),
                     'ece': st.column_config.NumberColumn("Calibración (ECE)", format="%.3f")})
    resumen = t.groupby('modelo')['log_loss'].mean().sort_values()
    st.success(f"Menor log loss promedio en lo común: **{resumen.index[0]}** ({resumen.iloc[0]:.4f}).")
    # Resultado (1X2): producción frente al ensamble V2 y las mezclas del laboratorio
    largos_1x2 = {}
    for k in elegidos:
        op = opciones[k]
        if op[0] == 'bt':
            largos_1x2[k] = V.largo_1x2_backtest(pd.read_csv(op[1]))
        else:
            for var in ('ensemble_v2', 'mezcla'):
                largos_1x2[f"{k.rsplit(' · ', 1)[0]} · 1X2 {var}"] = V.largo_1x2_laboratorio(op[1], var)
    largos_1x2 = {k: v for k, v in largos_1x2.items() if len(v)}
    if len(largos_1x2) >= 2:
        t1, n1 = V.comparar_1x2(largos_1x2)
        if n1:
            st.subheader("Resultado (1X2)")
            t1 = en_porcentaje(t1, ['acierto'])
            st.dataframe(t1[['modelo', 'partidos', 'acierto', 'brier', 'log_loss', 'ece']], hide_index=True, width='stretch',
                         column_config={'modelo': 'Modelo', 'partidos': st.column_config.NumberColumn("Partidos", format="%d"),
                                        'acierto': st.column_config.NumberColumn("Acierto", format="%.1f%%"),
                                        'brier': st.column_config.NumberColumn("Brier", format="%.3f"),
                                        'log_loss': st.column_config.NumberColumn("Log loss", format="%.4f"),
                                        'ece': st.column_config.NumberColumn("ECE", format="%.3f")})
    st.caption("Ojo: producción predice cada temporada con modelos entrenados hasta la anterior; el laboratorio reentrena cada semana. "
               "Comparar en los mismos partidos es justo en datos, pero no en frecuencia de reentrenamiento.")
