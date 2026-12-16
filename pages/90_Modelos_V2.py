from pathlib import Path
from datetime import date, timedelta
import os
import joblib
import pandas as pd
import numpy as np
import streamlit as st
from sklearn import __version__ as sklearn_version

ROOT = Path(os.environ.get('MODELO_PROY', Path(__file__).resolve().parents[1]))
DATA = Path(os.environ.get('FOOTBALL_V4_DIR', ROOT/'research_local'/'FOOTBALL_V4'))
MODELS = Path(os.environ.get('FOOTBALL_MODELS_DIR', ROOT/'research_local'/'FOOTBALL_MODELS_V2'))

# Same causal feature definitions as V4; model columns selected by its manifest.
def features(matches, league, home, away, day):
    day = pd.Timestamp(day).normalize()
    d = matches[(matches.league == league) & (pd.to_datetime(matches.date) < day)].sort_values('date')
    elo = {}; hist = {}; h2h = []
    for r in d.to_dict('records'):
        h,a = r['home'],r['away']; hg,ag=r['h_goals'],r['a_goals']
        if pd.isna(hg) or pd.isna(ag): continue
        e,f=elo.get(h,1500.),elo.get(a,1500.)
        score=1 if hg>ag else 0 if hg<ag else .5
        delta=20*(score-1/(1+10**((f-e-60)/400)))
        elo[h]=e+delta;elo[a]=f-delta
        for side,opp,team,points in [('h','a',h,3 if score==1 else 1 if score==.5 else 0),('a','h',a,3 if score==0 else 1 if score==.5 else 0)]:
            x={n:r.get(side+'_'+n,np.nan) for n in ['goals','corners','fouls','yellow','red','shots','target']}
            x.update(date=r['date'],points=points,goals_against=r[opp+'_goals'],corners_against=r.get(opp+'_corners',np.nan))
            hist.setdefault(team,[]).append(x)
        if {h,a}=={home,away}: h2h.append((h if score==1 else a if score==0 else None,hg+ag))
    result={'league':league,'elo_home':elo.get(home,1500.),'elo_away':elo.get(away,1500.)}
    result['elo_diff']=result['elo_home']-result['elo_away']
    for side,team in [('h',home),('a',away)]:
        h=hist.get(team,[]);result[side+'_history_n']=len(h);result[side+'_rest_days']=(day-pd.Timestamp(h[-1]['date'])).days if h else np.nan
        for n in [5,20]:
            for field in ['goals','corners','fouls','yellow','red','shots','target','goals_against','corners_against','points']:
                vals=[x[field] for x in h[-n:] if pd.notna(x[field])];result[f'{side}_{field}_last{n}']=sum(vals)/len(vals) if vals else np.nan
    hh=h2h[-5:];result.update(h2h_n=len(hh),h2h_home_win_rate=sum(w==home for w,g in hh)/len(hh) if hh else np.nan,h2h_goals_mean=sum(g for w,g in hh)/len(hh) if hh else np.nan)
    return result

@st.cache_data
def load_data(path): return pd.read_csv(path)
@st.cache_resource
def load_model(path): return joblib.load(path)


