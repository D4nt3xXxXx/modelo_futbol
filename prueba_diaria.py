"""Prueba diaria virtual: mercados de producción, histórico causal y cuotas teóricas."""
import math
import re
import numpy as np
import pandas as pd
from cuotas import equipo, utc

TZ="America/Bogota"
STATS={"goles":("FTHG","FTAG"),"corners":("HC","AC"),"amarillas":("HY","AY"),"rojas":("HR","AR"),
       "faltas":("HF","AF"),"tiros":("HS","AS"),"a_puerta":("HST","AST")}
# Mercados de un solo equipo: columna de Football-Data con la cantidad de ESE equipo del partido.
# Frecuencia del local en casa: sus propios córners (HC). Del visitante fuera: los córners que concede (HC).
TEAM={"corners_local":"HC","corners_visita":"AC"}
LABELS={"1X2":"Resultado 90 min","doble_oportunidad":"Doble oportunidad 90 min","ambos_marcan":"Ambos marcan",
        "goles":"Goles","corners":"Córners","amarillas":"Tarjetas amarillas","rojas":"Tarjetas rojas",
        "faltas":"Faltas","tiros":"Remates totales","a_puerta":"Remates al arco",
        "corners_local":"Córners del local","corners_visita":"Córners del visitante"}
UNIDAD={"goles":"goles","corners":"córners (tiros de esquina)","amarillas":"tarjetas amarillas",
        "rojas":"tarjetas rojas","faltas":"faltas cometidas","tiros":"remates","a_puerta":"remates al arco"}
PATRON=re.compile(r"p_("+"|".join(sorted([*STATS,*TEAM],key=len,reverse=True))+r")_mas_(\d+(?:\.\d+)?)")
SIDES={"Local":"p_local","Empate":"p_empate","Visitante":"p_visita"}
FAMILIES=list(LABELS)

def load_predictions(path,day,now=None):
    now=pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    d=pd.read_csv(path,dtype={"event_id":str},low_memory=False)
    d=d[d.event_id!="event_id"].copy()
    d["fecha_utc"]=utc(d.fecha_utc)
    d["generado_utc"]=pd.to_datetime(d.generado,format="%Y-%m-%d_%H%M",errors="coerce").dt.tz_localize(TZ).dt.tz_convert("UTC")
    d=d[(d.fecha_utc.dt.tz_convert(TZ).dt.date==day)&(d.fecha_utc>now)&(d.generado_utc<=now)&(d.generado_utc<d.fecha_utc)]
    if "competicion" not in d: d["competicion"]=d["liga"]
    return d.sort_values("generado_utc").drop_duplicates("event_id",keep="last")

def load_history(path,day):
    d=pd.read_csv(path,low_memory=False)
    raw=d.Date.astype(str).str.strip()
    iso=raw.str.match(r"^\d{4}-\d{2}-\d{2}")
    d["Date"]=pd.to_datetime(raw.where(iso).str[:10],format="%Y-%m-%d",errors="coerce")
    d.loc[~iso,"Date"]=pd.to_datetime(raw[~iso],dayfirst=True,format="mixed",errors="coerce")
    d=d[(d.Date>=pd.Timestamp("2022-01-01"))&(d.Date<pd.Timestamp(day))].copy()
    d=d.drop_duplicates(["Date","liga","HomeTeam","AwayTeam"])
    d["home_key"]=d.HomeTeam.map(equipo);d["away_key"]=d.AwayTeam.map(equipo)
    for c in {c for pair in STATS.values() for c in pair}|set(TEAM.values()):
        if c not in d:d[c]=np.nan
        d[c]=pd.to_numeric(d[c],errors="coerce")
        d.loc[(d[c]<0)|(d[c]%1!=0)|~np.isfinite(d[c]),c]=np.nan
    return d.dropna(subset=["FTHG","FTAG"])

def number(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError): return None

def probability(x):
    v=number(x)
    return v if v is not None and 0<=v<=1 else None

