from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import folium
import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title='RiverSentinel AI', page_icon='🌊', layout='wide')
KEY = ['Year', 'River_Segment', 'Season']

@st.cache_data
def read_data(path):
    return pd.read_csv(path)

def locate(name, sibling):
    candidates = [ROOT / name, ROOT / 'data' / name, ROOT.parent / sibling / name]
    return next((p for p in candidates if p.is_file()), None)

st.title('RiverSentinel AI')
st.caption('Sabarmati River • Ahmedabad • Historical and published satellite screening')
st.info('Research prototype: anomalies indicate unusual measurements, not verified sand mining. Published completed-season scans; not a real-time monitoring service.')
features = locate('riversentinel_features_all.csv', 'Step-3_Feature_Engineering/Feature_Output')
scores = locate('riversentinel_scored_all.csv', 'Step-4_AI_Model/AI_Output')
polygons = locate('RiverSentinel_Segment_Verification.csv', 'Step-2')
if not features or not scores:
    st.error('Missing feature or AI results CSV. Copy both into the dashboard data folder, or complete Steps 3 and 4.')
    st.stop()
try:
    data = read_data(features).merge(read_data(scores)[KEY + ['Model_Split','Anomaly_Score','AI_Flag']], on=KEY, how='left', validate='one_to_one')
except (ValueError, KeyError) as exc:
    st.error(f'Cannot combine input files: {exc}')
    st.stop()
data['AI_Flag'] = data['AI_Flag'].fillna('NOT_SCORED')
data['Model_Split'] = data['Model_Split'].fillna('NO_MODEL_SCORE')
data['Location'] = data.River_Segment.str.replace('_',' ',regex=False)
metrics = {'Water coverage':'Water_Coverage_Pct','Exposed-bed proxy':'Exposed_Bed_Coverage_Pct','Water distribution change':'Water_Change_Pct','Threshold sensitivity':'Threshold_Sensitivity'}
mode = st.sidebar.radio('Dashboard view', ['Latest monitoring results', 'Public overview', 'Research analysis'])
if mode == 'Latest monitoring results':
    st.header('Published environmental monitoring results')
    st.write('Explore completed seasonal scans published by the project administrator. New satellite scans are run separately by authorized staff.')
    prediction_dir = ROOT / 'Prediction_Output'
    available = sorted(prediction_dir.glob('riversentinel_predictions_*.csv'), reverse=True)
    if not available:
        st.info('No published scans yet.')
        st.stop()
    result_path = st.selectbox('Monitoring period', available, format_func=lambda p: p.stem.removeprefix('riversentinel_predictions_').replace('_', ' | '))
    period = result_path.stem.removeprefix('riversentinel_predictions_').split('_')
    year, season = period
    result=pd.read_csv(result_path)
    st.caption(f'Saved results: {year} {season}. Not live conditions.')
    a,b,c=st.columns(3)
    a.metric('Locations screened',len(result)); b.metric('AI review alerts',int(result.AI_Flag.eq('REVIEW').sum())); c.metric('Data review required',int(result.AI_Flag.eq('DATA_REVIEW').sum()))
    m=folium.Map(location=[result.Latitude.mean(),result.Longitude.mean()],zoom_start=11)
    folium.GeoJson(json.loads((ROOT/'RiverSentinel_Boundaries.geojson').read_text()),name='Study polygons').add_to(m)
    labels={'REVIEW':'Environmental review recommended','NOT_FLAGGED':'No AI flag','DATA_REVIEW':'Insufficient data quality'}
    colors={'REVIEW':'red','NOT_FLAGGED':'blue','DATA_REVIEW':'gray'}
    for _,row in result.iterrows():
        folium.Marker([row.Latitude,row.Longitude],tooltip=f"{row.River_Segment}: {labels.get(row.AI_Flag,row.AI_Flag)}",icon=folium.Icon(color=colors.get(row.AI_Flag,'gray'))).add_to(m)
    components.html(m.get_root().render(),height=420)
    st.caption('Blue does not establish environmental safety. Red is an unusual observation, not a confirmed incident.')
    for _,row in result.iterrows():
        with st.expander(f"{row.River_Segment.replace('_',' ')} — {labels.get(row.AI_Flag,row.AI_Flag)}",expanded=row.AI_Flag=='REVIEW'):
            a,b,c=st.columns(3)
            for col,label,key in [(a,'Water coverage','Water_Coverage_Pct'),(b,'Exposed-bed proxy','Exposed_Bed_Coverage_Pct'),(c,'Water distribution change','Water_Change_Pct')]:
                value=row[key]; delta=row[key+'_Deviation_pp']; col.metric(label,f'{value:.2f}%' if pd.notna(value) else 'Unavailable',f'{delta:+.2f} pp vs baseline' if pd.notna(delta) else None,delta_color='off')
            if row.AI_Flag=='REVIEW': st.write('Investigate rainfall, barrage operations, construction and satellite classification; seek field verification before attributing the cause.')
            elif row.AI_Flag=='DATA_REVIEW': st.write('Check satellite coverage and historical baseline before interpreting this observation.')
    st.download_button('Download screening results',result.to_csv(index=False),'screening_results.csv','text/csv')
    st.download_button('Download review queue',result[result.AI_Flag.ne('NOT_FLAGGED')].to_csv(index=False),'review_queue.csv','text/csv')
    st.write('Sustainability contribution: prioritize inspections and protect freshwater ecosystems (SDG 6). Actual environmental benefits remain unmeasured.')
    st.stop()
