"""SomniLoop V2 presentation API; retains original Session and engine."""
import asyncio
import json
from pathlib import Path
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
try:
    from .v2_server import app
except ModuleNotFoundError as exc:
    if exc.name != __package__ + '.v2_server': raise
    from .server import app
from .data import HERE, REPORTS, records, config, settings, reference
from .five_state import MODEL, DIR
from .research_session import ResearchSession
import csv

@app.middleware('http')
async def unified_home(request, call_next):
    if request.method in ('GET', 'HEAD') and request.url.path == '/':
        return RedirectResponse('/research', status_code=307)
    return await call_next(request)

@app.get('/research')
def dashboard_v2():
    return FileResponse(HERE / 'research.html')

@app.get('/research.js')
def javascript_v2():
    return FileResponse(HERE / 'research.js', media_type='text/javascript')

@app.get('/research.css')
def stylesheet_v2():
    return FileResponse(HERE / 'research.css', media_type='text/css')

@app.get('/research/status')
def status_v2():
    try:
        names = list(records())
        return {'names': names, 'default': Path(config()['recording']).name,
                'model': (REPORTS/'v2_staging'/'selected.joblib').is_file() and (REPORTS/'v2_staging'/'frozen.json').is_file(), 'v1_model': MODEL.is_file(), 'error': None}
    except (OSError, ValueError, KeyError) as exc:
        return {'names': [], 'default': None, 'model': False, 'v1_model': MODEL.is_file(), 'error': str(exc)}

@app.get('/research/metrics')
def research_metrics():
    def read(p):
        try: return json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError): return None
    folder=REPORTS/'v2_staging'
    cue_folder=REPORTS/'v2_cue'/'SC4001E0-PSG_30600_900_v2'
    cue=read(cue_folder/'summary.json')
    events=[]
    try:
        with (cue_folder/'cues.csv').open(newline='',encoding='utf-8') as f:
            events=[r for r in csv.DictReader(f) if r.get('mode')=='full']
    except OSError: pass
    return dict(split=read(folder/'split.json'), validation=read(folder/'validation.json'),
                test=read(folder/'test.json'), frozen=read(folder/'frozen.json'),
                cue=cue, demo_events=events)

@app.websocket('/research/ws')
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
                    ref_error = None
                    try:
                        ref = reference(path)
                    except (OSError, ValueError, KeyError, RuntimeError) as exc:
                        ref, ref_error = [], str(exc)
                    session = ResearchSession(path, int(msg['start']), msg.get('model','v2'))
                except Exception as exc:
                    await ws.send_json({'type': 'error', 'text': str(exc)})
                    continue
                await ws.send_json({'type': 'start', 'id': session.id,
                    'reference': ref, 'reference_error': ref_error, 'fs': session.r.fs,
                    'record': path.name, 'start': session.start, 'duration': session.r.seconds,
                    'speed': speed, 'cooldown': opts['cooldown'], 'model': True, 'model_version': session.provenance['version'], 'provenance': session.provenance})
                running = True
                deadline = loop.time() + 1/speed
            elif command == 'speed' and session:
                requested = msg.get('speed')
                if type(requested) is not int or requested not in (1, 2, 5, 10):
                    await ws.send_json({'type': 'speed_changed', 'speed': speed, 'id': session.id, 'error': 'Invalid playback speed'})
                    continue
                speed = requested
                if running:
                    deadline = loop.time() + 1/speed
                await ws.send_json({'type': 'speed_changed', 'speed': speed, 'id': session.id})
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
