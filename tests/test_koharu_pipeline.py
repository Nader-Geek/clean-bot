import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from app.services.koharu_pipeline import KoharuPipeline


class KoharuTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.page = self.root / 'source.png'
        Image.new('RGB', (12, 12), 'white').save(self.page)
        self.binary = self.root / 'adapter'
        self.binary.touch()
        self.binary.chmod(0o700)
        self.pipeline = KoharuPipeline(str(self.binary))

    def run_job(self, stages=None):
        return self.pipeline.process([self.page], str(self.root), stages)

    def test_missing_binary(self):
        self.binary.unlink()
        with self.assertRaisesRegex(RuntimeError, 'not installed'):
            self.run_job()

    def test_invalid_stages(self):
        for stages in ([], ['shell']):
            with self.assertRaises(ValueError):
                self.run_job(stages)

    @patch('app.services.koharu_pipeline.subprocess.run')
    def test_manifest_and_output(self, run):
        def execute(args, **kwargs):
            data = json.loads(Path(args[1]).read_text())
            self.assertEqual(data['stages'], ['detect', 'inpaint'])
            self.assertEqual(data['pages'], [str(self.page)])
            output = Path(data['output'])
            output.mkdir()
            Image.new('RGB', (12, 12)).save(output / '001.png')
            return subprocess.CompletedProcess(args, 0)
        run.side_effect = execute
        outputs = self.run_job()
        self.assertTrue(Path(outputs[0]).is_file())
        self.assertEqual(list(self.root.glob('koharu-*/job.json')), [])

    @patch('app.services.koharu_pipeline.subprocess.run')
    def test_no_partial_delivery(self, run):
        run.return_value = subprocess.CompletedProcess([], 0)
        with self.assertRaisesRegex(RuntimeError, 'every page'):
            self.run_job()

    @patch('app.services.koharu_pipeline.subprocess.run')
    def test_native_error(self, run):
        run.return_value = subprocess.CompletedProcess([], 2)
        with self.assertRaisesRegex(RuntimeError, 'exit 2'):
            self.run_job()

    @patch('app.services.koharu_pipeline.subprocess.run')
    def test_timeout(self, run):
        run.side_effect = subprocess.TimeoutExpired('adapter', 1)
        with self.assertRaisesRegex(RuntimeError, 'timed out'):
            self.run_job()


if __name__ == '__main__':
    unittest.main()
