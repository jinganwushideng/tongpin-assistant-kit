"""Offline checks for embedded lexicon extraction and old Full releases."""
import hashlib
import subprocess
import contextlib
import io
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path

from build import embedded_terms, restore_terms, publish_backend

class EmbeddedTermsTest(unittest.TestCase):
    text = b'DL-01\tDeadlock\tA\tB\nDL-02\tDeadlock\tC\tD\n'
    spec = dict(bytes=len(text), rows=2, sha256=hashlib.sha256(text).hexdigest())
    marker = len(text).to_bytes(4, 'little')
    exe = b'prefix' + marker + bytes(len(text)) + marker + text + b'tail'

    def test_looks_past_other_resources_of_same_length(self):
        self.assertEqual(embedded_terms(self.exe, self.spec), self.text)

    def test_rejects_broken_or_ambiguous_inputs(self):
        for data, spec in [(self.exe[:-6], self.spec), (self.exe*2, self.spec),
                           (self.text, self.spec), (self.exe, dict(self.spec, rows=3)),
                           (self.exe, dict(self.spec, bytes=-1)),
                           (self.exe, dict(self.spec, sha256='a'*64))]:
            with self.subTest(size=len(data), spec=spec), self.assertRaises(ValueError):
                embedded_terms(data, spec)

    def test_restores_only_verified_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            source = project/'full.zip'
            name = 'DeadlockTranslate.exe'
            with zipfile.ZipFile(source, 'w') as z:
                z.writestr('DeadlockTranslate-1.2.3/'+name, self.exe)
            item = dict(file=name, bytes=len(self.exe), sha256='0'*64)
            meta = dict(chatTerms=self.spec, files=[item])
            with self.assertRaises(ValueError):
                restore_terms(source, '1.2.3', project, meta)
            item['sha256'] = hashlib.sha256(self.exe).hexdigest()
            self.assertEqual(restore_terms(source, '1.2.3', project, meta), self.spec)
            self.assertEqual((project/'artifacts/chat/MessageTerms.tsv').read_bytes(), self.text)

    def test_legacy_without_lexicon_and_missing_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csproj = root/'src/Bridge/Bridge.csproj'
            csproj.parent.mkdir(parents=True)
            csproj.write_text('<Project/>', encoding='utf8')
            self.assertIsNone(restore_terms(None, '1.2.3', root, {}))
            csproj.write_text('<Project>MessageTerms.tsv</Project>', encoding='utf8')
            with self.assertRaises(ValueError):
                restore_terms(None, '1.2.3', root, {})

class PublishTests(unittest.TestCase):
    @patch('build.time.sleep')
    @patch('build.subprocess.run')
    def test_wait_for_windows_file_sharing_only(self, run, sleep):
        cmd = ['dotnet', 'publish']
        run.side_effect = [subprocess.CompletedProcess(cmd, 1, b'IOException 0x80070020'),
                           subprocess.CompletedProcess(cmd, 0, b'')]
        with contextlib.redirect_stdout(io.StringIO()):
            publish_backend(Path.cwd(), cmd)
        self.assertEqual(run.call_count, 2)
        sleep.assert_called_once_with(2)
        run.reset_mock()
        run.side_effect = [subprocess.CompletedProcess(cmd, 1, b'error CS1001')]
        with self.assertRaises(subprocess.CalledProcessError), contextlib.redirect_stdout(io.StringIO()):
            publish_backend(Path.cwd(), cmd)
        self.assertEqual(run.call_count, 1)

if __name__ == '__main__':
    unittest.main()
