"""Check that a syllabus-note refresh preserves other indexed sources."""

import os
from unittest import TestCase, skipUnless
from uuid import uuid4

import numpy as np

from teachme.postgres_store import (
    DIMENSIONS,
    database,
    import_collection,
    refresh_starter_passages,
)


@skipUnless(os.getenv("TEACHME_TEST_POSTGRES") == "1", "Set TEACHME_TEST_POSTGRES=1 for PostgreSQL integration.")
class StarterRefreshTests(TestCase):
    def test_refresh_preserves_other_sources_and_is_idempotent(self) -> None:
        collection = f"sec-2027-test-{uuid4()}"
        prefix = "TeachMe starter notes (TEST "
        original = {"source": "existing-material.pdf", "page": 3, "text": "Existing content.", "chapter": "01"}
        starter = {"source": f"{prefix}01)", "page": None, "text": "Old notes.", "chapter": "01"}
        replacement = {**starter, "text": "Updated notes."}
        vectors = np.eye(2, DIMENSIONS, dtype=np.float32)
        self.addCleanup(self.delete_collection, collection)
        import_collection(collection, "test-model", [original, starter], vectors)

        for _ in range(2):
            self.assertEqual(refresh_starter_passages(collection, "test-model", prefix, [replacement], vectors[1:]), 1)
        self.assertEqual(import_collection(collection, "test-model", [original, replacement], vectors), 2)
        with database() as connection:
            retained = connection.execute(
                "SELECT source, page, text FROM teachme_chunks WHERE collection = %s ORDER BY position", (collection,),
            ).fetchall()
        self.assertEqual(retained, [(original["source"], 3, original["text"]), (starter["source"], None, "Updated notes.")])

    def delete_collection(self, collection: str) -> None:
        with database() as connection:
            connection.execute("DELETE FROM teachme_chunks WHERE collection = %s", (collection,))
            connection.execute("DELETE FROM teachme_collections WHERE name = %s", (collection,))
