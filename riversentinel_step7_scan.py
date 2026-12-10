from pathlib import Path
from datetime import date
import json
import argparse
import ee
import pandas as pd

ROOT = Path(__file__).resolve().parent
PROJECT = 'amd-river-ai-project'
BANDS = ['B2', 'B3', 'B4', 'B8', 'B11']
NAMES = ['S1_Indira_Bridge', 'S2_Hansol', 'S3_Subhash_Bridge', 'S4_Gyaspur', 'S5_Sardar_Bridge', 'S6_Vasna_Barrage']


def composite(region, start, end):
    def clean(image):
        scl = image.select('SCL')
        clear = scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6)).Or(scl.eq(7))
        spectral = image.select(BANDS).divide(10000)
        return spectral.updateMask(clear.And(spectral.mask().reduce(ee.Reducer.min())))
    collection = (ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
                  .filterBounds(region).filterDate(start, end)
                  .filter(ee.Filter.lte('CLOUDY_PIXEL_PERCENTAGE', 80)).map(clean))
    empty = ee.Image.constant([0]*5).rename(BANDS).toFloat().updateMask(ee.Image.constant(0))
    image = ee.Image(ee.Algorithms.If(collection.size().gt(0), collection.median(), empty)).toFloat().clip(region)
    return image, collection.size()


def indicators(image):
    m = image.normalizedDifference(['B3', 'B11'])
    n = image.normalizedDifference(['B8', 'B4'])
    valid = m.mask().And(n.mask()).unmask(0, False)
    low, mid, high = [m.gt(t).updateMask(valid) for t in [-0.1, 0, 0.1]]
    exposed = m.lte(0.1).And(n.lt(0.2)).updateMask(valid)
    return valid, low, mid, high, exposed


def scan(feature, year, season):
    region = ee.Geometry(feature['geometry'])
    def dates(y):
        return (f'{y}-01-01', f'{y}-05-01') if season == 'Jan-Apr' else (f'{y}-10-01', f'{y+1}-01-01')
    start, end = dates(year)
    current, count = composite(region, start, end)
    previous, prev_count = composite(region, *dates(year-1))
    valid, low, mid, high, exposed = indicators(current)
    prev_valid, _, _, prev_high, _ = indicators(previous)
    common = valid.And(prev_valid)
    changed = high.unmask(0, False).neq(prev_high.unmask(0, False)).And(common)
    sensitive = low.neq(high).updateMask(valid)
    pixel = ee.Image.pixelArea()
    area = pixel.rename('Total')
    for name, mask in [('Valid',valid),('Previous_Valid',prev_valid),('Common',common),('Water_Low',low),('Water_Mid',mid),('Water_High',high),('Exposed',exposed),('Changed',changed),('Sensitive',sensitive)]:
        area = area.addBands(mask.unmask(0, False).multiply(pixel).rename(name))
    stats = area.reduceRegion(reducer=ee.Reducer.sum(), geometry=region, scale=20, crs='EPSG:32643', maxPixels=1000000000, tileScale=4)
    center = region.centroid(1).coordinates()
    s = stats.combine(ee.Dictionary({'Count': count, 'Previous_Count':prev_count,'Latitude':center.get(1),'Longitude':center.get(0),'Polygon_Area':region.area(1)})).getInfo()
    def num(key):
        return float(s.get(key) or 0)
    total, v, c = num('Total'), num('Valid'), num('Common')
    if total <= 0: raise ValueError('Zero analysis area')
    def pct(a,b): return 100*a/b if b>0 else None
    def km(a,b): return a/1e6 if b>0 else None
    def quality(p): return 'NO_VALID_DATA' if p==0 else 'LOW_COVERAGE' if p<70 else 'MODERATE_COVERAGE' if p<90 else 'GOOD_COVERAGE'
    return dict(River_Segment=feature['properties']['River_Segment'], Year=year, Season=season, Observation_Date=start, Latitude=s['Latitude'], Longitude=s['Longitude'], Polygon_Area_km2=num('Polygon_Area')/1e6, Analysis_Area_km2=total/1e6, Valid_Area_km2=v/1e6, Valid_Coverage_Pct=pct(v,total), Previous_Valid_Coverage_Pct=pct(num('Previous_Valid'),total), Common_Coverage_Pct=pct(c,total), Water_Area_km2=km(num('Water_High'),v), Water_Low_Threshold_km2=km(num('Water_Low'),v), Water_Mid_Threshold_km2=km(num('Water_Mid'),v), Water_High_Threshold_km2=km(num('Water_High'),v), Exposed_Sand_Area_Proxy_km2=km(num('Exposed'),v), Water_Edge_Change_Area_km2=km(num('Changed'),c), Water_Coverage_Pct=pct(num('Water_High'),v), Exposed_Bed_Coverage_Pct=pct(num('Exposed'),v), Water_Change_Pct=pct(num('Changed'),c), Threshold_Sensitivity=pct(num('Sensitive'),v), Current_Image_Count=s['Count'], Previous_Image_Count=s['Previous_Count'], Quality_Flag=quality(pct(v,total)), Comparison_Quality_Flag=quality(pct(c,total)).replace('COVERAGE','COMPARISON_COVERAGE').replace('NO_VALID_DATA','NO_COMPARISON_DATA'), Previous_Comparison=f'{year-1}_{season}', Satellite='Sentinel-2 L2A', Spatial_Resolution_m=20, Water_Threshold=0.1, Algorithm_Version='RiverSentinel_V2', Note='Screening indicators only; not proof of mining')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--year', type=int, default=2026)
    parser.add_argument('--season', choices=['Jan-Apr','Oct-Dec'], default='Jan-Apr')
    args = parser.parse_args()
    end = date(args.year,5,1) if args.season=='Jan-Apr' else date(args.year+1,1,1)
    if args.year<2018 or end>date.today(): raise SystemExit('Select a completed seasonal period from 2018 onwards.')
    features = json.loads((ROOT/'RiverSentinel_Boundaries.geojson').read_text(encoding='utf-8'))['features']
    if sorted(f['properties']['River_Segment'] for f in features)!=sorted(NAMES): raise SystemExit('Unexpected monitoring labels.')
    ee.Initialize(project=PROJECT)
    rows = []
    for f in features:
        print('Scanning',f['properties']['River_Segment'],flush=True)
        rows.append(scan(f,args.year,args.season))
    out = ROOT/'Scan_Output'
    out.mkdir(exist_ok=True)
    target = out/f'riversentinel_scan_{args.year}_{args.season}.csv'
    frame = pd.DataFrame(rows)
    frame.to_csv(target,index=False)
    print(frame[['River_Segment','Valid_Coverage_Pct','Common_Coverage_Pct','Water_Coverage_Pct','Quality_Flag']].to_string(index=False))
    print('Saved:',target)

if __name__=='__main__':
    main()
