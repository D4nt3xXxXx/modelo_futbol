"""Cuotas prepartido de API-Football y simulación local (sin dinero real)."""
from datetime import timezone, timedelta
from pathlib import Path
import json
import math
import os
import re
import time
import unicodedata
import uuid

import numpy as np
import pandas as pd
import requests

BASE="https://v3.football.api-sports.io"
LIGAS={"Premier League":39,"LaLiga":140,"Ligue 1":61}
COL=timezone(timedelta(hours=-5))
DIRECTORIO="https://www.coljuegos.gov.co/publicaciones/301841/juegosonline/"
# Coincidencia comercial orientativa: no demuestra que la cuota sea del portal CO.
MARCAS_CO={"betplay","wplay","betsson","zamba","codere","luckia","sportium",
           "rushbet","rivalo","yajuego","bwin","stake","betano","mryoker"}
ALIAS={
 "manchester united":"man united","manchester city":"man city",
 "tottenham hotspur":"tottenham","wolverhampton wanderers":"wolves",
 "wolverhampton":"wolves","brighton and hove albion":"brighton",
 "brighton hove albion":"brighton","nottingham forest":"nottm forest",
 "afc bournemouth":"bournemouth","newcastle united":"newcastle",
 "atletico madrid":"ath madrid","atletico de madrid":"ath madrid",
 "athletic club":"ath bilbao","athletic bilbao":"ath bilbao",
 "real sociedad":"sociedad","real betis":"betis","celta vigo":"celta",
 "rayo vallecano":"vallecano","deportivo alaves":"alaves",
 "espanyol barcelona":"espanyol","paris saint germain":"psg",
 "paris sg":"psg","paris saint germain fc":"psg","olympique marseille":"marseille",
 "olympique de marseille":"marseille","olympique lyonnais":"lyon",
 "stade rennais":"rennes","stade rennais 1901":"rennes",
 "stade brestois 29":"brest","stade de reims":"reims",
 "racing club de lens":"lens","rc lens":"lens","rc strasbourg alsace":"strasbourg",
 "clermont foot 63":"clermont","montpellier hsc":"montpellier",
 "losc lille":"lille","lille osc":"lille","as monaco":"monaco","ogc nice":"nice",
 "le havre ac":"le havre","angers sco":"angers","aj auxerre":"auxerre",
}
MARKETS={
 "match winner":"1X2","goals over under":"goles",
 "both teams score":"ambos_marcan","both teams to score":"ambos_marcan",
 "corners over under":"corners","yellow cards over under":"amarillas",
 "total yellow cards over under":"amarillas","fouls over under":"faltas",
 "total fouls over under":"faltas",
}
COLS=["event_id","fixture_id","liga","partido","fecha_utc","generado_utc",
      "casa_id","casa","mercado","linea","lado","mercado_api","seleccion_api",
      "cuota","prob_modelo","prob_implicita","prob_mercado_sin_margen",
      "actualizada_utc","consultada_utc","fuente","modelo"]

def normal(s):
    s=unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+"," ",s).strip()

def equipo(s):
    s=normal(s).replace("nott m","nottm")
    s=re.sub(r"^(fc|cf|rcd|ud|cd|ca|rc)\s+","",s)
    s=re.sub(r"\s+(fc|cf|afc)$","",s)
    return ALIAS.get(s,s)

def marca_co(s):
    return normal(s).replace(" ","") in MARCAS_CO

def utc(s):
    return pd.to_datetime(s,utc=True,errors="coerce",format="mixed")

def cargar_predicciones(path,ahora=None):
    ahora=pd.Timestamp.now(tz="UTC") if ahora is None else pd.Timestamp(ahora)
    d=pd.read_csv(path,dtype={"event_id":str},low_memory=False)
    necesarias={"event_id","liga","local","visita","fecha_utc","generado"}
    if not necesarias.issubset(d.columns): raise ValueError("El historial no tiene columnas de identidad requeridas")
    d=d[d.event_id!="event_id"].copy()
    d["fecha_utc"]=utc(d.fecha_utc)
    d["generado_utc"]=pd.to_datetime(d.generado,format="%Y-%m-%d_%H%M",errors="coerce").dt.tz_localize(COL).dt.tz_convert("UTC")
    d=d[(d.fecha_utc>ahora)&(d.fecha_utc<=ahora+pd.Timedelta(days=7))&
        (d.generado_utc<=ahora)&(d.generado_utc<d.fecha_utc)]
    d=d[d.liga.isin(LIGAS)]
    # La liga de referencia de una copa no es su competición.
    if "competicion" in d: d=d[d.competicion==d.liga]
    d=d.sort_values("generado_utc").drop_duplicates("event_id",keep="last")
    return d.sort_values("fecha_utc").reset_index(drop=True)

