"""SomniLoop V2 presentation API; retains original Session and engine."""
import asyncio
import json
from pathlib import Path
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from .server import app
from .data import HERE, REPORTS, records, config, settings, reference
from .five_state import MODEL, DIR
from .run import Session

@app.get('/v2')
def dashboard_v2():
    return FileResponse(HERE / 'v2.html')

@app.get('/v2.js')
def javascript_v2():
    return FileResponse(HERE / 'v2.js', media_type='text/javascript')

@app.get('/v2.css')
def stylesheet_v2():
    return FileResponse(HERE / 'v2.css', media_type='text/css')

@app.get('/v2/status')
def status_v2():
    try:
        names = list(records())
        return {'names': names, 'default': Path(config()['recording']).name,
                'model': MODEL.is_file(), 'error': None}
    except (OSError, ValueError, KeyError) as exc:
        return {'names': [], 'default': None, 'model': MODEL.is_file(), 'error': str(exc)}

@app.get('/v2/metrics')
def metrics_v2():
    path = DIR / 'evaluation.json'
    if not path.is_file():
        return {'report': None, 'reason': 'No five-stage evaluation report found.'}
    try:
        return {'report': json.loads(path.read_text(encoding='utf-8'))}
    except (OSError, ValueError) as exc:
        return JSONResponse({'report': None, 'reason': str(exc)}, status_code=500)

@app.websocket('/v2/ws')
async def stream_v2(ws: WebSocket):
    await ws.accept()
    session = None
    running = False
    speed = 1
    deadline = 0
    loop = asyncio.get_running_loop()
    receive = None

    async def finish():
        nonlocal session, running
        running = False
        if session is not None:
            current, session = session, None
            try:
                summary = current.save()
                await ws.send_json({'type': 'saved', 'id': current.id, 'summary': summary})
            finally:
                current.close()

    try:
        receive = asyncio.create_task(ws.receive_json())
        while True:
            timeout = max(0, deadline-loop.time()) if running else None
            done, _ = await asyncio.wait({receive}, timeout=timeout)
            if not done:
                event = session.tick()
                if event is None:
                    await finish()
                else:
                    await ws.send_json(dict(type='frame', **event))
                    deadline = max(deadline + 1/speed, loop.time())
                continue
            msg = receive.result()
            receive = asyncio.create_task(ws.receive_json())
            command = msg.get('cmd')
            if command == 'start':
                await finish()
                try:
                    path = records()[msg['record']]
                    speed = int(msg['speed'])
                    if speed not in (1, 2, 5, 10):
                        raise ValueError('Invalid playback speed')
                    opts = settings()
                    opts['strict'] = bool(msg.get('strict', True))
                    ref_error = None
                    try:
                        ref = reference(path)
                    except (OSError, ValueError, KeyError, RuntimeError) as exc:
                        ref, ref_error = [], str(exc)
                    session = Session(path, int(msg['start']), opts)
                except (OSError, ValueError, KeyError, RuntimeError) as exc:
                    await ws.send_json({'type': 'error', 'text': str(exc)})
                    continue
                await ws.send_json({'type': 'start', 'id': session.id,
                    'reference': ref, 'reference_error': ref_error, 'fs': session.r.fs,
                    'record': path.name, 'start': session.start, 'duration': session.r.seconds,
                    'speed': speed, 'cooldown': opts['cooldown'], 'model': MODEL.is_file()})
                running = True
                deadline = loop.time() + 1/speed
            elif command == 'pause' and session:
                running = False
                await ws.send_json({'type': 'paused'})
            elif command == 'resume' and session:
                running = True
                deadline = loop.time() + 1/speed
                await ws.send_json({'type': 'resumed'})
            elif command == 'stop':
                await finish()
            elif command == 'audio' and session and msg.get('id') == session.id:
                session.acks.append({'time': msg.get('time'), 'status': str(msg.get('status'))[:80],
                                     'cue': str(msg.get('cue'))[:20]})
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await ws.send_json({'type': 'error', 'text': str(exc)})
        except Exception:
            pass
        raise
    finally:
        if receive is not None:
            if not receive.done():
                receive.cancel()
            await asyncio.gather(receive, return_exceptions=True)
        if session is not None:
            try:
                session.save()
            finally:
                session.close()
