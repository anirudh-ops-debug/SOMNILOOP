"""Offline tests for the cloud EDF download and integrity fallback."""
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from . import bootstrap

class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.target=Path(self.temp.name)/'demo.edf'
        self.data=b'verified-demo-edf'
        self.meta={'bytes':len(self.data),'sha256':hashlib.sha256(self.data).hexdigest()}

    def download(self):
        bootstrap.download_recording(self.target.name,self.meta,self.target)

    def test_502_falls_back_to_s3(self):
        error=HTTPError('https://physionet.org/',502,'Bad Gateway',None,None)
        with patch.object(bootstrap.urllib.request,'urlopen',side_effect=[error,io.BytesIO(self.data)]) as get:
            self.download()
        self.assertEqual(self.target.read_bytes(),self.data)
        self.assertEqual(get.call_args_list[1].args[0],bootstrap.MIRRORS[1]+self.target.name)

    def test_invalid_hash_rejected_before_retry(self):
        with patch.object(bootstrap.urllib.request,'urlopen',side_effect=[io.BytesIO(b'x'*len(self.data)),io.BytesIO(self.data)]):
            self.download()
        self.assertEqual(self.target.read_bytes(),self.data)
        self.assertFalse(self.target.with_suffix('.part').exists())

    def test_verified_cache_avoids_network(self):
        self.target.write_bytes(self.data)
        with patch.object(bootstrap.urllib.request,'urlopen') as get:
            self.download()
        get.assert_not_called()

    def test_retry_all_sources_and_discard_invalid_downloads(self):
        with patch.object(bootstrap.urllib.request,'urlopen',side_effect=lambda *a,**kw: io.BytesIO(b'bad')) as get, patch.object(bootstrap.time,'sleep') as sleep:
            with self.assertRaises(RuntimeError):
                self.download()
        self.assertEqual(get.call_count,6)
        self.assertEqual(sleep.call_count,2)
        self.assertFalse(self.target.exists())
        self.assertFalse(self.target.with_suffix('.part').exists())

if __name__=='__main__':
    unittest.main()
