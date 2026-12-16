# Prueba diaria virtual multímercado

Panel 03: seleccionar fecha y partidos. Usa los pronósticos guardados de producción y el histórico local desde 2022, sin API ni reentrenamiento. Muestra todas las líneas .5 disponibles: goles, córners, amarillas, faltas, 1X2, ambos marcan y doble oportunidad (sumas de 1X2). Más/menos se calcula como p y 1-p. No se inventan probabilidades de mercados ausentes. Las frecuencias de local en casa y visitante fuera usan exclusivamente partidos de liga anteriores al día de generación del pronóstico; se excluyen datos faltantes. Si hay menos de 20 observaciones por lado, el pronóstico se muestra pero no entra en el boleto automático. No se validan copas mediante frecuencias de liga.

Cuotas teóricas automáticas 1/p, no cotizaciones reales ni ventaja de mercado. El filtro de cada selección es min(p, frecuencia local, frecuencia visitante), no una probabilidad calibrada. Búsqueda acotada por score, cuota máxima 40, de una a cuatro selecciones, una por encuentro, sin forzar picks. Probabilidad conjunta bajo independencia no validada. El panel se recalcula con los filtros, no necesita pulsar botón. Los CSV aportados son opcionales y se procesan por casa; su disponibilidad y vigencia no se verifican. Descargas CSV. No se realizan apuestas. No se ha sustituido producción con V2.

Pruebas: python -m unittest discover -s tests -p "test_prueba_diaria.py".

## Cuota objetivo
Modo adicional que busca la cuota combinada más cercana por debajo del objetivo (máximo 40), con búsqueda acotada por rangos de cuota. Mantiene un máximo de diez partidos distintos, un mercado por encuentro y el mínimo elegido por selección. No garantiza óptimo global ni que se alcance el objetivo; advierte el límite matemático para cuotas teóricas. Los nombres de selecciones son descripciones en español, no nombres verificados de un operador. Las cuotas teóricas no son ofertas reales. Los boletos siguen siendo virtuales.
