"""Panel de validacion visual. Solo consume datos locales y corridas verificadas."""
import os
import sys
import json
import subprocess
from datetime import datetime
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "laboratorio_resultados"
LIGAS = ["Premier League", "LaLiga", "Ligue 1"]
EVENTOS = {"1X2":"Resultado 1X2", "goles":"Goles", "corners":"Córners",
           "amarillas":"Tarjetas amarillas", "faltas":"Faltas"}
LINEAS = {"goles":[1.5,2.5,3.5],"corners":[8.5,9.5,10.5,11.5],
          "amarillas":[3.5,4.5,5.5],"faltas":[20.5,22.5,24.5,26.5]}
PRINCIPAL = {"goles":2.5,"corners":9.5,"amarillas":4.5,"faltas":22.5}
MODELOS = {"simple":"Promedio histórico","xgb":"XGBoost","dc":"Dixon-Coles","mezcla":"Híbrido 50/50","logistica":"Regresión logística","directo":"XGBoost 1X2","catboost":"CatBoost 1X2","lightgbm":"LightGBM 1X2","ensemble_v2":"Ensemble calibrado V2","mercados_v3":"Mercados calibrados V3"}
RESULTADO = {"H":"Local","D":"Empate","A":"Visitante"}
COLORES = ["#8da2b5","#4da3ff","#b49aff","#20c997","#f9c74f","#fb7185","#a3e635","#f97316","#38bdf8","#facc15"]

st.set_page_config(page_title="Laboratorio predictivo",page_icon="🧪",layout="wide")
st.markdown("""<style>
.block-container {max-width:1450px;padding-top:2.2rem}
[data-testid="stMetric"] {border:1px solid #344154;border-radius:12px;padding:14px}
[data-testid="stMetricValue"] {font-size:1.65rem}
</style>""",unsafe_allow_html=True)
st.title("Laboratorio de validación predictiva")
st.caption("BACKTEST OFFLINE  ·  WALK-FORWARD  ·  SEPARACIÓN TEMPORAL")
st.info("Benchmark causal reducido. No reutiliza los modelos entrenados actuales ni equivale a validar las 144 variables. "
        "Las métricas aparecen solo cuando se completa una corrida real.")
vista=st.radio("Sección",["⚙️ Nueva prueba","📊 Resultados visuales","📁 Historial y auditoría"],horizontal=True,key="lab_vista",label_visibility="collapsed")


def cobertura_view(report):
    if not report:
        return
    if report.get("valido"):
        st.success("Cobertura mínima superada. La exhaustividad del origen debe verificarse por separado.")
    else:
        st.error("Cobertura insuficiente. El entrenamiento queda bloqueado.")
    rows=[]
    for r in report.get("cobertura",[]):
        ev=r.get("cobertura_eventos",{})
        rows.append(dict(Liga=r["liga"],Año=r["anio"],Partidos=r["partidos"],
                         Enero_junio=r.get("semestre1"),Julio_diciembre=r.get("semestre2"),
                         Inicio=r["primera"],Fin=r["ultima"],
                         **{EVENTOS[k]:v for k,v in ev.items()}))
    if rows:
        d=pd.DataFrame(rows)
        st.altair_chart(alt.Chart(d).mark_bar(cornerRadiusEnd=3).encode(
            x=alt.X("Año:O",title="Año calendario"),
            xOffset="Liga:N", y=alt.Y("Partidos:Q",title="Partidos en CSV"),
            color=alt.Color("Liga:N",scale=alt.Scale(range=COLORES[:3])),
            tooltip=["Liga","Año","Partidos","Inicio","Fin"]).properties(height=260),use_container_width=True)
        st.dataframe(d,hide_index=True,use_container_width=True,
                     column_config={EVENTOS[k]:st.column_config.NumberColumn(format="percent") for k in LINEAS})
    if report.get("errores"):
        with st.expander("Motivos del bloqueo",expanded=True):
            for e in report["errores"]: st.write("• "+e)


