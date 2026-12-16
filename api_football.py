"""Importador online de API-Football v3 (API-Sports). Nunca se ejecuta desde backtest."""
import argparse
import getpass
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests

BASE="https://v3.football.api-sports.io"
LIGAS={39:"Premier League",140:"LaLiga",61:"Ligue 1"}
ROOT=Path(__file__).resolve().parent/"datos"/"api_football"
MAP={"Corner Kicks":("HC","AC"),"Yellow Cards":("HY","AY"),"Red Cards":("HR","AR"),
     "Fouls":("HF","AF"),"Total Shots":("HS","AS"),"Shots on Goal":("HST","AST"),
     "expected_goals":("HxG","AxG"),"Ball Possession":("HPoss","APoss"),
     "Goalkeeper Saves":("HSaves","ASaves"),"Total passes":("HPasses","APasses"),
     "Shots insidebox":("HBox","ABox")}


def atomic_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
    tmp.replace(path)


class Limite(RuntimeError):
    pass


class Cliente:
    def __init__(self,key,max_requests=100,por_minuto=9):
        self.s=requests.Session()
        self.s.headers["x-apisports-key"]=key
        self.max_requests=max_requests
        self.intervalo=60/por_minuto
        self.last=None
        self.n=0
        self.restante=None

    def get(self,endpoint,params):
        if self.n>=self.max_requests or self.restante==0:
            raise Limite("Cuota local o remanente agotado. Reejecute cuando disponga de cuota.")
        if self.last is not None:
            time.sleep(max(0.,self.intervalo-(time.monotonic()-self.last)))
        self.last=time.monotonic()
        self.n+=1
        try:
            res=self.s.get(BASE+"/"+endpoint,params=params,timeout=60,allow_redirects=False)
        except requests.RequestException as exc:
            raise RuntimeError("Error de conexión con API-Football; caché conservada.") from exc
        h=res.headers.get("x-ratelimit-requests-remaining")
        if h is not None and h.isdigit(): self.restante=int(h)
        if res.status_code==429: raise Limite("API devolvió 429. No se reintenta automáticamente.")
        if res.status_code!=200: raise RuntimeError(f"API HTTP {res.status_code}")
        d=res.json()
        if d.get("errors"):
            # No imprimir respuesta íntegra: podría incluir datos sensibles.
            raise RuntimeError("API rechazó la consulta. Revise plan, temporadas, cuota y tamaño de lote.")
        if not isinstance(d.get("response"),list):
            raise RuntimeError("Respuesta API inesperada")
        if d.get("paging",{}).get("total",1)>1:
            raise RuntimeError("Respuesta paginada no soportada para este endpoint: no se acepta parcial.")
        return d["response"]


def leer(path):
    return json.loads(path.read_text(encoding="utf-8"))


def finalizado(f):
    return f["fixture"]["status"]["short"]=="FT"


def valor(v):
    if v is None: return None
    try: return float(str(v).rstrip("%"))
    except (ValueError,TypeError): return None


def fila(f,detalle):
    fixture=f["fixture"]; teams=f["teams"]; goals=f["goals"]
    out=dict(Date=fixture["date"][:10],liga=LIGAS[f["league"]["id"]],
             HomeTeam=teams["home"]["name"],AwayTeam=teams["away"]["name"],
             FTHG=goals["home"],FTAG=goals["away"],fixture_id=fixture["id"],
             home_id=teams["home"]["id"],away_id=teams["away"]["id"],
             season=f["league"]["season"],fecha_utc=fixture["date"],fuente="API-Football",
             arbitro=fixture.get("referee"))
    stats={x["team"]["id"]:{a["type"]:a["value"] for a in x.get("statistics",[])}
           for x in (detalle or {}).get("statistics",[])}
    for k,pair in MAP.items():
        for side,col in zip(("home","away"),pair):
            out[col]=valor(stats.get(teams[side]["id"],{}).get(k))
    out["detalle_descargado"]=detalle is not None
    return out


