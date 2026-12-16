"""Laboratorio offline e independiente. No importa notebooks ni modelos de produccion."""
import argparse
import hashlib
import json
import sys
import os
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

import motor_v3
from motor_v2 import EXTRAS, NOMBRES, estado_mejorado, clase, ajustar_clasificadores, predecir_clasificadores

LIGAS = ("Premier League", "LaLiga", "Ligue 1")
DIV = {"E0": LIGAS[0], "SP1": LIGAS[1], "F1": LIGAS[2]}
EVENTOS = {"goles": ("FTHG", "FTAG"), "corners": ("HC", "AC"),
           "amarillas": ("HY", "AY"), "faltas": ("HF", "AF")}
LINEAS = {"goles": [1.5, 2.5, 3.5], "corners": [8.5, 9.5, 10.5, 11.5],
          "amarillas": [3.5, 4.5, 5.5], "faltas": [20.5, 22.5, 24.5, 26.5]}
STATS = dict(EVENTOS, tiros=("HS", "AS"), puerta=("HST", "AST"), rojas=("HR", "AR"))
DEFAULT = dict(goles=1.3, corners=5., amarillas=2., faltas=11., tiros=12., puerta=4., rojas=.1)
IDENTIDAD = ["Date", "liga", "HomeTeam", "AwayTeam"]
VARIANTES = ("simple", "xgb", "mezcla")


def bloquear_red():
    """Guardia Python irreversible durante el proceso CLI (no es firewall del SO)."""
    def guard(event, args):
        if (event.startswith("socket.") or event in ("subprocess.Popen", "os.system",
                "os.posix_spawn", "os.spawn", "os.exec", "os.fork", "os.forkpty",
                "ctypes.dlopen", "ctypes.dlsym")):
            # Las bibliotecas nativas necesitan cargarse; no bloqueamos ctypes
            # y no afirmamos aislamiento frente a codigo nativo arbitrario.
            if event.startswith("ctypes."):
                return
            raise PermissionError("Laboratorio offline: " + event)
    sys.addaudithook(guard)


class CoberturaInsuficiente(ValueError):
    def __init__(self, errores, cobertura):
        self.cobertura = cobertura
        self.errores = errores
        super().__init__("PRUEBA BLOQUEADA. No se rellenan datos ni se consulta internet.\n" + "\n".join(errores))


