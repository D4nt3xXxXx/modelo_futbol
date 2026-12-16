"""Mercados de conteo V3: distribuciones y calibración estrictamente cronológicas."""
import numpy as np
import pandas as pd
from scipy.stats import poisson, nbinom
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression

def calibrar(p,y):
    p=np.asarray(p,float);y=np.asarray(y,int)
    if len(y)<60 or len(np.unique(y))<2:return None
    m=LogisticRegression(C=.5)
    m.fit(logit(p.clip(1e-5,1-1e-5)).reshape(-1,1),y)
    # No aceptar inversiones de monotonía.
    return m if m.coef_[0,0]>0 else None

def aplicar(m,p):
    p=np.asarray(p,float)
    return p if m is None else m.predict_proba(logit(p.clip(1e-5,1-1e-5)).reshape(-1,1))[:,1]

def dispersión(y,mu):
    return max(0.,float(np.sum((y-mu)**2-y)/max(1e-6,np.sum(mu**2))))

def distrib(mu,alpha,line):
    mu=np.maximum(.05,mu)
    if alpha>1e-4:return nbinom.sf(int(line),1/alpha,1/(1+alpha*mu))
    return poisson.sf(int(line),mu)

def ajustar(muestras,corte,device,hilos,verificar,lineas):
    from xgboost import XGBRegressor
    from lightgbm import LGBMRegressor
    if not muestras or max(m[0] for m in muestras)>=corte:raise AssertionError("Corte temporal inválido V3")
    ms=[m for m in muestras if m[1]["local"]==1]
    X=pd.DataFrame([m[1] for m in ms]).replace([np.inf,-np.inf],np.nan)
    fechas=pd.DatetimeIndex([m[0] for m in ms])
    a=corte-pd.Timedelta(days=180);b=corte-pd.Timedelta(days=90)
    out={}
    for e,lns in lineas.items():
        y=np.asarray([m[4][e] for m in ms],float)
        valid=np.isfinite(y);tr=(fechas<a)&valid;cal=(fechas>=a)&(fechas<b)&valid;val=(fechas>=b)&valid
        if min(tr.sum(),cal.sum(),val.sum())<60:raise ValueError("Histórico insuficiente V3: "+e)
        models=[XGBRegressor(objective="count:poisson",n_estimators=250,learning_rate=.04,max_depth=3,
                min_child_weight=20,tree_method="hist",device=device,n_jobs=hilos,random_state=19),
                LGBMRegressor(objective="poisson",n_estimators=250,learning_rate=.04,max_depth=4,
                num_leaves=15,min_child_samples=30,verbosity=-1,n_jobs=hilos,random_state=19)]
        parts=[]
        for j,m in enumerate(models):
            m.fit(X.loc[tr],y[tr])
            if j==0:
                if device.startswith("cuda") and not verificar(m).startswith("cuda"):raise RuntimeError("CUDA no activa V3")
                m.set_params(device="cpu")
            mc=np.maximum(.05,m.predict(X.loc[cal]));mv=np.maximum(.05,m.predict(X.loc[val]))
            alpha=dispersión(y[cal],mc)
            cs={};ps={}
            for ln in lns:
                cs[ln]=calibrar(distrib(mc,alpha,ln),(y[cal]>ln).astype(int))
                ps[ln]=aplicar(cs[ln],distrib(mv,alpha,ln))
            parts.append((m,alpha,cs,ps))
        # Elegir peso global del mercado con validación posterior a calibración, anterior al corte.
        def loss(w):
            err=[]
            for ln in lns:
                p=(w*parts[0][3][ln]+(1-w)*parts[1][3][ln]).clip(1e-8,1-1e-8)
                z=y[val]>ln
                err.append(-np.mean(z*np.log(p)+(~z)*np.log(1-p)))
            return np.mean(err)
        w=min(np.linspace(0,1,11),key=loss)
        out[e]=(parts,w)
    return out,list(X.columns)

def predecir(fit,fs,lineas):
    models,cols=fit
    X=pd.DataFrame([h[0] for h,a in fs],columns=cols).replace([np.inf,-np.inf],np.nan)
    rows=[{} for _ in range(len(X))]
    for e,lns in lineas.items():
        parts,w=models[e];mus=[];probs=[]
        for m,alpha,cs,_ in parts:
            mu=np.maximum(.05,m.predict(X));mus.append(mu)
            probs.append(np.stack([aplicar(cs[ln],distrib(mu,alpha,ln)) for ln in sorted(lns)],axis=1))
        p=np.minimum.accumulate(w*probs[0]+(1-w)*probs[1],axis=1).clip(0,1)
        for i,row in enumerate(rows):
            row[f"mercados_v3_{e}_media"]=float(w*mus[0][i]+(1-w)*mus[1][i])
            for j,ln in enumerate(sorted(lns)):row[f"mercados_v3_{e}_{ln}"]=float(p[i,j])
    return rows
