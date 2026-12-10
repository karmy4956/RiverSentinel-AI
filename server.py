"""RiverSentinel local server: serve the showcase and run authorized seasonal scans.
The server binds only to loopback; public hosting uses index.html without this server.
"""
from pathlib import Path
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import argparse, json, os, secrets, shutil, subprocess, sys, tempfile, threading, webbrowser
from build_site import snapshot, build
from river_data import validate
from evidence_engine import generate, validate_request
import pandas as pd

ROOT = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
JOB = {'state':'idle','stage':0,'message':'Ready to run a completed seasonal scan.'}
SCAN_ENABLED = False
PORT = 8766


def job_update(**fields):
    with LOCK:
        JOB.update(fields)


def validate_period(year, season):
    if type(year) is not int or not 2026 <= year <= date.today().year or season not in ('Jan-Apr','Oct-Dec'):
        raise ValueError('Choose a completed seasonal period from 2026 onwards.')
    end = date(year,5,1) if season == 'Jan-Apr' else date(year+1,1,1)
    if end > date.today():
        raise ValueError('The selected seasonal period is not complete yet.')


def run_scan(year, season):
    try:
        with tempfile.TemporaryDirectory(prefix='rs_scan_',dir=ROOT) as tmp:
            work=Path(tmp)
            for file in ('riversentinel_step7_scan.py','RiverSentinel_Boundaries.geojson'):
                shutil.copy2(ROOT/file,work/file)
            def call(args, timeout):
                result=subprocess.run([sys.executable,*map(str,args)],cwd=work,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
                if result.returncode:
                    # Avoid displaying raw authentication diagnostics in the browser.
                    print(result.stderr[-3000:] or result.stdout[-3000:],flush=True)
                    raise RuntimeError('A scan step failed. Check the local PowerShell window, Earth Engine authorization, internet connection and installed libraries.')
            job_update(stage=1,message='Retrieving seasonal satellite imagery for the six monitoring areas…')
            call([work/'riversentinel_step7_scan.py','--year',year,'--season',season],1800)
            scan=work/'Scan_Output'/f'riversentinel_scan_{year}_{season}.csv'
            out=work/'Prediction_Output'
            job_update(stage=2,message='Comparing measurements with the historical baseline and running AI screening…')
            call([ROOT/'riversentinel_step8_predict.py','--scan',scan,'--history',ROOT/'data/riversentinel_features_all.csv','--output',out],180)
            pred=out/f'riversentinel_predictions_{year}_{season}.csv'
            frame=validate(pd.read_csv(pred))
            if len(frame)!=6 or not frame.Year.eq(year).all() or not frame.Season.eq(season).all():
                raise ValueError('The returned file does not match the six locations and requested period.')
            job_update(stage=3,message='Validating and publishing the new measurements…')
            for item in [scan,*out.glob('*.csv')]:
                dest=ROOT/item.parent.name/item.name;dest.parent.mkdir(exist_ok=True)
                staged=dest.with_suffix('.tmp');shutil.copy2(item,staged);os.replace(staged,dest)
            # Save a new standalone HTML snapshot so published/offline data can be updated too.
            build()
        job_update(state='done',stage=3,message='Scan completed. The new monitoring period is available.',period=f'{year}|{season}')
    except subprocess.TimeoutExpired:
        job_update(state='error',message='The scan timed out. Your previous saved data is still available. Try again after checking the connection.')
    except Exception as exc:
        print('Scan error:',exc,flush=True)
        job_update(state='error',message=str(exc) if isinstance(exc,(ValueError,RuntimeError)) else 'The scan could not finish. Check the local terminal for details; saved data is still available.')


class Handler(BaseHTTPRequestHandler):
    def allowed_host(self):
        return self.headers.get('Host','') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
    def reply(self, body, status=200, mime='application/json; charset=utf-8'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if not self.allowed_host():return self.reply({'error':'Local access only'},403)
        path=urlsplit(self.path).path
        if path in ('/','/index.html'):
            return self.reply((ROOT/'index.html').read_bytes(),mime='text/html; charset=utf-8')
        if path=='/api/status':
            with LOCK:job=JOB.copy()
            return self.reply({'riversentinel':True,'version':'V10-PNG','scan_enabled':SCAN_ENABLED,'token':TOKEN if SCAN_ENABLED else '', 'job':job})
        if path=='/api/data':
            try:return self.reply(snapshot())
            except Exception as exc:
                print(exc,flush=True);return self.reply({'error':'Unable to read saved data. Check local CSV files.'},500)
        if path=='/favicon.ico':return self.reply(b'',204,'image/x-icon')
        return self.reply({'error':'Not found'},404)
    def do_POST(self):
        if not self.allowed_host():return self.reply({'error':'Local access only'},403)
        path=urlsplit(self.path).path
        if path not in ('/api/scan','/api/evidence'):return self.reply({'error':'Not found'},404)
        if not SCAN_ENABLED:return self.reply({'error':'Scanning disabled. Start the authorized local edition.'},403)
        origin=self.headers.get('Origin','')
        if origin not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}') or not secrets.compare_digest(self.headers.get('X-RiverSentinel-Token',''),TOKEN):
            return self.reply({'error':'Unauthorized local scan request.'},403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if self.headers.get('Content-Type','').split(';')[0]!='application/json' or not 0<length<=2048:raise ValueError('Invalid request.')
            payload=json.loads(self.rfile.read(length))
            if path=='/api/evidence':validate_request(payload)
            else:
                year=payload.get('year');season=payload.get('season');validate_period(year,season)
        except (ValueError,TypeError,AttributeError,UnicodeError) as exc:return self.reply({'error':str(exc)},400)
        if path=='/api/evidence':
            try:return self.reply(generate(payload))
            except ValueError as exc:
                print('Evidence validation:',exc,flush=True)
                return self.reply({'error':str(exc)},422)
            except Exception as exc:
                import traceback
                print('V10 evidence error:',exc,flush=True)
                traceback.print_exc()
                return self.reply({'error':'V10 satellite request failed. The exact failing step is printed in PowerShell. Run the included diagnostic to check the connection and PNG response.'},502)
        with LOCK:
            if JOB['state']=='running':return self.reply({'error':'A scan is already running.'},409)
            JOB.update(state='running',stage=1,message='Starting satellite scan…',period=None)
        threading.Thread(target=run_scan,args=(year,season),daemon=True).start()
        return self.reply({'accepted':True},202)


def main():
    global SCAN_ENABLED, PORT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8766)
    parser.add_argument('--enable-scan',action='store_true',help='Enable local authenticated Earth Engine scans')
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args();PORT=args.port;SCAN_ENABLED=args.enable_scan
    build()
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    url=f'http://127.0.0.1:{PORT}'
    print('RiverSentinel AI V10 | PNG evidence engine | Website:',url,flush=True)
    print('Source folder:',ROOT,flush=True)
    print('Python executable:',sys.executable,flush=True)
    print('Local scanning:', 'enabled (authorization tested at scan time)' if SCAN_ENABLED else 'disabled',flush=True)
    if not args.no_browser:threading.Timer(.7,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