def leer_datos(path, inicio=2016, prueba=2019):
    if inicio >= prueba:
        raise ValueError("El entrenamiento debe preceder a la prueba.")
    d = pd.read_csv(path, low_memory=False)
    if "liga" not in d and "Div" in d:
        d["liga"] = d["Div"].map(DIV)
    requeridas = IDENTIDAD + [c for par in EVENTOS.values() for c in par]
    faltan = sorted(set(requeridas) - set(d.columns))
    if faltan:
        raise ValueError("Columnas faltantes: " + ", ".join(faltan))
    d = d[d.liga.isin(LIGAS)].copy()
    fechas = d.Date.astype(str).str.strip()
    iso = fechas.str.match(r"^\d{4}-\d{2}-\d{2}")
    d["Date"] = pd.to_datetime(fechas.where(iso).str[:10], format="%Y-%m-%d", errors="coerce")
    d.loc[~iso, "Date"] = pd.to_datetime(fechas[~iso], dayfirst=True, errors="coerce", format="mixed")
    if d.Date.isna().any():
        raise ValueError("Fechas invalidas en ligas seleccionadas.")
    d = d[d.Date.dt.year.between(inicio, prueba)].copy()
    if d[IDENTIDAD].isna().any().any():
        raise ValueError("Identidad incompleta.")
    for c in ("HomeTeam", "AwayTeam"):
        d[c] = d[c].astype(str).str.strip()
    if (d.HomeTeam.eq(d.AwayTeam) | d.HomeTeam.eq("") | d.AwayTeam.eq("")).any():
        raise ValueError("Equipos invalidos.")
    if d.duplicated(IDENTIDAD).any():
        raise ValueError("Partidos duplicados: depure el archivo de origen.")
    for c in sorted({c for p in STATS.values() for c in p}):
        if c not in d:
            d[c] = np.nan
        d[c] = pd.to_numeric(d[c], errors="coerce")
        d.loc[(d[c] < 0) | (d[c] % 1 != 0) | ~np.isfinite(d[c]), c] = np.nan
    errores, cobertura = [], []
    for liga in LIGAS:
        for year in range(inicio, prueba + 1):
            sub = d[(d.liga == liga) & (d.Date.dt.year == year)]
            n = len(sub)
            sem1 = int((sub.Date.dt.month <= 6).sum())
            sem2 = n - sem1
            completos = {e: float(sub[list(p)].notna().all(axis=1).mean()) if n else 0.
                         for e, p in EVENTOS.items()}
            cobertura.append(dict(liga=liga, anio=year, partidos=n,
                semestre1=sem1, semestre2=sem2,
                primera=str(sub.Date.min().date()) if n else None,
                ultima=str(sub.Date.max().date()) if n else None,
                cobertura_eventos=completos))
            # Umbrales de suficiencia, no certifican exhaustividad de calendarios.
            if (n < 250 or min(sem1, sem2) < 100 or
                (n and (sub.Date.dt.month.min() != 1 or sub.Date.dt.month.max() != 12))):
                errores.append(f"{liga} {year}: cobertura insuficiente ({n} partidos; mitades {sem1}/{sem2})")
            for e, frac in completos.items():
                if frac < (.999999 if e == "goles" else .90):
                    errores.append(f"{liga} {year}: {e} incompleto ({frac:.1%})")
    if errores:
        raise CoberturaInsuficiente(errores, cobertura)
    extra_cols = sorted({c for par in EXTRAS.values() for c in par})
    for c in extra_cols:
        if c not in d: d[c] = np.nan
        d[c] = pd.to_numeric(d[c],errors="coerce")
        d.loc[(d[c]<0)|~np.isfinite(d[c]),c]=np.nan
    cols = IDENTIDAD + sorted({c for p in STATS.values() for c in p}) + extra_cols
    return d[cols].sort_values(IDENTIDAD).reset_index(drop=True), cobertura


class Estado:
    def __init__(self):
        self.hist = defaultdict(list)
        self.elo = defaultdict(lambda: 1500.)
        self.ultimo = {}
        self.ultimo_dia = None

    def features(self, liga, local, visita, fecha):
        if self.ultimo_dia is not None and fecha <= self.ultimo_dia:
            raise AssertionError("Fuga temporal: fecha <= ultimo resultado revelado")
        def lado(eq, rv, casa):
            a, b = (liga, eq), (liga, rv)
            f = {"local": float(casa), "elo": self.elo[a], "elo_rival": self.elo[b],
                 "dif_elo": self.elo[a] - self.elo[b],
                 "liga_esp": float(liga == LIGAS[1]), "liga_fra": float(liga == LIGAS[2])}
            for k, suf in ((a, ""), (b, "_rv")):
                h = self.hist[k]
                f["n" + suf] = len(h)
                f["descanso" + suf] = min((fecha - self.ultimo[k]).days, 30) if k in self.ultimo else np.nan
                for span in (5, 20):
                    for stat in STATS:
                        for j, tipo in ((0, ""), (1, "_c")):
                            vals = np.asarray([v[stat][j] for v in h[-span:]], dtype=float)
                            w = np.arange(1, len(vals)+1, dtype=float)
                            ok = np.isfinite(vals)
                            f[f"{stat}{tipo}_{span}{suf}"] = float(np.average(vals[ok], weights=w[ok])) if ok.any() else np.nan
            simple = {}
            for e in EVENTOS:
                vals = [f[f"{e}_20"], f[f"{e}_c_20_rv"]]
                ok = [v for v in vals if np.isfinite(v)]
                simple[e] = float(np.mean(ok)) if ok else DEFAULT[e]
            return f, simple
        return lado(local, visita, True), lado(visita, local, False)

    def revelar(self, dia):
        fecha = dia.Date.iloc[0]
        if self.ultimo_dia is not None and fecha <= self.ultimo_dia:
            raise AssertionError("Resultados fuera de orden")
        # Todas las predicciones del dia ya existen. Se actualiza el Elo por lote.
        delta = defaultdict(float)
        for r in dia.itertuples(index=False):
            h, a = (r.liga, r.HomeTeam), (r.liga, r.AwayTeam)
            if np.isfinite(r.FTHG) and np.isfinite(r.FTAG):
                esp = 1 / (1 + 10 ** ((self.elo[a] - self.elo[h] - 60) / 400))
                real = 1. if r.FTHG > r.FTAG else .5 if r.FTHG == r.FTAG else 0.
                dd = 20 * (1 + np.log1p(abs(r.FTHG-r.FTAG))) * (real-esp)
                delta[h] += dd
                delta[a] -= dd
            for k, ix in ((h, 0), (a, 1)):
                self.hist[k].append({e: (getattr(r, p[ix]), getattr(r, p[1-ix])) for e, p in STATS.items()})
                self.ultimo[k] = fecha
        for k, v in delta.items():
            self.elo[k] += v
        self.ultimo_dia = fecha


