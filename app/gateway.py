import os, time, threading, json, itertools, urllib.request, urllib.error
from pathlib import Path
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from common import Handler, Server

CAP = {'private':int(os.getenv('PRIVATE_CAPACITY','3')), 'public':int(os.getenv('PUBLIC_CAPACITY','8'))}
URL = {'private':os.getenv('PRIVATE_URL','http://private:8000'), 'public':os.getenv('PUBLIC_URL','http://public:8000')}
PORT = int(os.getenv('PORT','8080'))
COOLDOWN = float(os.getenv('COOLDOWN_SECONDS','4'))
LOW = int(os.getenv('LOW_WATERMARK','1'))
WEB = Path(__file__).parent / 'web'
PRESETS = {'normal':1,'peak':8,'overload':16}

class State:
    def __init__(self):
        self.lock = threading.RLock()
        self.active = dict.fromkeys(CAP,0)
        self.enabled = True
        self.loading = False
        self.stop = threading.Event()
        self.reset()
    def reset(self):
        self.total = self.rejected = self.failed = 0
        self.done = dict.fromkeys(CAP,0)
        self.routed = dict.fromkeys(CAP,0)
        self.burst = False
        self.low_since = None
        self.ids = itertools.count(1)
        self.events = deque(maxlen=50)
        self.recent = deque(maxlen=30)
        self.history = deque(maxlen=90)
        self.previous = dict.fromkeys(CAP,0)
        self.previous_rejected = 0
        self.phase = 'idle'
        self.event('ready','Laboratorio preparado; prioridad privada.')
    def event(self, kind, message):
        self.events.appendleft({'time':time.strftime('%H:%M:%S'),'kind':kind,'message':message})
    def tick(self):
        if not self.burst: return
        if self.active['public'] == 0 and self.active['private'] <= LOW:
            if self.low_since is None: self.low_since = time.monotonic()
            if time.monotonic()-self.low_since >= COOLDOWN:
                self.burst = False
                self.low_since = None
                self.event('off','Fin del bursting: tráfico exclusivamente privado.')
        else: self.low_since = None
    def route(self):
        with self.lock:
            rid = next(self.ids)
            self.total += 1
            if self.active['private'] < CAP['private']: cloud = 'private'
            elif self.enabled and self.active['public'] < CAP['public']:
                cloud = 'public'
                if not self.burst:
                    self.burst = True
                    self.low_since = None
                    self.event('on','Capacidad privada agotada: se habilita el desbordamiento público.')
            else:
                self.rejected += 1
                self.recent.appendleft({'id':rid,'cloud':'none','status':503,'ms':0,'worker':'—'})
                return rid, None
            self.active[cloud] += 1
            self.routed[cloud] += 1
            self.tick()
            return rid, cloud
    def complete(self,rid,cloud,status,ms,worker):
        with self.lock:
            self.active[cloud] -= 1
            if status == 200: self.done[cloud] += 1
            else: self.failed += 1
            self.recent.appendleft({'id':rid,'cloud':cloud,'status':status,'ms':ms,'worker':worker})
            self.tick()
    def snapshot(self):
        with self.lock:
            self.tick()
            return {'capacity':CAP,'active':dict(self.active),'completed':dict(self.done),'routed':dict(self.routed),'total':self.total,'rejected':self.rejected,'failed':self.failed,'burst':self.burst,'enabled':self.enabled,'loading':self.loading,'phase':self.phase,'cooldown':COOLDOWN,'low_watermark':LOW,'events':list(self.events),'recent':list(self.recent),'history':list(self.history)}
    def monitor(self):
        while True:
            time.sleep(1)
            with self.lock:
                self.tick()
                self.history.append({'time':time.strftime('%H:%M:%S'), **{c:self.done[c]-self.previous[c] for c in CAP}, 'rejected':self.rejected-self.previous_rejected})
                self.previous = dict(self.done)
                self.previous_rejected = self.rejected

S = State()

def local_request():
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/api/work',timeout=5) as r: r.read()
    except (OSError, urllib.error.URLError): pass

