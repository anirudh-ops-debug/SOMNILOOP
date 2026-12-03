"""Local integration tests using a synthetic recording, not clinical evidence."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import tempfile,json
import numpy as np
from fastapi.testclient import TestClient
from . import research_session as rs, research_server as api

class Fixture:
    def __init__(self,path):
        self.path=path;self.fs=100;self.seconds=200
        self.native={'EEG Fpz-Cz':(100,'uV'),'EEG Pz-Oz':(100,'uV')}
        self.start=datetime(2000,1,1)
    def chunk(self,t):
        x=20*np.sin(2*np.pi*2*np.arange(100)/100)
        return np.array([x,x]),None,None
    def close(self): pass
class Context:
    def step(self,t,x):
        return dict(label=None,score=None,end=None,status='collecting',model='fixture')

def test_integrated_frame_no_early_cue():
    with patch.object(rs,'Recording',Fixture),patch.object(rs,'load_stage_context',return_value=(Context(),{'version':'v2','sha256':'fixture'})):
        s=rs.ResearchSession(Path('fixture'),0)
        try:
            for _ in range(35):
                e=s.tick(); assert e['cue'] is None
                assert 'micro' in e and 'policy' in e and 'legacy' in e
                assert e['disturbance']['cue'] is None
                assert e['sleep_stage']['label'] is None
            assert 'raw' not in s.rows[-1]['channels'][0]
        finally: s.close()

def test_research_websocket_and_export():
    with tempfile.TemporaryDirectory() as d,patch.object(rs,'Recording',Fixture),patch.object(rs,'load_stage_context',return_value=(Context(),{'version':'v2','sha256':'fixture'})),patch('somni_finish.run.REPORTS',Path(d)),patch.object(api,'records',return_value={'fixture':Path('fixture')}),patch.object(api,'reference',side_effect=FileNotFoundError('no reference')):
        with TestClient(api.app) as client:
            assert client.get('/research').status_code==200
            assert client.get('/research.js').status_code==200
            assert client.get('/research/metrics').status_code==200
            with client.websocket_connect('/research/ws') as ws:
                ws.send_json(dict(cmd='start',record='fixture',start=10,speed=10,model='v2'))
                start=ws.receive_json();assert start['type']=='start' and start['reference_error']
                frame=ws.receive_json();assert frame['type']=='frame' and frame['cue'] is None
                def until(kind):
                    for _ in range(30):
                        m=ws.receive_json()
                        if m['type']==kind:return m
                        assert m['type']=='frame',m
                    raise AssertionError('Missing '+kind)
                ws.send_json(dict(cmd='pause'));until('paused')
                ws.send_json(dict(cmd='resume'));until('resumed')
                assert ws.receive_json()['type']=='frame'
                ws.send_json(dict(cmd='stop')); saved=until('saved')
                folder=Path(d)/saved['id']; assert (folder/'session.csv').is_file()
                doc=json.loads((folder/'session.json').read_text())
                assert doc['config']['research']['model']['version']=='v2'
                assert doc['updates'][0]['policy']['cue'] is None
