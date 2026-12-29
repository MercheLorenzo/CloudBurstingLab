import os, time, socket, threading
from common import Handler, Server
CLOUD = os.environ.get('CLOUD', 'private')
CAPACITY = int(os.environ.get('CAPACITY', '3'))
DELAY = float(os.environ.get('WORK_SECONDS', '.75'))
SLOTS = threading.BoundedSemaphore(CAPACITY)

class Worker(Handler):
    def do_GET(self):
        if self.path == '/health':
            return self.respond(200, {'status':'ok','cloud':CLOUD,'capacity':CAPACITY})
        if self.path != '/work': return self.respond(404, {'error':'not_found'})
        if not SLOTS.acquire(blocking=False): return self.respond(503, {'error':'worker_full'})
        try:
            time.sleep(DELAY)
            result = {'cloud':CLOUD,'worker':socket.gethostname(),'processing_ms':round(DELAY*1000)}
        finally:
            SLOTS.release()
        self.respond(200, result)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8000'))
    print(f'{CLOUD}: capacidad={CAPACITY}, trabajo={DELAY}s, puerto={port}', flush=True)
    Server((os.getenv('BIND_ADDRESS','0.0.0.0'),port), Worker).serve_forever()