def automatic_panel(m):
    import requests, unicodedata
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    tz = ZoneInfo('America/Bogota')
    now = datetime.now(timezone.utc)
    today = now.astimezone(tz).date()
    leagues = {'Premier League':'eng.1','LaLiga':'esp.1','Ligue 1':'fra.1'}
    def norm(s):
        return ''.join(c for c in unicodedata.normalize('NFKD',str(s)).lower() if c.isascii() and c.isalnum())
    aliases = {'manchesterunited':'manutd','manchestercity':'mancity','tottenhamhotspur':'tottenham','newcastleunited':'newcastle','westhamunited':'westham','wolverhamptonwanderers':'wolves','brightonandhovealbion':'brighton','nottinghamforest':'nottmforest','parissaintgermain':'psg','atleticomadrid':'atletico','athleticclub':'athbilbao','deportivolacoruna':'lacoruna','realbetis':'betis','celta vigo':'celta','olympiquemarseille':'marseille','olympiquelyonnais':'lyon'}
    @st.cache_data(ttl=300, show_spinner=False)
    def calendar(start,end):
        from concurrent.futures import ThreadPoolExecutor
        # Include one extra UTC date because the interface uses Colombia time.
        dates=[start+timedelta(days=i) for i in range((end-start).days+2)]
        def fetch(task):
            league,code,day=task
            url='https://site.api.espn.com/apis/site/v2/sports/soccer/'+code+'/scoreboard'
            try:
                response=requests.get(url,params={'dates':day.strftime('%Y%m%d')},headers={'User-Agent':'Mozilla/5.0','Accept':'application/json'},timeout=15)
                response.raise_for_status()
                payload=response.json()
                if not isinstance(payload.get('events'),list):
                    raise ValueError('Respuesta sin calendario verificable')
                result=[]
                for e in payload['events']:
                    comps=e.get('competitions',[])
                    if not comps: continue
                    comp=comps[0]
                    status=comp.get('status',e.get('status',{})).get('type',{})
                    if status.get('state')!='pre' or status.get('name') in ('STATUS_POSTPONED','STATUS_CANCELED','STATUS_CANCELLED'): continue
                    teams={x['homeAway']:x['team'] for x in comp.get('competitors',[])}
                    if 'home' in teams and 'away' in teams:
                        result.append((league,str(e['id']),e['date'],teams['home'],teams['away']))
                return result,None
            except Exception as exc:
                return [],f'{league} / {day}: {exc}'
        tasks=[(league,code,day) for league,code in leagues.items() for day in dates]
        rows={}; errors=[]
        with ThreadPoolExecutor(max_workers=4) as pool:
            for result,error in pool.map(fetch,tasks):
                if error: errors.append(error)
                for row in result: rows[(row[0],row[1])]=row
        return list(rows.values()),errors
    st.subheader('Jornada automática')
    period=st.radio('Periodo',['Hoy','Mañana','Próximos 7 días'],horizontal=True,index=2)
    start=today+timedelta(days=1) if period=='Mañana' else today
    end=start+timedelta(days=6 if period=='Próximos 7 días' else 0)
    selected=st.multiselect('Ligas',list(leagues),default=list(leagues))
    if st.button('Actualizar calendario'): calendar.clear()
    with st.spinner('Consultando calendario y calculando modelos...'):
        fixtures,errors=calendar(start,end)
        if errors:
            st.warning(f'Calendario incompleto: {len(errors)} consultas fallidas. No se puede confirmar ausencia de partidos en esas fechas.')
            with st.expander('Detalles de conexión'):
                for err in errors: st.write(err)
        rows=[]; skipped=[]
        for league,eid,kickoff,ht,at in fixtures:
            dt=pd.Timestamp(kickoff)
            if dt<=pd.Timestamp(now) or league not in selected or not start<=dt.tz_convert(tz).date()<=end: continue
            sub=m[m.league==league]
            lookup={norm(t):t for t in set(sub.home)|set(sub.away)}
            def resolve(t):
                candidates=set()
                for key in ['displayName','shortDisplayName','name','abbreviation','location']:
                    n=norm(t.get(key,''))
                    if n in lookup: candidates.add(lookup[n])
                    if aliases.get(n) in lookup: candidates.add(lookup[aliases[n]])
                return next(iter(candidates)) if len(candidates)==1 else None
            home,away=resolve(ht),resolve(at)
            title=ht.get('displayName','?')+' vs '+at.get('displayName','?')
            if not home or not away or home==away:
                skipped.append(title+' (equivalencia no verificada)'); continue
            day=dt.tz_convert('Europe/Paris' if league=='Ligue 1' else 'Europe/Madrid' if league=='LaLiga' else 'Europe/London').date()
            f=features(m,league,home,away,day)
            if min(f['h_history_n'],f['a_history_n'])<5:
                skipped.append(title+' (historial insuficiente)');continue
            row={'Liga':league,'Partido':title,'Fecha Colombia':dt.tz_convert(tz).strftime('%Y-%m-%d %H:%M'),'event_id':eid}
            for path in sorted(MODELS.glob('*.joblib')):
                try:
                    pack=load_model(str(path)); model=pack['model']; cols=pack['columns']
                    X=pd.DataFrame([f])[cols]
                    if hasattr(model,'predict_proba'):
                        for label,p in zip(model.classes_,model.predict_proba(X)[0]):
                            row[path.stem+' '+str(label)]=float(p)
                    else: row[path.stem]=max(0,float(model.predict(X)[0]))
                except Exception as exc: skipped.append(title+' / '+path.stem+': '+str(exc))
            rows.append(row)
        if skipped:
            with st.expander('Encuentros o modelos no resueltos'):
                for msg in skipped: st.write(msg)
        if rows:
            table=pd.DataFrame(rows).sort_values('Fecha Colombia')
            st.dataframe(table,hide_index=True,use_container_width=True)
            st.download_button('Descargar jornada CSV',table.to_csv(index=False).encode('utf-8-sig'),'jornada_v2.csv','text/csv')
        elif errors: st.error('No se pudo verificar el calendario completo. Intenta actualizar nuevamente.')
        elif skipped: st.info('Hay encuentros, pero no se pudieron relacionar con el histórico.')
        else: st.info('El calendario consultado no contiene encuentros futuros en el periodo.')
    st.caption('Calendario ESPN sujeto a disponibilidad. Probabilidades de clasificación en escala 0–1; los demás valores son cantidades estimadas. El histórico local no se actualiza con esta consulta.')

