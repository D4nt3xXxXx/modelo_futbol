"""Fuentes gratuitas: Football-Data CSV sin clave, The Odds API opcional."""
import argparse
import io
import re
from pathlib import Path
import time
import pandas as pd
import requests
from cuotas import COLS, LIGAS, equipo, utc, parse_odds, emparejar

BASE="https://football-data.co.uk"
SPORTS={"Premier League":"soccer_epl","LaLiga":"soccer_spain_la_liga","Ligue 1":"soccer_france_ligue_one"}
DIV={"E0":"Premier League","SP1":"LaLiga","F1":"Ligue 1"}
BOOKS={"B365":"Bet365","BF":"Betfair","BFD":"Betfred","BMGM":"BetMGM","BW":"Bwin",
       "IW":"Interwetten","PS":"Pinnacle","P":"Pinnacle","WH":"William Hill","VC":"BetVictor",
       "PP":"Paddy Power","SK":"SkyBet","LB":"Ladbrokes","1XB":"1xBet","BV":"BetVictor"}
SOURCE="Football-Data CSV (captura, no en vivo)"

def download(url,headers=None,params=None):
    # No mostrar URLs con parámetros, cabeceras ni mensajes que puedan contener claves.
    from urllib.parse import urlsplit
    destino=urlsplit(url).netloc+urlsplit(url).path
    for intento in range(1,4):
        try:
            r=requests.get(url,headers=headers,params=params,timeout=(15,60),allow_redirects=True)
        except requests.exceptions.SSLError:
            raise RuntimeError(f"{destino}: error TLS/certificado. Revise fecha, certificados y proxy; no se desactiva TLS.") from None
        except requests.exceptions.ProxyError:
            raise RuntimeError(f"{destino}: error de proxy. Revise configuración de red.") from None
        except (requests.exceptions.Timeout,requests.exceptions.ConnectionError) as e:
            msg=f"{destino}: {type(e).__name__} (intento {intento}/3)"
            if intento==3: raise RuntimeError(msg+". Compruebe DNS, HTTPS y conexión.") from None
            print(msg,flush=True);time.sleep(2**intento);continue
        except requests.RequestException as e:
            raise RuntimeError(f"{destino}: {type(e).__name__}") from None
        if r.status_code==200: return r
        if r.status_code in (502,503,504) and intento<3:
            print(f"{destino}: HTTP {r.status_code}; reintentando",flush=True)
            time.sleep(2**intento);continue
        raise RuntimeError(f"{destino}: HTTP {r.status_code}. Revise disponibilidad, acceso y límites del proveedor.")
    raise RuntimeError("Descarga no completada")

def csv_body(r):
    try: return pd.read_csv(io.BytesIO(r.content),encoding="utf-8-sig",low_memory=False)
    except UnicodeDecodeError: return pd.read_csv(io.BytesIO(r.content),encoding="latin1",low_memory=False)

def fecha_publicada(html):
    m=re.search(r"Latest fixtures uploaded:\s*(\d{2}/\d{2}/\d{2,4})\s+(\d{1,2}:\d{2})",html,re.I)
    if not m: raise RuntimeError("No se pudo verificar la fecha de publicación del archivo de cuotas.")
    fmt="%d/%m/%Y %H:%M" if len(m[1].split("/")[-1])==4 else "%d/%m/%y %H:%M"
    return pd.to_datetime(m[1]+" "+m[2],format=fmt).tz_localize("Europe/London").tz_convert("UTC")

