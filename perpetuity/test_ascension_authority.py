"""Authority/transport contracts; no real production credentials."""
import sys,unittest
from unittest.mock import patch
import engine,verify as v
class AuthorityTests(unittest.TestCase):
    def test_redirects(self):
        for url in ("https://api.github.com/repos/x","https://release-assets.githubusercontent.com/a","https://a.blob.core.windows.net/b"):
            self.assertTrue(engine.allowed(url))
        for url in ("http://api.github.com/x","https://api.github.com.evil.test/a","https://token@api.github.com/a","https://api.github.com:444/a","https://api.github.com/a#secret"):
            self.assertFalse(engine.allowed(url))
    def test_production_release_metadata(self):
        m=dict(commit="a"*40,tree="b"*40,delivery=dict(release_id=7,tag="approved-1",name="naroth.zip"),bundle=dict(asset_id=8,size=3,sha256=v.sha(b"abc")))
        release=dict(id=7,tag_name="approved-1",draft=False,prerelease=False,assets=[dict(id=8,name="naroth.zip",size=3,digest="sha256:"+v.sha(b"abc"),state="uploaded")])
        replies={"releases/7":release,"git/ref/tags/approved-1":{"object":{"type":"commit","sha":m["commit"]}},"git/commits/"+m["commit"]:{"sha":m["commit"],"tree":{"sha":m["tree"]}}}
        with patch.object(engine,"meta",side_effect=lambda p:replies[p]),patch.object(engine,"fetch",return_value=b"abc") as fetch:
            self.assertEqual(engine.release_bytes(m),b"abc");fetch.assert_called_once_with("releases/assets/8",3,"application/octet-stream")
            release["draft"]=True
            with self.assertRaises(ValueError):engine.release_bytes(m)
            release["draft"]=False;release["assets"][0]["digest"]="sha256:"+"0"*64
            with self.assertRaises(ValueError):engine.release_bytes(m)
if __name__=="__main__":unittest.main()
