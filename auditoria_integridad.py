"""Auditoría diaria de integridad (documento maestro, sección 14).

Revisa que los datos, las predicciones y el modelo activo estén completos y coherentes, sin cambiar
nada. Guarda el informe en logs/auditoria_AAAA-MM-DD_HHMM.json y lo imprime. Termina con código 1 si
hay algún problema GRAVE (para que el Programador de tareas lo marque como fallido).

Revisa:
- Archivos base: existen, se pueden leer y no perdieron filas frente a la auditoría anterior.
- Historial de predicciones: filas duplicadas, encabezados repetidos, fechas ilegibles, y que
  ninguna predicción usada en el seguimiento se haya hecho después del pitazo.
- Resultados: marcadores imposibles (negativos) y estadísticas fuera de rango.
- Modelo activo: archivos completos, config.json coherente con su backtest y version.json.
- Actualidad: cuándo fue la última predicción y la última ejecución sin errores.
"""
import glob
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

COL_TZ = timezone(timedelta(hours=-5))
GRAVE, AVISO, OK = 'grave', 'aviso', 'ok'
BASE_ARCHIVOS = {'datos/partidos_cuotas.csv': 1000, 'datos/espn_partidos.csv': 1000, 'datos/espn_equipos.csv': 1000,
                 'datos/variables_eventos.csv.gz': 1000}


