"""Prueba diaria automática sin clave. Todas las cuotas teóricas son de simulación."""
from pathlib import Path
from datetime import timedelta
import pandas as pd
import streamlit as st
from prueba_diaria import TZ,LABELS,load_predictions,load_history,all_markets,candidates,tickets

ROOT=Path(__file__).resolve().parents[1]
st.set_page_config(page_title="Prueba diaria virtual",page_icon="🧪",layout="wide")
st.title("Prueba diaria · todos los mercados")
st.caption("SIN API OBLIGATORIA · SIMULACIÓN · HISTÓRICO DESDE 2022")
st.info("Pronósticos guardados del modelo de producción. La V2 todavía es experimental. "
        "Las frecuencias históricas son descriptivas y corresponden a liga, incluso si el partido futuro es de copa.")
today=pd.Timestamp.now(tz=TZ).date()
a,b=st.columns(2)
day=a.date_input("Fecha (Colombia)",value=today+timedelta(days=1),min_value=today)
try:
    pred=load_predictions(ROOT/"predicciones"/"historial_predicciones.csv",day)
    hist=load_history(ROOT/"datos"/"partidos_cuotas.csv",day)
except (ValueError,OSError,KeyError) as e:
    st.error(str(e));st.stop()
if pred.empty:
    st.warning("No existen pronósticos futuros guardados para esta fecha. Actualiza y predice en la página principal.")
    st.stop()
ids=pred.event_id.tolist()
names=dict(zip(ids,pred.local+" vs "+pred.visita))
selected=b.multiselect("Partidos",ids,default=ids,format_func=names.get)
pred=pred[pred.event_id.isin(selected)]
if pred.empty:st.stop()

@st.cache_data(max_entries=8,show_spinner=False)
def analizar(pred,hist):
    return all_markets(pred,hist)
d=analizar(pred,hist)
if d.empty:
    st.warning("Sin probabilidades válidas en el historial de pronósticos.")
    st.stop()
a,b,c=st.columns(3)
a.metric("Partidos",len(pred));b.metric("Mercados / selecciones",len(d));c.metric("Histórico desde 2022",f"{len(hist):,}")
st.caption("Cada línea histórica usa solo fechas anteriores al día local de generación del pronóstico, excluye datos faltantes y exige 20 partidos por condición para el filtro automático.")
pct={x:st.column_config.NumberColumn(format="percent") for x in ("prob_modelo","historico_local","historico_visita","score")}
pct["cuota_teorica"]=st.column_config.NumberColumn(format="%.2f")
pct["cuota"]=st.column_config.NumberColumn(format="%.2f")
with st.expander("Resumen de cantidades esperadas por partido"):
    cols=["local","visita","competicion"]+[x for x in ("goles_total","corners_total","amarillas_total","faltas_total") if x in pred]
    st.dataframe(pred[cols].rename(columns={"local":"Local","visita":"Visitante","competicion":"Competición",
        "goles_total":"Goles esperados","corners_total":"Córners esperados","amarillas_total":"Amarillas esperadas",
        "faltas_total":"Faltas esperadas"}),hide_index=True,use_container_width=True)
st.subheader("1 · Probabilidades por partido")
families=list(dict.fromkeys(d.mercado))
markets=st.multiselect("Mercados a analizar",families,default=families,format_func=lambda x:LABELS[x])
view=d[d.mercado.isin(markets)].copy()
if view.empty:st.info("Selecciona algún mercado.");st.stop()
st.dataframe(view.sort_values(["fecha_utc","partido","mercado","prob_modelo"],ascending=[True,True,True,False])[
    ["partido","competicion","mercado_nombre","seleccion","prob_modelo","cuota_teorica",
     "historico_local","historico_visita","n_local","n_visita"]],hide_index=True,use_container_width=True,column_config=pct)
st.download_button("Descargar todas las probabilidades CSV",view.to_csv(index=False).encode("utf-8-sig"),
    f"probabilidades_{day}.csv","text/csv")
st.caption("Cuota teórica = 1 / probabilidad del modelo. NO es cuota ofrecida por una casa; no incluye margen.")
with st.expander("Selección de mayor probabilidad por mercado"):
    best=view.sort_values("prob_modelo",ascending=False).drop_duplicates(["event_id","mercado"])
    st.dataframe(best[["partido","mercado_nombre","seleccion","prob_modelo","cuota_teorica","score"]],
        hide_index=True,use_container_width=True,column_config=pct)
