"""Use the existing authorized project to test the real PNG service and comparison."""
import argparse, sys, traceback
from pathlib import Path
from evidence_engine import fetch_png, generate, VERSION

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--probe-only',action='store_true')
    p.add_argument('--place',default='S5_Sardar_Bridge')
    p.add_argument('--season',default='Oct-Dec',choices=['Jan-Apr','Oct-Dec'])
    p.add_argument('--first',type=int,default=2021)
    p.add_argument('--second',type=int,default=2022)
    args=p.parse_args()
    import ee, numpy as np
    from riversentinel_step7_scan import PROJECT
    from PIL import __version__ as pillow_version
    print('Evidence engine:',VERSION,flush=True)
    print('Python:',sys.executable,flush=True)
    print('Versions: EE',ee.__version__,'NumPy',np.__version__,'Pillow',pillow_version,flush=True)
    ee.Initialize(project=PROJECT)
    grid={'dimensions':{'width':4,'height':3},'affineTransform':{'scaleX':20,'shearX':0,'translateX':255000,'shearY':0,'scaleY':-20,'translateY':2547000},'crsCode':'EPSG:32643'}
    probe=ee.Image.constant([17,123,239]).rename(['r','g','b']).toByte()
    arr=fetch_png(ee,probe,grid,['r','g','b'],'PNG connection and channel-order probe')
    if not np.all(arr==[17,123,239]):
        raise ValueError(f'Unexpected channel values: {arr[0,0].tolist()}; expected [17, 123, 239]. No comparison performed.')
    print('PNG connection probe: PASSED',flush=True)
    if not args.probe_only:
        result=generate(dict(place=args.place,season=args.season,first=args.first,second=args.second),force=True)
        print('Actual satellite comparison: PASSED',flush=True)
        print('Earlier / later candidate images:',result['first_count'],result['second_count'])
        print('Comparable area coverage:',round(result['common_pct'],2),'%')
        print('Classified water loss / gain (m2):',result['loss_m2'],result['gain_m2'])
        import base64
        out=Path(__file__).resolve().parent/'Diagnostic_Images';out.mkdir(exist_ok=True)
        for key in ('before','after','before_enhanced','after_enhanced','overlay'):
            (out/(key+'.png')).write_bytes(base64.b64decode(result[key].split(',')[1]))
        print('Saved real images:',out)

if __name__=='__main__':
    try:main()
    except Exception:
        traceback.print_exc();sys.exit(1)
