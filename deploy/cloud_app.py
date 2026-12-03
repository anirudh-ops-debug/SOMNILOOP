"""Small password-gated hosted demo; no patient uploads or clinical use."""
import os, hmac, hashlib, base64, binascii, logging, asyncio
log=logging.getLogger('uvicorn.error')
from http.cookies import SimpleCookie
from somni_finish.research_server import app as upstream
PASSWORD=os.environ.get('DEMO_PASSWORD','')
if len(PASSWORD)<16: raise RuntimeError('Set DEMO_PASSWORD to a private password of at least 16 characters.')
TOKEN=hmac.new(PASSWORD.encode(),b'somniloop-demo-cookie-v1',hashlib.sha256).hexdigest()
active=None
handoff=asyncio.Lock()
async def app(scope,receive,send):
    global active
    kind=scope['type']; path=scope.get('path','')
    if kind not in ('http','websocket'): return await upstream(scope,receive,send)
    headers=dict(scope.get('headers',[]))
    async def response(status,body,extra=()):
        await send({'type':'http.response.start','status':status,'headers':[(b'content-type',b'text/plain; charset=utf-8'),(b'cache-control',b'no-store'),*extra]})
        await send({'type':'http.response.body','body':body})
    if kind=='http' and path=='/healthz': return await response(200,b'ok')
    cookies=SimpleCookie()
    try: cookies.load(headers.get(b'cookie',b'').decode('latin1'))
    except Exception: pass
    cookie=cookies.get('somni_demo')
    valid=bool(cookie and hmac.compare_digest(cookie.value,TOKEN))
    if kind=='websocket':
        host=headers.get(b'host',b''); origin=headers.get(b'origin',b'')
        if not valid or origin!=b'https://'+host or path!='/research/ws':
            log.warning('SomniLoop WS denied: authenticated=%s origin_matches=%s path_matches=%s',valid,origin==b'https://'+host,path=='/research/ws')
            await send({'type':'websocket.close','code':1008}); return
        # Only one replay worker. A newly authenticated tab takes ownership.
        # Wait for the old worker's session cleanup before starting a new one.
        async with handoff:
            if active is not None:
                previous=active
                previous['superseded']=True
                previous['task'].cancel()
                await asyncio.gather(previous['task'],return_exceptions=True)
                log.info('SomniLoop WS previous worker cleaned up')
            owner={'superseded':False,'task':None,'accepted':False}
            async def tracked_send(message):
                await send(message)
                if message['type']=='websocket.accept':
                    owner['accepted']=True
            owner['task']=asyncio.create_task(upstream(scope,receive,tracked_send))
            active=owner
        log.info('SomniLoop WS connected')
        try:
            return await owner['task']
        except asyncio.CancelledError:
            if not owner['superseded']:
                raise
            try:
                await send({'type':'websocket.close','code':4001})
            except (RuntimeError,OSError):
                pass
            log.info('SomniLoop WS replaced by newer authenticated connection')
        finally:
            if active is owner:
                active=None
            log.info('SomniLoop WS released')
    if not valid:
        auth=headers.get(b'authorization',b'')
        try:
            scheme,encoded=auth.split(b' ',1)
            decoded=base64.b64decode(encoded,validate=True)
            valid=scheme.lower()==b'basic' and hmac.compare_digest(decoded,b'demo:'+PASSWORD.encode())
        except (ValueError,binascii.Error): pass
        if not valid: return await response(401,b'SomniLoop research demo: sign in to continue.',[(b'www-authenticate',b'Basic realm="SomniLoop demo", charset="UTF-8"')])
    if path not in ('/','/research','/research.css','/research.js','/research/status','/research/metrics','/plot.js') and not path.startswith('/export/'):
        return await response(404,b'Not found')
    async def wrapped(message):
        if message['type']=='http.response.start':
            message=dict(message,headers=[*message.get('headers',[]),(b'set-cookie',f'somni_demo={TOKEN}; Path=/; Secure; HttpOnly; SameSite=Strict'.encode()),(b'cache-control',b'no-store')])
        await send(message)
    await upstream(scope,receive,wrapped)
