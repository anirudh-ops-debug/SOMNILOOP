"""Local-only V3 lab: synthetic and prerecorded EEG. Never drives patient hardware."""
import asyncio
from dataclasses import asdict
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from .sleep_assist_v3 import SleepAssist, synthetic, from_v2

app = FastAPI(title='SomniLoop 3.0 research lab')
@app.get('/')
def home():
    return FileResponse(Path(__file__).with_name('v3_lab.html'))

@app.get('/v3/audio.js')
def audio_script():
    return FileResponse(Path(__file__).with_name('v3_audio.js'), media_type='text/javascript')

@app.websocket('/v3/ws')
async def replay(ws: WebSocket):
    await ws.accept()
    session = None
    try:
        request = await ws.receive_json()
        mode = request.get('mode')
        speed = request.get('speed',1)
        if type(speed) is not int or speed not in (1,5,10):
            raise ValueError('Invalid speed')
        if mode == 'synthetic':
            samples = synthetic(request.get('scenario','clears'))
        elif mode == 'edf':
            from .data import records
            from .research_session import ResearchSession
            start = request.get('start',30600)
            if type(start) is not int or start < 0:
                raise ValueError('Invalid start')
            session = ResearchSession(records()['SC4001E0-PSG.edf'],start,'v2')
            def source():
                for _ in range(900):
                    frame = session.tick()
                    if frame is None: break
                    yield from_v2(frame)
            samples = source()
        else:
            raise ValueError('Invalid mode')
        controller = SleepAssist()
        for sample in samples:
            decision = controller.update(sample)
            await ws.send_json(dict(type='frame',mode=mode,sample=asdict(sample),decision=decision))
            await asyncio.sleep(1/speed)
        await ws.send_json(dict(type='done'))
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try: await ws.send_json(dict(type='error',message=str(exc)))
        except Exception: pass
    finally:
        if session is not None: session.close()
        try: await ws.close()
        except Exception: pass
