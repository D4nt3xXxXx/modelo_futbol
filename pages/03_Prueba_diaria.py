"""Prueba diaria automática sin clave. Todas las cuotas teóricas son de simulación."""
from pathlib import Path
from datetime import timedelta
import pandas as pd
import streamlit as st
import json,sys
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from prueba_diaria import TZ,LABELS,load_predictions,load_history,all_markets,candidates,tickets
import interfaz as I
st.set_page_config(page_title="Prueba diaria virtual",page_icon="🧪",layout="wide")
import navegacion; navegacion.barra()  # noqa: E402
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

@st.cache_data(ttl=600,show_spinner=False)
def validacion_1x2():
    for ruta in (ROOT/"modelos"/"backtest_eventos.csv",ROOT/"datos"/"backtest_eventos.csv"):
        if ruta.exists():return I.validacion_1x2(pd.read_csv(ruta,low_memory=False))
    return {}
@st.cache_data(max_entries=8,show_spinner=False)
def analizar(pred,hist):
    try:cfg=json.load(open(ROOT/"modelos"/"config.json",encoding="utf-8"))
    except (OSError,ValueError):cfg={}
    return I.enriquecer(all_markets(pred,hist),cfg,validacion_1x2(),dict(zip(pred.event_id,pred.liga)))
d=analizar(pred,hist)
if d.empty:
    st.warning("Sin probabilidades válidas en el historial de pronósticos.")
    st.stop()
a,b,c=st.columns(3)
a.metric("Partidos",len(pred));b.metric("Mercados / selecciones",len(d));c.metric("Histórico desde 2022",f"{len(hist):,}")
st.caption("Cada línea histórica usa solo fechas anteriores al día local de generación del pronóstico, excluye datos faltantes y exige 20 partidos por condición para el filtro automático.")
pct={x:st.column_config.NumberColumn(label,format="percent",width=95) for x,label in (
    ("prob_modelo","Probabilidad del modelo"),("historico_local","Frecuencia local en casa"),
    ("historico_visita","Frecuencia visitante fuera"),("score","Filtro histórico/modelo"))}
pct["cuota_teorica"]=st.column_config.NumberColumn("Cuota teórica",format="%.2f")
pct["cuota"]=st.column_config.NumberColumn("Cuota simulada / aportada",format="%.2f")
pct.update({"partido":st.column_config.TextColumn("Partido",width=170),"competicion":st.column_config.TextColumn("Competición",width=105),
    "mercado_nombre":st.column_config.TextColumn("Mercado",width=120),
    "seleccion":st.column_config.TextColumn("Selección (descripción completa)",width=260),
    "n_local":"Muestra local","n_visita":"Muestra visitante","casa":"Fuente / casa",
    "validacion":"Estado de validación","metodo":st.column_config.TextColumn("Método de estimación",width="medium"),
    "fuente":"Fuente de información"})
with st.expander("Resumen de cantidades esperadas por partido"):
    cols=["local","visita","competicion"]+[x for x in ("goles_total","corners_total","amarillas_total","faltas_total") if x in pred]
    st.dataframe(pred[cols].rename(columns={"local":"Local","visita":"Visitante","competicion":"Competición",
        "goles_total":"Goles esperados","corners_total":"Córners esperados","amarillas_total":"Amarillas esperadas",
        "faltas_total":"Faltas esperadas"}),hide_index=True,width='stretch')
st.subheader("1 · Estadísticas por mercado")
families=list(dict.fromkeys(d.mercado))
f1,f2,f3=st.columns([1.4,1,2.6])
comps=f1.multiselect("Competición",sorted(d.competicion.dropna().unique()),placeholder="Todas")
equipo=f2.text_input("Equipo",placeholder="Ej: Arsenal")
markets=f3.multiselect("Mercados a analizar",families,default=families,format_func=lambda x:LABELS[x])
solo_validados=st.toggle("Solo líneas validadas",value=False,help="Oculta las líneas que no mejoran al menos 1 % frente a la frecuencia histórica en el backtest.")
view=d[d.mercado.isin(markets)].copy()
if comps:view=view[view.competicion.isin(comps)]
if equipo:view=view[view.partido.str.contains(equipo,case=False,na=False)]
if solo_validados:view=view[view.validacion.str.startswith("Validado")]
for aviso in I.sin_informacion(view).values():st.warning(aviso)
if view.empty:st.info("Ningún resultado con estos filtros (competición, equipo, mercados).");st.stop()
st.dataframe(view.sort_values(["fecha_utc","partido","mercado","prob_modelo"],ascending=[True,True,True,False])[
    ["partido","competicion","mercado_nombre","seleccion","prob_modelo","historico_local","n_local","historico_visita","n_visita",
     "validacion","cuota_teorica","metodo","fuente"]],hide_index=True,width='stretch',column_config=pct)
