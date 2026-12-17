"""Panel de cuotas y boletos de prueba. No accede a cuentas de apuestas."""
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from cuotas import (ClienteCuotas,cargar_predicciones,consultar,guardar_snapshot,
    vigentes,borrador,resumen,marca_co,DIRECTORIO)

from fuentes_libres import cuotas_csv,cuotas_odds_api,SOURCE

ROOT=Path(__file__).resolve().parents[1]
HIST=ROOT/"predicciones"/"historial_predicciones.csv"
SNAPS=ROOT/"datos"/"cuotas_api"/"snapshots"
st.set_page_config(page_title="Cuotas y boletos de prueba",page_icon="🎟️",layout="wide")
import navegacion; navegacion.barra()  # noqa: E402
st.title("Comparador de cuotas y boletos de prueba")
st.caption("SIMULACIÓN · UNIDADES VIRTUALES · NO SE REALIZAN APUESTAS")
st.info("Las probabilidades proceden de las predicciones guardadas de producción, no del laboratorio V2. "
        "Las cuotas son indicativas del proveedor, no una confirmación de disponibilidad en Colombia.")
if not HIST.is_file():
    st.warning("Primero genera predicciones en la página principal.")
    st.stop()
try: pred=cargar_predicciones(HIST)
except (ValueError,OSError) as e:
    st.error(str(e));st.stop()
with st.expander("Consultar cuotas prepartido",expanded=True):
    st.write(f"{len(pred)} partidos futuros de Premier League, LaLiga y Ligue 1 con predicción guardada.")
    if len(pred):
        ids=pred.event_id.tolist()
        labels=dict(zip(ids,pred.local+" vs "+pred.visita+" · "+pred.fecha_utc.dt.tz_convert("America/Bogota").dt.strftime("%d/%m %H:%M")))
        seleccion=st.multiselect("Partidos a consultar",ids,default=ids[:10],format_func=labels.get)
        proveedor=st.radio("Fuente de cuotas",["Football-Data (sin clave)","The Odds API (plan gratuito)","API-Football (opcional)"])
        key=""
        if proveedor.startswith("The Odds"):
            key=os.environ.get("ODDS_API_KEY","") or st.text_input("Clave gratuita de The Odds API",type="password")
            st.caption("Consulta 1X2 y totales de goles en región EU. Consume créditos; no hay suscripción obligatoria.")
        elif proveedor.startswith("API-Football"):
            key=os.environ.get("API_FOOTBALL_KEY","") or st.text_input("Clave API-Football",type="password")
            a,b=st.columns(2)
            maxreq=a.number_input("Límite de peticiones",min_value=1,max_value=100,value=40)
            ritmo=b.number_input("Peticiones por minuto",min_value=1,max_value=100,value=9)
        else:
            st.caption("CSV público: sin cuenta ni clave. Cotizaciones publicadas normalmente martes y viernes, no en vivo.")
        if st.button("Actualizar cuotas",type="primary",disabled=not seleccion or (not proveedor.startswith("Football-Data") and not key)):
            bar=st.progress(0,text="Buscando coincidencias de partidos")
            try:
                partidos=pred[pred.event_id.isin(seleccion)]
                if proveedor.startswith("Football-Data"):
                    data,audit,error=cuotas_csv(partidos)
                elif proveedor.startswith("The Odds"):
                    data,audit,error=cuotas_odds_api(partidos,key)
                else:
                    client=ClienteCuotas(key,int(maxreq),int(ritmo))
                    data,audit,error=consultar(partidos,client,
                        lambda n,t:bar.progress(n/max(t,1),text=f"Cuotas consultadas: {n}/{t}"))
                if len(data):
                    path=guardar_snapshot(SNAPS,data,audit,error)
                    st.session_state["ultima_cuota"]=path.name
                    st.success(f"Guardadas {len(data)} cuotas compatibles · {proveedor}")
                else: st.warning("No se encontraron cuotas compatibles; no se inventan precios.")
                st.dataframe(audit,hide_index=True)
                if error: st.warning("Consulta parcial: "+error)
            except (RuntimeError,ValueError,OSError) as exc: st.error(str(exc))
            finally: bar.empty()
    else: st.warning("No hay partidos próximos. Actualiza y predice en la página principal.")

snapshots=sorted((p for p in SNAPS.glob("*.csv") if not p.name.endswith(".auditoria.csv")),reverse=True)
if not snapshots:
    st.caption("Cuando consultes cuotas aparecerán aquí el comparador y el boleto.")
    st.stop()
names=[p.name for p in snapshots]
selected=st.selectbox("Consulta guardada (UTC)",names,index=names.index(st.session_state["ultima_cuota"]) if st.session_state.get("ultima_cuota") in names else 0)
d=pd.read_csv(SNAPS/selected,dtype={"event_id":str,"casa_id":str,"fixture_id":str})
meta=SNAPS/Path(selected).with_suffix(".json")
if meta.is_file() and json.loads(meta.read_text(encoding="utf-8")).get("parcial"):
    st.warning("Esta consulta fue parcial; pueden faltar partidos o casas.")
es_csv=d.fuente.eq(SOURCE)
fresh=vigentes(d[~es_csv])
if es_csv.any():
    st.warning("El CSV es una fotografía histórica publicada, no una cotización vigente. Los boletos basados en ella son exclusivamente experimentales.")
    if st.checkbox("Permitir boletos de simulación con capturas CSV de hasta 7 días",value=True):
        fresh=pd.concat([fresh,vigentes(d[es_csv],max_horas=168)],ignore_index=True)
