"""Mide HTTP de extremo a extremo desde un cliente local, sin navegador."""
import argparse, csv, math, sys, platform, time, threading, urllib.error, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from iniciar import servicios, request

def intento(base,barrier):
    barrier.wait(timeout=10)
    t = time.perf_counter()
    try:
        data = request(base+'/api/work')
        http = 200
    except urllib.error.HTTPError as e:
        http, data = e.code, json.load(e)
    ms = round(1000*(time.perf_counter()-t),3)
    return dict(id=data['id'],http=http,destino=data.get('cloud','sin_plaza'),ms=ms)

def ensayo(base, nombre, enabled, n, rounds, rep, delay):
    request(base+'/api/config',dict(enabled=enabled))
    request(base+'/api/reset',{})
    rows=[]
    with ThreadPoolExecutor(max_workers=n) as pool:
        for b in range(1,rounds+1):
            t=time.perf_counter()
            sync = threading.Barrier(n)
            futures=[pool.submit(intento,base,sync) for _ in range(n)]
            for f in futures:
                rows.append(dict(caso=nombre,repeticion=rep,tanda=b,simultaneas=n,
                                 espera_publica_ms=round(delay*1000),**f.result()))
            if b<rounds: time.sleep(max(0,1-(time.perf_counter()-t)))
    s=request(base+'/api/status')
    assert s['total']==len(rows)==sum(s['completed'].values())+s['rejected']+s['failed']
    assert s['rejected']==sum(x['http']==503 for x in rows)
    return rows

def resumen(rows):
    ok=sorted(x['ms'] for x in rows if x['http']==200)
    return dict(caso=rows[0]['caso'],n=len(rows),
                privada=sum(x['http']==200 and x['destino']=='private' for x in rows),
                publica=sum(x['http']==200 and x['destino']=='public' for x in rows),
                h200=len(ok),h503=sum(x['http']==503 for x in rows),
                h502=sum(x['http']==502 for x in rows),
                a_tiempo=sum(t<=1000 for t in ok),p95_ms=ok[math.ceil(.95*len(ok))-1] if ok else '')

def guardar(ruta, registros):
    with ruta.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f, fieldnames=registros[0].keys())
        writer.writeheader()
        writer.writerows(registros)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeticiones',type=int,default=5,choices=range(1,21))
    args=parser.parse_args()
    dest=Path(__file__).resolve().parent/('mediciones_'+time.strftime('%Y%m%d_%H%M%S'))
    dest.mkdir()
    print(sys.version,platform.system(),flush=True)
    total,summary=[],[]
    for delay,cases in [(.75,[('base',True,1,1),('solo_privada',False,8,6),
                             ('ampliacion',True,8,6),('sobrecarga',True,16,6)]),
                        (1.05,[('publica_lenta',True,8,6)])]:
        with servicios(0,delay) as base:
            for name,on,n,rounds in cases:
                rows=[]
                for r in range(1,args.repeticiones+1):
                    rows.extend(ensayo(base,name,on,n,rounds,r,delay))
                total.extend(rows)
                summary.append(resumen(rows))
                print(summary[-1],flush=True)
                guardar(dest/'peticiones.csv',total)
                guardar(dest/'resumen.csv',summary)
    print(dest)
if __name__=='__main__': main()
