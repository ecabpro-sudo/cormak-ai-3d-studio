import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extension"))
from asset_format import check_asset, check_glb
from cloud import CloudError, read_reference, safe_download_url
from tempfile import TemporaryDirectory


def model(manifest):
    raw = json.dumps(manifest).encode()
    raw += b" " * (-len(raw) % 4)
    return struct.pack("<4sIII4s", b"glTF", 2, 20 + len(raw), len(raw), b"JSON") + raw


class MediaTests(unittest.TestCase):
    def test_self_contained_glb(self):
        check_glb(model({"asset": {"version": "2.0"}, "buffers": []}))

    def test_external_gltf_uris_and_invalid_headers_are_rejected(self):
        for key, uri in [("images", "file:///private/image.png"), ("buffers", "../data.bin")]:
            with self.subTest(uri=uri), self.assertRaises(ValueError):
                check_glb(model({key: [{"uri": uri}]}))
        with self.assertRaises(ValueError):
            check_glb(model({})[:-2])

    def test_video_magic(self):
        check_asset(b"1234ftyp12345678", "video/mp4")
        with self.assertRaises(ValueError):
            check_asset(b"1234mdat12345678", "video/mp4")

    def test_local_blend_cannot_be_a_reference(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "scene.blend"
            path.write_bytes(b"BLENDER")
            with self.assertRaises(CloudError):
                read_reference(path)

    def test_download_url_uses_signed_cormak_storage(self):
        uuid = "00000000-0000-4000-8000-000000000000"
        path = f"/storage/v1/object/sign/developer-studio/{uuid}/{uuid}?token=test"
        good = "https://abcdefghijklmnopqrst.supabase.co" + path
        self.assertEqual(good, safe_download_url(good))
        for host in ("http://abcdefghijklmnopqrst.supabase.co", "https://127.0.0.1",
                     "https://cormak.app@abc.supabase.co", "https://abcdefghijklmnopqrst.supabase.co:444"):
            with self.subTest(host=host), self.assertRaises(CloudError):
                safe_download_url(host + path)


if __name__ == "__main__":
    unittest.main()
