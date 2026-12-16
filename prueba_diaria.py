"""Prueba diaria virtual, usando predicciones existentes y estadísticas históricas."""
from itertools import combinations
from pathlib import Path
import math
import numpy as np
import pandas as pd
from cuotas import equipo, utc

TZ="America/Bogota"
ALIAS={"liverpool":"liverpool","bournemouth":"bournemouth","crystal palace":"crystal palace","sunderland":"sunderland","girona":"girona","alaves":"alaves"}
def load_predictions(path,day,now=None):
    now=pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    d=pd.read_csv(path,dtype={"event_id":str},low_memory=False)
    d=d[d.event_id!="event_id"].copy()
    d["fecha_utc"]=utc(d.fecha_utc)
    d["generado_utc"]=pd.to_datetime(d.generado,format="%Y-%m-%d_%H%M",errors="coerce").dt.tz_localize(TZ).dt.tz_convert("UTC")
    d=d[(d.fecha_utc.dt.tz_convert(TZ).dt.date==day)&(d.fecha_utc>now)&(d.generado_utc<=now)&(d.generado_utc<d.fecha_utc)]
    return d.sort_values("generado_utc").drop_duplicates("event_id",keep="last")

def load_history(path,day):
    d=pd.read_csv(path,low_memory=False)
    d["Date"]=pd.to_datetime(d.Date,errors="coerce",format="mixed",dayfirst=True)
    d=d[(d.Date>=pd.Timestamp("2022-01-01"))&(d.Date<pd.Timestamp(day))].copy()
    d=d.drop_duplicates(["Date","liga","HomeTeam","AwayTeam"])
    d["home_key"]=d.HomeTeam.map(equipo);d["away_key"]=d.AwayTeam.map(equipo)
    for c in ("FTHG","FTAG"):
        d[c]=pd.to_numeric(d[c],errors="coerce")
    return d.dropna(subset=["FTHG","FTAG"])

def historical(row,hist,line,side):
    h=hist[hist.liga==row["liga"]]
    a=h[h.home_key==equipo(row["local"])];b=h[h.away_key==equipo(row["visita"])]
    total=lambda d:d.FTHG+d.FTAG
    hit=lambda d:int((total(d)>line if side=="Más" else total(d)<line).sum())
    # Report separate venue-conditioned samples; no claim of calibration or independence.
    return (hit(a),len(a),hit(b),len(b))

def candidates(pred,hist,odds):
    rows=[]
    for o in odds.to_dict("records"):
        g=pred[pred.event_id.astype(str)==str(o["event_id"])]
        if len(g)!=1: continue
        p=g.iloc[0]
        if str(o.get("mercado",""))!="goles" or o["lado"] not in ("Más","Menos"): continue
        try:
            line=float(o["linea"]);odd=float(o["cuota"])
            prob=float(p[f"p_goles_mas_{line}"])
        except (ValueError,KeyError,TypeError): continue
        if not all(map(math.isfinite,(line,odd,prob))) or odd<=1 or not 0<=prob<=1 or line%1!=.5: continue
        if o["lado"]=="Menos":prob=1-prob
        k1,n1,k2,n2=historical(p,hist,line,o["lado"])
        if min(n1,n2)<20: continue
        score=min(prob,k1/n1,k2/n2)
        rows.append({**o,"partido":p.local+" vs "+p.visita,"competicion":p.competicion,
            "fecha_utc":p.fecha_utc,"prob_modelo":prob,"historico_local":k1/n1,
            "historico_visita":k2/n2,"n_local":n1,"n_visita":n2,"score":score})
    return pd.DataFrame(rows)

def tickets(d,cap=40,max_legs=3,threshold=.65):
    if d.empty:return []
    d=d[d.score>=threshold].sort_values("score",ascending=False)
    # Never claim mixed bookmaker prices form a bookable ticket. Use one source group.
    out=[]
    for casa,g in d.groupby("casa",sort=False):
        # Bound enumeration; one selection per event.
        items=g.head(25).to_dict("records")
        for n in range(1,min(max_legs,len(items))+1):
            for legs in combinations(items,n):
                if len({x["event_id"] for x in legs})!=n:continue
                odd=math.prod(x["cuota"] for x in legs)
                if odd>cap:continue
                p=math.prod(x["prob_modelo"] for x in legs)
                score=math.prod(x["score"] for x in legs)
                out.append(dict(casa=casa,n=n,cuota=odd,prob_independencia=p,score=score,legs=list(legs)))
    # Best conservative score for each leg count; not an assurance of profitability.
    return [max([x for x in out if x["n"]==n],key=lambda x:x["score"]) for n in range(1,max_legs+1) if any(x["n"]==n for x in out)]