class ClienteCuotas:
    def __init__(self,key,max_requests=40,por_minuto=9):
        if not key.strip(): raise ValueError("Falta API key")
        if max_requests<1 or por_minuto<1: raise ValueError("Límites inválidos")
        self.s=requests.Session()
        self.s.headers["x-apisports-key"]=key.strip()
        self.limit=max_requests
        self.interval=60/por_minuto
        self.n=0
        self.last=None
        self.remaining=None
    def get(self,endpoint,params):
        out=[];page=1
        while True:
            if self.n>=self.limit or self.remaining==0: raise RuntimeError("Límite de peticiones alcanzado")
            if self.last is not None: time.sleep(max(0,self.interval-(time.monotonic()-self.last)))
            self.last=time.monotonic();self.n+=1
            query=dict(params)
            if page>1: query["page"]=page
            try:
                r=self.s.get(BASE+"/"+endpoint,params=query,timeout=40,allow_redirects=False)
            except requests.RequestException: raise RuntimeError("Error de conexión con API-Football") from None
            rem=r.headers.get("x-ratelimit-requests-remaining","")
            if rem.isdigit(): self.remaining=int(rem)
            if r.status_code!=200: raise RuntimeError(f"API-Football HTTP {r.status_code}")
            data=r.json()
            if data.get("errors"): raise RuntimeError("API rechazó consulta: revisar plan, clave o cuota")
            if not isinstance(data.get("response"),list): raise RuntimeError("Respuesta inesperada")
            out.extend(data["response"])
            paging=data.get("paging",{})
            if page>=int(paging.get("total",1)): return out
            page+=1

def emparejar(row,fixtures):
    candidates=[]
    for f in fixtures:
        try:
            if f["league"]["id"]!=LIGAS[row["liga"]]: continue
            if f["fixture"]["status"]["short"]!="NS": continue
            fecha=utc(f["fixture"]["date"])
            if pd.isna(fecha) or abs(fecha-row["fecha_utc"])>pd.Timedelta(minutes=15): continue
            if equipo(row["local"])!=equipo(f["teams"]["home"]["name"]): continue
            if equipo(row["visita"])!=equipo(f["teams"]["away"]["name"]): continue
            candidates.append(f)
        except (KeyError,TypeError,ValueError): continue
    return candidates[0] if len(candidates)==1 else None

def prob(r,market,side,line):
    if market=="1X2":
        col={"Local":"p_local","Empate":"p_empate","Visitante":"p_visita"}.get(side)
        v=r.get(col)
    elif market=="ambos_marcan":
        v=r.get("p_ambos_marcan")
    else:
        v=r.get(f"p_{market}_mas_{float(line)}")
    try: p=float(v)
    except (TypeError,ValueError): return None
    if not math.isfinite(p) or not 0<=p<=1: return None
    if side in ("No","Menos"): p=1-p
    return p

def mercado_seleccion(bet,value):
    market=MARKETS.get(normal(bet))
    if market is None: return None
    val=normal(value)
    if market=="1X2":
        side={"home":"Local","draw":"Empate","away":"Visitante"}.get(val)
        return (market,None,side) if side else None
    if market=="ambos_marcan":
        side={"yes":"Sí","no":"No"}.get(val)
        return (market,None,side) if side else None
    # Solo líneas .5, sin devolución ni hándicap asiático.
    m=re.fullmatch(r"(Over|Under)\s+(\d+\.5)",str(value).strip(),re.I)
    if not m: return None
    return market,float(m[2]),"Más" if m[1].lower()=="over" else "Menos"

def parse_odds(row,fixture,entries,ahora):
    out=[];fid=fixture["fixture"]["id"]
    for entry in entries:
        if entry.get("fixture",{}).get("id")!=fid: continue
        updated=utc(entry.get("update"))
        if pd.isna(updated) or updated>ahora+pd.Timedelta(minutes=2) or updated>=row["fecha_utc"]: continue
        for book in entry.get("bookmakers",[]):
            for bet in book.get("bets",[]):
                group=[]
                for val in bet.get("values",[]):
                    sel=mercado_seleccion(bet.get("name",""),val.get("value",""))
                    if not sel: continue
                    market,line,side=sel
                    p=prob(row,market,side,line)
                    try: odd=float(val["odd"])
                    except (KeyError,TypeError,ValueError): continue
                    if p is None or not math.isfinite(odd) or odd<=1: continue
                    group.append(dict(event_id=str(row["event_id"]),fixture_id=str(fid),
                        liga=row["liga"],partido=row["local"]+" vs "+row["visita"],
                        fecha_utc=row["fecha_utc"],generado_utc=row["generado_utc"],
                        casa_id=str(book["id"]),casa=book["name"],mercado=market,linea=line,
                        lado=side,mercado_api=bet["name"],seleccion_api=val["value"],
                        cuota=odd,prob_modelo=p,prob_implicita=1/odd,
                        actualizada_utc=updated,consultada_utc=ahora,
                        fuente="API-Football / odds",modelo="Producción actual (no V2 experimental)"))
                for leg in group:
                    same=[x for x in group if x["linea"]==leg["linea"]]
                    expected={"Local","Empate","Visitante"} if leg["mercado"]=="1X2" else (
                        {"Sí","No"} if leg["mercado"]=="ambos_marcan" else {"Más","Menos"})
                    if len(same)==len(expected) and {x["lado"] for x in same}==expected:
                        leg["prob_mercado_sin_margen"]=leg["prob_implicita"]/sum(x["prob_implicita"] for x in same)
                    else: leg["prob_mercado_sin_margen"]=np.nan
                out.extend(group)
    d=pd.DataFrame(out,columns=COLS)
    if len(d):
        d=d.sort_values("actualizada_utc").drop_duplicates(["event_id","casa_id","mercado","linea","lado"],keep="last")
    return d

