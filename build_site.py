"""Generate an offline-capable website from the original RiverSentinel datasets."""
from pathlib import Path
import base64, json, pandas as pd
import numpy as np
from PIL import Image
from evidence_engine import enhance_display, png_url
from river_data import load_data
ROOT=Path(__file__).resolve().parent
METRICS=['Water_Coverage_Pct','Exposed_Bed_Coverage_Pct','Water_Change_Pct']
COLS=['Year','Season','River_Segment','Location','Latitude','Longitude','AI_Flag','Anomaly_Score','Model_Split','Valid_Coverage_Pct','Common_Coverage_Pct','Threshold_Sensitivity','Current_Image_Count','Previous_Image_Count','Water_Area_km2','Exposed_Sand_Area_Proxy_km2','Water_Edge_Change_Area_km2','Polygon_Area_km2']+METRICS+[c+s for c in METRICS for s in ['_Baseline','_Deviation_pp']]
def snapshot():
    data,issues=load_data(ROOT)
    data=data.reindex(columns=COLS).sort_values(['Year','Season','River_Segment'])
    # Pandas serializes missing values as JSON null, not zero.
    return {'rows':json.loads(data.to_json(orient='records',double_precision=12)), 'boundaries':json.loads((ROOT/'RiverSentinel_Boundaries.geojson').read_text(encoding='utf-8')), 'issues':issues}
def build():
    raw=(ROOT/'site'/'template.html').read_text(encoding='utf-8')
    raw=raw.replace('/*__STYLE__*/',(ROOT/'site'/'style.css').read_text(encoding='utf-8')).replace('/*__APP__*/',(ROOT/'site'/'app.js').read_text(encoding='utf-8'))
    raw=raw.replace('__DATA_JSON__',json.dumps(snapshot(),ensure_ascii=False,allow_nan=False).replace('<','\\u003c'))
    for stem in ['2024','2025','Water_Loss','Water_Gain']:
        raw=raw.replace('__IMG_'+stem+'__','data:image/png;base64,'+base64.b64encode((ROOT/'evidence'/f'Sardar_Bridge_{stem}.png').read_bytes()).decode())
    for year in ['2024','2025']:
        source=Image.open(ROOT/'evidence'/f'Sardar_Bridge_{year}.tif').convert('RGBA')
        raw=raw.replace('__ENH_'+year+'__',png_url(enhance_display(np.asarray(source))))
    target=ROOT/'index.html'; staged=ROOT/'index.html.tmp'; staged.write_text(raw,encoding='utf-8'); staged.replace(target); print('Published',target)
if __name__=='__main__':build()