def run_load(mode, seconds):
    phases = [('normal',6),('peak',12),('normal',7)] if mode=='scenario' else [(mode,seconds)]
    try:
        with ThreadPoolExecutor(max_workers=16) as pool:
            for phase,duration in phases:
                with S.lock:
                    S.phase = phase
                    S.event('load',f'Generador: {phase}, {PRESETS[phase]} peticiones por tanda.')
                for _ in range(duration):
                    if S.stop.is_set(): break
                    start = time.monotonic()
                    futures = [pool.submit(local_request) for i in range(PRESETS[phase])]
                    for f in futures: f.result()
                    if S.stop.wait(max(0,1-(time.monotonic()-start))): break
                if S.stop.is_set(): break
    finally:
        with S.lock:
            S.loading = False
            S.phase = 'idle'
            S.event('load','Generador detenido; las solicitudes admitidas han terminado.')

class Gateway(Handler):
    def do_GET(self):
        if self.path in ('/','/style.css','/app.js','/aula','/aula.js','/aula.css'):
            file,mime = {'/aula':('aula.html','text/html'),'/aula.js':('aula.js','application/javascript'),'/aula.css':('aula.css','text/css'),'/':('index.html','text/html'),'/style.css':('style.css','text/css'),'/app.js':('app.js','application/javascript')}[self.path]
            return self.respond(200,(WEB/file).read_bytes(),mime+'; charset=utf-8')
        if self.path == '/health': return self.respond(200,{'status':'ok'})
        if self.path == '/api/status': return self.respond(200,S.snapshot())
        if self.path != '/api/work': return self.respond(404,{'error':'not_found'})
        rid,cloud = S.route()
        if cloud is None: return self.respond(503,{'id':rid,'error':'capacity_exhausted'})
        start = time.monotonic(); worker = '—'
        try:
            with urllib.request.urlopen(URL[cloud]+'/work',timeout=3) as r:
                data = json.load(r)
            if data.get('cloud') != cloud: raise ValueError('unexpected cloud')
            worker = data['worker']; status = 200
        except (OSError, ValueError, KeyError, urllib.error.URLError):
            status = 502; data = {'error':'worker_unavailable','cloud':cloud}
        ms = round((time.monotonic()-start)*1000)
        S.complete(rid,cloud,status,ms,worker)
        self.respond(status,dict(data,id=rid,latency_ms=ms))
    def do_POST(self):
        if self.path not in ('/api/load','/api/stop','/api/reset','/api/config'):
            return self.respond(404,{'error':'not_found'})
        # Controls are intentionally local; reject cross-origin browser calls.
        if self.headers.get('Sec-Fetch-Site') == 'cross-site' or (self.headers.get('Origin') and self.headers['Origin'] != 'http://'+self.headers.get('Host','')):
            return self.respond(403,{'error':'origin_not_allowed'})
        try:
            n = int(self.headers.get('Content-Length','0'))
            if n < 0 or n > 1024: raise ValueError()
            body = json.loads(self.rfile.read(n)) if n else {}
            if not isinstance(body,dict): raise ValueError()
        except (ValueError,TypeError): return self.respond(400,{'error':'invalid_json'})
        with S.lock:
            if self.path == '/api/stop':
                S.stop.set(); return self.respond(200,{'ok':True})
            if self.path == '/api/load':
                mode = body.get('mode'); seconds = body.get('seconds',12)
                if not isinstance(mode,str) or mode not in (*PRESETS,'scenario') or type(seconds) is not int or not 1<=seconds<=30:
                    return self.respond(400,{'error':'invalid_load'})
                if S.loading: return self.respond(409,{'error':'load_already_running'})
                S.loading = True; S.stop.clear()
                threading.Thread(target=run_load,args=(mode,seconds),daemon=True).start()
                return self.respond(202,{'ok':True})
            if S.loading or any(S.active.values()): return self.respond(409,{'error':'wait_until_idle'})
            if self.path == '/api/reset':
                S.reset(); return self.respond(200,{'ok':True})
            if type(body.get('enabled')) is not bool: return self.respond(400,{'error':'invalid_config'})
            S.enabled = body['enabled']
            if not S.enabled:
                S.burst = False; S.low_since = None
            S.event('config','Cloud bursting '+('habilitado' if S.enabled else 'deshabilitado')+' para la comparación.')
            return self.respond(200,{'ok':True})

if __name__=='__main__':
    if min(CAP.values())<1 or not 0<=LOW<CAP['private'] or COOLDOWN<=0: raise ValueError('Invalid capacity/cooldown')
    threading.Thread(target=S.monitor,daemon=True).start()
    print(f'Gateway :{PORT}, capacity={CAP}, cooldown={COOLDOWN}',flush=True)
    Server((os.getenv('BIND_ADDRESS','0.0.0.0'),PORT),Gateway).serve_forever()
