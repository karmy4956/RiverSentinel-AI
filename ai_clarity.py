"""Display-only EDSR inference. Never used for water classification."""
from pathlib import Path
from functools import lru_cache
from threading import Lock
MODEL = Path(__file__).resolve().parent / 'models' / 'EDSR_x4.pb'
LOCK = Lock()

@lru_cache(maxsize=1)
def load_model():
    import cv2
    if not MODEL.is_file():
        raise RuntimeError('AI model missing. Follow AI_Upgrade.txt to install EDSR.')
    sr = cv2.dnn_superres.DnnSuperResImpl_create()
    sr.readModel(str(MODEL))
    sr.setModel('edsr', 4)
    return sr

def enhance(rgba):
    import numpy as np
    from PIL import Image
    rgba = np.asarray(rgba, dtype=np.uint8)
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError('Expected RGBA satellite image')
    h, w = rgba.shape[:2]
    rgb = rgba[:,:,:3].copy()
    rgb[rgba[:,:,3] != 255] = 0
    bgr = np.ascontiguousarray(rgb[:,:,::-1])
    out = np.empty((h*4,w*4,3), dtype=np.uint8)
    with LOCK:
        sr = load_model()
        for y in range(0,h,64):
            for x in range(0,w,64):
                y1,x1=min(y+64,h),min(x+64,w)
                a,b=max(0,y-24),max(0,x-24)
                c,d=min(h,y1+24),min(w,x1+24)
                tile=sr.upsample(np.ascontiguousarray(bgr[a:c,b:d]))
                out[y*4:y1*4,x*4:x1*4]=tile[(y-a)*4:(y1-a)*4,(x-b)*4:(x1-b)*4,::-1]
    alpha=np.asarray(Image.fromarray(rgba[:,:,3]).resize((w*4,h*4),Image.Resampling.NEAREST))
    out[alpha != 255]=0
    return np.dstack((out,alpha))

if __name__ == '__main__':
    import numpy as np
    img=np.full((12,16,4),255,dtype=np.uint8)
    img[:,:,:3]=100; img[:2,:,3]=0
    out=enhance(img)
    assert out.shape==(48,64,4) and not out[:8,:,3].any()
    print('EDSR model inference and mask test: PASSED')
