import io, unittest, base64
import numpy as np
from PIL import Image
from evidence_engine import decode_png, fetch_png, binary_channels, compose_result, png_url, validate_request

class EvidenceTests(unittest.TestCase):
    def test_png(self):
        raw=np.full((2,3,3),[17,123,239],dtype=np.uint8)
        buf=io.BytesIO();Image.fromarray(raw).save(buf,format='PNG')
        np.testing.assert_array_equal(decode_png(buf.getvalue(),(2,3)),raw)
        for bad in [b'not png',np.array([{}],dtype=object), b'\x93NUMPY']:
            with self.assertRaises(ValueError):decode_png(bad,(2,3))
        with self.assertRaises(ValueError):decode_png(buf.getvalue(),(3,2))
        transparent=np.zeros((2,3,4),dtype=np.uint8);b2=io.BytesIO();Image.fromarray(transparent).save(b2,format='PNG')
        with self.assertRaises(ValueError):decode_png(b2.getvalue(),(2,3))
    def test_png_request(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        raw=np.full((2,3,3),[17,123,239],dtype=np.uint8);buf=io.BytesIO();Image.fromarray(raw).save(buf,format='PNG')
        compute=Mock(return_value=buf.getvalue());ee=SimpleNamespace(data=SimpleNamespace(computePixels=compute))
        result=fetch_png(ee,'image',{'dimensions':{'width':3,'height':2}},['r','g','b'],'test')
        self.assertEqual(compute.call_args.args[0]['fileFormat'],'PNG');np.testing.assert_array_equal(result,raw)
        with self.assertRaises(ValueError):binary_channels(raw)
        np.testing.assert_array_equal(binary_channels(np.array([0,255])),[False,True])
        compute.return_value=b'bad'
        with self.assertRaises(RuntimeError):fetch_png(ee,'image',{'dimensions':{'width':3,'height':2}},['r','g','b'],'test')
    def test_evidence_and_masks(self):
        rgba=np.full((4,6,4),255,dtype=np.uint8);rgba[0,0,3]=0
        a=dict(rgba=rgba,rgb=png_url(rgba),valid=np.array([[1,1,1],[1,0,1]],bool),water=np.array([[1,1,0],[0,1,0]],bool),inside=np.ones((2,3),bool),count=4)
        b=dict(a,water=np.array([[0,0,1],[0,0,0]],bool),count=5)
        r=compose_result(a,b,dict(place='S5_Sardar_Bridge',first=2021,second=2022,season='Oct-Dec'))
        self.assertEqual((r['loss_m2'],r['gain_m2'],r['net_m2']),(800,400,-400));self.assertAlmostEqual(r['common_pct'],100*5/6)
        for k in ['before','after','before_enhanced','after_enhanced','overlay','loss_image','gain_image']:
            with Image.open(io.BytesIO(base64.b64decode(r[k].split(',')[1]))) as im:
                self.assertEqual(im.format,'PNG');im.load()
                if k=='before_enhanced':self.assertEqual(im.getpixel((0,0))[3],0);self.assertGreater(im.width,6)
        with self.assertRaises(ValueError):compose_result(a,dict(b,valid=np.zeros((2,3),bool)),{})
    def test_years(self):
        q=dict(place='S5_Sardar_Bridge',first=2021,second=2022,season='Oct-Dec')
        self.assertEqual(validate_request(q)[2:],(2021,2022))
        with self.assertRaises(ValueError):validate_request(dict(q,second=2021))

if __name__=='__main__':unittest.main()