def construir(root,inicio,fin):
    rows=[]
    for liga in LIGAS:
        for season in range(inicio,fin+1):
            p=root/"temporadas"/f"{liga}_{season}.json"
            if not p.is_file(): continue
            for f in leer(p):
                if not finalizado(f): continue
                dp=root/"fixtures"/f"{f['fixture']['id']}.json"
                rows.append(fila(f,leer(dp) if dp.is_file() else None))
    if not rows: return None
    df=pd.DataFrame(rows)
    if df.fixture_id.duplicated().any(): raise RuntimeError("Fixture ID duplicado; revise origen.")
    df=df.sort_values(["Date","liga","fixture_id"])
    dest=root/f"partidos_{inicio}_{fin}.csv"
    tmp=dest.with_suffix(".tmp")
    df.to_csv(tmp,index=False);tmp.replace(dest)
    cov=df.groupby(["liga","season"]).agg(partidos=("fixture_id","size"),
        detalles=("detalle_descargado","sum"),xg=("HxG","count"),corners=("HC","count"),
        tarjetas=("HY","count"),faltas=("HF","count")).reset_index()
    print(cov.to_string(index=False))
    print("CSV local (puede ser parcial; auditar antes de entrenar):",dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--desde",type=int,default=2020,help="Año inicial de temporada")
    p.add_argument("--hasta",type=int,default=2025,help="Año inicial de última temporada")
    p.add_argument("--max-requests",type=int,default=90)
    p.add_argument("--por-minuto",type=int,default=9)
    p.add_argument("--lote",type=int,default=20,choices=range(1,21))
    p.add_argument("--solo-construir",action="store_true")
    a=p.parse_args()
    if not 1900<=a.desde<=a.hasta<=2100 or min(a.max_requests,a.por_minuto)<1:
        p.error("Rango o cuota inválidos")
    if a.solo_construir:
        if construir(ROOT,a.desde,a.hasta) is None: raise SystemExit("Sin caché local")
        return
    key=os.environ.get("API_FOOTBALL_KEY") or getpass.getpass("API-Football key (no se muestra): ")
    if not key.strip(): raise SystemExit("Falta API key")
    c=Cliente(key.strip(),a.max_requests,a.por_minuto)
    incompleto=False
    try:
        # Primero todos los calendarios; después detalles. Reanudar por fixture ID.
        ids=[]
        for liga in LIGAS:
            for season in range(a.desde,a.hasta+1):
                path=ROOT/"temporadas"/f"{liga}_{season}.json"
                if not path.exists():
                    fs=c.get("fixtures",{"league":liga,"season":season})
                    if not fs: raise RuntimeError(f"Sin partidos para {LIGAS[liga]} temporada {season}")
                    if any(f["league"]["id"]!=liga or f["league"]["season"]!=season for f in fs):
                        raise RuntimeError("La respuesta no corresponde a la temporada solicitada")
                    atomic_json(path,fs)
                fs=leer(path)
                ids.extend(f["fixture"]["id"] for f in fs if finalizado(f))
        faltan=[x for x in dict.fromkeys(ids) if not (ROOT/"fixtures"/f"{x}.json").exists()]
        for pos in range(0,len(faltan),a.lote):
            lote=faltan[pos:pos+a.lote]
            param={"id":lote[0]} if len(lote)==1 else {"ids":"-".join(map(str,lote))}
            fs=c.get("fixtures",param)
            if {f["fixture"]["id"] for f in fs}!=set(lote):
                raise RuntimeError("Lote incompleto; revise si su plan admite ids. Pruebe --lote 1.")
            for f in fs:
                atomic_json(ROOT/"fixtures"/f"{f['fixture']['id']}.json",f)
            print(f"Detalle {min(pos+len(lote),len(faltan))}/{len(faltan)} · peticiones {c.n}",flush=True)
    except (Limite,RuntimeError) as exc:
        incompleto=True
        print("IMPORTACIÓN PAUSADA:",exc)
    finally:
        construir(ROOT,a.desde,a.hasta)
        print("Peticiones realizadas:",c.n)
    if incompleto: raise SystemExit(2)


if __name__=="__main__":
    main()
