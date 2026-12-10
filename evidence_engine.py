"""Generate dated, aligned evidence from actual Sentinel-2 measurements."""
from pathlib import Path
from datetime import date
import base64, hashlib, io, json, math, os, threading
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'Evidence_Cache'
LOCK = threading.Lock()
VERSION = 'v10-png-mask-edsr4-2026-12-10'


def validate_request(p):
    names = [f['properties']['River_Segment'] for f in json.loads((ROOT/'RiverSentinel_Boundaries.geojson').read_text())['features']]
    place, season, first, second = (p.get(k) for k in ('place','season','first','second'))
    if place not in names or season not in ('Jan-Apr','Oct-Dec'):
        raise ValueError('Choose one monitoring place and season.')
    if any(type(y) is not int or y < 2018 or y > date.today().year for y in (first, second)) or first >= second:
        raise ValueError('Choose two different years, earlier year first.')
    for y in (first,second):
        end = date(y,5,1) if season=='Jan-Apr' else date(y+1,1,1)
        if end > date.today(): raise ValueError('Only completed seasons can be compared.')
    return place, season, first, second


def png_url(arr):
    from PIL import Image
    out = io.BytesIO(); Image.fromarray(arr).save(out,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode('ascii')


def decode_png(payload, shape, preserve_alpha=False):
    """Accept only genuine PNG bytes. Never deserialize NumPy or pickle objects."""
    import numpy as np
    from PIL import Image
    if not isinstance(payload, (bytes, bytearray, memoryview)) or bytes(payload[:8]) != b'\x89PNG\r\n\x1a\n':
        kind = type(payload).__name__
        signature = bytes(payload[:8]).hex() if isinstance(payload, (bytes, bytearray, memoryview)) else 'not-bytes'
        raise ValueError(f'Expected a PNG from Earth Engine; got {kind} (signature {signature}). Run the diagnostic in PowerShell.')
    with Image.open(io.BytesIO(payload)) as image:
        if image.format != 'PNG' or image.size != (shape[1],shape[0]):
            raise ValueError('Earth Engine returned a PNG with unexpected dimensions.')
        rgba=np.asarray(image.convert('RGBA'))
        if preserve_alpha:
            return rgba.copy()
        if (rgba[:,:,3] != 255).any():
            raise ValueError('The satellite service returned unexpected transparent pixels in the unmasked image.')
        return rgba[:,:,:3].copy()


def fetch_png(ee, image, grid, bands, stage, preserve_alpha=False):
    """Explicit PNG byte response; three byte channels in known order."""
    shape=(grid['dimensions']['height'],grid['dimensions']['width'])
    print(f'[V10 PNG] {stage}: {shape[1]} x {shape[0]}', flush=True)
    try:
        response=ee.data.computePixels({'expression':image,'fileFormat':'PNG','grid':grid,'bandIds':bands,
            'visualizationOptions':{'ranges':[{'min':0,'max':255} for _ in bands]}})
        result=decode_png(response,shape,preserve_alpha=preserve_alpha)
    except Exception as exc:
        raise RuntimeError(f'{stage} failed ({type(exc).__name__}): {exc}') from exc
    print(f'[V10 PNG] {stage}: OK, {len(response)} bytes',flush=True)
    return result


def binary_channels(arr):
    import numpy as np
    if not np.isin(arr,[0,255]).all():
        raise ValueError('A classification PNG did not preserve binary pixel values. No measurement was calculated.')
    return arr == 255


def opaque_binary(ee, condition, grid, name):
    """Write classification into an unmasked constant on the requested grid.

    A masked condition keeps the input zero; no fractional source mask is
    inherited by the output. Zero here is transport only, not a water verdict.
    """
    t = grid['affineTransform']
    transform = [t['scaleX'], t['shearX'], t['translateX'],
                 t['shearY'], t['scaleY'], t['translateY']]
    base = ee.Image.constant(0).toByte().rename(name).reproject(
        crs=grid['crsCode'], crsTransform=transform)
    return base.where(condition.gt(0), 255).toByte().rename(name)


def unpack_measurement(rgba, inside):
    """Do not infer water/non-water from transparent or partial-alpha pixels."""
    import numpy as np
    if rgba.shape != (*inside.shape, 4):
        raise ValueError('Classification and boundary grids are not aligned.')
    opaque = rgba[:, :, 3] == 255
    # RGB beneath transparency is not meaningful, even if it looks binary.
    values = rgba[:, :, :3][opaque]
    if not np.isin(values, [0, 255]).all():
        raise ValueError('Opaque classification pixels are not binary.')
    valid = opaque & inside & (rgba[:, :, 0] == 255)
    water = valid & (rgba[:, :, 1] == 255)
    # The independent, opaque boundary defines the denominator for all years.
    if (opaque & ((rgba[:, :, 2] == 255) != inside)).any():
        raise ValueError('Classification and independent boundary masks disagree.')
    return valid, water, int((inside & ~opaque).sum())


def enhance_display(rgba):
    from ai_clarity import enhance
    return enhance(rgba)


def overlay_display(rgba, loss, gain):
    import numpy as np
    from PIL import Image
    base = Image.fromarray(rgba, 'RGBA')
    overlay = np.zeros((*loss.shape, 4), dtype=np.uint8)
    overlay[loss] = [241, 146, 68, 175]
    overlay[gain] = [52, 188, 222, 175]
    layer = Image.fromarray(overlay, 'RGBA').resize(base.size, Image.Resampling.NEAREST)
    return np.asarray(Image.alpha_composite(base, layer))


def compose_result(a,b,metadata):
    import numpy as np
    va,vb = a['valid'], b['valid']; common=va & vb
    inside=a['inside'];
    if not np.array_equal(inside,b['inside']): raise ValueError('Year boundaries differ; comparison rejected.')
    common &= inside
    denom=int(inside.sum()); n=int(common.sum())
    if not n or not denom: raise ValueError('No comparable usable satellite pixels for these years. Try a different season or year.')
    loss=common & a['water'] & ~b['water']; gain=common & ~a['water'] & b['water']
    def mask_png(mask, color):
        img=np.zeros((*mask.shape,4),dtype=np.uint8); img[common]=[22,43,48,255]; img[mask]=[*color,255]; return png_url(img)
    return dict(**metadata, before=a['rgb'],after=b['rgb'],before_enhanced=png_url(enhance_display(a['rgba'])),after_enhanced=png_url(enhance_display(b['rgba'])),overlay=png_url(overlay_display(b['rgba'],loss,gain)),loss_image=mask_png(loss,[241,146,68]),gain_image=mask_png(gain,[52,188,222]),loss_m2=int(loss.sum())*400,gain_m2=int(gain.sum())*400,net_m2=(int(gain.sum())-int(loss.sum()))*400,common_pct=100*n/denom,first_pct=100*int((va&inside).sum())/denom,second_pct=100*int((vb&inside).sum())/denom,first_count=a['count'],second_count=b['count'],grid_pixels=denom,source='COPERNICUS/S2_SR_HARMONIZED',rgb_resolution=10,analysis_resolution=20)


def context_bounds(ee, geom, crs):
    """Get the projected envelope, then add context using local metre arithmetic.

    No Geometry.buffer operation is needed: context is a rectangular display
    envelope, while scientific calculations still use the original polygon.
    """
    projection = ee.Projection(crs)
    margin = ee.ErrorMargin(1, 'projected')
    ring = geom.bounds(maxError=margin, proj=projection).coordinates().getInfo()[0]
    if len(ring) < 4 or any(len(p) < 2 or not all(math.isfinite(v) for v in p[:2]) for p in ring):
        raise ValueError('Invalid projected monitoring bounds.')
    if any(not (100000 <= p[0] <= 900000 and 0 <= p[1] <= 10000000) for p in ring):
        raise ValueError('Expected UTM metre coordinates for the monitoring region.')
    west = math.floor((min(p[0] for p in ring) - 200) / 20) * 20
    east = math.ceil((max(p[0] for p in ring) + 200) / 20) * 20
    south = math.floor((min(p[1] for p in ring) - 200) / 20) * 20
    north = math.ceil((max(p[1] for p in ring) + 200) / 20) * 20
    return west, south, east, north


def generate(p, force=False):
    place,season,first,second=validate_request(p)
    raw=(ROOT/'RiverSentinel_Boundaries.geojson').read_bytes()
    key=hashlib.sha256(raw+repr((VERSION,place,season,first,second)).encode()).hexdigest()[:24]
    target=CACHE/(key+'.json')
    with LOCK:
        if target.exists() and not force:
            try:
                saved=json.loads(target.read_text(encoding='utf-8'))
                if all(k in saved for k in ('before','after','before_enhanced','after_enhanced','overlay','common_pct')):
                    return dict(saved,cached=True)
            except (ValueError,OSError):
                pass
        import ee, numpy as np
        from riversentinel_step7_scan import composite, indicators, PROJECT
        ee.Initialize(project=PROJECT)
        feature=next(f for f in json.loads(raw)['features'] if f['properties']['River_Segment']==place)
        geom=ee.Geometry(feature['geometry']); crs='EPSG:32643'
        # Fixed, north-up UTM grid shared by both years. 200 m surrounding context.
        west,south,east,north = context_bounds(ee, geom, crs)
        print(f'[V10 geometry hotfix] UTM bounds: {west}, {south}, {east}, {north}', flush=True)
        context=ee.Geometry.Rectangle([west,south,east,north],ee.Projection(crs),False)
        def grid(res):
            g={'dimensions':{'width':(east-west)//res,'height':(north-south)//res},'affineTransform':{'scaleX':res,'shearX':0,'translateX':west,'shearY':0,'scaleY':-res,'translateY':north},'crsCode':crs}
            width,height=g['dimensions']['width'],g['dimensions']['height']
            if not (0 < width <= 2048 and 0 < height <= 2048):
                raise ValueError('Study area grid is too large or invalid. Check the saved polygon.')
            return g
        g20 = grid(20)
        # Generate one independent, fully opaque boundary raster on the exact
        # measurement grid. Never derive study area from source image alpha.
        boundary_condition = ee.Image.constant(1).reproject(crs=crs, crsTransform=[20,0,west,0,-20,north]).clip(geom)
        boundary_bands = ee.Image.cat([opaque_binary(ee,boundary_condition,g20,n) for n in ('r','g','b')])
        boundary_rgb = binary_channels(fetch_png(ee,boundary_bands,g20,['r','g','b'],'independent monitoring boundary'))
        if not (boundary_rgb[:,:,0] == boundary_rgb[:,:,1]).all() or not (boundary_rgb[:,:,0] == boundary_rgb[:,:,2]).all():
            raise ValueError('Monitoring boundary channels disagree.')
        inside_grid = boundary_rgb[:,:,0]
        if not inside_grid.any(): raise ValueError('No monitoring pixels on the 20 m grid.')
        print(f'[V10 mask hotfix] Boundary pixels: {int(inside_grid.sum())}',flush=True)
        def year_data(y):
            start,end=(f'{y}-01-01',f'{y}-05-01') if season=='Jan-Apr' else (f'{y}-10-01',f'{y+1}-01-01')
            full,count=composite(context,start,end)
            cnt=int(count.getInfo())
            print(f'[V10 PNG] {y} candidate scenes: {cnt}',flush=True)
            if cnt==0: raise ValueError(f'No Sentinel-2 surface-reflectance scenes available for {y}.')
            rgb=full.select(['B4','B3','B2'])
            rgb_valid=rgb.mask().reduce(ee.Reducer.min()).unmask(0,False).gt(0)
            # Render the real reflectance bands onto the fixed 10 m grid. Fill only
            # for transport; the independent validity image restores transparency.
            rgb_byte=rgb.subtract(.02).divide(.23).clamp(0,1).pow(1/1.15).multiply(255).round().unmask(0,False).toByte().rename(['r','g','b'])
            colors=fetch_png(ee,rgb_byte,grid(10),['r','g','b'],f'{y} RGB image')
            v=rgb_valid.multiply(255).toByte()
            valid_png=ee.Image.cat([v.rename('r'),v.rename('g'),v.rename('b')])
            rgb_mask=binary_channels(fetch_png(ee,valid_png,grid(10),['r','g','b'],f'{y} RGB validity'))
            if not (rgb_mask[:,:,0]==rgb_mask[:,:,1]).all() or not (rgb_mask[:,:,0]==rgb_mask[:,:,2]).all():
                raise ValueError('RGB validity channels disagree.')
            alpha=rgb_mask[:,:,0].astype(np.uint8)*255
            if not alpha.any(): raise ValueError(f'No usable RGB pixels for {y}.')
            # Use the original polygon and unchanged V2 indicators for measurement.
            original,_=composite(geom,start,end)
            valid,_,_,water,_=indicators(original)
            masks=ee.Image.cat([opaque_binary(ee,valid,g20,'r'),opaque_binary(ee,water,g20,'g'),opaque_binary(ee,boundary_condition,g20,'b')])
            arr20=fetch_png(ee,masks,g20,['r','g','b'],f'{y} measurement masks',preserve_alpha=True)
            valid_grid, water_grid, unknown = unpack_measurement(arr20,inside_grid)
            print(f'[V10 mask hotfix] {y}: usable measurement pixels={int(valid_grid.sum())}; transparent/partial pixels inside boundary={unknown}',flush=True)
            rgba=np.dstack((colors,alpha))
            return {'rgb':png_url(rgba),'rgba':rgba,'valid':valid_grid,'water':water_grid,'inside':inside_grid,'count':cnt}
        result=compose_result(year_data(first),year_data(second),dict(place=place,season=season,first=first,second=second,version=VERSION))
        CACHE.mkdir(exist_ok=True); tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(result),encoding='utf-8');os.replace(tmp,target)
        return dict(result,cached=False)