st.subheader("2 · Generador automático de boletos de prueba")
a,b,c=st.columns(3)
cap=a.number_input("Cuota máxima teórica / importada",min_value=1.01,max_value=40.,value=40.,step=.5)
n=b.slider("Máximo de selecciones",1,4,3)
threshold=c.slider("Mínimo modelo e histórico",0.,.95,.65,.05)
mode=st.radio("Origen de cuotas",["Teóricas automáticas (sin API)","CSV de cuotas aportadas"],horizontal=True)
if mode.startswith("Teóricas"):
    eligible=view[(view.prob_modelo>0)&(view.prob_modelo<1)].copy()
    eligible["cuota"]=eligible.cuota_teorica
    eligible["casa"]="Modelo (teórica)"
    eligible["fuente"]="1/p del modelo; no es cuota real"
else:
    st.warning("El CSV puede contener precios antiguos. No se verifica disponibilidad actual. Solo simulación.")
    template=view[["event_id","mercado","linea","lado"]].copy()
    template["cuota"]=None;template["casa"]="";template["fuente"]=""
    st.download_button("Descargar plantilla CSV",template.to_csv(index=False).encode("utf-8-sig"),"plantilla_cuotas.csv","text/csv")
    uploaded=st.file_uploader("CSV con cuotas",type="csv")
    if not uploaded:st.stop()
    try:
        odds=pd.read_csv(uploaded,dtype={"event_id":str})
        req={"event_id","mercado","linea","lado","cuota","casa"}
        if not req.issubset(odds):raise ValueError("Faltan columnas: "+", ".join(sorted(req-set(odds))))
        eligible=candidates(pred,hist,odds)
        if not eligible.empty:eligible=eligible[eligible.mercado.isin(markets)]
    except (ValueError,KeyError,OSError) as e:st.error(str(e));st.stop()
st.caption("Los boletos se recalculan automáticamente. Criterio heurístico: mínimo entre probabilidad del modelo y frecuencias local/visitante. "
    "No constituye probabilidad calibrada, ni garantiza ganancias. Una selección por encuentro: no se multiplican mercados correlacionados del mismo partido.")
if eligible.empty:
    st.warning("Sin cuotas compatibles.")
    st.stop()
options=tickets(eligible,cap,n,threshold)
if not options:
    st.warning("Ningún boleto cumple los filtros. No se fuerza una selección; consulta las probabilidades de arriba.")
else:
    for t in options:
        with st.container(border=True):
            st.subheader(f"Boleto virtual · {t['n']} selección(es)")
            st.caption(t["casa"])
            legs=pd.DataFrame(t["legs"])
            st.dataframe(legs[["partido","mercado_nombre","seleccion","prob_modelo","historico_local",
                "historico_visita","cuota"]],hide_index=True,use_container_width=True,column_config=pct)
            a,b,c=st.columns(3)
            a.metric("Cuota total teórica" if mode.startswith("Teóricas") else "Cuota combinada de referencia",f"{t['cuota']:.2f}")
            b.metric("Prob. conjunta (independencia)",f"{t['prob_independencia']:.1%}")
            c.metric("Score de selección",f"{t['score']:.1%}")
            st.download_button("Descargar boleto CSV",legs.to_csv(index=False).encode("utf-8-sig"),
                f"boleto_virtual_{day}_{t['n']}.csv","text/csv",key=f"dl_{day}_{t['n']}")
    st.caption("La probabilidad conjunta supone independencia entre encuentros y no es una medición validada. "
        "Las cuotas teóricas se deducen de esas mismas probabilidades, por lo que no prueban ventaja frente al mercado.")

st.subheader("3 · Opciones por mercado")
st.caption("Alternativas individuales de cada familia que cumplen los mismos filtros. No se obliga a incluir todos los mercados en un único boleto.")
by_market=[]
for market,g in eligible.groupby("mercado",sort=False):
    opts=tickets(g,cap,1,threshold)
    if opts:by_market.extend(opts[0]["legs"])
if by_market:
    b=pd.DataFrame(by_market)
    st.dataframe(b[["mercado_nombre","partido","seleccion","prob_modelo","historico_local","historico_visita","cuota","casa"]],
        hide_index=True,use_container_width=True,column_config=pct)
    st.download_button("Descargar alternativas por mercado",b.to_csv(index=False).encode("utf-8-sig"),
        f"opciones_por_mercado_{day}.csv","text/csv")
else:st.info("No hay alternativas individuales que cumplan el filtro.")