def selections(row):
    """Todas las probabilidades existentes; complementos y doble oportunidad son derivados exactos."""
    p={side:probability(row.get(col)) for side,col in SIDES.items()}
    if all(v is not None for v in p.values()) and abs(sum(p.values())-1)<.002:
        for side,v in p.items(): yield "1X2",None,side,v
        for side,keys in (("1X",("Local","Empate")),("X2",("Empate","Visitante")),("12",("Local","Visitante"))):
            yield "doble_oportunidad",None,side,min(1.,sum(p[k] for k in keys))
    v=probability(row.get("p_ambos_marcan"))
    if v is not None:
        yield "ambos_marcan",None,"Sí",v
        yield "ambos_marcan",None,"No",1-v
    for key in row.index if isinstance(row,pd.Series) else row:
        m=PATRON.fullmatch(str(key))
        if not m:continue
        line=float(m[2]);v=probability(row.get(key))
        if v is None or line%1!=.5:continue
        yield m[1],line,"Más",v
        yield m[1],line,"Menos",1-v

MIN_MUESTRA=5   # partidos mínimos para mostrar una frecuencia histórica (Bloque 4: no generar sin información suficiente)

def historical(row,hist,line,side,market="goles"):
    # No resultado posterior a la fecha local en que se generó el pronóstico.
    if pd.notna(row.get("generado_utc")):
        corte=pd.Timestamp(row["generado_utc"]).tz_convert(TZ).tz_localize(None).normalize()
        hist=hist[hist.Date<corte]
    h=hist[hist.liga==row["liga"]]
    a=h[h.home_key==equipo(row["local"])];b=h[h.away_key==equipo(row["visita"])]
    def count(d):
        if market in TEAM:
            col=TEAM[market]
            if col not in d.columns:return 0,0
            g=d.dropna(subset=[col])
            hit=g[col]>line if side=="Más" else g[col]<line
        elif market in STATS:
            cols=list(STATS[market])
            if not set(cols).issubset(d.columns):return 0,0
            g=d.dropna(subset=cols)
            total=g[cols[0]]+g[cols[1]]
            hit=total>line if side=="Más" else total<line
        else:
            g=d.dropna(subset=["FTHG","FTAG"])
            x,y=g.FTHG,g.FTAG
            if market=="ambos_marcan":
                hit=(x>0)&(y>0)
                if side=="No":hit=~hit
            else:
                hit={"Local":x>y,"Empate":x==y,"Visitante":x<y,"1X":x>=y,"X2":x<=y,"12":x!=y}[side]
        return int(hit.sum()),len(g)
    return (*count(a),*count(b))

def nombre_seleccion(row,market,line,side):
    if market in TEAM:
        quien=row["local"] if market.endswith("_local") else row["visita"]
        return f"{side} de {line:g} córners de {quien} (90 min)"
    if market in STATS:
        return f"{side} de {line:g} {UNIDAD[market]} en total (90 min)"
    if market=="1X2":
        return {"Local":f"Gana {row['local']} (90 min)","Empate":"Empate (90 min)",
                "Visitante":f"Gana {row['visita']} (90 min)"}[side]
    if market=="doble_oportunidad":
        return {"1X":f"{row['local']} o empate (1X)",
                "X2":f"Empate o {row['visita']} (X2)",
                "12":"Gana cualquiera de los dos equipos (12, sin empate)"}[side]
    return f"Ambos equipos marcan: {side} (90 min)"

def all_markets(pred,hist):
    rows=[]
    for _,p in pred.iterrows():
        for market,line,side,v in selections(p):
            k1,n1,k2,n2=historical(p,hist,line,side,market)
            # Con menos de MIN_MUESTRA partidos la frecuencia no se muestra (no es información suficiente)
            h1=k1/n1 if n1>=MIN_MUESTRA else np.nan;h2=k2/n2 if n2>=MIN_MUESTRA else np.nan
            score=min(v,h1,h2) if min(n1,n2)>=20 else np.nan
            selection=nombre_seleccion(p,market,line,side)
            rows.append(dict(event_id=str(p.event_id),partido=p.local+" vs "+p.visita,
                competicion=p.get("competicion",p.liga),fecha_utc=p.fecha_utc,mercado=market,
                mercado_nombre=LABELS[market],linea=line,lado=side,seleccion=selection,
                prob_modelo=v,historico_local=h1,historico_visita=h2,n_local=n1,n_visita=n2,
                score=score,cuota_teorica=1/v if v>0 else np.nan))
    return pd.DataFrame(rows)