if mode == 'Public overview':
    st.header('Observe. Understand. Protect.')
    st.write('RiverSentinel uses satellite observations and AI to help decide where river conditions need investigation.')
    recent = data[data.Year.eq(2025)]
    alerts = recent[recent.AI_Flag.eq('REVIEW')]
    a,b,c = st.columns(3)
    a.metric('Locations monitored', recent.River_Segment.nunique())
    b.metric('Historical observations', len(data))
    c.metric('2025 locations needing review', alerts.River_Segment.nunique())
    st.subheader('Where should we investigate?')
    m = folium.Map(location=[recent.Latitude.mean(), recent.Longitude.mean()],zoom_start=11)
    for name,g in recent.groupby('Location'):
        r=g.iloc[0]; flag=g.AI_Flag.eq('REVIEW').any()
        status='Review recommended' if flag else 'No 2025 flag' if g.AI_Flag.ne('NOT_SCORED').any() else 'Not scored'
        folium.Marker([r.Latitude,r.Longitude],tooltip=f'{name}: {status}',icon=folium.Icon(color='red' if flag else 'blue' if status=='No 2025 flag' else 'gray')).add_to(m)
    components.html(m.get_root().render(),height=400)
    st.caption('Red = review recommended; blue = no flag (not proof of good health); gray = unscored.')
    st.subheader('Sardar Bridge: what changed?')
    st.write('The AI flagged January–April 2025 for unusually low water coverage and increased exposed-bed coverage relative to earlier same-season observations.')
    a,b=st.columns(2)
    a.image(str(ROOT/'evidence'/'Sardar_Bridge_2024.png'),caption='Jan–Apr 2024 | Sentinel-2 composite')
    b.image(str(ROOT/'evidence'/'Sardar_Bridge_2025.png'),caption='Jan–Apr 2025 | Sentinel-2 composite')
    a,b=st.columns(2)
    a.metric('Classified water loss','84,400 m²'); b.metric('Classified water gain','6,400 m²')
    st.metric('Net classified water-area decrease','78,000 m²')
    with st.expander('View classified change maps'):
        a,b=st.columns(2)
        a.image(str(ROOT/'evidence'/'Sardar_Bridge_Water_Loss.png'),caption='Orange: water loss')
        b.image(str(ROOT/'evidence'/'Sardar_Bridge_Water_Gain.png'),caption='Blue: water gain')
        st.caption('Original 33 × 48 pixel exports enlarged without interpolation. 20 m grid; 400 m² per coloured pixel. Black is background in these exports.')
    st.warning('A change in classified water area does not establish illegal mining. Rainfall, barrage releases, construction and classification error are alternative explanations. The 2024 comparison differs from the AI multi-year baseline.')
    st.subheader('What should happen next?')
    st.write('1. Review original imagery and monitoring boundaries. 2. Check rainfall, barrage operations and construction records. 3. Request independent field verification before any enforcement decision.')
    st.subheader('Sustainability contribution')
    st.write('SDG 6: protect water-related ecosystems. SDG 12: responsible resource use. SDG 15: freshwater habitat conservation. SDG 13: support climate resilience through monitoring.')
    st.table(pd.DataFrame({'Indicator':['Historical monitoring locations','2025 flags','Independently verified alerts','Inspection time saved'],'Status':[str(recent.River_Segment.nunique()),str(len(alerts)),'Not measured','Not measured']}))
    report='RiverSentinel AI – Sardar Bridge investigation brief\nPeriod: Jan–Apr 2025 vs Jan–Apr 2024\nClassified loss: 84,400 m²; gain: 6,400 m²; net decrease: 78,000 m².\nAI alert: unusual seasonal water and exposed-bed conditions.\nStatus: independent verification pending. Check rainfall, barrage operations, construction and field evidence. Not proof of mining.\n'
    st.download_button('Download investigation brief',report,'Sardar_Bridge_investigation.txt','text/plain')
    st.stop()

with st.sidebar:
    st.header('Monitoring controls')
    years = sorted(data.Year.unique().tolist())
    year = st.selectbox('Observation year', years, index=len(years)-1)
    season = st.selectbox('Season', ['All seasons'] + sorted(data.Season.unique().tolist()))
    selected = st.multiselect('Monitoring segments', sorted(data.Location.unique().tolist()), default=sorted(data.Location.unique().tolist()))
    st.caption('Select one season to compare like-for-like observations.')
    st.caption('Data: local CSV snapshots. Internet needed for online map tiles and hosting.')