a,b,c=st.columns(3)
a.metric("Cuotas guardadas",len(d));b.metric("Cuotas aptas para simulación",len(fresh));c.metric("Casas en consulta",d.casa_id.nunique())
st.caption("API: máximo 4 horas de antigüedad. CSV: hasta 7 días si se habilita. Se excluyen partidos iniciados. No se garantiza disponibilidad ni precio actual.")
st.subheader("1 · Comparar cuotas")
show=st.checkbox("Mostrar también cotizaciones antiguas (solo consulta)",value=False)
view=d if show else fresh
view=view.copy()
view["Marca en directorio CO"]=view.casa.map(lambda x:"Revisar portal CO" if marca_co(x) else "No identificada")
st.caption("Coincidencia de marca solamente. Verifica la autorización y la oferta local en el directorio de Coljuegos.")
st.markdown("[Directorio oficial de operadores autorizados]("+DIRECTORIO+")")
markets=st.multiselect("Mercados",sorted(view.mercado.unique()),default=sorted(view.mercado.unique()))
view=view[view.mercado.isin(markets)]
columnas=["partido","casa","mercado","linea","lado","cuota","prob_modelo","prob_implicita","prob_mercado_sin_margen","actualizada_utc","fuente","Marca en directorio CO"]
st.dataframe(view[columnas],hide_index=True,width='stretch',
    column_config={x:st.column_config.NumberColumn(format="percent") for x in ("prob_modelo","prob_implicita","prob_mercado_sin_margen")})
st.download_button("Exportar comparación CSV",view.to_csv(index=False).encode("utf-8-sig"),"cuotas_comparadas.csv","text/csv")
if fresh.empty:
    st.warning("No hay cuotas recientes para un boleto nuevo. Actualiza la consulta.")
    st.stop()
st.subheader("2 · Boleto virtual")
books=fresh.drop_duplicates("casa_id").set_index("casa_id").casa.to_dict()
book=st.selectbox("Casa para el boleto de prueba",list(books),format_func=books.get)
eligible=fresh[fresh.casa_id==book].copy()
eligible["leg_id"]=eligible.event_id+"|"+eligible.mercado+"|"+eligible.linea.fillna(-1).astype(str)+"|"+eligible.lado
eligible=eligible.drop_duplicates("leg_id")
labels=dict(zip(eligible.leg_id,eligible.partido+" · "+eligible.mercado+" "+eligible.linea.fillna("").astype(str)+" "+eligible.lado+" · "+eligible.cuota.map(lambda x:f"{x:.2f}")))
col1,col2=st.columns(2)
n=col1.slider("Selecciones del borrador",1,4,2)
minimum=col2.slider("Probabilidad mínima estimada",0.,.95,.55,.05)
draft=borrador(eligible,book,n,minimum)
widget="boleto_"+selected+"_"+book
if st.button("Generar borrador simulado"):
    st.session_state[widget]=draft.leg_id.tolist()
chosen=st.multiselect("Selecciones del boleto",eligible.leg_id.tolist(),format_func=labels.get,key=widget,max_selections=4)
st.caption("Borrador descriptivo por probabilidad del modelo, no pronóstico seguro. Una selección por partido; no combina mercados correlacionados del mismo encuentro.")
leg=eligible[eligible.leg_id.isin(chosen)]
units=st.number_input("Unidades virtuales",min_value=1,max_value=10000,value=100)
if len(leg):
    try: result=resumen(leg,units)
    except ValueError as e: st.warning(str(e));st.stop()
    st.dataframe(leg[["partido","mercado","linea","lado","cuota","prob_modelo"]],hide_index=True,
        column_config={"prob_modelo":st.column_config.NumberColumn(format="percent")},width='stretch')
    a,b,c=st.columns(3)
    a.metric("Cuota combinada teórica",f"{result['cuota_teorica']:.2f}")
    b.metric("Prob. conjunta (independencia)",f"{result['prob_independencia']:.1%}")
    c.metric("Retorno bruto si acierta",f"{result['retorno_bruto_si_acierta']:,.2f} u")
    st.write(f"Ganancia neta hipotética: {result['ganancia_neta_si_acierta']:,.2f} u · "
        f"Pérdida si falla una selección: {result['perdida_si_falla']:,.0f} u.")
    st.caption("Multiplicar probabilidades supone independencia, no verificada. La cuota combinada es teórica; "
        "el operador puede rechazar combinaciones o aplicar reglas distintas. No se incluyen impuestos, comisiones ni devoluciones.")
    payload={"simulado":True,"casa_proveedor":books[book],"coincidencia_marca_CO":marca_co(books[book]),
        "directorio_verificacion":DIRECTORIO,"resumen":result,
        "selecciones":json.loads(leg.drop(columns="leg_id").to_json(orient="records",date_format="iso",force_ascii=False))}
    st.download_button("Descargar boleto de prueba JSON",json.dumps(payload,ensure_ascii=False,indent=2),
        "boleto_simulado.json","application/json")
    st.download_button("Descargar boleto de prueba CSV",leg.drop(columns="leg_id").to_csv(index=False).encode("utf-8-sig"),
        "boleto_simulado.csv","text/csv")
else: st.caption("Elige selecciones manualmente o genera un borrador.")
st.caption("Solo para simulación y evaluación del modelo. Si eres mayor de edad y consideras usar un operador real, verifica autorización local, precio y reglas. No hay enlaces de apuesta ni transacciones automatizadas.")
