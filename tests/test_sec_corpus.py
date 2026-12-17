"""Verify that the default corpus build uses only the bundled notes."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from teachme import sec_corpus
from teachme.prompting import format_passages
from teachme.velocity_practice import find_velocity_evidence

CORPUS = Path(__file__).resolve().parents[1] / "data" / "sec-g3-2027"


class CorpusBuildTests(TestCase):
    def test_default_build_ignores_cached_external_files(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for filename in ("curriculum.json", "starter-notes.json"):
                copyfile(CORPUS / filename, root / filename)
            (root / "K323_y27_sy.pdf").write_text("Must not be read.", encoding="utf-8")
            (root / "o-level-physics.html").write_text("Must not be read.", encoding="utf-8")
            with (
                patch("sys.argv", ["sec_corpus", directory]),
                patch.object(sec_corpus, "initialize"),
                patch.object(sec_corpus, "SentenceTransformer"),
                patch.object(sec_corpus, "import_collection") as save,
                patch.object(sec_corpus, "syllabus_passages") as syllabus,
                patch.object(sec_corpus, "revision_passages") as revision,
                redirect_stdout(StringIO()),
            ):
                sec_corpus.main()

        syllabus.assert_not_called()
        revision.assert_not_called()
        self.assertEqual(save.call_count, 5)
        passages = [chunk for call in save.call_args_list for chunk in call.args[2]]
        self.assertTrue(all(chunk["source"].startswith("TeachMe starter notes (") for chunk in passages))
        self.assertEqual(len({(chunk["source"], chunk["chapter"]) for chunk in passages}), 45)
        kinematics = [chunk for chunk in passages if chunk["source"] == "TeachMe starter notes (K323 02)"]
        self.assertIsNotNone(find_velocity_evidence(format_passages(kinematics)))

    def test_obsolete_download_flag_exits_before_opening_database(self) -> None:
        with (
            patch("sys.argv", ["sec_corpus", str(CORPUS), "--download"]),
            patch.object(sec_corpus, "initialize") as initialize,
            redirect_stderr(StringIO()),
            self.assertRaises(SystemExit) as exit_status,
        ):
            sec_corpus.main()

        self.assertEqual(exit_status.exception.code, 2)
        initialize.assert_not_called()
