"""Mercados y líneas del modelo de producción (documento maestro, sección 12).

Un solo lugar para lo que antes estaba repetido en los cuadernos 06, 07 y 08, en metricas.py y en
la aplicación: qué mercados hay, sus líneas, su nombre en español y cómo se calcula la probabilidad
de cada línea a partir de la cantidad esperada.

Mercados de TOTAL del partido: el modelo predice el total (local + visitante) y la probabilidad de
cada línea sale de una binomial negativa con la dispersión del total (Poisson si no hay dispersión
extra). Mercados de EQUIPO (córners del local y del visitante): igual, con la dispersión por equipo.
"""
import numpy as np
from scipy.stats import nbinom, poisson

# Evento -> nombre en español, líneas del total, líneas por equipo y columnas del modelo simple
MERCADOS = {
    'goles': {'nombre': 'Goles', 'lineas': [0.5, 1.5, 2.5, 3.5, 4.5]},
    'corners': {'nombre': 'Córners', 'lineas': [7.5, 8.5, 9.5, 10.5, 11.5, 12.5],
                'lineas_equipo': [2.5, 3.5, 4.5, 5.5, 6.5]},
    'amarillas': {'nombre': 'Tarjetas amarillas', 'lineas': [2.5, 3.5, 4.5, 5.5, 6.5]},
    'rojas': {'nombre': 'Tarjetas rojas', 'lineas': [0.5, 1.5],
              # las rojas son sobre todo propias: no hay columna de "rojas que provoca el rival"
              'simple': ('rojas_l20', None)},
    'faltas': {'nombre': 'Faltas', 'lineas': [18.5, 20.5, 22.5, 24.5, 26.5],
               'simple': ('faltas_l20', 'faltas_c_l20_rv')},
    'tiros': {'nombre': 'Remates totales', 'lineas': [19.5, 21.5, 23.5, 25.5, 27.5]},
    'a_puerta': {'nombre': 'Remates al arco', 'lineas': [5.5, 6.5, 7.5, 8.5, 9.5]},
}
OBJETIVOS = list(MERCADOS)
LINEAS = {y: m['lineas'] for y, m in MERCADOS.items()}
LINEAS_EQUIPO = {y: m['lineas_equipo'] for y, m in MERCADOS.items() if m.get('lineas_equipo')}
LINEA_PRINCIPAL = {'goles': 2.5, 'corners': 9.5, 'amarillas': 4.5, 'rojas': 0.5, 'faltas': 22.5,
                   'tiros': 23.5, 'a_puerta': 7.5}
LADOS = {'local': 'del local', 'visita': 'del visitante'}

# Estadística de ESPN (espn_equipos.csv) y de Football-Data (local, visitante) para cada evento
ESPN = {'corners': 'wonCorners', 'amarillas': 'yellowCards', 'rojas': 'redCards', 'faltas': 'foulsCommitted',
        'tiros': 'totalShots', 'a_puerta': 'shotsOnTarget'}
FOOTBALL_DATA = {'goles': ('FTHG', 'FTAG'), 'corners': ('HC', 'AC'), 'amarillas': ('HY', 'AY'), 'rojas': ('HR', 'AR'),
                 'faltas': ('HF', 'AF'), 'tiros': ('HS', 'AS'), 'a_puerta': ('HST', 'AST')}


# Mercados que salen de la matriz de marcadores (no son un conteo propio del modelo)
NOMBRES_EXTRA = {'ambos_marcan': 'Ambos marcan', '1x2': 'Resultado (1X2)'}


def nombre(y, lado=None):
    """Nombre en español: 'Córners', 'Córners del local'..."""
    base = MERCADOS.get(y, {}).get('nombre') or NOMBRES_EXTRA.get(y, y)
    return f'{base} {LADOS[lado]}' if lado else base


def columnas_simple(y):
    """Columnas del modelo simple: lo que suele hacer el equipo y lo que suele conceder el rival."""
    return MERCADOS[y].get('simple', (f'{y}_l20', f'{y}_c_l20_rv'))


def p_mas_de(mu, linea, alfa):
    """Probabilidad de que el conteo supere la línea (binomial negativa; Poisson si alfa ~ 0)."""
    mu = np.clip(np.asarray(mu, float), 0.05, None)
    if alfa is None or alfa < 1e-4:
        return poisson.sf(np.floor(linea), mu)
    r = 1 / alfa
    return nbinom.sf(np.floor(linea), r, r / (r + mu))


def cuantil(p, mu, alfa):
    mu = np.clip(np.asarray(mu, float), 0.05, None)
    if alfa is None or alfa < 1e-4:
        return poisson.ppf(p, mu)
    r = 1 / alfa
    return nbinom.ppf(p, r, r / (r + mu))


def dispersion(mu, real):
    """Dispersión extra de una binomial negativa por momentos (0 = Poisson)."""
    mu, real = np.asarray(mu, float), np.asarray(real, float)
    ok = np.isfinite(mu) & np.isfinite(real)
    mu, real = np.clip(mu[ok], 0.05, None), real[ok]
    if len(mu) == 0:
        return 0.0
    return float(max(((real - mu) ** 2 - mu).mean() / (mu ** 2).mean(), 0.0))


MEJORA_MINIMA_VALIDADO = 0.01   # el modelo debe mejorar al menos 1% el log loss de la frecuencia histórica


def estado_validacion(logloss_modelo, logloss_frecuencia, partidos, minimo=300):
    """Estado de una línea en el backtest, comparada con la simple frecuencia histórica de la línea.

    - 'validado': mejora al menos 1% el log loss de la frecuencia, con muestra suficiente.
    - 'marginal': mejora menos de 1%; la probabilidad se muestra con esa advertencia.
    - 'no supera la frecuencia histórica' o 'sin datos suficientes': no se debe presentar como probabilidad del modelo.
    """
    if partidos is None or partidos < minimo or not np.isfinite(logloss_modelo) or not np.isfinite(logloss_frecuencia):
        return 'sin datos suficientes'
    mejora = (logloss_frecuencia - logloss_modelo) / logloss_frecuencia
    if mejora >= MEJORA_MINIMA_VALIDADO:
        return 'validado'
    return 'marginal' if mejora > 0 else 'no supera la frecuencia histórica'