def candidates(pred,hist,odds=None):
    d=all_markets(pred,hist)
    if d.empty:return d
    if odds is None:
        d=d[(d.prob_modelo>0)&(d.prob_modelo<1)].copy()
        d["cuota"]=d["cuota_teorica"]
        d["casa"]="Modelo (teórica)"
        d["fuente"]="1 / probabilidad del modelo; no es precio de operador"
        return d
    rows=[]
    for o in odds.to_dict("records"):
        odd=number(o.get("cuota"))
        if odd is None or odd<=1 or pd.isna(o.get("casa")):continue
        g=d[(d.event_id==str(o["event_id"]))&(d.mercado==o["mercado"])&(d.lado==o["lado"])]
        ln=number(o.get("linea"))
        g=g[g.linea.isna()] if ln is None else g[g.linea==ln]
        if len(g)!=1:continue
        rows.append({**g.iloc[0].to_dict(),"cuota":odd,"casa":str(o["casa"]),
                     "fuente":str(o.get("fuente","CSV aportado"))})
    return pd.DataFrame(rows)

def tickets(d,cap=40,max_legs=3,threshold=.65,width=250,objetivo=False):
    """Búsqueda acotada, una opción por longitud, una selección por encuentro."""
    if d.empty:return []
    d=d[(d.score>=threshold)&(d.cuota>1)&(d.cuota<=cap)].copy()
    best={}
    for casa,g in d.groupby("casa",sort=False):
        states={0:[dict(casa=casa,n=0,cuota=1.,prob_independencia=1.,score=1.,legs=[])]}
        for _,event in g.groupby("event_id",sort=False):
            # Eliminar duplicados y dominados: mayor score y menor cuota siempre es preferible
            # en el criterio de esta simulación. Mantener alternativas no dominadas.
            event=event.sort_values(["cuota","score"],ascending=[True,False])
            choices=[];max_score=-1
            for x in event.to_dict("records"):
                if objetivo or x["score"]>max_score:
                    choices.append(x);max_score=x["score"]
            next_states={n:list(a) for n,a in states.items()}
            for n,group in states.items():
                if n>=max_legs:continue
                dest=next_states.setdefault(n+1,[])
                for t in group:
                    for x in choices:
                        odd=t["cuota"]*x["cuota"]
                        if odd<=cap:
                            dest.append(dict(casa=casa,n=n+1,cuota=odd,
                                prob_independencia=t["prob_independencia"]*x["prob_modelo"],
                                score=t["score"]*x["score"],legs=t["legs"]+[x]))
            # Conservar mejores scores y los más económicos para no perder opciones por el límite.
            states={}
            for n,a in next_states.items():
                if objetivo:
                    # Preservar distintos rangos de cuota: los de mayor cuota no
                    # son dominados cuando se busca aproximarse al objetivo.
                    buckets={}
                    for t in a:
                        k=min(width-1,int(math.log(t["cuota"])/math.log(cap)*width))
                        prev=buckets.get(k)
                        if prev is None or (t["score"],t["cuota"])>(prev["score"],prev["cuota"]):
                            buckets[k]=t
                    # Retener también el máximo exacto de cada longitud.
                    high=max(a,key=lambda t:(t["cuota"],t["score"]))
                    states[n]=list(buckets.values())+[high]
                else:
                    a=sorted(a,key=lambda t:(-t["score"],t["cuota"]))
                    top=a[:width]
                    low=sorted(a[width:],key=lambda t:(t["cuota"],-t["score"]))[:width//4]
                    states[n]=top+low
        for n,a in states.items():
            if n==0 or not a:continue
            rank=(lambda x:(x["cuota"],x["score"])) if objetivo else (lambda x:(x["score"],-x["cuota"]))
            t=max(a,key=rank)
            if n not in best or rank(t)>rank(best[n]):best[n]=t
    return [best[n] for n in sorted(best)]
