# Comparador de cuotas y boletos de prueba

En la aplicación, actualiza las predicciones de producción. Abre **Cuotas y boletos de prueba**.
La integración utiliza API-Football v3 (API-Sports) /fixtures y /odds. Es una consulta de datos de solo lectura; no entra en cuentas ni ejecuta apuestas.
Introduce la clave en el campo de contraseña o define API_FOOTBALL_KEY localmente. No se guarda en archivos ni GitHub.
Selecciona partidos y límites de peticiones; la actualización es manual. Cada consulta almacena una captura local con hora de actualización del proveedor, hora de consulta, predicción prepartido y auditoría de coincidencia. No se consulta internet durante el backtest.
Se usa el histórico de predicciones del notebook 07 (modelo de producción original). V2 todavía es experimental y no genera predicciones en vivo.
La unión ESPN/API requiere competición exacta, local/visitante normalizados y comienzo UTC con tolerancia de 15 minutos. Los casos ambiguos o no coincidentes se omiten. Solo tres ligas, no copas.
Mercados: 1X2, ambos marcan, totales de goles y córners a media unidad, tarjetas amarillas y faltas solo cuando nombre del mercado y línea son explícitos y existe la probabilidad correspondiente guardada. Se excluyen tarjetas genéricas, líneas enteras, asiáticas, parciales y cualquier mercado no mapeado. No se extrapolan probabilidades ni inventan cuotas. La cobertura depende del proveedor.
Las cuotas antiguas (más de cuatro horas desde la actualización de API) no entran en un nuevo boleto; el usuario puede consultarlas como historia. API-Football indica actualización aproximada cada tres horas y retención limitada; no se afirma información en vivo. La marca puede coincidir con el directorio colombiano, pero no se garantiza precio local. Consulte https://www.coljuegos.gov.co/publicaciones/301841/juegosonline/ (directorio vigente al consultar).
Boleto de prueba: máximo cuatro selecciones, una por partido y una misma casa, unidades exclusivamente virtuales; el borrador selecciona por probabilidad estimada, sin garantía de rentabilidad. La multiplicación de probabilidades presupone independencia; la cuota combinada es teórica y no es una oferta vinculante. Se descargan JSON/CSV.
Los snapshots son locales (datos/cuotas_api); el módulo no descarga cuotas históricas de 2024, no liquida boletos ni calcula ROI prospectivo automáticamente en esta versión.
Pruebas: .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_cuotas.py"
