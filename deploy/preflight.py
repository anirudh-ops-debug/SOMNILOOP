"""Build-time real-data release checks. No live clinical data or actual audio."""
import csv, gc, hashlib, importlib, json, os, secrets, shutil
from pathlib import Path
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from .bootstrap import BASE, ROOT, digest
from somni_finish.data import records, config, reference
from somni_finish.research_session import ResearchSession

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def main():
    import mne
    print('MNE version:', mne.__version__, flush=True)
    lock = json.loads((BASE/'v2_staging/frozen.json').read_text(encoding='utf-8'))
    for rel,key in [('somniloop_five_state/model.joblib','baseline_sha256'),
                    ('v2_staging/selected.joblib','model_sha256'),
                    ('v2_staging/split.json','split_sha256'),
                    ('v2_staging/validation.json','validation_sha256')]:
        require(digest(BASE/rel)==lock[key], 'Frozen artifact hash mismatch: '+rel)
    folder = BASE/'v2_cue/SC4001E0-PSG_30600_900_v2'
    report = json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    with (folder/'cues.csv').open(newline='',encoding='utf-8') as f:
        expected = [(int(r['time']),r['cue']) for r in csv.DictReader(f) if r['mode']=='full']
    require(len(expected)==11, 'Expected 11 frozen demonstration cues')
    path=records()[report['recording']]
    require(bool(reference(path)), 'Expert hypnogram is empty')
    for version,n in [('v1',30),('v2',report['processed_seconds'])]:
        s=ResearchSession(path,report['start'],version)
        actual=[]
        try:
            for _ in range(n):
                event=s.tick()
                require(event is not None, 'Replay ended early')
                json.dumps(event,allow_nan=False)
                if event['cue']: actual.append((event['time'],event['cue']))
            require(s.t==report['start']+n, 'Replay time mismatch')
            if version=='v2':
                require(actual==expected, f'Cue parity mismatch: expected {expected}, actual {actual}')
        finally:
            s.close()
        del s
        gc.collect()
        print(f'PASS: {version} actual EDF, {n} updates; {len(actual)} cues',flush=True)
    # Isolated subprocess-only credential; never use or print the deployed password.
    password=secrets.token_hex(24)
    os.environ['DEMO_PASSWORD']=password
    os.environ['DEMO_PUBLIC']='false'
    from . import cloud_app
    app=cloud_app.app
    session_id=None
    try:
        with TestClient(app,base_url='https://testserver') as client:
            require(client.get('/healthz').status_code==200,'Health endpoint failed')
            require(client.get('/research').status_code==401,'Unauthenticated page not protected')
            page=client.get('/research',auth=('demo',password))
            require(page.status_code==200,'Authenticated dashboard failed')
            cookie=page.cookies.get('somni_demo')
            require(bool(cookie),'Authentication cookie absent')
            for route in ('/research.css','/research.js','/plot.js'):
                with client.stream('GET',route) as resp:
                    require(resp.status_code==200,'Asset missing: '+route)
            status=client.get('/research/status').json()
            require(status['model'] and status['v1_model'] and not status['error'],'Model/dataset status failed')
            metrics=client.get('/research/metrics').json()
            require(bool(metrics['test']) and bool(metrics['cue']),'Research reports missing')
            headers={'origin':'https://testserver','cookie':'somni_demo='+cookie}
            # An idle old browser tab must not permanently lock the replay slot.
            with client.websocket_connect('wss://testserver/research/ws',headers=headers) as old_ws:
                with client.websocket_connect('wss://testserver/research/ws',headers=headers) as new_ws:
                    require(old_ws.receive().get('code')==4001,'Stale socket was not replaced')
            print('PASS: authenticated tab handover',flush=True)
            with client.websocket_connect('wss://testserver/research/ws',headers=headers) as ws:
                ws.send_json(dict(cmd='start',record=path.name,start=report['start'],speed=10,model='v2'))
                start=ws.receive_json()
                require(start.get('type')=='start',f'WebSocket start failed: {start.get("text")}')
                session_id=start['id']
                require(bool(start['reference']) and not start['reference_error'],'WebSocket reference failed')
                for _ in range(30):
                    event=ws.receive_json()
                    require(event.get('type')=='frame','Expected replay frame')
                require(event['time']==report['start']+30,'WebSocket replay time mismatch')
                require(event['sleep_stage']['status']=='completed','No completed sleep stage')
                # Change pace without rebuilding the analysis session.
                ws.send_json(dict(cmd='speed',speed=1))
                previous_time=event['time']
                for _ in range(30):
                    changed=ws.receive_json()
                    if changed.get('type')=='speed_changed': break
                    require(changed.get('type')=='frame','Unexpected speed response')
                    previous_time=changed['time']
                require(changed.get('type')=='speed_changed' and changed.get('speed')==1 and changed.get('id')==session_id,'Live speed switch failed')
                next_frame=ws.receive_json()
                require(next_frame.get('type')=='frame' and next_frame['time']==previous_time+1,'Speed switch interrupted EEG sequence')
                require(next_frame['sleep_stage']['status']=='completed','Speed switch reset stage history')
                ws.send_json(dict(cmd='speed',speed=10))
                for _ in range(30):
                    changed=ws.receive_json()
                    if changed.get('type')=='speed_changed': break
                    require(changed.get('type')=='frame','Unexpected return-speed response')
                require(changed.get('type')=='speed_changed' and changed.get('speed')==10 and changed.get('id')==session_id,'Return to fast replay failed')
                print('PASS: live playback speed changes preserve session and EEG sequence',flush=True)
                ws.send_json(dict(cmd='stop'))
                for _ in range(30):
                    saved=ws.receive_json()
                    if saved.get('type')=='saved': break
                    require(saved.get('type')=='frame','WebSocket stop failed')
                require(saved.get('type')=='saved','Missing saved session')
            for kind in ('json','csv'):
                resp=client.get(f'/export/{session_id}/{kind}')
                require(resp.status_code==200 and bool(resp.content),'Export failed: '+kind)
            print('PASS: authenticated dashboard, assets, reports, real WebSocket replay and exports',flush=True)
    finally:
        if session_id and len(session_id)==32 and all(c in '0123456789abcdef' for c in session_id):
            shutil.rmtree(BASE/session_id,ignore_errors=True)
    # Test the public mode independently, without any credentials or auth cookie.
    # This process is isolated from the live Render service.
    os.environ['DEMO_PUBLIC']='true'
    os.environ.pop('DEMO_PASSWORD',None)
    public_app=importlib.reload(cloud_app).app
    with TestClient(public_app,base_url='https://testserver') as client:
        page=client.get('/research')
        require(page.status_code==200,'Public dashboard failed')
        require('www-authenticate' not in page.headers and 'somni_demo' not in page.cookies,'Public mode still challenges or sets auth cookie')
        for route in ('/research.css','/research.js','/plot.js','/research/status','/research/metrics'):
            require(client.get(route).status_code==200,'Public route failed: '+route)
        require(client.get('/docs').status_code==404,'Public mode exposed a restricted route')
        headers={'origin':'https://testserver'}
        with client.websocket_connect('wss://testserver/research/ws',headers=headers) as old_ws:
            with client.websocket_connect('wss://testserver/research/ws',headers=headers):
                require(old_ws.receive().get('code')==4001,'Public mode did not retain single-worker handover')
        try:
            with client.websocket_connect('wss://testserver/research/ws',headers={'origin':'https://other.example'}):
                raise RuntimeError('Public mode accepted cross-origin WebSocket')
        except WebSocketDisconnect as exc:
            require(exc.code==1008,'Unexpected cross-origin rejection code')
        print('PASS: credential-free public dashboard and WebSocket; route and origin restrictions preserved',flush=True)
    print('CLOUD PREFLIGHT PASSED: 11/11 frozen cues reproduced; both models and hosted replay verified in private and public modes.',flush=True)

if __name__=='__main__':
    main()