def ejecutar(path,inicio,prueba,solo,modo,hilos,diagnostico=False,version="v1"):
    dest=RUNS/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    cmd=[sys.executable,"-u",str(ROOT/"laboratorio.py"),"--datos",str(path),
         "--inicio",str(inicio),"--prueba",str(prueba),"--salida",str(dest)]
    cmd.extend(["--dispositivo",modo,"--hilos",str(hilos),"--version",version])
    if solo: cmd.append("--solo-auditar")
    if diagnostico: cmd.append("--diagnostico-hardware")
    env=os.environ.copy()
    env.update(PYTHONIOENCODING="utf-8",OMP_NUM_THREADS=str(hilos),OPENBLAS_NUM_THREADS=str(hilos),MKL_NUM_THREADS=str(hilos))
    bar=st.progress(0,text="Verificando datos locales")
    status=st.empty()
    logs=[]
    report=None
    try:
        with subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,encoding="utf-8",errors="replace",env=env) as p:
            for line in p.stdout:
                line=line.rstrip()
                try: msg=json.loads(line)
                except (ValueError,TypeError):
                    logs.append(line);continue
                if not isinstance(msg,dict): logs.append(line);continue
                if msg.get("tipo")=="auditoria":
                    report=msg
                    st.session_state["lab_audit"]=msg
                    status.info("Cobertura revisada; iniciando cálculos." if msg.get("valido") else "Faltan datos históricos.")
                elif msg.get("tipo")=="hardware":
                    st.session_state["lab_hardware"]=msg
                    status.info(f"Entrenamiento: {msg['dispositivo']} · {msg['hilos']} hilos CPU")
                elif msg.get("tipo")=="progreso":
                    n,total=msg["n"],msg["total"]
                    etapa={"preparando":"Reconstruyendo historial","reentrenando":"Reentrenando modelos",
                           "prediciendo":"Validando partidos","evaluando":"Calculando métricas"}[msg["etapa"]]
                    pct=min(.99,n/max(1,total))
                    bar.progress(pct,text=f"{etapa} · {n:,}/{total:,} partidos · {msg['fecha']}")
                else: logs.append(line)
            code=p.wait()
    except OSError as e:
        st.error(str(e));return
    if report is not None: st.session_state["lab_audit"]=report
    if code:
        bar.empty();status.error("Prueba bloqueada o fallida. No se publican métricas parciales.")
    elif diagnostico:
        bar.progress(1.,text="Diagnóstico de hardware completado");status.success("Diagnóstico completado.")
    elif solo:
        bar.progress(1.,text="Auditoría completada");status.success("Auditoría completada.")
    elif (dest/"manifiesto.json").is_file():
        bar.progress(1.,text="Prueba completada")
        status.success("Prueba completada. Abre Resultados visuales.")
        st.session_state["lab_ultimo"]=str(dest)
    else:
        status.error("No existe un manifiesto de corrida completa.")
    if logs:
        with st.expander("Registro de ejecución",expanded=bool(code)): st.code("\n".join(logs[-100:]))


