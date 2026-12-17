"""Revisión de calidad del dataset (fase 7, Bloque 2 del documento maestro).

Solo lee; no cambia ningún dato. Revisa:
1. Cobertura por liga y temporada (partidos esperados, cruzados entre fuentes, estadísticas completas, árbitro).
2. Equivalencias de nombres entre Football-Data y ESPN (que cada equipo tenga una sola pareja).
3. Identificadores únicos y duplicados.
4. Coherencia entre fuentes (goles, córners, amarillas, faltas y remates de Football-Data frente a ESPN).
5. Estadísticas individuales: que los jugadores sumen lo mismo que el equipo y que haya 11 titulares.
6. Nulos, valores imposibles y ceros sospechosos (datos desconocidos que parecen cero).
7. xG: si el dataset lo trae.

Uso: python calidad_datos.py [--salida docs/calidad_datos]   → imprime el resumen y guarda las tablas en CSV.
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

PROY = os.environ.get('MODELO_PROY', os.path.dirname(os.path.abspath(__file__)))
ESPERADOS = {('Premier League', None): 380, ('LaLiga', None): 380, ('Ligue 1', None): 380}
LIGUE1_18 = '2023/24'          # desde esta temporada la Ligue 1 tiene 18 equipos (306 partidos)
COMPARAR = {  # Football-Data (local, visitante) -> ESPN espn_equipos
    'goles': (('FTHG', 'FTAG'), None),
    'córners': (('HC', 'AC'), 'wonCorners'),
    'amarillas': (('HY', 'AY'), 'yellowCards'),
    'rojas': (('HR', 'AR'), 'redCards'),
    'faltas': (('HF', 'AF'), 'foulsCommitted'),
    'remates': (('HS', 'AS'), 'totalShots'),
    'remates al arco': (('HST', 'AST'), 'shotsOnTarget'),
}
LIMITES = {'wonCorners': 25, 'yellowCards': 10, 'redCards': 4, 'foulsCommitted': 40, 'totalShots': 45, 'shotsOnTarget': 25,
           'possessionPct': 100}


def esperados(liga, temporada):
    if liga == 'Ligue 1' and temporada >= LIGUE1_18:
        return 306
    return 380


def cargar(proy=PROY):
    d = os.path.join(proy, 'datos')
    fd = pd.read_csv(os.path.join(d, 'partidos_cuotas.csv'), parse_dates=['Date'], dayfirst=False, low_memory=False)
    fd = fd.dropna(subset=['Date', 'FTHG', 'FTAG']).sort_values('Date').reset_index(drop=True)
    fd['id_partido'] = np.arange(len(fd))          # igual que los cuadernos 05 y 06
    ep = pd.read_csv(os.path.join(d, 'espn_partidos.csv'), dtype={'event_id': str}, low_memory=False)
    eq = pd.read_csv(os.path.join(d, 'espn_equipos.csv'), dtype={'event_id': str, 'team_id': str}, low_memory=False)
    ju = pd.read_csv(os.path.join(d, 'espn_jugadores.csv'), dtype={'event_id': str, 'team_id': str, 'jugador_id': str}, low_memory=False)
    tp = pd.read_csv(os.path.join(d, 'variables_eventos.csv.gz'), low_memory=False,
                     usecols=lambda c: c in ('id_partido', 'event_id', 'es_local', 'equipo', 'team_id', 'liga', 'temporada'),
                     dtype={'event_id': str, 'team_id': str})
    return fd, ep, eq, ju, tp


def cobertura(fd, ep, eq, tp):
    cruce = tp[tp['es_local'] == 1].dropna(subset=['event_id'])
    cruzados = set(cruce['id_partido'])
    completas = eq.groupby('event_id')['stats_completas'].min() if 'stats_completas' in eq else pd.Series(dtype=float)
    fd = fd.copy()
    fd['cruzado'] = fd['id_partido'].isin(cruzados)
    ev = fd['id_partido'].map(cruce.set_index('id_partido')['event_id'])
    fd['stats_completas'] = ev.map(completas)
    fd['arbitro'] = fd['Referee'].notna() | ev.map(ep.set_index('event_id')['arbitro']).notna()
    t = fd.groupby(['liga', 'temporada']).agg(partidos_fd=('id_partido', 'size'), cruzados_espn=('cruzado', 'sum'),
                                              stats_completas=('stats_completas', 'mean'), con_arbitro=('arbitro', 'mean')).reset_index()
    t['esperados'] = [esperados(l, s) for l, s in zip(t['liga'], t['temporada'])]
    t['completa'] = t['partidos_fd'] >= t['esperados']
    t['pct_cruzados'] = t['cruzados_espn'] / t['partidos_fd']
    return t


def equivalencias(tp, fd):
    """Cada team_id de ESPN debe corresponder a un solo nombre de Football-Data y viceversa."""
    loc = tp.dropna(subset=['event_id', 'team_id'])[['equipo', 'team_id']].drop_duplicates()
    por_id = loc.groupby('team_id')['equipo'].nunique()
    por_nombre = loc.groupby('equipo')['team_id'].nunique()
    sin_cruce = tp[tp['event_id'].isna()].groupby('equipo').size().sort_values(ascending=False)
    return {'equipos_fd': int(fd['HomeTeam'].nunique()), 'parejas': int(len(loc)),
            'ids_con_varios_nombres': por_id[por_id > 1].index.tolist(),
            'nombres_con_varios_ids': por_nombre[por_nombre > 1].index.tolist(),
            'filas_sin_cruce_por_equipo': sin_cruce.head(15).to_dict()}


def duplicados(fd, ep, eq, ju):
    return {'football_data (fecha, local)': int(fd.duplicated(['Date', 'HomeTeam']).sum()),
            'espn_partidos (event_id)': int(ep['event_id'].duplicated().sum()),
            'espn_partidos (fecha, local, visita)': int(ep.duplicated(['fecha_utc', 'local', 'visita']).sum()),
            'espn_equipos (event_id, team_id)': int(eq.duplicated(['event_id', 'team_id']).sum()),
            'espn_jugadores (event_id, jugador_id)': int(ju.duplicated(['event_id', 'jugador_id']).sum()),
            'equipos por partido distinto de 2': int((eq.groupby('event_id').size() != 2).sum())}


def coherencia(fd, ep, eq, tp):
    """Diferencias entre Football-Data y ESPN en los partidos cruzados (solo partidos con estadísticas completas)."""
    cruce = tp[tp['es_local'] == 1].dropna(subset=['event_id']).drop_duplicates('id_partido')
    base = fd.merge(cruce[['id_partido', 'event_id']], on='id_partido')
    lado = eq.merge(ep[['event_id', 'local_id', 'goles_local', 'goles_visita']], on='event_id')
    lado['es_local'] = lado['team_id'] == lado['local_id'].astype(str)
    filas = []
    for nombre, ((cl, cv), col) in COMPARAR.items():
        if col is None:
            g = ep.set_index('event_id')[['goles_local', 'goles_visita']]
            e_l, e_v = base['event_id'].map(g['goles_local']), base['event_id'].map(g['goles_visita'])
        else:
            ok = lado[lado.get('stats_completas', 1) == 1]
            e_l = base['event_id'].map(ok[ok['es_local']].set_index('event_id')[col])
            e_v = base['event_id'].map(ok[~ok['es_local']].set_index('event_id')[col])
        if cl not in base:
            continue
        dif = pd.concat([(base[cl] - e_l), (base[cv] - e_v)]).dropna()
        filas.append({'estadística': nombre, 'comparados': len(dif), 'iguales': (dif == 0).mean(),
                      'dif_1': (dif.abs() == 1).mean(), 'dif_mayor_1': (dif.abs() > 1).mean(), 'dif_media': dif.mean()})
    return pd.DataFrame(filas)


def individuales(ep, eq, ju):
    """Jugadores frente a equipo: titulares, goles, amarillas, rojas, faltas y remates."""
    ju = ju.copy()
    for c in ('titular', 'totalGoals', 'ownGoals', 'yellowCards', 'redCards', 'foulsCommitted', 'totalShots', 'shotsOnTarget', 'minutos'):
        if c in ju:
            ju[c] = pd.to_numeric(ju[c], errors='coerce')
    s = ju.groupby(['event_id', 'team_id']).agg(titulares=('titular', 'sum'), goles_j=('totalGoals', 'sum'),
                                                autogoles=('ownGoals', 'sum'), amarillas_j=('yellowCards', 'sum'),
                                                rojas_j=('redCards', 'sum'), faltas_j=('foulsCommitted', 'sum'),
                                                remates_j=('totalShots', 'sum'), sin_stats=('totalShots', lambda x: x.isna().all()))
    s = s.reset_index()
    t = eq.merge(s, on=['event_id', 'team_id'], how='left').merge(ep[['event_id', 'local_id', 'goles_local', 'goles_visita']], on='event_id')
    t['es_local'] = t['team_id'] == t['local_id'].astype(str)
    t['goles_equipo'] = np.where(t['es_local'], t['goles_local'], t['goles_visita'])
    rival_autogoles = t.groupby('event_id')['autogoles'].transform('sum') - t['autogoles']
    completas = t[t.get('stats_completas', 1) == 1]
    out = {'equipos-partido con jugadores': int(t['titulares'].notna().sum()),
           'sin titulares registrados': int((t['titulares'].fillna(0) == 0).sum()),
           'titulares distinto de 11': int(((t['titulares'] != 11) & t['titulares'].notna()).sum()),
           'sin estadísticas de jugadores': int(t['sin_stats'].fillna(True).sum()),
           'goles: jugadores + autogoles del rival = marcador': float(((t['goles_j'] + rival_autogoles) == t['goles_equipo']).mean())}
    for nombre, cj, ce in (('amarillas', 'amarillas_j', 'yellowCards'), ('rojas', 'rojas_j', 'redCards'),
                           ('faltas', 'faltas_j', 'foulsCommitted'), ('remates', 'remates_j', 'totalShots')):
        if ce in completas:
            out[f'{nombre}: jugadores = equipo'] = float((completas[cj] == completas[ce]).mean())
    return out


def anomalias(eq, ep):
    filas = []
    for c, lim in LIMITES.items():
        if c in eq:
            v = pd.to_numeric(eq[c], errors='coerce')
            filas.append({'columna': c, 'nulos_%': v.isna().mean() * 100, 'negativos': int((v < 0).sum()),
                          f'mayores_al_límite': int((v > lim).sum()), 'límite': lim})
    t = pd.DataFrame(filas)
    # ceros sospechosos: partidos con estadísticas "completas" pero cero córners y cero remates de ambos equipos
    if {'wonCorners', 'totalShots', 'stats_completas'} <= set(eq.columns):
        tot = eq[eq['stats_completas'] == 1].groupby('event_id')[['wonCorners', 'totalShots']].sum()
        ceros = int(((tot['wonCorners'] == 0) & (tot['totalShots'] == 0)).sum())
    else:
        ceros = None
    marcador_nulo = int(ep['goles_local'].isna().sum())
    return t, {'partidos con estadísticas completas pero todo en cero': ceros, 'partidos sin marcador (incluye futuros)': marcador_nulo}


def xg(fd, ep, eq):
    cols = [c for df in (fd, ep, eq) for c in df.columns if 'xg' in c.lower() or 'expected' in c.lower()]
    return cols


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', default=os.path.join(PROY, 'docs', 'calidad_datos'))
    a = ap.parse_args(argv)
    os.makedirs(a.salida, exist_ok=True)
    fd, ep, eq, ju, tp = cargar()
    cob = cobertura(fd, ep, eq, tp)
    cob.to_csv(os.path.join(a.salida, 'cobertura.csv'), index=False)
    print('1. Cobertura por liga y temporada'); print(cob.round(3).to_string(index=False))
    equi = equivalencias(tp, fd)
    print('\n2. Equivalencias de nombres'); print(json.dumps(equi, ensure_ascii=False, indent=1))
    dup = duplicados(fd, ep, eq, ju)
    print('\n3. Duplicados'); print(json.dumps(dup, ensure_ascii=False, indent=1))
    coh = coherencia(fd, ep, eq, tp)
    coh.to_csv(os.path.join(a.salida, 'coherencia_fuentes.csv'), index=False)
    print('\n4. Football-Data frente a ESPN'); print(coh.round(3).to_string(index=False))
    ind = individuales(ep, eq, ju)
    print('\n5. Estadísticas individuales'); print(json.dumps(ind, ensure_ascii=False, indent=1))
    anom, extra = anomalias(eq, ep)
    anom.to_csv(os.path.join(a.salida, 'anomalias.csv'), index=False)
    print('\n6. Nulos y valores imposibles'); print(anom.round(2).to_string(index=False)); print(json.dumps(extra, ensure_ascii=False))
    x = xg(fd, ep, eq)
    print('\n7. xG:', ', '.join(x) if x else 'el dataset no trae xG (ninguna columna de goles esperados)')
    json.dump({'equivalencias': equi, 'duplicados': dup, 'individuales': ind, 'anomalias_extra': extra, 'xg': x},
              open(os.path.join(a.salida, 'resumen.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    return 0


if __name__ == '__main__':
    sys.exit(main())
