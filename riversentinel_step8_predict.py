from pathlib import Path
import argparse
import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest

ROOT = Path(__file__).resolve().parent
KEYS = ['River_Segment', 'Season']
METRICS = ['Water_Coverage_Pct', 'Exposed_Bed_Coverage_Pct', 'Water_Change_Pct']
FEATURES = [c + '_Deviation_pp' for c in METRICS]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scan', type=Path, default=ROOT / 'Scan_Output' / 'riversentinel_scan_2026_Jan-Apr.csv')
    parser.add_argument('--history', type=Path, default=ROOT.parent / 'Step-3_Feature_Engineering' / 'Feature_Output' / 'riversentinel_features_all.csv')
    parser.add_argument('--output', type=Path, default=ROOT / 'Prediction_Output')
    args = parser.parse_args()
    history = pd.read_csv(args.history)
    scan = pd.read_csv(args.scan)
    for frame in (history, scan):
        if frame.duplicated(KEYS + ['Year']).any():
            raise ValueError('Duplicate observation keys')
        for c in METRICS + ['Year', 'Valid_Coverage_Pct', 'Common_Coverage_Pct', 'Threshold_Sensitivity']:
            frame[c] = pd.to_numeric(frame[c], errors='raise')
    if scan.empty or not scan.Year.gt(2025).all() or scan.Year.nunique()!=1 or scan.Season.nunique()!=1:
        raise ValueError('Expected one completed post-2025 season')
    if not scan.Season.isin(['Jan-Apr','Oct-Dec']).all():
        raise ValueError('Unknown season')
    from datetime import date
    year = int(scan.Year.iloc[0]); season = scan.Season.iloc[0]
    end = date(year,5,1) if season=='Jan-Apr' else date(year+1,1,1)
    if date.today()<end: raise ValueError('Season is incomplete')
    if set(scan.River_Segment)!=set(history.River_Segment):
        raise ValueError('Monitoring segment mismatch')
    if not history.Year.le(2025).all(): raise ValueError('Expected historical data through 2025 only')
    eligible = history.Eligible.astype(str).str.lower().eq('true')
    ready = history.Baseline_Ready.astype(str).str.lower().eq('true')
    train = history.loc[eligible & ready & history.Year.between(2021,2024)].sort_values(['Year']+KEYS)
    if len(train)<20 or not np.isfinite(train[FEATURES].to_numpy(dtype=float)).all():
        raise ValueError('Insufficient or invalid training data')
    model = IsolationForest(n_estimators=300, contamination=0.10, random_state=42)
    model.fit(train[FEATURES])
    rows=[]
    for _, row in scan.iterrows():
        r=row.to_dict()
        prior=history.loc[eligible & history.Year.lt(row.Year) & history.River_Segment.eq(row.River_Segment) & history.Season.eq(row.Season)]
        r['Baseline_Count']=len(prior)
        for c in METRICS:
            r[c+'_Baseline']=prior[c].median()
            r[c+'_Deviation_pp']=row[c]-r[c+'_Baseline']
        cols=METRICS+['Valid_Coverage_Pct','Common_Coverage_Pct','Threshold_Sensitivity']
        good=all(pd.notna(row[c]) and 0<=row[c]<=100.000001 for c in cols) and row.Valid_Coverage_Pct>=90 and row.Common_Coverage_Pct>=90
        r['AI_Flag']='DATA_REVIEW'; r['Anomaly_Score']=np.nan
        if good and len(prior)>=3 and all(np.isfinite(r[c]) for c in FEATURES):
            x=pd.DataFrame([{c:r[c] for c in FEATURES}])
            r['Anomaly_Score']=float(-model.decision_function(x)[0])
            r['AI_Flag']='REVIEW' if model.predict(x)[0]==-1 else 'NOT_FLAGGED'
        r['Model_Split']='NEW_OBSERVATION_FIXED_2021_2024_MODEL'
        rows.append(r)
    result=pd.DataFrame(rows).sort_values('Anomaly_Score',ascending=False)
    args.output.mkdir(parents=True,exist_ok=True)
    result.to_csv(args.output/f'riversentinel_predictions_{year}_{season}.csv',index=False)
    result[result.AI_Flag.ne('NOT_FLAGGED')].to_csv(args.output/f'riversentinel_review_{year}_{season}.csv',index=False)
    print('Training records:',len(train))
    print(result[['River_Segment']+FEATURES+['Anomaly_Score','AI_Flag']].to_string(index=False))
    print('Output:',args.output)

if __name__=='__main__':
    main()
