# Motor experimental V2 e importación API-Football

## Instalación
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-v2.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Importar datos
Proveedor elegido: API-Football de API-Sports v3 (https://www.api-football.com/documentation-v3).
Crea una clave en https://dashboard.api-football.com/ y no la compartas ni la subas al repo.
```powershell
.\.venv\Scripts\python.exe api_football.py --desde 2020 --hasta 2025 --max-requests 90 --por-minuto 9
```
Solicita clave sin eco o lee API_FOOTBALL_KEY del entorno. El rango se refiere a temporadas por año de inicio. Los detalles FT se almacenan por fixture ID en datos/api_football/fixtures, incluyendo eventos, estadísticas, alineaciones y jugadores si API los devuelve. Se reutiliza la caché al repetir el mismo comando. Si el plan rechaza lotes, use --lote 1. Revise cuotas y temporadas autorizadas; la descarga se pausa en errores y no reintenta automáticamente. Para 2016–2019 calendario se requieren temporadas 2015–2019. No se rellenan datos faltantes ni se mezclan proveedores. El CSV generado puede ser parcial; el laboratorio aplica cobertura mínima. El importador no refresca temporadas en caché (para temporadas en curso, utilice un rango/caché actualizada explícitamente). No se incluyen secretos ni datos API en Git.
Importación y entrenamiento separados. Use el archivo datos/api_football/partidos_2020_2025.csv en Laboratorio, opción Personalizado, inicio 2021 y evaluación 2024 (comparación diagnóstica). Para evaluación 2025 use datos 2022–2024 y no ajuste con las métricas 2025. No afirmar que hay test final independiente si ya se usó para seleccionar métodos.

## V2
Se conservan V1 y producción. V2 reconstruye historia por día, añade xG/xGA, posesión, paradas, pases y tiros dentro del área históricos si existen, rendimiento condicionado local/visitante, empates, H2H y diferencia de descanso. No usa estadísticas del partido que predice. Los modelos de conteo V2 también usan nuevas variables. Para 1X2 se añaden regresión logística, XGBoost directo, CatBoost y LightGBM. Cada semana se ajustan con datos anteriores a los últimos 180 días; se calibra temperatura en la primera mitad de esos 180 días y se aprende mezcla convexa en la segunda mitad. Pesos por liga solo si hay 80 observaciones, si no global. Dixon-Coles y mezcla original siguen como referencias separadas. Los clasificadores V2 optimizan Log Loss y no fuerzan empates. No se garantiza mejora. XGBoost CUDA si se selecciona; los demás CPU. No se reutilizan modelos actuales. No se incorporan lesiones retrospectivas, alineación actual, predicciones del proveedor, cuotas ni agregados de temporada sin snapshots prepartido. Las alineaciones/jugadores se conservan en crudo, no se usan como features todavía.
El motor V2 no es una réplica de 144 variables; no incluye SHAP, Optuna ni calibración de los mercados de conteo. El selector de confianza es descriptivo y no valida un umbral fuera de muestra. Para comparar versiones ejecutar mismo rango y mismo CSV. El panel muestra matriz de confusión, cobertura, acierto y Log Loss.
