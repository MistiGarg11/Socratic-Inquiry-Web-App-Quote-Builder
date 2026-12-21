"""Run every test against a throw-away SQLite file, never the real data/app.db."""
import os
import tempfile

os.environ["GIZ_DB"] = os.path.join(tempfile.mkdtemp(prefix="giz_test_"), "test.db")
