from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from nba_platform.bootstrap import create_database
from nba_platform.config import load_config
from nba_platform.prop_models import load_suite
from nba_platform.storage import connect


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'clean.sqlite'
        self.config = dict(load_config(), database=str(self.path))
        create_database(self.config)

    def test_bootstrap_preserves_versions_and_relative_paths(self):
        with connect(self.path, readonly=True) as db:
            models = db.execute('SELECT model_version,model_path FROM model_registry WHERE active=1').fetchall()
            active = db.execute('SELECT DISTINCT model_version,artifact_path FROM prop_model_registry WHERE active=1').fetchall()
            count = db.execute('SELECT COUNT(*) FROM players').fetchone()[0]
        self.assertEqual([tuple(row) for row in models], [('pregame_v3', 'models/best_points_model_v3.joblib')])
        self.assertEqual([tuple(row) for row in active],
                         [('props_v1_20261112', 'models/props/props_v1_20261112/suite.joblib')])
        self.assertEqual(count, 0)
        suite, row = load_suite(self.config, 'points')
        self.assertEqual(suite.version, row['model_version'])

    def test_missing_legacy_absolute_path_resolves_by_version_and_hash(self):
        with connect(self.path) as db:
            db.execute("UPDATE prop_model_registry SET artifact_path='/unavailable/legacy/suite.joblib' WHERE active=1")
        suite, _ = load_suite(self.config, 'points')
        self.assertEqual(suite.version, 'props_v1_20261112')
        with connect(self.path) as db:
            db.execute("UPDATE prop_model_registry SET artifact_sha256='invalid' WHERE active=1")
        with self.assertRaisesRegex(ValueError, 'fingerprint mismatch'):
            load_suite(self.config, 'points')

    def test_repeated_bootstrap_leaves_database_untouched(self):
        checksum = sha256(self.path.read_bytes()).digest()
        with self.assertRaises(FileExistsError):
            create_database(self.config, demo=True)
        self.assertEqual(sha256(self.path.read_bytes()).digest(), checksum)