def preparar_dia(estado, fixtures):
    """Solo recibe fecha, liga y equipos. Nunca recibe etiquetas ni cuotas."""
    if list(fixtures.columns) != IDENTIDAD:
        raise ValueError("El predictor solo acepta IDENTIDAD")
    return [estado.features(r.liga, r.HomeTeam, r.AwayTeam, r.Date)
            for r in fixtures.itertuples(index=False)]


def anexar_entrenamiento(muestras, dia, fs):
    for r, (h, a) in zip(dia.itertuples(index=False), fs):
        for ix, (f, simple) in enumerate((h, a)):
            y = {e: getattr(r, p[ix]) for e, p in EVENTOS.items()}
            tot = {e: getattr(r, p[0]) + getattr(r, p[1]) for e, p in EVENTOS.items()}
            st = {e: h[1][e] + a[1][e] for e in EVENTOS}
            muestras.append((r.Date, f, simple, y, tot, st))


def dispositivo_real(modelo):
    cfg = json.loads(modelo.get_booster().save_config())
    return cfg["learner"]["generic_param"].get("device", "cpu")


def seleccionar_dispositivo(modo="auto"):
    """Prueba CUDA real, no solo presencia de una tarjeta. No usa datos de partidos."""
    if modo == "cpu":
        return "cpu", "CPU seleccionada"
    try:
        from xgboost import XGBRegressor
        X = np.arange(64, dtype=np.float32).reshape(32, 2)
        y = np.arange(32, dtype=np.float32) % 4
        m = XGBRegressor(n_estimators=2, max_depth=2, tree_method="hist",
                         device="cuda", objective="count:poisson", n_jobs=2, verbosity=0)
        m.fit(X,y)
        real = dispositivo_real(m)
        if not real.startswith("cuda"):
            raise RuntimeError("XGBoost no activo CUDA (dispositivo real: "+real+")")
        return real, "Prueba CUDA completada"
    except Exception as exc:
        if modo == "cuda":
            raise RuntimeError("CUDA solicitada pero no disponible: "+str(exc)) from exc
        return "cpu", "CUDA no disponible; CPU: "+str(exc)


