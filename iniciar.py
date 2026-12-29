"""Lanzador local para Python 3.10+ sin paquetes de terceros."""
import argparse, json, os, socket, subprocess, sys, time, urllib.request, webbrowser
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = '127.0.0.1'
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def request(url, data=None):
    req = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(),
                                 headers={'Content-Type':'application/json'})
    with direct.open(req, timeout=6) as resp:
        return json.load(resp)

@contextmanager
def servicios(port=8080, public_delay=0.75):
    """Procesos privados ligados a loopback. Libera todos los hijos al salir."""
    workers, reserved, ports = [], [], []
    try:
        for wanted in (port,0,0):
            s = socket.socket()
            reserved.append(s)
            s.bind((HOST,wanted))
            ports.append(s.getsockname()[1])
        urls = [f'http://{HOST}:{p}' for p in ports]
        def start(idx, script, **kwargs):
            env = dict(os.environ, PORT=str(ports[idx]), BIND_ADDRESS=HOST,
                       NO_PROXY='localhost,127.0.0.1',no_proxy='localhost,127.0.0.1',**kwargs)
            reserved[idx].close()
            proc = subprocess.Popen([sys.executable,'-B',str(ROOT/'app'/script)],
                                    env=env,stdout=subprocess.DEVNULL)
            workers.append(proc)
            for _ in range(120):
                if proc.poll() is not None: break
                try:
                    if request(urls[idx]+'/health')['status']=='ok': return
                except OSError: pass
                time.sleep(.05)
            raise RuntimeError(f'No se pudo iniciar {script} en {urls[idx]}')
        start(1,'worker.py',CLOUD='private',CAPACITY='3',WORK_SECONDS='0.75')
        start(2,'worker.py',CLOUD='public',CAPACITY='8',WORK_SECONDS=str(public_delay))
        start(0,'gateway.py',PRIVATE_URL=urls[1],PUBLIC_URL=urls[2],PRIVATE_CAPACITY='3',
              PUBLIC_CAPACITY='8',LOW_WATERMARK='1',COOLDOWN_SECONDS='4')
        yield urls[0]
    finally:
        for s in reserved: s.close()
        for p in reversed(workers):
            if p.poll() is None: p.terminate()
        for p in workers:
            try: p.wait(timeout=3)
            except subprocess.TimeoutExpired: p.kill(); p.wait()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--puerto', type=int, default=8080)
    parser.add_argument('--sin-abrir',action='store_true')
    args=parser.parse_args()
    try:
        with servicios(args.puerto) as base:
            print(f'Vista de aula: {base}/aula\nPanel completo: {base}/\nCtrl+C para cerrar.',flush=True)
            if not args.sin_abrir: webbrowser.open(base+'/aula')
            while True: time.sleep(1)
    except KeyboardInterrupt:
        print('Laboratorio cerrado.')
    except (OSError,RuntimeError) as err:
        sys.exit(f'Error de arranque: {err}. Si el puerto está ocupado, prueba --puerto 8090.')