def run():
    st.set_page_config(page_title='Laboratorio predictivo V2',layout='wide')
    st.title('Football AI | Laboratorio V2')
    st.warning('Investigación no comercial. Datos históricos estáticos; no es un servicio en vivo ni garantiza resultados.')
    if sklearn_version!='1.8.0': st.error('Se requiere scikit-learn 1.8.0 para estos modelos.');st.stop()
    if not (DATA/'matches.csv').is_file() or not (MODELS/'result.joblib').is_file():
        st.error('Faltan datos o modelos en research_local. Ejecuta instalar_v2.ps1.');st.stop()
    m=load_data(str(DATA/'matches.csv')); end=pd.to_datetime(m.date).max().date()
    st.caption(f'Histórico: {len(m):,} partidos | Última fecha: {end} | Modelos entrenados hasta 2025-12-31')
    mode=st.radio('Modo',['Jornada automática','Laboratorio manual'],horizontal=True)
    if mode=='Jornada automática':
        if end<date.today(): st.warning(f'Histórico local hasta {end}; los resultados posteriores no se incorporan automáticamente.')
        automatic_panel(m)
        return
    league=st.selectbox('Liga',sorted(m.league.unique())); sub=m[m.league==league]; teams=sorted(set(sub.home)|set(sub.away))
    c1,c2,c3=st.columns(3);home=c1.selectbox('Local',teams);away=c2.selectbox('Visitante',[t for t in teams if t!=home]); day=c3.date_input('Fecha del encuentro',value=max(date.today(),end+timedelta(days=1)),min_value=date(2026,1,1))
    if day>end+timedelta(days=1):st.warning(f'Histórico desactualizado para esta fecha: último dato {end}. No se incorporan partidos posteriores.')
    if st.button('Calcular pronóstico'):
        f=features(m,league,home,away,day)
        if min(f['h_history_n'],f['a_history_n'])<5:st.warning('Historial insuficiente: menos de cinco partidos para algún equipo.')
        rows=[]
        for path in sorted(MODELS.glob('*.joblib')):
            pack=load_model(str(path)); model=pack['model']; cols=pack['columns']; missing=set(cols)-set(f)
            if missing:st.error(f'{path.stem}: variables no disponibles {missing}');continue
            X=pd.DataFrame([f])[cols]
            if hasattr(model,'predict_proba'):
                for label,p in zip(model.classes_,model.predict_proba(X)[0]):rows.append({'Modelo':path.stem,'Salida':str(label),'Valor':f'{p:.1%}'})
            else:rows.append({'Modelo':path.stem,'Salida':'Cantidad estimada','Valor':f'{max(0,float(model.predict(X)[0])):.2f}'})
        st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
        st.caption('1X2: H=local, D=empate, A=visitante. En over25 y btts, 1=sí, 0=no. Las cantidades no son probabilidades.')
    with st.expander('Métricas históricas V2'):
        st.dataframe(load_data(str(MODELS/'metrics.csv')),hide_index=True)

if __name__=='__main__': run()
