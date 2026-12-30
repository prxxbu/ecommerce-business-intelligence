from pathlib import Path
import tempfile
import unittest

from src.cloud_job import process
from src.generate_data import generate


class MockS3:
    def __init__(self, raw):
        self.raw, self.keys = raw, []
    def download_file(self, bucket, key, destination):
        Path(destination).write_bytes((self.raw / key.split("/")[-1]).read_bytes())
    def upload_file(self, path, bucket, key):
        assert Path(path).is_file()
        self.keys.append(key)
    def put_object(self, **kwargs):
        self.keys.append(kwargs["Key"])


class CloudTest(unittest.TestCase):
    def test_complete_manifest_is_uploaded_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            generate(raw)
            client = MockS3(raw)
            result = process(client, "test-bucket", "raw", "curated", "test-run")
            self.assertEqual(result["metrics"]["rejected_lines"], 5)
            self.assertEqual(len(client.keys), 7)
            self.assertEqual(client.keys[-1], "curated/test-run/manifest.json")
            self.assertIn("curated/test-run/fact_order_line/data.csv", client.keys)

    def test_reject_bad_run_id(self):
        with self.assertRaises(ValueError):
            process(None, "bucket", "raw", "curated", "../escape")


if __name__ == "__main__":
    unittest.main()
