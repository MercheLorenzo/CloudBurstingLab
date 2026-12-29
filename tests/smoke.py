"""Integracion HTTP con tres procesos locales, sin Docker ni dependencias."""
import os, sys, time, socket, subprocess, json, urllib.request, urllib.error
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]
ports=[free_port() for _ in range(3)]
BASE=f'http://127.0.0.1:{ports[2]}'
procs=[]
def call(path,body=None,base=BASE):
    req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=5) as r: return r.status,json.load(r)
    except urllib.error.HTTPError as e: return e.code,json.load(e)
def status(): return call('/api/status')[1]
def wait(pred,seconds=10):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            if pred(): return
        except OSError: pass
        time.sleep(.05)
    raise AssertionError('Tiempo de espera agotado')
def check(name,cond):
    if not cond: raise AssertionError(name)
    print('PASS:',name,flush=True)
def start(file,env):
    procs.append(subprocess.Popen([sys.executable,str(ROOT/'app'/file)],env={**os.environ,'BIND_ADDRESS':'127.0.0.1','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost',**env},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
def batch(n):
    with ThreadPoolExecutor(max_workers=n) as pool: return list(pool.map(lambda _:call('/api/work'),range(n)))
def accounting():
    s=status(); return s['total']==sum(s['completed'].values())+s['failed']+s['rejected']+sum(s['active'].values())
try:
    for i,cloud in enumerate(('private','public')):
        start('worker.py',{'CLOUD':cloud,'CAPACITY':str([3,8][i]),'PORT':str(ports[i]),'WORK_SECONDS':'.75'})
        wait(lambda:call('/health',base=f'http://127.0.0.1:{ports[i]}')[0]==200)
    start('gateway.py',{'PORT':str(ports[2]),'PRIVATE_URL':f'http://127.0.0.1:{ports[0]}','PUBLIC_URL':f'http://127.0.0.1:{ports[1]}','PRIVATE_CAPACITY':'3','PUBLIC_CAPACITY':'8','LOW_WATERMARK':'1','COOLDOWN_SECONDS':'4'})
    wait(lambda:call('/health')[0]==200)
    with urllib.request.urlopen(BASE+'/') as r: check('HTML servido por gateway',b'Cloud Bursting' in r.read())
    check('Normal: HTTP 200 y nube privada',call('/api/work')[1]['cloud']=='private')
    check('Estado inicial sin bursting',not status()['burst'])
    check('Reset',call('/api/reset',{})[0]==200)
    result=batch(8)
    check('Pico: 3 privadas + 5 publicas, 8 HTTP 200',all(c==200 for c,d in result) and sum(d['cloud']=='private' for c,d in result)==3 and sum(d['cloud']=='public' for c,d in result)==5)
    check('Evento de activacion y modo bursting',status()['burst'] and any(e['kind']=='on' for e in status()['events']))
    wait(lambda:not status()['burst'],6)
    check('Retorno automatico y evento de fin',any(e['kind']=='off' for e in status()['events']))
    check('Siguiente solicitud privada',call('/api/work')[1]['cloud']=='private')
    check('Contabilidad tras pico',accounting())
    check('Desactivar bursting',call('/api/config',{'enabled':False})[0]==200)
    call('/api/reset',{})
    result=batch(8)
    check('Sin bursting: 3 HTTP 200 + 5 HTTP 503',sum(c==200 for c,d in result)==3 and sum(c==503 for c,d in result)==5 and status()['completed']['public']==0)
    call('/api/config',{'enabled':True}); call('/api/reset',{})
    result=batch(16)
    check('Sobrecarga: 11 HTTP 200 + 5 HTTP 503',sum(c==200 for c,d in result)==11 and sum(c==503 for c,d in result)==5)
    check('Contabilidad tras sobrecarga',accounting())
    call('/api/reset',{})
    check('Generador admite pico',call('/api/load',{'mode':'peak','seconds':3})[0]==202)
    check('Segundo generador bloqueado',call('/api/load',{'mode':'peak','seconds':3})[0]==409)
    check('Reset bloqueado durante carga',call('/api/reset',{})[0]==409)
    wait(lambda:not status()['loading'],8)
    s=status(); check('Generador HTTP real: 24 recibidas, 24 completadas',s['total']==24 and sum(s['completed'].values())==24 and s['completed']['public']>0)
    check('Historial de trafico disponible',bool(s['history']))
    check('Entrada invalida rechazada',call('/api/load',{'mode':'peak','seconds':31})[0]==400)
    check('Arranque generador para detencion',call('/api/load',{'mode':'normal','seconds':30})[0]==202)
    check('Solicitud de detencion',call('/api/stop',{})[0]==200)
    wait(lambda:not status()['loading'],5)
    check('Detencion anticipada',not status()['loading'] and accounting())
    call('/api/reset',{})
    procs[0].terminate(); procs[0].wait(timeout=5)
    check('Backend no disponible: HTTP 502',call('/api/work')[0]==502 and status()['failed']==1 and accounting())
    print('RESULTADO: todas las comprobaciones superadas.',flush=True)
finally:
    for p in reversed(procs):
        if p.poll() is None: p.terminate()
    for p in procs:
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill()
