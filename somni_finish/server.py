import asyncio,json,re
from pathlib import Path
from fastapi import FastAPI,WebSocket,WebSocketDisconnect,HTTPException
from fastapi.responses import FileResponse
from .data import HERE,REPORTS,records,settings,reference,config
from .run import Session
app=FastAPI()

@app.get("/")
def home(): return FileResponse(HERE/"index.html")
@app.get("/plot.js")
def plots():
    import plotly
    return FileResponse(Path(plotly.__file__).parent/"package_data"/"plotly.min.js",media_type="application/javascript")
@app.get("/records")
def inventory(): return {"names":list(records()),"default":Path(config()["recording"]).name}
@app.get("/validation")
def results():
    files=sorted(REPORTS.glob("validation-*.json"))
    return [json.loads(f.read_text()) for f in files]
@app.get("/export/{key}/{kind}")
def export(key:str,kind:str):
    if not re.fullmatch("[0-9a-f]{32}",key) or kind not in ("csv","json"): raise HTTPException(404)
    f=REPORTS/key/("session."+kind)
    if not f.is_file(): raise HTTPException(404)
    return FileResponse(f,filename=key+"."+kind)

@app.websocket("/ws")
async def live(ws:WebSocket):
    await ws.accept()
    session=None
    running=False
    loop=asyncio.get_running_loop()
    deadline=0
    speed=1
    async def finish():
        nonlocal session,running
        if session:
            summary=session.save()
            await ws.send_json(dict(type="saved",id=session.id,summary=summary))
            session.close()
            session=None
        running=False
    try:
        while True:
            try:
                msg=await asyncio.wait_for(ws.receive_json(),max(deadline-loop.time(),.0001)) if running else await ws.receive_json()
            except asyncio.TimeoutError:
                event=session.tick()
                if event is None:
                    await finish()
                else:
                    await ws.send_json(dict(type="frame",**event))
                    deadline=max(deadline+1/speed,loop.time())
                continue
            cmd=msg.get("cmd")
            if cmd=="start":
                await finish()
                try:
                    path=records()[msg["record"]]
                    speed=int(msg["speed"])
                    if speed not in (1,2,5,10): raise ValueError("Invalid speed")
                    ref=reference(path)
                    opts=settings()
                    opts["strict"]=bool(msg.get("strict",True))
                    session=Session(path,int(msg["start"]),opts)
                except (ValueError,KeyError,OSError) as exc:
                    await ws.send_json(dict(type="error",text=str(exc)))
                    continue
                await ws.send_json(dict(type="start",reference=ref,fs=session.r.fs,id=session.id,speed=speed,cooldown=opts["cooldown"]))
                running=True
                deadline=loop.time()+1/speed
            elif cmd=="pause" and session: running=False
            elif cmd=="resume" and session:
                running=True
                deadline=loop.time()+1/speed
            elif cmd=="stop": await finish()
            elif cmd=="audio" and session and msg.get("id")==session.id:
                session.acks.append(dict(time=msg.get("time"),status=str(msg.get("status"))[:80],cue=str(msg.get("cue"))[:20]))
    except WebSocketDisconnect: pass
    finally:
        if session:
            try: session.save()
            finally: session.close()