def consultar(pred,cliente,progreso=None):
    fixtures=[]
    for liga,g in pred.groupby("liga"):
        # Temporadas europeas inician en verano; la ventana puede cruzar dos.
        for season,h in g.groupby(g.fecha_utc.dt.year-(g.fecha_utc.dt.month<7).astype(int)):
            fixtures.extend(cliente.get("fixtures",{"league":LIGAS[liga],"season":int(season),
                "from":str(h.fecha_utc.min().date()),"to":str(h.fecha_utc.max().date()),"timezone":"UTC"}))
    frames=[];audit=[];error=None
    for i,row in enumerate(pred.to_dict("records")):
        f=emparejar(row,fixtures)
        if f is None:
            audit.append({"partido":row["local"]+" vs "+row["visita"],"estado":"Sin coincidencia inequívoca"})
        else:
            try:
                entries=cliente.get("odds",{"fixture":f["fixture"]["id"]})
                now=pd.Timestamp.now(tz="UTC")
                if now>=row["fecha_utc"]:
                    audit.append({"partido":row["local"]+" vs "+row["visita"],"estado":"Ya inició"});continue
                d=parse_odds(row,f,entries,now);frames.append(d)
                audit.append({"partido":row["local"]+" vs "+row["visita"],"estado":f"{len(d)} cuotas compatibles"})
            except RuntimeError as exc:
                error=str(exc);break
        if progreso: progreso(i+1,len(pred))
    return (pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=COLS)),pd.DataFrame(audit),error

def vigentes(d,ahora=None,max_horas=4):
    now=pd.Timestamp.now(tz="UTC") if ahora is None else pd.Timestamp(ahora)
    out=d.copy()
    for c in ("fecha_utc","actualizada_utc","consultada_utc","generado_utc"):
        out[c]=utc(out[c])
    return out[(out.fecha_utc>now)&(out.actualizada_utc<=now+pd.Timedelta(minutes=2))&
        (out.actualizada_utc>=now-pd.Timedelta(hours=max_horas))&
        (out.consultada_utc<=now)&(out.generado_utc<out.fecha_utc)].copy()

def borrador(d,casa,n=3,min_prob=.55):
    # Heurística de demostración, no recomendación ni optimización de ganancias.
    g=d[(d.casa_id.astype(str)==str(casa))&(d.prob_modelo>=min_prob)]
    return g.sort_values(["prob_modelo","fecha_utc"],ascending=[False,True]).drop_duplicates("event_id").head(n)

def resumen(d,unidades=100):
    if d.empty: raise ValueError("No hay selecciones")
    if d.casa_id.astype(str).nunique()!=1: raise ValueError("Un boleto debe corresponder a una sola casa")
    if d.event_id.nunique()!=len(d): raise ValueError("Solo una selección por partido")
    if not 0<unidades<=10000: raise ValueError("Unidades virtuales fuera de rango")
    o=np.asarray(d.cuota,float);p=np.asarray(d.prob_modelo,float)
    if not np.isfinite(o).all() or (o<=1).any() or not np.isfinite(p).all() or ((p<0)|(p>1)).any(): raise ValueError("Cuotas o probabilidades inválidas")
    combo=float(np.prod(o));proba=float(np.prod(p))
    return {"selecciones":len(d),"cuota_teorica":combo,
            "prob_independencia":proba,"umbral_equilibrio":1/combo,
            "unidades":float(unidades),"retorno_bruto_si_acierta":unidades*combo,
            "ganancia_neta_si_acierta":unidades*(combo-1),
            "perdida_si_falla":float(unidades)}

def guardar_snapshot(root,d,audit,error=None):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    name=pd.Timestamp.now(tz="UTC").strftime("%Y%m%dT%H%M%S_%f")+"_"+uuid.uuid4().hex[:6]
    path=root/(name+".csv");tmp=path.with_suffix(".tmp")
    d.to_csv(tmp,index=False);tmp.replace(path)
    audit.to_csv(root/(name+".auditoria.csv"),index=False)
    (root/(name+".json")).write_text(json.dumps({"fuente":", ".join(sorted(d.fuente.dropna().unique())),"parcial":error is not None,"error":error,"filas":len(d)},ensure_ascii=False),encoding="utf-8")
    return path
