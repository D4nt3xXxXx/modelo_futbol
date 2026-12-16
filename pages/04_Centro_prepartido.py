"""Centro prepartido: contexto observado, sin inventar lesiones ni probabilidades."""
from pathlib import Path
import json
import sys
import subprocess
import pandas as pd
import streamlit as st
from prueba_diaria import TZ,load_predictions,load_history,all_markets

ROOT=Path(__file__).resolve().parents[1]
st.set_page_config(page_title="Centro prepartido",page_icon="📋",layout="wide")
st.title("Centro prepartido")
st.caption("Actualiza · revisa la información · analiza probabilidades")
a,b,c=st.columns(3)
if a.button("1 · Actualizar datos y pronósticos",type="primary",use_container_width=True):
    with st.status("Consultando fuentes de producción",expanded=True) as status:
        result=subprocess.run([sys.executable,str(ROOT/"correr.py"),"07_prediccion_jornada.ipynb"],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace")
        st.code(result.stdout[-4000:])
        status.update(label="Actualizado" if result.returncode==0 else "Error de actualización; revisar logs",state="complete" if result.returncode==0 else "error")
b.page_link("pages/03_Prueba_diaria.py",label="2 · Analizar probabilidades",icon="📊")
c.page_link("pages/01_Laboratorio_predictivo.py",label="3 · Validar modelos",icon="🧪")
today=pd.Timestamp.now(tz=TZ).date()
day=st.date_input("Fecha (Colombia)",value=today,min_value=today)
try:pred=load_predictions(ROOT/"predicciones"/"historial_predicciones.csv",day)
except (OSError,ValueError,KeyError) as e:st.warning(str(e));st.stop()
if pred.empty:st.info("No hay pronósticos futuros guardados para la fecha.");st.stop()
labels=dict(zip(pred.event_id,pred.local+" vs "+pred.visita))
eid=st.selectbox("Selecciona partido",pred.event_id.tolist(),format_func=labels.get)
p=pred[pred.event_id==eid].iloc[0]
snap=[]
for f in (ROOT/"predicciones"/"contexto_prepartido").glob("contexto_*.json"):
    try:
        for x in json.loads(f.read_text(encoding="utf-8")):
            if str(x.get("event_id"))==eid and pd.Timestamp(x["capturado_utc"])<p.fecha_utc:snap.append(x)
    except (OSError,ValueError,KeyError,TypeError):continue
ctx=max(snap,key=lambda x:pd.Timestamp(x["capturado_utc"])) if snap else {}
st.subheader(labels[eid])
a,b,c=st.columns(3)
a.metric("Alineaciones",ctx.get("estado_alineacion",str(p.get("titulares","Sin datos"))))
b.metric("Árbitro",ctx.get("arbitro") or "Sin confirmar")
c.metric("Contexto", "Capturado" if ctx else "Sin captura nueva")
if ctx:
    st.caption("Consulta: "+ctx["capturado_utc"]+" · "+ctx["fuente"])
    a,b=st.columns(2)
    for col,k,title in ((a,"local",p.local),(b,"visita",p.visita)):
        with col:
            st.markdown("**"+title+"**")
            st.caption("Confirmada por fuente" if ctx.get(k+"_confirmado") else "Estimada / sin confirmar")
            st.dataframe(pd.DataFrame(ctx.get("titulares_"+k,[])),hide_index=True,use_container_width=True)
else:st.warning("Actualiza pronósticos para guardar árbitro y once titular. Los datos antiguos no acreditan una captura prepartido.")
st.caption("Lesiones, sanciones, táctica y clima: sin fuente histórica prepartido verificable integrada. No se asume ausencia de lesiones.")
try:
    hist=load_history(ROOT/"datos"/"partidos_cuotas.csv",day)
    d=all_markets(pred[pred.event_id==eid],hist)
    if len(d):
        st.subheader("Probabilidades estimadas de producción")
        st.dataframe(d[["mercado_nombre","seleccion","prob_modelo","historico_local","historico_visita","n_local","n_visita"]],
            hide_index=True,use_container_width=True,column_config={k:st.column_config.NumberColumn(format="percent") for k in ("prob_modelo","historico_local","historico_visita")})
except (OSError,ValueError,KeyError) as e:st.warning(str(e))
st.info("Los cortes de 24 h, 6 h, 60 min y 15 min requieren actualizar en esos momentos; no se crean tareas automáticas en esta versión. V3 es experimental y no modifica aún las probabilidades de producción.")
