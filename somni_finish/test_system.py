import csv,json,tempfile,unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
import numpy as np
from scipy.signal import sosfilt,sosfilt_zi
from fastapi.testclient import TestClient
from .data import settings,ROOT,config,records,reference,Recording,CHANNELS
from .engine import Engine,Channel,spectrum
from .arousal import match
from .run import Session
from .server import app

class Fixture:
    """Synthetic engineering signal used only in tests."""
    def __init__(self,path):
        self.path=path;self.fs=100;self.seconds=200
        self.native={n:(100,"uV") for n in CHANNELS}
        self.start=datetime(2000,1,1)
    def chunk(self,t):
        x=np.sin(2*np.pi*2*np.arange(100)/100)*10
        return np.array([x,x]),None,None
    def close(self):pass

class Engineering(unittest.TestCase):
    def test_power(self):
        x=10*np.sin(2*np.pi*2*np.arange(500)/100)
        a,r,f,p=spectrum(x,100,2)
        self.assertAlmostEqual(a["delta"],50,places=4)
        self.assertGreater(r["delta"],.99)
        self.assertEqual(f[1],.5)
    def test_filter_continuity(self):
        c=Channel(settings(),100)
        x=np.random.default_rng(4).normal(size=500)
        for part in np.split(x,5): c.update(part,None,None,None)
        truth,_=sosfilt(c.sos,x,zi=sosfilt_zi(c.sos)*x[0])
        np.testing.assert_allclose(np.concatenate(c.filtered),truth)
        self.assertEqual(len(np.concatenate(c.raw)),500)
    def test_rejection(self):
        c=Channel(settings(),100)
        for _ in range(10):e=c.update(np.zeros(100),None,None,None)
        self.assertIn("flatline",e["quality"])
        self.assertEqual(len(c.history),0)
        self.assertEqual(c.update(np.full(100,np.nan),None,None,None)["quality"],"invalid samples")
    def test_adaptation_and_cooldown(self):
        e=Engine(settings())
        x,eye,emg=Fixture(Path("fixture")).chunk(0)
        events=[e.update(t,x) for t in range(1,90)]
        self.assertEqual(sum(a["channels"][0]["state"]=="calibrating" for a in events),20)
        times=[a["time"] for a in events if a["cue"]]
        self.assertGreaterEqual(len(times),2)
        self.assertGreaterEqual(min(np.diff(times)),30)
        self.assertEqual(events[-1]["channels"][0]["delta_threshold"],.7)
    def test_disturbance(self):
        c=Channel(settings(),100)
        c.history.extend([np.array([.6,.1,.1,.12,.08,.01])]*20)
        for _ in range(6): c.update(np.sin(np.arange(100)),None,None,None)
        c.context=15
        r=dict(zip(("delta","theta","alpha","sigma","beta","gamma"),(.2,.12,.12,.09,.22,.08)))
        with patch("somni_finish.engine.spectrum",return_value=(r,r,[],[])):
            for _ in range(4):
                event=c.update(np.sin(np.arange(100)),None,None,None)
        self.assertEqual(event["state"],"disturbance")
        self.assertEqual(len(c.history),20)
    def test_multi_channel_and_conflict(self):
        e=Engine(settings())
        x=np.zeros((2,100))
        a=dict(quality="ok",state="delta")
        with patch.object(e.ch[0],"update",return_value=a),patch.object(e.ch[1],"update",return_value=dict(a,state="stable")):
            self.assertEqual(e.update(1,x)["reason"],"channel disagreement")
            e.c["strict"]=False
            self.assertEqual(e.update(2,x)["cue"],"delta")
        with patch.object(e.ch[0],"update",return_value=a),patch.object(e.ch[1],"update",return_value=dict(a,state="sigma")):
            self.assertEqual(e.update(100,x)["reason"],"uncertain")
    def test_event_matching(self):
        r=match([10,50],[9,12,52],5,3600)
        self.assertEqual((r["matches"],r["FP"],r["FN"]),(2,1,0))
    def test_export(self):
        with tempfile.TemporaryDirectory() as d,patch("somni_finish.run.Recording",Fixture),patch("somni_finish.run.REPORTS",Path(d)):
            s=Session(Path("synthetic"),10)
            for _ in range(20):s.tick()
            s.save()
            f=Path(d)/s.id
            with (f/"session.csv").open() as stream:self.assertEqual(len(list(csv.DictReader(stream))),40)
            self.assertEqual(json.loads((f/"session.json").read_text())["summary"]["updates"],20)
            s.close()
    def test_websocket(self):
        with tempfile.TemporaryDirectory() as d,patch("somni_finish.run.Recording",Fixture),patch("somni_finish.run.REPORTS",Path(d)),patch("somni_finish.server.records",return_value={"fixture":Path("fixture")}),patch("somni_finish.server.reference",return_value=[]):
            with TestClient(app).websocket_connect("/ws") as ws:
                ws.send_json(dict(cmd="start",record="fixture",start=10,speed=10))
                self.assertEqual(ws.receive_json()["type"],"start")
                self.assertEqual(ws.receive_json()["time"],11)
                ws.send_json(dict(cmd="stop"))
                for _ in range(20):
                    message = ws.receive_json()
                    if message["type"] == "saved":
                        break
                    self.assertEqual(message["type"], "frame")
                else:
                    self.fail("Stop acknowledgement not received")

                folder = Path(d) / message["id"]
                self.assertTrue((folder / "session.json").is_file())
                self.assertTrue((folder / "session.csv").is_file())
                self.assertGreaterEqual(message["summary"]["updates"], 1)
                self.assertLess(message["summary"]["updates"], 190)

@unittest.skipUnless((ROOT/"config.json").is_file(),"Local genuine recording required")
class LocalEDF(unittest.TestCase):
    def test_genuine_record(self):
        path=records()[Path(config()["recording"]).name]
        r=Recording(path)
        try:
            self.assertEqual(r.fs,100)
            self.assertEqual(r.chunk(0)[0].shape,(2,100))
            self.assertTrue(any(a<r.seconds and b>0 for a,b,_ in reference(path)))
        finally:r.close()