class Auditoria:
    def __init__(self, proy):
        self.proy, self.items, self.conteos = proy, [], {}

    def r(self, *p):
        return os.path.join(self.proy, *p)

    def add(self, nivel, tema, detalle):
        self.items.append({'nivel': nivel, 'tema': tema, 'detalle': detalle})

    # ------------------------------------------------------------ revisiones
    def archivos_base(self, anterior):
        for rel, minimo in BASE_ARCHIVOS.items():
            ruta = self.r(*rel.split('/'))
            if not os.path.exists(ruta):
                self.add(GRAVE, rel, 'no existe'); continue
            try:
                n = len(pd.read_csv(ruta, usecols=[0], low_memory=False))
            except Exception as e:
                self.add(GRAVE, rel, f'no se puede leer: {e}'); continue
            self.conteos[rel] = n
            antes = (anterior or {}).get(rel)
            if n < minimo:
                self.add(GRAVE, rel, f'solo {n} filas (mínimo esperado {minimo})')
            elif antes and n < antes:
                self.add(GRAVE, rel, f'perdió filas: {antes} → {n}')
            else:
                self.add(OK, rel, f'{n} filas' + (f' (+{n - antes})' if antes else ''))

    def historial(self):
        ruta = self.r('predicciones', 'historial_predicciones.csv')
        if not os.path.exists(ruta):
            self.add(AVISO, 'historial de predicciones', 'todavía no existe'); return
        try:
            h = pd.read_csv(ruta, dtype={'event_id': str}, low_memory=False)
        except Exception as e:
            self.add(GRAVE, 'historial de predicciones', f'no se puede leer: {e}'); return
        self.conteos['predicciones/historial_predicciones.csv'] = len(h)
        enc = (h['event_id'] == 'event_id').sum()
        if enc:
            self.add(AVISO, 'historial de predicciones', f'{enc} encabezados repetidos dentro del archivo')
        dup = h.duplicated(subset=['event_id', 'generado']).sum()
        if dup:
            self.add(AVISO, 'historial de predicciones', f'{dup} predicciones repetidas (mismo partido y misma corrida)')
        fu = pd.to_datetime(h['fecha_utc'], utc=True, errors='coerce', format='mixed')
        gen = pd.to_datetime(h['generado'], format='%Y-%m-%d_%H%M', errors='coerce').dt.tz_localize(COL_TZ).dt.tz_convert('UTC')
        malas = (fu.isna() | gen.isna()).sum() - enc
        if malas > 0:
            self.add(GRAVE, 'historial de predicciones', f'{malas} filas con fecha del partido o de la predicción ilegible')
        prob = [c for c in h.columns if c.startswith('p_')]
        if prob:
            P = h[prob].apply(pd.to_numeric, errors='coerce')
            fuera = ((P < 0) | (P > 1)).sum().sum()
            if fuera:
                self.add(GRAVE, 'historial de predicciones', f'{fuera} probabilidades fuera de 0–100 %')
        antes = gen < fu
        self.add(OK, 'historial de predicciones', f'{len(h)} predicciones de {h["event_id"].nunique()} partidos; '
                 f'{int(antes.sum())} hechas antes del pitazo (las únicas que usa el seguimiento)')
        if 'p_local' in h:
            s = h[['p_local', 'p_empate', 'p_visita']].apply(pd.to_numeric, errors='coerce').sum(axis=1)
            mal = ((s - 1).abs() > 0.02).sum()
            if mal:
                self.add(AVISO, 'historial de predicciones', f'{mal} filas donde 1X2 no suma 100 %')

    def resultados(self):
        ruta = self.r('datos', 'espn_partidos.csv')
        if not os.path.exists(ruta):
            return
        p = pd.read_csv(ruta, low_memory=False)
        g = p[['goles_local', 'goles_visita']].apply(pd.to_numeric, errors='coerce')
        neg = (g < 0).sum().sum()
        if neg:
            self.add(GRAVE, 'resultados', f'{neg} marcadores negativos en espn_partidos.csv')
        dup = p['event_id'].duplicated().sum() if 'event_id' in p else 0
        if dup:
            self.add(AVISO, 'resultados', f'{dup} partidos repetidos en espn_partidos.csv')
        ruta_eq = self.r('datos', 'espn_equipos.csv')
        if os.path.exists(ruta_eq):
            eq = pd.read_csv(ruta_eq, low_memory=False)
            limites = {'wonCorners': 30, 'yellowCards': 12, 'redCards': 5, 'foulsCommitted': 45, 'totalShots': 50, 'shotsOnTarget': 30}
            raros = {c: int(((pd.to_numeric(eq[c], errors='coerce') < 0) | (pd.to_numeric(eq[c], errors='coerce') > m)).sum())
                     for c, m in limites.items() if c in eq}
            raros = {k: v for k, v in raros.items() if v}
            if raros:
                self.add(AVISO, 'resultados', f'estadísticas fuera de rango: {raros}')
        if not any(i['tema'] == 'resultados' for i in self.items):
            self.add(OK, 'resultados', 'sin marcadores ni estadísticas imposibles')

    def modelo(self):
        carpeta = self.r('modelos')
        cfg_ruta = os.path.join(carpeta, 'config.json')
        if not os.path.exists(cfg_ruta):
            self.add(GRAVE, 'modelo activo', 'falta modelos/config.json'); return
        cfg = json.load(open(cfg_ruta, encoding='utf-8'))
        faltan = [f'xgb_{y}{s}.json' for y in cfg.get('lineas', {}) for s in ('', '_total')
                  if not os.path.exists(os.path.join(carpeta, f'xgb_{y}{s}.json'))]
        if faltan:
            self.add(GRAVE, 'modelo activo', f'faltan archivos: {", ".join(faltan)}')
        bt_ruta = os.path.join(carpeta, 'backtest_eventos.csv')
        if not os.path.exists(bt_ruta):
            bt_ruta = self.r('datos', 'backtest_eventos.csv')
        if os.path.exists(bt_ruta):
            cols = set(pd.read_csv(bt_ruta, nrows=0).columns)
            sin_bt = [f'{y} {ln}' for y, lns in cfg.get('lineas', {}).items() for ln in lns if f'final_p_{y}_mas_{ln}' not in cols]
            if sin_bt:
                self.add(AVISO, 'modelo activo', f'líneas sin backtest: {", ".join(sin_bt[:8])}')
        else:
            self.add(AVISO, 'modelo activo', 'no hay backtest del modelo activo')
        v = {}
        if os.path.exists(os.path.join(carpeta, 'version.json')):
            v = json.load(open(os.path.join(carpeta, 'version.json'), encoding='utf-8'))
        n_lineas = sum(len(l) for l in cfg.get('lineas', {}).values()) + 2 * sum(len(l) for l in cfg.get('lineas_equipo', {}).values())
        if not faltan:
            self.add(OK, 'modelo activo', f'versión {v.get("version", "anterior al sistema de versiones")} · '
                     f'{len(cfg.get("lineas", {}))} mercados · {n_lineas} líneas')

    def actualidad(self, ahora):
        preds = sorted(glob.glob(self.r('predicciones', 'pred_*.csv')))
        if preds:
            ultima = datetime.fromtimestamp(os.path.getmtime(preds[-1]))
            horas = (ahora - ultima).total_seconds() / 3600
            nivel = OK if horas <= 8 else (AVISO if horas <= 30 else GRAVE)
            self.add(nivel, 'última predicción', f'hace {horas:.1f} horas ({os.path.basename(preds[-1])})')
        logs = sorted(glob.glob(self.r('logs', '20*.txt')))
        if logs:
            texto = open(logs[-1], encoding='utf-8', errors='replace').read()
            if 'ERROR:' in texto or 'SE DETUVO' in texto:
                self.add(AVISO, 'última ejecución', f'terminó con error: {os.path.basename(logs[-1])}')
            else:
                self.add(OK, 'última ejecución', f'sin errores: {os.path.basename(logs[-1])}')

    def correr(self, ahora=None):
        ahora = ahora or datetime.now()
        previas = sorted(glob.glob(self.r('logs', 'auditoria_*.json')))
        anterior = json.load(open(previas[-1], encoding='utf-8')).get('conteos') if previas else None
        for paso in (lambda: self.archivos_base(anterior), self.historial, self.resultados, self.modelo, lambda: self.actualidad(ahora)):
            try:
                paso()
            except Exception as e:     # una revisión que falla no detiene las demás
                self.add(GRAVE, 'auditoría', f'falló una revisión: {e!r}')
        niveles = [i['nivel'] for i in self.items]
        estado = GRAVE if GRAVE in niveles else (AVISO if AVISO in niveles else OK)
        informe = {'fecha': ahora.strftime('%Y-%m-%d %H:%M'), 'estado': estado, 'items': self.items, 'conteos': self.conteos}
        os.makedirs(self.r('logs'), exist_ok=True)
        with open(self.r('logs', f'auditoria_{ahora:%Y-%m-%d_%H%M}.json'), 'w', encoding='utf-8') as f:
            json.dump(informe, f, ensure_ascii=False, indent=1)
        return informe


def imprimir(informe):
    icono = {OK: '✓', AVISO: '!', GRAVE: '✗'}
    print(f"Auditoría de integridad {informe['fecha']}: {informe['estado'].upper()}")
    for i in informe['items']:
        print(f"  {icono[i['nivel']]} {i['tema']}: {i['detalle']}")


if __name__ == '__main__':
    proy = os.environ.get('MODELO_PROY', os.path.dirname(os.path.abspath(__file__)))
    inf = Auditoria(proy).correr()
    imprimir(inf)
    sys.exit(1 if inf['estado'] == GRAVE else 0)