def ajustar(muestras, corte, device="cpu", hilos=2):
    from xgboost import XGBRegressor
    if not muestras or max(m[0] for m in muestras) >= corte:
        raise AssertionError("Entrenamiento incluye resultados de la fecha de prueba")
    X = pd.DataFrame([m[1] for m in muestras])
    mask = X.local.eq(1).to_numpy()
    models, alfa = {}, {}
    for e in EVENTOS:
        for tipo, idx in (("equipo", 3), ("total", 4)):
            y = np.array([m[idx][e] for m in muestras], dtype=float)
            ok = np.isfinite(y) & (mask if tipo == "total" else True)
            if ok.sum() < 100:
                raise ValueError("Entrenamiento insuficiente: " + e)
            model = XGBRegressor(objective="count:poisson", n_estimators=500,
                learning_rate=.03, max_depth=4, min_child_weight=30, subsample=.8,
                colsample_bytree=.6, reg_lambda=5., max_delta_step=.7,
                n_jobs=hilos, random_state=2019, tree_method="hist", device=device)
            model.fit(X.loc[ok], y[ok])
            if device.startswith("cuda") and not dispositivo_real(model).startswith("cuda"):
                raise RuntimeError("CUDA se desactivo durante entrenamiento. Corrida cancelada para evitar mezclar dispositivos.")
            # Las inferencias diarias son pequenas y reciben DataFrames CPU.
            # Evita transferencias CUDA repetidas y advertencias por dispositivos distintos.
            model.set_params(device="cpu")
            models[e, tipo] = model
        mu = np.array([m[5][e] for m in muestras], dtype=float)[mask].clip(.1)
        y = np.array([m[4][e] for m in muestras], dtype=float)[mask]
        ok = np.isfinite(y)
        alfa[e] = float(max(0., np.mean(((y[ok]-mu[ok])**2-mu[ok])) / np.mean(mu[ok]**2)))
    return models, alfa, list(X.columns)


def ajustar_dc(hist, corte):
    from scipy.optimize import minimize
    from scipy.special import gammaln
    out = {}
    for liga in LIGAS:
        d = hist[(hist.liga == liga) & (hist.Date < corte) &
                 (hist.Date >= corte - pd.Timedelta(days=1095))]
        equipos = sorted(set(d.HomeTeam) | set(d.AwayTeam))
        ix = {e:i for i,e in enumerate(equipos)}
        n = len(ix)
        h = d.HomeTeam.map(ix).to_numpy(dtype=int)
        a = d.AwayTeam.map(ix).to_numpy(dtype=int)
        x, y = d.FTHG.to_numpy(), d.FTAG.to_numpy()
        w = np.exp(-.0019*(corte-d.Date).dt.days.to_numpy())
        def nll(p):
            att = p[:n] - p[:n].mean()
            de = p[n:2*n]
            l = np.exp(np.clip(p[-2]+att[h]+de[a], -6, 5))
            m = np.exp(np.clip(att[a]+de[h], -6, 5))
            rho = p[-1]
            t = np.select([(x==0)&(y==0),(x==0)&(y==1),(x==1)&(y==0),(x==1)&(y==1)],
                [1-l*m*rho,1+l*rho,1+m*rho,1-rho], default=1.)
            ll = np.log(t.clip(1e-10)) + x*np.log(l)-l-gammaln(x+1)+y*np.log(m)-m-gammaln(y+1)
            return -(w*ll).sum()+.05*(w.mean())*((att**2).sum()+(de**2).sum())
        opt = minimize(nll, np.r_[np.zeros(2*n), .25, -.05], method="L-BFGS-B",
            bounds=[(-3.,3.)]*(2*n)+[(-2.,2.),(-.3,.3)], options={"maxiter":300})
        if not opt.success or not np.isfinite(opt.fun):
            raise RuntimeError(f"Dixon-Coles no convergio: {liga} {corte.date()}: {opt.message}")
        p = opt.x
        out[liga] = (ix, p[:n]-p[:n].mean(), p[n:2*n], p[-2], p[-1])
    return out


def dc_matriz(model, local, visita):
    ix, att, de, home, rho = model
    peores = np.argsort(att-de)[:3]
    def par(e):
        return (att[ix[e]],de[ix[e]]) if e in ix else (att[peores].mean(),de[peores].mean())
    ah, dh = par(local); av, dv = par(visita)
    return matriz(np.exp(home+ah+dv), np.exp(av+dh), rho)