if vista.startswith('⚙️'):
    st.subheader("1 · Período y fuente de datos")
    opcion=st.radio("Experimento",["2021–2023 → 2024 (datos del repositorio)",
                                 "2016–2018 → 2019 (requiere histórico adicional)","Personalizado"],
                    horizontal=False)
    if opcion.startswith("2021"):
        ini,fin=2021,2024
        default=ROOT/"datos"/"partidos_cuotas.csv"
    elif opcion.startswith("2016"):
        ini,fin=2016,2019
        default=ROOT/"datos"/"partidos_2016_2019.csv"
    else:
        a,b=st.columns(2)
        ini=int(a.number_input("Entrenar desde",min_value=1900,max_value=2098,value=2021))
        fin=int(b.number_input("Año de prueba",min_value=1901,max_value=2099,value=2024))
        default=ROOT/"datos"/"partidos_cuotas.csv"
    importados=sorted(list((ROOT/"datos"/"api_football").glob("partidos_*.csv"))+list((ROOT/"datos"/"football_data_libre").glob("partidos_*.csv")))
    fuentes=[default]+[x for x in importados if x!=default]
    fuente=st.selectbox("Fuente local",[str(x) for x in fuentes]+["Otra ruta"],format_func=lambda x: Path(x).name if x!="Otra ruta" else x)
    ruta=st.text_input("CSV histórico local",value=fuente if fuente!="Otra ruta" else str(default),key="ruta_"+opcion+"_"+fuente)
    with st.expander("Ampliar dataset gratis, sin clave"):
        st.code(r".\.venv\Scripts\python.exe fuentes_libres.py --desde 2015 --hasta 2025 --solo-local",language="powershell")
        st.caption("Football-Data: importa CSV autorizados en datos/football_data_libre/cache (por ejemplo 1516_E0.csv). Comprueba condiciones de uso antes de automatizar. También puedes usar el dataset existente del repositorio.")
    with st.expander("Ampliar dataset con API-Football (opcional)"):
        st.caption("La importación es un proceso online separado. El backtest permanece offline. No se guardan claves en el repositorio.")
        st.code(r".\.venv\Scripts\python.exe api_football.py --desde 2020 --hasta 2025 --max-requests 90 --por-minuto 9",language="powershell")
        st.caption("El script solicita la API key sin mostrarla. Ajusta temporadas a tu plan; repite el comando para reanudar. Luego selecciona el CSV importado aquí.")
    path=Path(ruta).expanduser()
    if not path.is_absolute(): path=ROOT/path
    a,b,c=st.columns(3)
    a.metric("Entrenamiento inicial",f"{ini}–{fin-1}")
    b.metric("Evaluación",str(fin))
    c.metric("Competiciones","3")
    st.caption("Premier League · LaLiga · Ligue 1")
    st.markdown("**Protocolo:** predicción diaria → revelar resultados → actualizar historial → reentrenar semanalmente.")
    st.caption("Bloqueo de red del proceso Python obligatorio; para aislamiento de sistema operativo, desconecta la red. "
               "El calendario retrospectivo se considera disponible; no se utilizan alineaciones ni cuotas.")
    version=st.radio("Motor de validación",["v3","v2","v1"],format_func=lambda v:{"v3":"V3 · calibración de goles, córners, tarjetas y faltas","v2":"V2 · clasificación 1X2 y ensemble calibrado","v1":"V1 · referencia original"}[v],horizontal=True)
    if version in ("v2","v3"): st.caption("Instala requirements-v2.txt. La calibración y los pesos usan únicamente datos anteriores a cada corte semanal.")
    st.subheader("Aceleración de entrenamiento")
    aa,bb=st.columns(2)
    modo=aa.selectbox("Dispositivo",["auto","cpu","cuda"],format_func=lambda v:{"auto":"Automático (CUDA o CPU)","cpu":"CPU","cuda":"NVIDIA CUDA (obligatoria)"}[v])
    max_hilos=max(1,os.cpu_count() or 1)
    hilos=bb.number_input("Hilos de CPU",min_value=1,max_value=max_hilos,value=min(2,max_hilos),step=1)
    st.caption("CUDA acelera XGBoost si es compatible; Dixon-Coles, preparación de datos y gráficos conservan CPU. Automático verifica CUDA y usa CPU si no está disponible.")
    if st.button("Comprobar GPU / CPU"):
        st.session_state.pop("lab_hardware",None)
        ejecutar(path,ini,fin,False,modo,int(hilos),diagnostico=True)
    hw=st.session_state.get("lab_hardware")
    if hw:
        st.write("Último dispositivo comprobado: **"+hw["dispositivo"]+"**")
        st.caption(hw["detalle"])
    valid=ini<fin and path.is_file()
    if not valid: st.warning("No se encontró el CSV o el período no es válido. Selecciona un archivo local existente.")
    a,b=st.columns(2)
    aud=a.button("Auditar cobertura",disabled=not valid,use_container_width=True)
    run=b.button("Ejecutar prueba offline",type="primary",disabled=not valid,use_container_width=True)
    if aud or run:
        st.session_state.pop("lab_audit",None)
        ejecutar(path,ini,fin,aud,modo,int(hilos),version=version)
    st.subheader("2 · Cobertura del histórico")
    if st.session_state.get("lab_audit"):
        st.caption("Última auditoría ejecutada (no necesariamente corresponde a la selección actual).")
        cobertura_view(st.session_state["lab_audit"])
    else: st.caption("Pulsa Auditar cobertura para ver partidos disponibles por liga y año.")