def parse_csv(pred,fd,updated,now):
    required={"Div","Date","Time","HomeTeam","AwayTeam"}
    if not required.issubset(fd.columns): raise ValueError("CSV sin identificación o hora de inicio")
    if updated>now+pd.Timedelta(minutes=2) or updated<now-pd.Timedelta(days=7):
        raise ValueError("Publicación de cuotas fuera del intervalo admitido")
    d=fd.copy();d["liga"]=d.Div.map(DIV)
    dates=pd.to_datetime(d.Date,dayfirst=True,errors="coerce",format="mixed")
    clocks=d.Time.astype(str).str.extract(r"^(\d{1,2}:\d{2})",expand=False)
    kick=pd.to_datetime(dates.dt.strftime("%Y-%m-%d")+" "+clocks,errors="coerce")
    d["kick"]=kick.dt.tz_localize("Europe/London",ambiguous="NaT",nonexistent="NaT").dt.tz_convert("UTC")
    d["home"]=d.HomeTeam.map(equipo);d["away"]=d.AwayTeam.map(equipo)
    frames=[];audit=[]
    for row in pred.to_dict("records"):
        g=d[(d.liga==row["liga"])&(d.home==equipo(row["local"]))&(d.away==equipo(row["visita"]))&
            ((d.kick-row["fecha_utc"]).abs()<=pd.Timedelta(minutes=15))]
        label=row["local"]+" vs "+row["visita"]
        if len(g)!=1 or row["fecha_utc"]<=now:
            audit.append({"partido":label,"estado":"Sin coincidencia inequívoca en CSV"});continue
        rec=g.iloc[0];fid="fd:"+str(row["event_id"])
        bookmap={}
        for code,name in BOOKS.items():
            vals=[]
            for suffix,side in (("H","Home"),("D","Draw"),("A","Away")):
                if pd.notna(rec.get(code+suffix)):
                    vals.append({"value":side,"odd":rec[code+suffix]})
            if len(vals)==3:
                bookmap.setdefault(name,[]).append({"name":"Match Winner","values":vals})
            vals=[]
            for sign,side in ((">","Over 2.5"),("<","Under 2.5")):
                col=code+sign+"2.5"
                if pd.notna(rec.get(col)): vals.append({"value":side,"odd":rec[col]})
            if len(vals)==2: bookmap.setdefault(name,[]).append({"name":"Goals Over/Under","values":vals})
        entries=[{"fixture":{"id":fid},"update":updated.isoformat(),"bookmakers":[
            {"id":"fd:"+name,"name":name,"bets":bets} for name,bets in bookmap.items()]}]
        v=parse_odds(row,{"fixture":{"id":fid}},entries,now)
        v["fuente"]=SOURCE
        frames.append(v);audit.append({"partido":label,"estado":f"{len(v)} cuotas compatibles"})
    return pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=COLS),pd.DataFrame(audit),None

def cuotas_csv(pred):
    page=download(BASE+"/matches.php")
    updated=fecha_publicada(page.text)
    d=csv_body(download(BASE+"/fixtures.csv"))
    now=pd.Timestamp.now(tz="UTC")
    return parse_csv(pred,d,updated,now)

def cuotas_odds_api(pred,key):
    if not key.strip(): raise ValueError("Falta clave gratuita de The Odds API")
    frames=[];audit=[];error=None
    for liga,g in pred.groupby("liga"):
        try:
            r=download("https://api.the-odds-api.com/v4/sports/"+SPORTS[liga]+"/odds",
                headers={"x-api-key":key.strip()},params={"regions":"eu","markets":"h2h,totals","oddsFormat":"decimal","dateFormat":"iso"})
            events=r.json()
            if not isinstance(events,list): raise RuntimeError("Respuesta de The Odds API no válida")
            now=pd.Timestamp.now(tz="UTC")
            for row in g.to_dict("records"):
                label=row["local"]+" vs "+row["visita"]
                matches=[e for e in events if equipo(e["home_team"])==equipo(row["local"]) and
                    equipo(e["away_team"])==equipo(row["visita"]) and
                    abs(utc(e["commence_time"])-row["fecha_utc"])<=pd.Timedelta(minutes=15)]
                if len(matches)!=1 or row["fecha_utc"]<=now:
                    audit.append({"partido":label,"estado":"Sin coincidencia inequívoca"});continue
                event=matches[0];fid=event["id"];entries=[]
                for book in event.get("bookmakers",[]):
                    for market in book.get("markets",[]):
                        vals=[]
                        for out in market.get("outcomes",[]):
                            name=out["name"]
                            if market["key"]=="h2h":
                                name="Home" if name==event["home_team"] else "Away" if name==event["away_team"] else name
                            elif market["key"]=="totals":
                                name=name+" "+str(out.get("point"))
                            else: continue
                            vals.append({"value":name,"odd":out["price"]})
                        entries.append({"fixture":{"id":fid},"update":market.get("last_update") or book.get("last_update"),
                          "bookmakers":[{"id":"toa:"+book["key"],"name":book["title"],"bets":[
                              {"name":"Match Winner" if market["key"]=="h2h" else "Goals Over/Under","values":vals}]}]})
                v=parse_odds(row,{"fixture":{"id":fid}},entries,now)
                v["fuente"]="The Odds API / EU"
                frames.append(v);audit.append({"partido":label,"estado":f"{len(v)} cuotas compatibles"})
        except (RuntimeError,ValueError,KeyError) as exc:
            error=str(exc);break
    return pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=COLS),pd.DataFrame(audit),error

