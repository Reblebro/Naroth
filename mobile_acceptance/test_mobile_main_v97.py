"""Independent Seth.Main integration contract tests; run outside candidate app tree.

These tests import the real trusted topics/waypoints implementation in CI. They
never run controller inference, arbitrary shell, Docker or generated code.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
MOBILE=ROOT/'ios-companion'
SOURCE=ROOT/'naroth' if (ROOT/'naroth').is_dir() else ROOT
sys.path.insert(0,str(SOURCE))
sys.path.insert(0,str(MOBILE))

class CanonicalWaypointRoundTrip(unittest.TestCase):
    def test_real_main_topics_roundtrip_and_dedup(self):
        if not (SOURCE/'topics.py').exists():
            self.skipTest('Requires full Seth.Main checkout; tested in GitHub CI')
        import topics
        import server
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            integration=home/'integration.json'
            db=home/'canonical-waypoints.sqlite'
            state=home/'experiments';state.mkdir()
            with mock.patch.object(server,'INTEGRATION_FILE',integration):
                result=server.configure_integration(SOURCE,state,db,False)
                self.assertEqual(result['waypoints'],'configured')
                digest=hashlib.sha256(b'verified independent canonical test observation').hexdigest()
                data={'state':'historical_receipt','controller':'v97','status':'no_reproduced_public_defect',
                      'backend':'mutation','active':False,'source':'self_evolve97'}
                first=server.mobile_waypoint('observe_self_development',digest,data)
                self.assertEqual(first['state'],'recorded',first)
                second=server.mobile_waypoint('observe_self_development',digest,data)
                self.assertEqual(second['checkpoint'],first['checkpoint'])
                self.assertEqual(second['knowledge'],first['knowledge'])
                record=topics.read_checkpoint(db,first['checkpoint'])
                self.assertEqual(record['topic'],'Seth.Mobile development')
                self.assertIn(first['knowledge'],record['knowledge'])
                note=topics.read_knowledge(db,first['knowledge'])
                self.assertEqual(json.loads(note['body'])['source_sha256'],digest)
                self.assertTrue(topics.verify(db)['ok'])

if __name__=='__main__':unittest.main()