def runs():
    return sorted([p for p in RUNS.glob("*") if (p/"manifiesto.json").is_file()],reverse=True)


@st.cache_data(show_spinner=False, max_entries=8)
def cargar_corrida(ruta, huella):
    dest=Path(ruta)
    m=pd.read_csv(dest/"metricas.csv")
    p=pd.read_csv(dest/"predicciones_congeladas.csv")
    real=pd.read_csv(dest/"resultados_reales.csv")
    cal=pd.read_csv(dest/"calibracion.csv")
    d=p.merge(real,on=["fecha","liga","local","visita"],validate="one_to_one")
    d["fecha"]=pd.to_datetime(d["fecha"])
    d["Partido"]=d.fecha.dt.strftime("%Y-%m-%d")+" · "+d.local+" vs "+d.visita
    manifest=json.loads((dest/"manifiesto.json").read_text(encoding="utf-8"))
    return m,d,cal,manifest


def color():
    return alt.Color("Modelo:N",scale=alt.Scale(domain=list(MODELOS.values()),range=COLORES))


def seleccionar(choices):
    labels={}
    for p in choices:
        try:
            m=json.loads((p/"manifiesto.json").read_text(encoding="utf-8"))
            labels[p]=f"{m.get('version_motor','v1').upper()} · {m['inicio']}–{m['fin_entrenamiento']} → {m['prueba']} | {p.name}"
        except (OSError,ValueError,KeyError):
            labels[p]=p.name
    last=Path(st.session_state.get("lab_ultimo",""))
    idx=choices.index(last) if last in choices else 0
    return st.selectbox("Corrida completada",choices,index=idx,format_func=lambda p:labels[p],key="lab_run")


