"""Perfiles históricos prepartido. No consulta internet ni altera probabilidades."""
from pathlib import Path
import numpy as np
import pandas as pd
from cuotas import normal

def arbitro_principal(oficiales):
    """Árbitro principal de la lista gameInfo.officials de ESPN.

    ESPN no envía el campo 'position' (solo fullName, displayName y order) y marca al
    árbitro principal con order == 1. Si algún día envía 'position', se usa primero.
    Sin una identificación clara se devuelve None: nunca se adivina."""
    oficiales=[o for o in (oficiales or []) if isinstance(o,dict) and o.get("displayName")]
    def puesto(o):
        pos=o.get("position")
        return str(pos.get("name","") if isinstance(pos,dict) else (pos or "")).strip().lower()
    explicitos=[o for o in oficiales if puesto(o) in ("referee","head referee","main referee")]
    if explicitos:
        return explicitos[0]["displayName"] if len(explicitos)==1 else None
    primeros=[o for o in oficiales if str(o.get("order"))=="1"]
    return primeros[0]["displayName"] if len(primeros)==1 else None

def historia_partidos(path,captura):
    """Usar días UTC completos anteriores a captura; no contar partidos del mismo día."""
    cols=["event_id","fecha_utc","liga","local_id","visita_id","arbitro","goles_local","goles_visita"]
    d=pd.read_csv(path,usecols=cols,dtype={"event_id":str,"local_id":str,"visita_id":str},low_memory=False)
    d["fecha_utc"]=pd.to_datetime(d.fecha_utc,utc=True,errors="coerce",format="mixed")
    cutoff=pd.Timestamp(captura).tz_convert("UTC").normalize()
    d=d[(d.fecha_utc<cutoff)&d.goles_local.notna()&d.goles_visita.notna()]
    return d.drop_duplicates("event_id",keep="last").copy()

def perfil_arbitro(partidos,equipos,arbitro,liga):
    """Solo identidad exacta normalizada; no inferir árbitros por apellidos."""
    if not arbitro or pd.isna(arbitro):return pd.DataFrame()
    keys=["foulsCommitted","yellowCards","redCards","penaltyKickShots"]
    d=equipos.copy()
    if "stats_completas" not in d:return pd.DataFrame()
    d=d[pd.to_numeric(d.stats_completas,errors="coerce").eq(1)]
    for k in keys:
        if k not in d:d[k]=np.nan
        d[k]=pd.to_numeric(d[k],errors="coerce")
    d=d.drop_duplicates(["event_id","team_id"],keep="last")
    totals=d.groupby("event_id")[keys].sum(min_count=2)
    counts=d.groupby("event_id").team_id.nunique()
    totals=totals[counts.reindex(totals.index).eq(2)]
    p=partidos[partidos.liga==liga].merge(totals,left_on="event_id",right_index=True,how="inner")
    mask=p.arbitro.notna()&p.arbitro.map(normal).eq(normal(arbitro))
    q=p[mask].sort_values("fecha_utc")
    rows=[]
    labels={"foulsCommitted":"Faltas","yellowCards":"Amarillas","redCards":"Rojas","penaltyKickShots":"Penaltis ejecutados"}
    for k in keys:
        s=q[k].dropna();base=p[k].dropna()
        for n in (5,10,20):
            a=s.tail(n);rows.append({"Indicador":labels[k],"Ventana":n,"Partidos":len(a),
                "Promedio árbitro":a.mean() if len(a) else np.nan,
                "Promedio liga":base.mean() if len(base) else np.nan})
    return pd.DataFrame(rows)

def perfil_jugadores(partidos,jugadores,titulares,captura):
    if not titulares:return pd.DataFrame()
    cutoff=pd.Timestamp(captura).tz_convert("UTC").normalize()
    cols=["minutos","totalGoals","goalAssists","totalShots","shotsOnTarget","foulsCommitted","yellowCards","saves","goalsConceded"]
    js=jugadores[jugadores.jugador_id.astype(str).isin([str(j["id"]) for j in titulares])].copy()
    js=js.merge(partidos[["event_id","fecha_utc"]],on="event_id",how="inner")
    for c in cols:
        if c not in js:js[c]=np.nan
        js[c]=pd.to_numeric(js[c],errors="coerce")
    js=js[js.minutos>0].sort_values("fecha_utc").drop_duplicates(["jugador_id","event_id"],keep="last")
    rows=[]
    for j in titulares:
        a=js[js.jugador_id.astype(str)==str(j["id"])]
        recent=a.tail(10);minutes=recent.minutos.sum()
        row={"Jugador":j.get("nombre"),"Posición":j.get("posicion"),"Partidos últimos 10":len(recent),
             "Minutos últimos 14 días":a.loc[a.fecha_utc>=cutoff-pd.Timedelta(days=14),"minutos"].sum() if len(a) else np.nan}
        for k,label in (("totalGoals","Goles/90"),("goalAssists","Asist./90"),("shotsOnTarget","Tiros puerta/90"),
                        ("foulsCommitted","Faltas/90"),("yellowCards","Amarillas/90"),("saves","Paradas/90"),
                        ("goalsConceded","Goles recibidos/90")):
            valid=recent[recent[k].notna()]
            denom=valid.minutos.sum()
            row[label]=90*valid[k].sum()/denom if denom>=180 else np.nan
        rows.append(row)
    return pd.DataFrame(rows)