def descargar_historico(desde,hasta,root,solo_local=False):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    cache=root/"cache";cache.mkdir(exist_ok=True)
    frames=[]
    for season in range(desde,hasta+1):
        code=f"{season%100:02d}{(season+1)%100:02d}"
        for div,liga in DIV.items():
            p=cache/f"{code}_{div}.csv"
            if not p.is_file():
                if solo_local: raise RuntimeError(f"Falta CSV local: {p}. Importe manualmente un archivo autorizado de la temporada y liga indicadas.")
                print(f"Descargando {liga} {code}...",flush=True)
                r=download(BASE+f"/mmz4281/{code}/{div}.csv")
                d=csv_body(r)
                if not {"Date","HomeTeam","AwayTeam","FTHG","FTAG","Div"}.issubset(d.columns):
                    raise ValueError(f"Archivo inválido {code} {div}")
                if not d.Div.dropna().eq(div).all(): raise ValueError("Liga incorrecta")
                tmp=p.with_suffix(".tmp");tmp.write_bytes(r.content);tmp.replace(p)
                time.sleep(1)
            else:
                try: d=pd.read_csv(p,encoding="utf-8-sig",low_memory=False)
                except UnicodeDecodeError: d=pd.read_csv(p,encoding="latin1",low_memory=False)
            d=d[d.Div==div].copy();d["liga"]=liga;d["temporada_inicio"]=season
            d=d.dropna(subset=["FTHG","FTAG"])
            frames.append(d)
            print(liga,season,len(d),flush=True)
    d=pd.concat(frames,ignore_index=True)
    fechas=pd.to_datetime(d.Date,dayfirst=True,format="mixed",errors="coerce")
    if fechas.isna().any(): raise ValueError("Fechas históricas inválidas")
    d["Date"]=fechas.dt.strftime("%Y-%m-%d")
    if d.duplicated(["Date","liga","HomeTeam","AwayTeam"]).any(): raise ValueError("Partidos duplicados")
    p=root/f"partidos_{desde}_{hasta}.csv"
    temp=p.with_suffix(".tmp");d.sort_values(["Date","liga"]).to_csv(temp,index=False);temp.replace(p)
    print("Dataset:",p, "·",len(d),"partidos. Auditar antes de entrenar.")
    return p

if __name__=="__main__":
    p=argparse.ArgumentParser(description="Descarga CSV histórica sin clave. Años de inicio de temporada.")
    p.add_argument("--desde",type=int,default=2015);p.add_argument("--hasta",type=int,default=2025)
    p.add_argument("--solo-local",action="store_true",help="Construir exclusivamente con CSV ya guardados en cache")
    p.add_argument("--permiso-descarga",action="store_true",help="Confirmo que el proveedor permite esta descarga automatizada y el uso previsto")
    a=p.parse_args()
    if not a.solo_local and not a.permiso_descarga: p.error("Verifique condiciones de Football-Data. Use --solo-local para CSV autorizados o --permiso-descarga si tiene permiso para automatizar.")
    if not 1993<=a.desde<=a.hasta<=pd.Timestamp.now().year: p.error("Rango inválido")
    try:
        descargar_historico(a.desde,a.hasta,Path(__file__).resolve().parent/"datos"/"football_data_libre",solo_local=a.solo_local)
    except (RuntimeError,ValueError,OSError) as e:
        p.exit(2,"Descarga/construcción incompleta. Se conserva la caché. "+str(e)+"\n")