if vista.startswith('📊'):
    choices=runs()
    if not choices:
        st.info("Aún no hay pruebas completadas. Ejecuta primero el experimento 2021–2023 → 2024 o aporta el histórico de 2016–2019.")
    else:
        dest=seleccionar(choices)
        try:
            huella=tuple((dest/n).stat().st_mtime_ns for n in ("metricas.csv","predicciones_congeladas.csv","resultados_reales.csv","calibracion.csv","manifiesto.json"))
            m,d,cal,manifest=cargar_corrida(str(dest),huella)
        except (OSError,ValueError,KeyError) as e:
            st.error("Corrida inválida: "+str(e));st.stop()
        st.caption(f"Evaluación {manifest['prueba']} · {len(d):,} partidos · benchmark reducido")
        if manifest.get("hardware"): st.caption("Entrenamiento XGBoost: "+manifest["hardware"]["dispositivo"])
        a,b,c=st.columns(3)
        liga=a.selectbox("Liga",["Todas"]+LIGAS)
        evento=b.selectbox("Evento",list(EVENTOS),format_func=EVENTOS.get)
        linea=c.selectbox("Línea",LINEAS[evento],index=LINEAS[evento].index(PRINCIPAL[evento])) if evento!="1X2" else None
        subset=m[(m.liga==liga)&(m.evento==evento)].copy()
        if linea is not None: subset=subset[pd.to_numeric(subset.linea,errors="coerce").eq(linea)]
        if subset.empty: st.warning("No existen métricas para esta selección.");st.stop()
        subset["Modelo"]=subset.modelo.map(MODELOS)
        dd=d if liga=="Todas" else d[d.liga==liga]
        best=subset.sort_values("log_loss").iloc[0]
        elegido="mercados_v3" if "mercados_v3" in subset.modelo.values else "ensemble_v2" if "ensemble_v2" in subset.modelo.values else "mezcla"
        hybrid=subset[subset.modelo==elegido].iloc[0]
        a,b,c,e=st.columns(4)
        a.metric("Partidos evaluados",f"{int(hybrid.n):,}")
        b.metric("Acierto "+MODELOS[elegido],f"{hybrid.accuracy:.1%}")
        c.metric("Log Loss "+MODELOS[elegido],f"{hybrid.log_loss:.4f}")
        e.metric("Menor Log Loss",MODELOS[best.modelo],f"{best.log_loss:.4f}",delta_color="off")
        st.caption("El menor Log Loss indica mejor calidad probabilística en esta muestra. No es una garantía de rendimiento futuro.")
        if evento=="1X2" and "recall_empate" in subset:
            st.dataframe(subset[["Modelo","recall_empate","n_empates","pred_empates"]].rename(
                columns={"recall_empate":"Empates detectados","n_empates":"Empates reales","pred_empates":"Empates predichos"}),
                hide_index=True,use_container_width=True,column_config={"Empates detectados":st.column_config.NumberColumn(format="percent")})
        anteriores=[]
        for otro in choices:
            if otro==dest: continue
            try:
                mm=json.loads((otro/"manifiesto.json").read_text(encoding="utf-8"))
                if all(mm.get(k)==manifest.get(k) for k in ("inicio","prueba","sha256_datos")):
                    anteriores.append((otro,mm))
            except (OSError,ValueError): continue
        if anteriores:
            with st.expander("Comparación con otras corridas del mismo dataset y período"):
                comp=[]
                for otro,mm in [(dest,manifest)]+anteriores:
                    z=pd.read_csv(otro/"metricas.csv")
                    z=z[(z.liga==liga)&(z.evento==evento)]
                    if linea is not None: z=z[pd.to_numeric(z.linea,errors="coerce").eq(linea)]
                    z=z.copy();z["Versión"]=mm.get("version_motor","v1");z["Corrida"]=otro.name
                    comp.append(z[["Versión","Corrida","modelo","n","accuracy","log_loss","brier"]])
                st.dataframe(pd.concat(comp,ignore_index=True),hide_index=True,use_container_width=True)
                st.caption("Comparación diagnóstica; no selecciones un modelo en este año y después lo declares prueba independiente.")
        a,b=st.columns(2)
        a.altair_chart(alt.Chart(subset).mark_bar(cornerRadiusEnd=5).encode(
            x=alt.X("accuracy:Q",title="Acierto",axis=alt.Axis(format="%"),scale=alt.Scale(domain=[0,1])),
            y=alt.Y("Modelo:N",sort="-x",title=None),color=color(),
            tooltip=["Modelo",alt.Tooltip("accuracy:Q",format=".2%"),"n"]).properties(title="Acierto por modelo",height=230),use_container_width=True)
        b.altair_chart(alt.Chart(subset).mark_bar(cornerRadiusEnd=5).encode(
            x=alt.X("log_loss:Q",title="Log Loss (menor es mejor)"),y=alt.Y("Modelo:N",sort="x",title=None),
            color=color(),tooltip=["Modelo",alt.Tooltip("log_loss:Q",format=".4f"),"n"]).properties(title="Error probabilístico",height=230),use_container_width=True)
        st.dataframe(subset[["Modelo","n","accuracy","log_loss","brier","mae"]].rename(
            columns={"n":"Partidos","accuracy":"Acierto","log_loss":"Log Loss","brier":"Brier","mae":"MAE total"}),
            hide_index=True,use_container_width=True,column_config={"Acierto":st.column_config.NumberColumn(format="percent")})
        st.subheader("Evolución mensual y calibración")
        model=st.selectbox("Modelo para el análisis detallado",subset.modelo.tolist(),format_func=MODELOS.get,
                           index=subset.modelo.tolist().index(elegido))
        if evento=="1X2":
            q=dd[[f"{model}_{k}" for k in "HDA"]].to_numpy()
            pred=np.array(list("HDA"))[q.argmax(axis=1)]
            hit=(pred==dd.real_HDA.to_numpy()).astype(float)
            confidence=q.max(axis=1)
            st.subheader("Diagnóstico 1X2 y umbral de confianza")
            conf=pd.crosstab(dd.real_HDA,pd.Series(pred,index=dd.index),rownames=["Real"],colnames=["Predicho"]).reindex(index=list("HDA"),columns=list("HDA"),fill_value=0)
            conf.index=[RESULTADO[k] for k in conf.index];conf.columns=[RESULTADO[k] for k in conf.columns]
            st.dataframe(conf,use_container_width=True)
            umbral=st.slider("Confianza mínima",0.,.95,.60,.05)
            mask=confidence>=umbral
            a,b,c=st.columns(3)
            a.metric("Partidos seleccionados",int(mask.sum()))
            b.metric("Cobertura",f"{mask.mean():.1%}")
            c.metric("Acierto filtrado",f"{hit[mask].mean():.1%}" if mask.any() else "Sin muestra")
            st.caption("Filtro descriptivo del período; no implica que ese umbral funcione en años futuros.")
            cf=pd.DataFrame({"p":confidence,"y":hit})
            cf["bin"]=np.minimum((cf.p*10).astype(int),9)
            cc=cf.groupby("bin",as_index=False).agg(prob_media=("p","mean"),frecuencia=("y","mean"),n=("y","size"))
        else:
            vals=dd[f"real_{evento}"].to_numpy(dtype=float)
            prob=dd[f"{model}_{evento}_{linea}"].to_numpy(dtype=float)
            hit=np.where(np.isfinite(vals)&np.isfinite(prob),((prob>=.5)==(vals>linea)).astype(float),np.nan)
            cc=cal[(cal.liga==liga)&(cal.evento==evento)&(cal.modelo==model)&
                   pd.to_numeric(cal.linea,errors="coerce").eq(linea)].copy()
        monthly=pd.DataFrame({"Mes":dd.fecha.dt.to_period("M").dt.to_timestamp(),"Acierto":hit})
        monthly=monthly.groupby("Mes",as_index=False).agg(Acierto=("Acierto","mean"),Partidos=("Acierto","count"))
        a,b=st.columns(2)
        a.altair_chart(alt.Chart(monthly).mark_line(point=True,color="#4da3ff").encode(
            x=alt.X("Mes:T",axis=alt.Axis(format="%b")),y=alt.Y("Acierto:Q",axis=alt.Axis(format="%"),scale=alt.Scale(domain=[0,1])),
            tooltip=["Mes:T",alt.Tooltip("Acierto:Q",format=".1%"),"Partidos"]).properties(height=270,title="Acierto por mes"),use_container_width=True)
        ideal=pd.DataFrame({"x":[0,1],"y":[0,1]})
        base=alt.Chart(ideal).mark_line(strokeDash=[5,4],color="#9ca3af").encode(x="x:Q",y="y:Q")
        dots=alt.Chart(cc).mark_circle(color="#20c997",opacity=.9).encode(
            x=alt.X("prob_media:Q",title="Probabilidad media",scale=alt.Scale(domain=[0,1]),axis=alt.Axis(format="%")),
            y=alt.Y("frecuencia:Q",title="Frecuencia observada",scale=alt.Scale(domain=[0,1]),axis=alt.Axis(format="%")),
            size=alt.Size("n:Q",title="Observaciones"),
            tooltip=[alt.Tooltip("prob_media:Q",format=".1%"),alt.Tooltip("frecuencia:Q",format=".1%"),"n"])
        b.altair_chart((base+dots).properties(height=270,title="Calibración de confianza" if evento=="1X2" else "Calibración del evento"),use_container_width=True)
        st.caption("Línea diagonal = calibración ideal. El tamaño de los puntos representa la muestra.")
        st.subheader("Partido a partido")
        detail=dd[["fecha","liga","local","visita","Partido","corte_entrenamiento","entrenamiento_hasta"]].copy()
        if evento=="1X2":
            detail["Predicción"]=[RESULTADO[x] for x in pred]
            detail["Real"]=dd.real_HDA.map(RESULTADO).values
            detail["Confianza"]=confidence
        else:
            detail["Predicción"]=np.where(prob>=.5,"Más","Menos")
            detail["Real"]=np.where(np.isfinite(vals),np.where(vals>linea,"Más","Menos"),"Sin dato")
            detail["Confianza"]=np.maximum(prob,1-prob)
            detail["Total esperado"]=dd[f"{model}_{evento}_media"].values
            detail["Total real"]=vals
        detail["Acierto"]=np.where(np.isnan(hit),"Sin dato",np.where(hit==1,"Correcto","Incorrecto"))
        fil=st.radio("Mostrar",["Todos","Correcto","Incorrecto","Sin dato"],horizontal=True)
        shown=detail if fil=="Todos" else detail[detail.Acierto==fil]
        paginas=max(1,(len(shown)+99)//100)
        pag=st.selectbox("Página de partidos",list(range(1,paginas+1)),key=f"lab_pag_{liga}_{evento}_{linea}_{model}_{fil}_{paginas}")
        visible=shown.iloc[(pag-1)*100:pag*100]
        st.caption(f"{len(shown):,} partidos filtrados · hasta 100 filas por página")
        st.dataframe(visible.drop(columns="Partido"),hide_index=True,use_container_width=True,
                     column_config={"Confianza":st.column_config.NumberColumn(format="percent")})
        st.download_button("Descargar selección CSV",shown.to_csv(index=False).encode("utf-8-sig"),
                           file_name="detalle_validacion.csv",mime="text/csv")
        if len(shown):
            label=st.selectbox("Inspeccionar partido",visible.Partido.tolist())
            match=dd[dd.Partido==label].iloc[0]
            st.write(f"**{match.local} vs {match.visita}** · {match.fecha.date()}")
            st.caption(f"Último resultado usado para ajustar modelos: {match.entrenamiento_hasta} · Corte: {match.corte_entrenamiento}")
            if evento=="1X2":
                probs=pd.DataFrame({"Resultado":["Local","Empate","Visitante"],"Probabilidad":[match[f"{model}_{k}"] for k in "HDA"]})
                st.altair_chart(alt.Chart(probs).mark_bar(color="#4da3ff").encode(
                    x="Resultado:N",y=alt.Y("Probabilidad:Q",scale=alt.Scale(domain=[0,1]),axis=alt.Axis(format="%")),tooltip=["Resultado","Probabilidad"]).properties(height=200),use_container_width=True)
                st.write("Resultado real: **"+RESULTADO[match.real_HDA]+"**")
            else:
                x,y,z=st.columns(3)
                x.metric("Total esperado",f"{match[f'{model}_{evento}_media']:.2f}")
                rr=match[f"real_{evento}"]
                y.metric("Total real",f"{rr:g}" if pd.notna(rr) else "Sin dato")
                z.metric(f"Prob. más de {linea}",f"{match[f'{model}_{evento}_{linea}']:.1%}")

if vista.startswith('📁'):
    st.subheader("Auditoría y trazabilidad")
    st.markdown("[Consultar informe de auditoría del proyecto](https://github.com/D4nt3xXxXx/modelo_futbol/blob/main/docs/AUDITORIA_LABORATORIO.md)")
    choices=runs()
    if not choices: st.caption("No hay corridas finalizadas.")
    else:
        for dest in choices:
            with st.expander(dest.name):
                manifest=json.loads((dest/"manifiesto.json").read_text(encoding="utf-8"))
                st.json(manifest,expanded=False)
                for n in ("predicciones_congeladas.csv","resultados_reales.csv","metricas.csv","calibracion.csv","manifiesto.json"):
                    file=dest/n
                    if file.is_file():
                        st.download_button("Descargar "+n,file.read_bytes(),file_name=n,key=f"{dest.name}_{n}")
