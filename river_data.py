from pathlib import Path
import pandas as pd
import numpy as np
KEY=['Year','Season','River_Segment']
LABEL={'REVIEW':'Needs a closer look','NOT_FLAGGED':'No unusual change flagged','DATA_REVIEW':'Check data first','NOT_SCORED':'AI not yet evaluated'}
METRICS={'Water_Coverage_Pct':'Water-covered area','Exposed_Bed_Coverage_Pct':'Potential exposed riverbed','Water_Change_Pct':'Area where water changed'}
NAMES=['S1_Indira_Bridge','S2_Hansol','S3_Subhash_Bridge','S4_Gyaspur','S5_Sardar_Bridge','S6_Vasna_Barrage']

def validate(frame):
    required=KEY+list(METRICS)+['Latitude','Longitude','AI_Flag','Anomaly_Score','Valid_Coverage_Pct','Common_Coverage_Pct','Threshold_Sensitivity','Model_Split']
    if missing:=set(required)-set(frame.columns): raise ValueError('Missing columns: '+', '.join(sorted(missing)))
    if frame.empty or frame[KEY].isna().any().any() or frame.duplicated(KEY).any(): raise ValueError('Empty data, missing identifiers or duplicate records')
    frame=frame.copy()
    for c in ['Year','Latitude','Longitude','Anomaly_Score',*METRICS,'Valid_Coverage_Pct','Common_Coverage_Pct','Threshold_Sensitivity']:
        frame[c]=pd.to_numeric(frame[c],errors='raise')
        if np.isinf(frame[c]).any(): raise ValueError('Infinite value in '+c)
    if not frame.Year.mod(1).eq(0).all() or not frame.Season.isin(['Jan-Apr','Oct-Dec']).all(): raise ValueError('Invalid monitoring period')
    frame.Year=frame.Year.astype(int)
    if not frame.Latitude.between(-90,90).all() or not frame.Longitude.between(-180,180).all(): raise ValueError('Invalid coordinates')
    for c in [*METRICS,'Valid_Coverage_Pct','Common_Coverage_Pct','Threshold_Sensitivity']:
        if not frame[c].dropna().between(-1e-6,100.000001).all(): raise ValueError('Invalid percentage in '+c)
    if not frame.AI_Flag.isin(LABEL).all(): raise ValueError('Unknown review status')
    for _,group in frame.groupby(['Year','Season']):
        if set(group.River_Segment)!=set(NAMES): raise ValueError('A monitoring period does not contain all six places')
    scored=frame.AI_Flag.isin(['REVIEW','NOT_FLAGGED'])
    if frame.loc[scored,'Anomaly_Score'].isna().any(): raise ValueError('Missing AI score')
    return frame

def load_data(root):
    root=Path(root); history=pd.read_csv(root/'data/riversentinel_features_all.csv'); scores=pd.read_csv(root/'data/riversentinel_scored_all.csv')
    history=history.drop(columns=['AI_Flag','Anomaly_Score','Model_Split'],errors='ignore').merge(scores[KEY+['AI_Flag','Anomaly_Score','Model_Split']],on=KEY,how='left',validate='one_to_one')
    history.AI_Flag=history.AI_Flag.fillna('NOT_SCORED'); history=validate(history)
    frames=[history]; issues=[]; seen=set(zip(history.Year,history.Season))
    for f in sorted((root/'Prediction_Output').glob('riversentinel_predictions_*.csv')):
        try:
            d=validate(pd.read_csv(f)); periods=set(zip(d.Year,d.Season))
            if len(periods)!=1 or min(d.Year)<=2025 or periods&seen: raise ValueError('Duplicate or invalid published period')
            y,s=next(iter(periods))
            if f.name!=f'riversentinel_predictions_{y}_{s}.csv': raise ValueError('Filename does not match data period')
            frames.append(d); seen.update(periods)
        except (OSError,ValueError,KeyError) as e: issues.append(f'{f.name}: {e}')
    data=pd.concat(frames,ignore_index=True); data['Location']=data.River_Segment.str.split('_',n=1).str[1].str.replace('_',' ',regex=False)
    return data,issues

def period_name(p): return f'{p[0]} · '+('January–April' if p[1]=='Jan-Apr' else 'October–December')

def explain(r):
    items=[]
    for c,label in METRICS.items():
        v=r.get(c); b=r.get(c+'_Baseline'); d=r.get(c+'_Deviation_pp')
        if pd.notna(v) and pd.notna(b): items.append(f'{label}: {v:.1f}% now, compared with {b:.1f}% usually ({abs(v-b):.1f} percentage points {"higher" if v>b else "lower" if v<b else "difference"}).')
        elif pd.notna(v): items.append(f'{label}: {v:.1f}%; historical comparison unavailable.')
    return ' '.join(items) or 'Measurements unavailable.'

def brief(view):
    lines=['RiverSentinel AI | River review report',period_name((view.Year.iloc[0],view.Season.iloc[0])),'AI alerts are not proof of illegal mining. Human verification is required.','']
    for _,r in view.iterrows(): lines.extend([r.Location+': '+LABEL[r.AI_Flag],explain(r),''])
    return '\n'.join(lines)

def estimate(n,priority,cost,hours,km,rate):
    deferred=max(0,n-priority); return deferred,deferred*cost,deferred*hours,deferred*km*rate