def matriz(l, m, rho=0.):
    from scipy.stats import poisson
    g = np.arange(21)
    l, m = max(.01,l), max(.01,m)
    M = np.outer(poisson.pmf(g,l), poisson.pmf(g,m))
    M[0,0] *= max(0.,1-l*m*rho)
    M[0,1] *= max(0.,1+l*rho)
    M[1,0] *= max(0.,1+m*rho)
    M[1,1] *= max(0.,1-rho)
    return M/M.sum()


def pronosticar(fixtures, fs, modelos, dc, corte, entrenamiento_hasta):
    from scipy.stats import poisson, nbinom
    models, alfa, cols = modelos
    X = pd.DataFrame([f for par in fs for f,s in par], columns=cols)
    sal = []
    preds = {k: m.predict(X.iloc[::2] if k[1]=="total" else X) for k,m in models.items()}
    for i,(r,(h,a)) in enumerate(zip(fixtures.itertuples(index=False), fs)):
        row = dict(fecha=r.Date, liga=r.liga, local=r.HomeTeam, visita=r.AwayTeam,
                   corte_entrenamiento=corte, entrenamiento_hasta=entrenamiento_hasta)
        for e, lineas in LINEAS.items():
            sm = h[1][e]+a[1][e]
            xg = float(preds[e,"total"][i])
            for variant, mu in zip(VARIANTES,(sm,xg,(sm+xg)/2)):
                mu=max(.05,mu)
                row[f"{variant}_{e}_media"]=mu
                for ln in lineas:
                    alpha=alfa[e]
                    p=nbinom.sf(int(ln),1/alpha,1/(1+alpha*mu)) if alpha>=1e-4 else poisson.sf(int(ln),mu)
                    row[f"{variant}_{e}_{ln}"]=float(p)
            for j,side in enumerate(("local","visita")):
                row[f"xgb_{e}_{side}"]=float(preds[e,"equipo"][2*i+j])
        smat=matriz(h[1]["goles"],a[1]["goles"])
        xmat=matriz(row["xgb_goles_local"],row["xgb_goles_visita"],-.05)
        dmat=dc_matriz(dc[r.liga],r.HomeTeam,r.AwayTeam)
        for v,M in (("simple",smat),("xgb",xmat),("dc",dmat),("mezcla",(xmat+dmat)/2)):
            row.update({f"{v}_H":np.tril(M,-1).sum(),f"{v}_D":np.trace(M),f"{v}_A":np.triu(M,1).sum(),
                        f"{v}_ambos":M[1:,1:].sum()})
        sal.append(row)
    return sal


def walk(d, inicio=2016, prueba=2019, progreso=None, device='cpu', hilos=2, version='v1'):
    estado, muestras, pred, real, hist = (estado_mejorado(Estado) if version in ('v2','v3') else Estado()), [], [], [], []
    muestras_cls=[]
    week = None
    total = int(d.Date.dt.year.eq(prueba).sum())
    if progreso:
        progreso("preparando", 0, total, "")
    for fecha,dia in d.groupby("Date",sort=True):
        if fecha.year < inicio or fecha.year > prueba:
            continue
        fixtures=dia[IDENTIDAD].copy()
        fs=preparar_dia(estado,fixtures)
        if fecha.year == prueba:
            w=(fecha.isocalendar().year,fecha.isocalendar().week)
            if w != week:
                corte=fecha
                if progreso:
                    progreso("reentrenando", len(pred), total, str(fecha.date()))
                modelos=ajustar(muestras,corte,device=device,hilos=hilos)
                dc=ajustar_dc(pd.concat(hist,ignore_index=True),corte)
                if version in ('v2','v3'):
                    clasificadores=ajustar_clasificadores(muestras_cls,corte,device,hilos,dispositivo_real)
                if version=='v3':
                    mercados_v3=motor_v3.ajustar(muestras,corte,device,hilos,dispositivo_real,LINEAS)
                entrenado=max(m[0] for m in muestras)
                week=w
            # No se pasan resultados al predictor; todos los encuentros del dia se congelan juntos.
            hoy=pronosticar(fixtures,fs,modelos,dc,corte,entrenado)
            if version in ('v2','v3'):
                for row,extra in zip(hoy,predecir_clasificadores(clasificadores,fs,fixtures)):
                    row.update(extra)
            if version=='v3':
                for row,extra in zip(hoy,motor_v3.predecir(mercados_v3,fs,LINEAS)):
                    row.update(extra)
            pred.extend(hoy)
            # Revelar etiquetas solo despues de generar el lote completo.
            for r in dia.itertuples(index=False):
                real.append(dict(fecha=r.Date,liga=r.liga,local=r.HomeTeam,visita=r.AwayTeam,
                    real_HDA="H" if r.FTHG>r.FTAG else "A" if r.FTHG<r.FTAG else "D",
                    **{f"real_{e}":getattr(r,p[0])+getattr(r,p[1]) for e,p in EVENTOS.items()}))
        if version in ('v2','v3'):
            for r,(h,a) in zip(dia.itertuples(index=False),fs):
                muestras_cls.append((fecha,h[0],clase(r.FTHG,r.FTAG),r.liga))
        anexar_entrenamiento(muestras,dia,fs)
        estado.revelar(dia)
        hist.append(dia)
        if progreso and fecha.year == prueba:
            progreso("prediciendo", len(pred), total, str(fecha.date()))
    return pd.DataFrame(pred),pd.DataFrame(real)


