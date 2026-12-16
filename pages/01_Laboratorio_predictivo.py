"""Pagina Streamlit: ejecuta el laboratorio en un proceso aislado de la app."""
import subprocess
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd
import streamlit as st

ROOT=Path(__file__).resolve().parents[1]
st.set_page_config(page_title="Laboratorio predictivo",layout="wide")
st.title("Laboratorio de validacion predictiva")
st.caption("Walk-forward estricto | Premier League, LaLiga y Ligue 1")
st.warning("Prueba de referencia causal reducida, no del modelo de produccion de 144 variables. "
           "El repositorio original comienza en agosto de 2019; hace falta importar el historico 2016-2019.")
st.write("Se pronostica cada dia antes de revelar sus resultados. Reentrenamiento semanal. "
         "No se consultan APIs, cuotas futuras ni modelos entrenados existentes.")
path=st.text_input("CSV historico local (ruta en el equipo donde corre Streamlit)",
                   value=str(ROOT/"datos"/"partidos_2016_2019.csv"))
a,b=st.columns(2)
inicio=a.number_input("Primer anio de entrenamiento",min_value=1900,max_value=2098,value=2016,step=1)
prueba=b.number_input("Anio de evaluacion",min_value=1901,max_value=2099,value=2019,step=1)
st.caption(f"Entrenamiento inicial: {inicio}-{prueba-1}. Bloqueo de red y separacion temporal obligatorios.")
audit,run=st.columns(2)
do_audit=audit.button("Auditar cobertura sin entrenar")
do_run=run.button("Ejecutar prueba offline",type="primary")
if do_audit or do_run:
    if inicio>=prueba or not Path(path).is_file():
        st.error("Seleccione un CSV local existente y un periodo valido.")
    else:
        dest=ROOT/"laboratorio_resultados"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        cmd=[sys.executable,str(ROOT/"laboratorio.py"),"--datos",path,"--inicio",str(inicio),
             "--prueba",str(prueba),"--salida",str(dest)]
        if do_audit: cmd.append("--solo-auditar")
        with st.spinner("Procesando exclusivamente datos locales..."):
            p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace")
        if p.returncode:
            st.error("La prueba no se completo; no hay metricas validas.")
            st.code(p.stderr or p.stdout)
        else:
            st.success("Auditoria de cobertura superada." if do_audit else "Evaluacion completada.")
            with st.expander("Registro de ejecucion"):
                st.code(p.stdout)
            if do_run: st.session_state["lab_ultimo"]=str(dest)
if st.session_state.get("lab_ultimo"):
    dest=Path(st.session_state["lab_ultimo"])
    if (dest/"manifiesto.json").is_file():
        st.subheader("Resultados de la ultima prueba completada")
        m=pd.read_csv(dest/"metricas.csv")
        st.dataframe(m,use_container_width=True)
        st.subheader("Calibracion")
        st.dataframe(pd.read_csv(dest/"calibracion.csv"),use_container_width=True)
        for n in ("predicciones_congeladas.csv","resultados_reales.csv","metricas.csv","calibracion.csv","manifiesto.json"):
            st.download_button("Descargar "+n,(dest/n).read_bytes(),file_name=n,key=n)
