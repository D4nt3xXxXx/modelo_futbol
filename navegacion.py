"""Menú lateral común a todas las páginas de la aplicación (en español y con el orden de uso)."""
import streamlit as st

PAGINAS = [
    ('app.py', 'Inicio · próximos partidos', '⚽'),
    ('pages/00_Centro_de_control.py', 'Centro de control', '🛰️'),
    ('pages/03_Prueba_diaria.py', 'Estadísticas por mercado y prueba diaria', '📊'),
    ('pages/02_Cuotas_y_boletos.py', 'Cuotas y boletos de prueba', '🎟️'),
    ('pages/04_Centro_prepartido.py', 'Centro prepartido', '📋'),
    ('pages/05_Validacion_del_modelo.py', 'Validación del modelo', '✅'),
]
SECUNDARIAS = [('pages/01_Laboratorio_predictivo.py', 'Laboratorio manual (V1 / V2 / V3)', '🧪')]


def barra():
    """Dibuja el menú en la barra lateral (el menú automático de Streamlit está desactivado en .streamlit/config.toml)."""
    with st.sidebar:
        for ruta, nombre, icono in PAGINAS:
            st.page_link(ruta, label=nombre, icon=icono)
        with st.expander('Herramientas secundarias'):
            for ruta, nombre, icono in SECUNDARIAS:
                st.page_link(ruta, label=nombre, icon=icono)
        st.divider()
