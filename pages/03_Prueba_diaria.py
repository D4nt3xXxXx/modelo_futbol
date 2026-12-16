"""Simulación diaria sin dependencia de API."""
from pathlib import Path
from datetime import timedelta
import pandas as pd
import streamlit as st
from prueba_diaria import TZ,load_predictions,load_history,candidates,tickets

ROOT=Path(__file__).resolve().parents[1]
st.set_page_config(page_title="Prueba diaria virtual",page_icon="🧪",layout="wide")
st.title("Prueba diaria · boletos virtuales")
st.caption("SIN API · SIN DINERO REAL · HISTÓRICO DESDE 2022")
st.info("Se usan predicciones de producción existentes, no un nuevo modelo entrenado desde 2022. "
        "Las frecuencias históricas corresponden a liga; no validan rendimiento en copas.")
today=pd.Timestamp.now(tz=TZ).date()
day=st.date_input("Fecha de partidos (Colombia)",value=today+timedelta(days=1),min_value=today)
try:
    pred=load_predictions(ROOT/"predicciones"/"historial_predicciones.csv",day)
    hist=load_history(ROOT/"datos"/"partidos_cuotas.csv",day)
except (ValueError,OSError,KeyError) as e:
    st.error(str(e));st.stop()
st.caption(f"{len(hist):,} partidos históricos anteriores a la fecha seleccionada · {len(pred)} predicciones futuras")
if pred.empty:
    st.warning("No hay predicciones futuras guardadas para ese día. Actualiza y predice desde el inicio.")
    st.stop()
st.dataframe(pred[["event_id","competicion","local","visita","fecha_utc","p_goles_mas_1.5","p_goles_mas_2.5"]],hide_index=True)
default=ROOT/"datos"/"referencias_prueba"/f"{day.isoformat()}.csv"
if default.is_file():
    base=pd.read_csv(default,dtype={"event_id":str})
    st.warning("Cuotas de referencia de una consulta externa, no verificadas en una misma casa. "
        "Las combinaciones de este grupo son únicamente matemáticas, no boletos disponibles para apostar.")
else:
    base=pd.DataFrame([dict(event_id=str(p.event_id),mercado="goles",linea=1.5,lado="Más",
        cuota=None,casa="Referencia manual",fuente="Introducida por usuario") for p in pred.itertuples(index=False)])
st.subheader("Cuotas para la prueba")
st.caption("Puedes editar cuotas, añadir líneas .5 de goles o importar un CSV con las columnas mostradas. "
    "No se consulta internet ni se inventan precios. No mezcles casas: cada casa se procesa por separado.")
uploaded=st.file_uploader("CSV de cuotas (opcional)",type="csv")
if uploaded:
    try:base=pd.read_csv(uploaded,dtype={"event_id":str})
    except Exception as e:st.error(str(e));st.stop()
req={"event_id","mercado","linea","lado","cuota","casa","fuente"}
if not req.issubset(base.columns):
    st.error("Faltan columnas: "+", ".join(sorted(req-set(base.columns))));st.stop()
odds=st.data_editor(base,num_rows="dynamic",hide_index=True,key=f"prueba_{day}")
st.caption("Una cuota máxima no es un objetivo de rentabilidad. Las combinaciones reducen la probabilidad conjunta.")
a,b,c=st.columns(3)
cap=a.number_input("Cuota máxima",min_value=1.01,max_value=40.,value=40.,step=.5)
n=b.slider("Máximo de selecciones",1,3,3)
threshold=c.slider("Mínimo de modelo e histórico",0.,.95,.65,.05)
if st.button("Generar opciones de prueba",type="primary"):
    d=candidates(pred,hist,odds)
    if d.empty:
        st.warning("Sin selecciones con cuota válida e histórico mínimo de 20 partidos por equipo en su condición local/visitante.")
        st.stop()
    st.dataframe(d[["partido","lado","linea","cuota","prob_modelo","historico_local","historico_visita","n_local","n_visita","score","fuente"]],hide_index=True,
        column_config={x:st.column_config.NumberColumn(format="percent") for x in ("prob_modelo","historico_local","historico_visita","score")})
    options=tickets(d,cap,n,threshold)
    if not options:st.warning("No hay opción que cumpla los criterios. No se fuerza una selección.")
    for t in options:
        st.subheader(f"Opción · {t['n']} selección(es) · {t['casa']}")
        st.dataframe(pd.DataFrame(t["legs"])[["partido","lado","linea","cuota","prob_modelo","fuente"]],hide_index=True)
        a,b,c=st.columns(3)
        a.metric("Cuota teórica",f"{t['cuota']:.2f}")
        b.metric("Probabilidad (independencia)",f"{t['prob_independencia']:.1%}")
        c.metric("Retorno de 100 u. virtuales si acierta",f"{100*t['cuota']:.2f}")
        st.caption("El score es un filtro heurístico (mínimo de modelo y frecuencias), no una probabilidad calibrada. "
            "La probabilidad combinada presupone independencia; no se garantiza el acierto ni la cuota.")
        st.download_button("Descargar opción CSV",pd.DataFrame(t["legs"]).to_csv(index=False).encode("utf-8-sig"),f"prueba_{day}_{t['n']}.csv",key=f"dl_{day}_{t['n']}")
