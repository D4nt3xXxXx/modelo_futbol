"""Clasificación 1X2 causal, calibración y mezcla de clasificadores."""
import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.special import softmax

EXTRAS={"xg":("HxG","AxG"),"posesion":("HPoss","APoss"),
        "paradas":("HSaves","ASaves"),"pases":("HPasses","APasses"),
        "tiros_area":("HBox","ABox")}
NOMBRES=("logistica","directo","catboost","lightgbm")
CLASES="HDA"


def clase(a,b):
    return 0 if a>b else 1 if a==b else 2


def clase_features(f):
    # Identidad de local ya implícita; solo valores calculados antes del partido.
    return f


def estado_mejorado(base):
    class EstadoV2(base):
        def features(self,liga,local,visita,fecha):
            pares=super().features(liga,local,visita,fecha)
            for (f,_),eq,rv,casa in zip(pares,(local,visita),(visita,local),(True,False)):
                for equipo,lado,suf in ((eq,casa,""),(rv,not casa,"_rv")):
                    hist=self.hist[(liga,equipo)]
                    for n in (5,20):
                        prev=hist[-n:]
                        localia=[v for v in hist if v.get("_casa")==lado][-n:]
                        for stat in EXTRAS:
                            for j,lab in ((0,""),(1,"_c")):
                                vs=np.array([v.get(stat,(np.nan,np.nan))[j] for v in prev],float)
                                f[f"{stat}{lab}_{n}{suf}"]=float(np.nanmean(vs)) if np.isfinite(vs).any() else np.nan
                        for tag,hh in (("general",prev),("localia",localia)):
                            arr=np.array([v["goles"] for v in hh],float).reshape(-1,2)
                            ok=np.isfinite(arr).all(1)
                            arr=arr[ok]
                            f[f"n_{tag}_{n}{suf}"]=len(arr)
                            for j,lab in ((0,"gf"),(1,"gc")):
                                f[f"{lab}_{tag}_{n}{suf}"]=float(arr[:,j].mean()) if len(arr) else np.nan
                            f[f"empates_{tag}_{n}{suf}"]=float((arr[:,0]==arr[:,1]).mean()) if len(arr) else np.nan
                            f[f"victorias_{tag}_{n}{suf}"]=float((arr[:,0]>arr[:,1]).mean()) if len(arr) else np.nan
                h2h=[v["goles"] for v in self.hist[(liga,eq)] if v.get("_rival")==rv][-5:]
                a=np.array(h2h,float).reshape(-1,2)
                f["h2h_n"]=len(a)
                f["h2h_empates"]=float((a[:,0]==a[:,1]).mean()) if len(a) else np.nan
                f["h2h_dif"]=float((a[:,0]-a[:,1]).mean()) if len(a) else np.nan
                f["descanso_dif"]=f["descanso"]-f["descanso_rv"]
            return pares

        def revelar(self,dia):
            super().revelar(dia)
            # Si un equipo aparece dos veces el mismo día, preservar orden de sus filas.
            offsets={}
            for r in reversed(list(dia.itertuples(index=False))):
                for ix,eq,rv in ((0,r.HomeTeam,r.AwayTeam),(1,r.AwayTeam,r.HomeTeam)):
                    k=(r.liga,eq);offsets[k]=offsets.get(k,0)+1
                    item=self.hist[k][-offsets[k]]
                    item["_casa"]=ix==0;item["_rival"]=rv
                    for stat,p in EXTRAS.items():
                        item[stat]=(getattr(r,p[ix],np.nan),getattr(r,p[1-ix],np.nan))
    return EstadoV2()


def normalizar(P):
    P=np.asarray(P,dtype=float)
    if P.ndim!=2 or P.shape[1]!=3 or not np.isfinite(P).all(): raise ValueError("Probabilidades 1X2 inválidas")
    P=P.clip(1e-10,1)
    return P/P.sum(axis=1,keepdims=True)


def temperatura(P,t):
    return softmax(np.log(normalizar(P))/t,axis=1)


def perdida(P,y):
    return float(-np.log(normalizar(P)[np.arange(len(y)),y]).mean())


def pesos(P,y):
    # P: modelos x partidos x clases. Minimización convexa de log loss + regularización.
    n=len(P);uniform=np.ones(n)/n
    def obj(w):
        return perdida(np.einsum("i,ijk->jk",w,P),y)+.015*np.sum((w-uniform)**2)
    opt=minimize(obj,uniform,method="SLSQP",bounds=[(0,1)]*n,
                 constraints=[{"type":"eq","fun":lambda w:w.sum()-1}],options={"maxiter":100})
    if not opt.success: return uniform
    w=np.clip(opt.x,0,1)
    return w/w.sum()