base = data[data.Location.isin(selected)]
if season != 'All seasons': base = base[base.Season.eq(season)]
view = base[base.Year.eq(year)].copy()
if view.empty:
    st.warning('No records for these filters. Select at least one segment.')
    st.stop()
flagged = view[view.AI_Flag.eq('REVIEW')]
scored = view[view.AI_Flag.ne('NOT_SCORED')]
a,b,c,d = st.columns(4)
a.metric('Observations',len(view)); b.metric('Segments',view.Location.nunique()); c.metric('AI review flags',len(flagged)); d.metric('Scored records',len(scored))
st.caption('2025 scores are held-out results; 2021–2024 scores are in-sample. Earlier records are not scored.')
maptab, trendtab, alerttab, qualitytab = st.tabs(['Monitoring map','Historical trends','AI review queue','Data quality & export'])
with maptab:
    m = folium.Map(location=[view.Latitude.mean(),view.Longitude.mean()], zoom_start=11, tiles='OpenStreetMap')
    if polygons:
        for _, r in read_data(polygons).iterrows():
            try:
                if str(r['name']).split('_')[0] in set(view.River_Segment.str.split('_').str[0]):
                    folium.GeoJson(json.loads(r['.geo']), style_function=lambda _: {'color':'#167b88','weight':2,'fillOpacity':0.07}, tooltip=str(r['name'])).add_to(m)
            except (ValueError,KeyError,TypeError): pass
    for name, group in view.groupby('Location'):
        r = group.iloc[0]
        status = 'Review' if group.AI_Flag.eq('REVIEW').any() else ('Not flagged' if group.AI_Flag.eq('NOT_FLAGGED').any() else 'Not scored')
        color = {'Review':'red','Not flagged':'blue','Not scored':'gray'}[status]
        folium.Marker([r.Latitude,r.Longitude], tooltip=f'{name}: {status}', popup=f'{name}<br>{year}<br>{status}', icon=folium.Icon(color=color,icon='info-sign')).add_to(m)
    components.html(m.get_root().render(), height=520)
    st.caption('Red: review flag; blue: not flagged; gray: unscored. Outlines are imported study boundaries, not validated river channels.')
with trendtab:
    metric = st.selectbox('Indicator',list(metrics))
    hist = base.sort_values('Year')
    fig = px.line(hist,x='Year',y=metrics[metric],color='Location',line_dash='Season',markers=True,labels={metrics[metric]:metric+' (%)'},title='Historical seasonal measurements')
    st.plotly_chart(fig,use_container_width=True)
    st.caption('Percentages use valid or common valid pixel areas as denominators, depending on the indicator.')
with alerttab:
    st.subheader(f'AI screening — {year}')
    if scored.empty: st.info('No model scores available for this selection.')
    else:
        chart = scored.copy(); chart['Observation'] = chart.Location+' · '+chart.Season
        fig=px.bar(chart.sort_values('Anomaly_Score'),x='Anomaly_Score',y='Observation',color='AI_Flag',orientation='h',color_discrete_map={'REVIEW':'#c24435','NOT_FLAGGED':'#247b85'})
        fig.add_vline(x=0,line_dash='dash'); st.plotly_chart(fig,use_container_width=True)
    if flagged.empty: st.info('No review flags in the selected scored observations. This does not establish absence of mining.')
    else:
        for _,r in flagged.sort_values('Anomaly_Score',ascending=False).iterrows():
            st.warning(f"{r.Location} | {r.Season} | score {r.Anomaly_Score:.4f}")
            a,b,c=st.columns(3)
            for col,label,key in [(a,'Water deviation','Water_Coverage_Pct_Deviation_pp'),(b,'Exposed-bed deviation','Exposed_Bed_Coverage_Pct_Deviation_pp'),(c,'Water-change deviation','Water_Change_Pct_Deviation_pp')]:
                col.metric(label,f'{r[key]:+.2f} pp')
            st.write('Review historical imagery, barrage operations, rainfall and construction; seek independent evidence before attribution.')
    st.download_button('Download selected review flags',flagged.to_csv(index=False).encode('utf-8'),'selected_alerts.csv','text/csv')
with qualitytab:
    st.subheader('Satellite quality and uncertainty')
    cols=['Location','Season','Valid_Coverage_Pct','Common_Coverage_Pct','Threshold_Sensitivity','Quality_Flag','Comparison_Quality_Flag','AI_Flag']
    st.dataframe(view[cols],hide_index=True,use_container_width=True)
    st.warning('Coverage is not classification accuracy. Rectangular study boundaries can include non-river surfaces. Threshold sensitivity is not a probability of error.')
    st.download_button('Download selected observations',view.to_csv(index=False).encode('utf-8'),'selected_observations.csv','text/csv')
    with st.expander('Model and source notes'):
        st.write('Isolation Forest: 300 trees, contamination 0.10, seed 42; trained on 2021–2024 and tested on 2025. No labelled incident accuracy is available. Positive anomaly scores indicate unusual observations, not mining probabilities.')
        st.write(f'Feature source: {features.name} | Score source: {scores.name}')
