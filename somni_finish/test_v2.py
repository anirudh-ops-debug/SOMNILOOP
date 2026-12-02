"""V2 transport and API tests; synthetic data, never clinical validation."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from .test_system import Fixture
from . import v2_server as v2


def test_v2_assets_and_inventory():
    with TestClient(v2.app) as client:
        assert client.get('/v2').status_code == 200
        assert 'SomniLoop' in client.get('/v2').text
        assert client.get('/v2.js').status_code == 200
        assert client.get('/v2.css').status_code == 200
        with patch.object(v2, 'records', return_value={'fixture': Path('fixture')}), patch.object(v2, 'config', return_value={'recording': 'fixture'}):
            result = client.get('/v2/status').json()
            assert result['names'] == ['fixture']
            assert result['default'] == 'fixture'
        with patch.object(v2, 'records', side_effect=FileNotFoundError('Missing recording')):
            result = client.get('/v2/status').json()
            assert result['names'] == [] and 'Missing recording' in result['error']


def test_v2_metrics_missing_and_present():
    with tempfile.TemporaryDirectory() as folder, patch.object(v2, 'DIR', Path(folder)), TestClient(v2.app) as client:
        assert client.get('/v2/metrics').json()['report'] is None
        report = {'training_subject': '01', 'evaluation_subject': '02'}
        (Path(folder)/'evaluation.json').write_text(json.dumps(report))
        assert client.get('/v2/metrics').json()['report'] == report


def test_v2_stream_pause_resume_stop():
    with tempfile.TemporaryDirectory() as folder, patch('somni_finish.run.Recording', Fixture), patch('somni_finish.run.REPORTS', Path(folder)), patch.object(v2, 'records', return_value={'fixture': Path('fixture')}), patch.object(v2, 'reference', side_effect=FileNotFoundError('no expert annotation')):
        with TestClient(v2.app).websocket_connect('/v2/ws') as ws:
            ws.send_json(dict(cmd='start', record='fixture', start=10, speed=10))
            started = ws.receive_json()
            assert started['type'] == 'start'
            assert started['reference'] == [] and started['reference_error']
            assert started['fs'] == 100
            assert ws.receive_json()['time'] == 11
            def until(kind):
                for _ in range(30):
                    m = ws.receive_json()
                    if m['type'] == kind:
                        return m
                    assert m['type'] == 'frame', m
                raise AssertionError(f'Missing {kind} response')
            ws.send_json(dict(cmd='pause'))
            until('paused')
            ws.send_json(dict(cmd='resume'))
            until('resumed')
            assert ws.receive_json()['type'] == 'frame'
            ws.send_json(dict(cmd='stop'))
            saved = until('saved')
            assert saved['id'] == started['id']
            output = Path(folder)/saved['id']
            assert (output/'session.csv').is_file()
            assert json.loads((output/'session.json').read_text())['summary']['updates'] >= 2