def evaluar(pred, real):
    keys=["fecha","liga","local","visita"]
    d=pred.merge(real,on=keys,validate="one_to_one")
    if len(d)!=len(pred) or len(d)!=len(real):
        raise ValueError("Predicciones y resultados no coinciden")
    metrics,cal=[],[]
    def fila(v,e,ln,liga,p,y,mae=np.nan):
        ok=np.isfinite(p)&np.isfinite(y)
        p,y=p[ok],y[ok]
        if not len(y): return
        pp=p.clip(1e-12,1-1e-12)
        metrics.append(dict(liga=liga,modelo=v,evento=e,linea=ln,n=len(y),
            accuracy=float(((p>=.5)==y).mean()),log_loss=float(-np.mean(y*np.log(pp)+(1-y)*np.log(1-pp))),
            brier=float(np.mean((p-y)**2)),mae=mae))
        for i in range(10):
            m=(p>=i/10)&((p<(i+1)/10) if i<9 else (p<=1))
            if m.any(): cal.append(dict(liga=liga,modelo=v,evento=e,linea=ln,bin=i,n=int(m.sum()),
                 prob_media=float(p[m].mean()),frecuencia=float(y[m].mean())))
    for liga,g in [("Todas",d)]+list(d.groupby("liga")):
        for e,lineas in LINEAS.items():
            yy=g["real_"+e].to_numpy(dtype=float)
            for v in (*VARIANTES,'mercados_v3'):
                if f'{v}_{e}_media' not in g: continue
                mae=float(np.nanmean(abs(g[f"{v}_{e}_media"].to_numpy()-yy)))
                for ln in lineas:
                    y=np.where(np.isfinite(yy),(yy>ln).astype(float),np.nan)
                    fila(v,e,ln,liga,g[f"{v}_{e}_{ln}"].to_numpy(),y,mae)
        for v in ("simple","xgb","dc","mezcla",*NOMBRES,"ensemble_v2"):
            if f"{v}_H" not in g: continue
            P=g[[f"{v}_{k}" for k in "HDA"]].to_numpy()
            Y=np.column_stack([(g.real_HDA==k).to_numpy() for k in "HDA"]).astype(float)
            metrics.append(dict(liga=liga,modelo=v,evento="1X2",linea="",n=len(g),
                accuracy=float((P.argmax(1)==Y.argmax(1)).mean()),
                log_loss=float(-np.log((P*Y).sum(1).clip(1e-12)).mean()),
                brier=float(((P-Y)**2).sum(1).mean()),mae=np.nan,
                recall_empate=float((P.argmax(1)[Y[:,1]==1]==1).mean()) if Y[:,1].sum() else np.nan,
                n_empates=int(Y[:,1].sum()),pred_empates=int((P.argmax(1)==1).sum())))
    return pd.DataFrame(metrics),pd.DataFrame(cal)