st.download_button("Descargar todas las probabilidades CSV",view.to_csv(index=False).encode("utf-8-sig"),
    f"probabilidades_{day}.csv","text/csv")
st.caption("Cuota teórica = 1 / probabilidad del modelo. NO es cuota ofrecida por una casa; no incluye margen.")
with st.expander("Selección de mayor probabilidad por mercado"):
    best=view.sort_values("prob_modelo",ascending=False).drop_duplicates(["event_id","mercado"])
    st.dataframe(best[["partido","mercado_nombre","seleccion","prob_modelo","cuota_teorica","score"]],
        hide_index=True,width='stretch',column_config=pct)
st.subheader("2 · Generador automático de boletos de prueba")
strategy=st.radio("Objetivo del simulador",["Aproximar cuota objetivo sin superarla","Priorizar filtro de confianza"],horizontal=True)
goal=strategy.startswith("Aproximar")
a,b,c=st.columns(3)
cap=a.number_input("Cuota objetivo (máximo)" if goal else "Cuota máxima",min_value=1.01,max_value=40.,value=40.,step=.5)
n=b.slider("Máximo de selecciones (partidos distintos)",1,10,min(4,max(1,len(pred))))
threshold=c.slider("Mínimo modelo e histórico por selección",0.,.95,.65,.05)
st.caption("Las cuotas decimales se multiplican, no se suman. El modo objetivo busca aproximarse por debajo de la cifra, respetando el filtro y sin repetir partidos.")
if goal:
    st.info("Una cuota teórica de 40 equivale al 2,5 % de probabilidad conjunta bajo independencia. "
            "El objetivo de cuota alta no equivale a alta confianza.")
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
if goal and mode.startswith("Teóricas") and threshold>0:
    max_legs=min(n,eligible.event_id.nunique())
    bound=min(cap,threshold**(-max_legs))
    if bound<cap-1e-8:
        st.warning(f"Con {max_legs} partidos distintos y un mínimo de {threshold:.0%} por selección, "
                   f"el máximo teórico posible es {bound:.2f}; no se puede alcanzar {cap:.2f} con estos filtros.")
options=tickets(eligible,cap,n,threshold,objetivo=goal)
if goal and options:
    closest=max(options,key=lambda t:t["cuota"])
    st.metric("Mayor cuota simulada encontrada",f"{closest['cuota']:.2f}",
        f"Objetivo {cap:.2f}",delta_color="off")
    if closest["cuota"]<cap*.95:
        st.caption("El objetivo queda lejos con los pronósticos disponibles. No se reduce el filtro automáticamente ni se inventan cuotas.")
    options=sorted(options,key=lambda t:t["cuota"],reverse=True)
if not options:
    st.warning("Ningún boleto cumple los filtros. No se fuerza una selección; consulta las probabilidades de arriba.")
else:
    for t in options:
        with st.container(border=True):
            st.subheader(f"Boleto virtual · {t['n']} selección(es) · cuota {t['cuota']:.2f}")
            st.caption(t["casa"])
            legs=pd.DataFrame(t["legs"])
            st.dataframe(legs[["partido","mercado_nombre","seleccion","prob_modelo","historico_local",
                "historico_visita","cuota"]],hide_index=True,width='stretch',column_config=pct)
            a,b,c=st.columns(3)
            a.metric("Cuota total teórica" if mode.startswith("Teóricas") else "Cuota combinada de referencia",f"{t['cuota']:.2f}")
            b.metric("Prob. conjunta (independencia)",f"{t['prob_independencia']:.1%}")
            c.metric("Prob. de no acertar todo (estimada)",f"{1-t['prob_independencia']:.1%}")
            st.caption("Nombres descriptivos en español: pueden variar según operador. No se verifica que exista la línea ofrecida; tarjetas amarillas no equivalen a puntos de tarjetas. Se excluye prórroga.")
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
        hide_index=True,width='stretch',column_config=pct)
    st.download_button("Descargar alternativas por mercado",b.to_csv(index=False).encode("utf-8-sig"),
        f"opciones_por_mercado_{day}.csv","text/csv")
else:st.info("No hay alternativas individuales que cumplan el filtro.")