def ventanas_cronologicas(fechas,corte,validos=None,minimo=60):
    """Entrenamiento, calibracion y validacion en orden temporal, todo antes del corte.

    Por defecto: calibracion = 180 a 90 dias antes del corte, validacion = ultimos 90 dias.
    Tras una pausa larga (verano, parones) esas ventanas quedan casi vacias y las corridas V2/V3
    se caian en agosto. Si tienen menos de ``minimo`` partidos, se usan los ultimos partidos por
    cantidad: validacion = el 10% mas reciente (min. ``minimo``), calibracion = el 10% anterior."""
    fechas=pd.DatetimeIndex(fechas)
    ok=np.ones(len(fechas),bool) if validos is None else np.asarray(validos,bool)
    a,b=corte-pd.Timedelta(days=180),corte-pd.Timedelta(days=90)
    train=(fechas<a)&ok;cal=(fechas>=a)&(fechas<b)&ok;val=(fechas>=b)&ok
    if min(cal.sum(),val.sum())>=minimo:
        return train,cal,val
    idx=np.flatnonzero(ok);orden=idx[np.argsort(fechas.values[idx],kind="stable")]
    k=max(minimo,int(len(orden)*.1))
    train=np.zeros(len(fechas),bool);cal=train.copy();val=train.copy()
    val[orden[len(orden)-k:]]=True;cal[orden[max(0,len(orden)-2*k):len(orden)-k]]=True;train[orden[:max(0,len(orden)-2*k)]]=True
    return train,cal,val


def ajustar_clasificadores(muestras,corte,device,hilos,verificar):
    """Entrenar únicamente antes de corte; último semestre previo se usa para calibrar."""
    from sklearn.pipeline import make_pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from xgboost import XGBClassifier
    try:
        from catboost import CatBoostClassifier
        from lightgbm import LGBMClassifier
    except ImportError as exc:
        raise RuntimeError("Instale requirements-v2.txt para activar el motor V2") from exc
    if not muestras or max(m[0] for m in muestras)>=corte:
        raise AssertionError("Fuga temporal en clasificación")
    fechas=pd.DatetimeIndex([m[0] for m in muestras])
    X=pd.DataFrame([m[1] for m in muestras]).replace([np.inf,-np.inf],np.nan)
    y=np.array([m[2] for m in muestras],int)
    ligas=np.array([m[3] for m in muestras])
    train,cal,val=ventanas_cronologicas(fechas,corte)
    if min(train.sum(),cal.sum(),val.sum())<60 or len(np.unique(y[train]))!=3:
        raise ValueError("Histórico insuficiente para calibración cronológica V2")
    modelos={
      "logistica":make_pipeline(SimpleImputer(strategy="constant",fill_value=0),StandardScaler(),LogisticRegression(C=.03,max_iter=1000)),
      "directo":XGBClassifier(objective="multi:softprob",num_class=3,n_estimators=300,max_depth=3,
              learning_rate=.035,min_child_weight=15,subsample=.8,colsample_bytree=.7,reg_lambda=5,
              tree_method="hist",device=device,n_jobs=hilos,random_state=2019),
      "catboost":CatBoostClassifier(loss_function="MultiClass",iterations=300,depth=4,learning_rate=.035,
              l2_leaf_reg=6,verbose=False,allow_writing_files=False,thread_count=hilos,random_seed=2019),
      "lightgbm":LGBMClassifier(objective="multiclass",n_estimators=300,max_depth=4,num_leaves=15,
              learning_rate=.035,min_child_samples=30,reg_lambda=5,verbosity=-1,n_jobs=hilos,random_state=2019)}
    ts={};ps=[]
    for name,m in modelos.items():
        m.fit(X.loc[train],y[train])
        if name=="directo":
            if device.startswith("cuda") and not verificar(m).startswith("cuda"):
                raise RuntimeError("CUDA no se mantuvo activa en clasificador")
            m.set_params(device="cpu")
        pc=normalizar(m.predict_proba(X.loc[cal]))
        opt=minimize_scalar(lambda t:perdida(temperatura(pc,t),y[cal]),bounds=(.5,3),method="bounded")
        ts[name]=float(opt.x) if opt.success else 1.
        ps.append(temperatura(m.predict_proba(X.loc[val]),ts[name]))
    ps=np.stack(ps)
    ws={"Todas":pesos(ps,y[val])}
    for liga in np.unique(ligas[val]):
        mask=ligas[val]==liga
        # Solo usar ponderación por liga con muestra razonable; si no, global.
        if mask.sum()>=80:
            ws[liga]=pesos(ps[:,mask],y[val][mask])
    # fechas de corte reales (inicio de calibracion y de validacion), que pueden no ser 180/90 dias tras una pausa
    return modelos,ts,ws,list(X.columns),str(fechas[cal].min().date()),str(fechas[val].min().date())


def predecir_clasificadores(modelo,fs,fixtures):
    ms,ts,ws,cols,fit_hasta,cal_hasta=modelo
    X=pd.DataFrame([clase_features(h[0]) for h,a in fs],columns=cols).replace([np.inf,-np.inf],np.nan)
    ps=np.stack([temperatura(ms[n].predict_proba(X),ts[n]) for n in NOMBRES])
    sal=[]
    for i,r in enumerate(fixtures.itertuples(index=False)):
        w=ws.get(r.liga,ws["Todas"])
        probs={n:ps[j,i] for j,n in enumerate(NOMBRES)}
        probs["ensemble_v2"]=np.einsum("i,ij->j",w,ps[:,i])
        row={f"{n}_{k}":float(p[j]) for n,p in probs.items() for j,k in enumerate(CLASES)}
        row.update({f"peso_{n}":float(w[j]) for j,n in enumerate(NOMBRES)})
        row.update({f"temperatura_{n}":float(ts[n]) for n in NOMBRES})
        row["v2_fit_antes"]=fit_hasta;row["v2_cal_antes"]=cal_hasta
        sal.append(row)
    return sal