def hash_file(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos",default="datos/partidos_cuotas.csv")
    p.add_argument("--inicio",type=int,default=2016)
    p.add_argument("--prueba",type=int,default=2019)
    p.add_argument("--salida",default="laboratorio_resultados/2019_walk")
    p.add_argument("--solo-auditar",action="store_true")
    p.add_argument("--dispositivo",choices=["auto","cpu","cuda"],default="auto")
    p.add_argument("--hilos",type=int,default=2)
    p.add_argument("--diagnostico-hardware",action="store_true")
    p.add_argument("--version",choices=["v1","v2","v3"],default="v1")
    a=p.parse_args()
    bloquear_red()
    def emitir(tipo, **kw):
        print(json.dumps(dict(tipo=tipo, **kw), ensure_ascii=False), flush=True)
    if a.hilos < 1 or a.hilos > max(1, os.cpu_count() or 1):
        raise ValueError("Cantidad de hilos fuera del rango permitido")
    if a.diagnostico_hardware:
        device, detalle = seleccionar_dispositivo(a.dispositivo)
        emitir("hardware", solicitado=a.dispositivo, dispositivo=device, detalle=detalle,hilos=a.hilos)
        return
    try:
        d,cob=leer_datos(a.datos,a.inicio,a.prueba)
    except CoberturaInsuficiente as exc:
        emitir("auditoria", valido=False, cobertura=exc.cobertura, errores=exc.errores)
        raise
    emitir("auditoria", valido=True, cobertura=cob, errores=[])
    if a.solo_auditar: return
    device, detalle = seleccionar_dispositivo(a.dispositivo)
    emitir("hardware", solicitado=a.dispositivo, dispositivo=device, detalle=detalle,hilos=a.hilos)
    out=Path(a.salida)
    out.mkdir(parents=True,exist_ok=False)
    pred,real=walk(d,a.inicio,a.prueba,
        progreso=lambda etapa,n,total,fecha: emitir("progreso", etapa=etapa,n=n,total=total,fecha=fecha),
        device=device,hilos=a.hilos,version=a.version)
    emitir("progreso", etapa="evaluando", n=len(pred), total=len(pred), fecha="")
    pred.to_csv(out/"predicciones_congeladas.csv",index=False)
    ph=hash_file(out/"predicciones_congeladas.csv")
    # El evaluador lee de nuevo el artefacto congelado, sin modificarlo.
    real.to_csv(out/"resultados_reales.csv",index=False)
    metrics,cal=evaluar(pd.read_csv(out/"predicciones_congeladas.csv"),pd.read_csv(out/"resultados_reales.csv"))
    metrics.to_csv(out/"metricas.csv",index=False)
    cal.to_csv(out/"calibracion.csv",index=False)
    import scipy,xgboost
    manifest=dict(metodo="walk",version_motor=a.version,inicio=a.inicio,fin_entrenamiento=a.prueba-1,prueba=a.prueba,
        alcance="benchmark V3: clasificación 1X2 V2 y calibración de conteos; no replica 144 variables" if a.version=="v3" else "benchmark causal ampliado V2; no replica 144 variables" if a.version=="v2" else "baseline causal reducido; no equivale a las 144 variables",ligas=list(LIGAS),
        cobertura=cob,sha256_datos=hash_file(a.datos),sha256_predicciones=ph,
        n_predicciones=len(pred),bloqueo_red="auditoria Python, no aislamiento SO",
        hardware=dict(solicitado=a.dispositivo, dispositivo=device, detalle=detalle, hilos=a.hilos, inferencia="cpu"),
        versiones=dict(python=sys.version,pandas=pd.__version__,numpy=np.__version__,
                       scipy=scipy.__version__,xgboost=xgboost.__version__))
    (out/"manifiesto.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Evaluacion completada: {len(pred)} partidos; archivos en {out}")


if __name__=="__main__":
    try:
        main()
    except (ValueError,RuntimeError,PermissionError,FileExistsError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(2)
