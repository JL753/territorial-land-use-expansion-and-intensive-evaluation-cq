from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.analysis.checkpoints import deserialize_window, merge_windows, serialize_window, window_checkpoint_key
from apps.analysis.expansion import WindowScope, aggregate_window, expansion_metrics
from apps.analysis.grid import aligned_grid, iter_windows
from apps.analysis.tests.fixtures import hand_counted_pair, one_cell_halo
from apps.jobs import worker
from apps.jobs.models import Job


class WindowResumeTests(TestCase):
    def setUp(self):
        self.grid = aligned_grid((0, 0, 90, 90))
        self.scope = WindowScope("fixture-run", 2015, 2020, self.grid.fingerprint, 8)
        self.early, self.late = hand_counted_pair()
        self.owners = np.array([[1, 1, 2], [1, 1, 2], [2, 2, 2]])
        self.parts = list(iter_windows(self.grid, block_size=2))

    def tally(self, part, late=None):
        col, row, width, height = part.core.flatten()
        core = np.s_[row:row + height, col:col + width]
        return aggregate_window(self.scope, part, self.owners[core], one_cell_halo(self.early, part.core),
                                (self.late if late is None else late)[core])

    def test_two_dimensional_chunk_aggregation_matches_single_core(self):
        expected = self.tally(next(iter_windows(self.grid))).counties
        actual = merge_windows(self.scope, self.grid, map(self.tally, self.parts), block_size=2)
        self.assertEqual(actual, expected)
        for owner in expected:
            area = 0.01
            self.assertEqual(expansion_metrics(actual[owner], self.grid, area, 5),
                             expansion_metrics(expected[owner], self.grid, area, 5))

    def test_window_encoding_is_canonical_and_roundtrips_all_counts(self):
        aggregate = self.tally(next(iter_windows(self.grid)))
        reordered = replace(aggregate, counties=dict(reversed(tuple(aggregate.counties.items()))))
        encoded = serialize_window(aggregate)
        self.assertEqual(encoded, serialize_window(reordered))
        self.assertEqual(aggregate, deserialize_window(encoded))
        self.assertEqual(encoded, serialize_window(deserialize_window(encoded)))

    def test_checkpoint_identity_distinguishes_run_interval_grid_and_layout(self):
        part = self.parts[0]
        key = window_checkpoint_key(self.scope, part)
        self.assertEqual(len(key), 64)
        for scope in (replace(self.scope, run_id="other"), replace(self.scope, end_year=2022),
                      replace(self.scope, grid_fingerprint="0" * 64), replace(self.scope, built_class=0)):
            self.assertNotEqual(window_checkpoint_key(scope, part), key)
        self.assertNotEqual(window_checkpoint_key(self.scope, next(iter_windows(self.grid))), key)

    def test_conflicting_claim_for_same_window_is_not_summed_or_arbitrarily_selected(self):
        partials = [self.tally(part) for part in self.parts]
        different = self.tally(self.parts[0], late=np.zeros_like(self.late))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            merge_windows(self.scope, self.grid, [*partials, different], block_size=2)

    def test_partial_or_wrong_partition_cannot_publish(self):
        partials = [self.tally(part) for part in self.parts]
        with self.assertRaisesRegex(ValueError, "missing"):
            merge_windows(self.scope, self.grid, partials[:-1], block_size=2)
        with self.assertRaisesRegex(ValueError, "partition"):
            merge_windows(self.scope, self.grid, [self.tally(next(iter_windows(self.grid)))], block_size=2)
        with self.assertRaisesRegex(ValueError, "scope"):
            merge_windows(replace(self.scope, end_year=2022), self.grid, partials, block_size=2)

    def test_inconsistent_matrix_margins_are_rejected_before_persistence(self):
        aggregate = self.tally(self.parts[0])
        counts = aggregate.counties[1]
        corrupted = replace(counts, pair=replace(counts.pair, start=counts.pair.start + 1))
        with self.assertRaisesRegex(ValueError, "transition"):
            serialize_window(replace(aggregate, counties={1: corrupted}))

    def test_real_job_checkpoint_retry_reads_saved_artifact_without_double_counting(self):
        job = Job.objects.create(kind="analysis.fixture", owner=get_user_model().objects.create_user(username="fixture"))
        now = datetime(2020, 1, 1, tzinfo=UTC)
        token = worker.claim(job.pk, now)
        processed = []
        with TemporaryDirectory() as storage:
            def persist(part):
                processed.append(part.index)
                payload = serialize_window(self.tally(part))
                digest = sha256(payload).hexdigest()
                filename = f"{digest}.json"
                (Path(storage) / filename).write_bytes(payload)
                return worker.record_checkpoint(job, window_checkpoint_key(self.scope, part), digest=digest,
                                                artifact_ref=filename)

            initial = persist(self.parts[0])
            again = worker.record_checkpoint(job, initial.window_key, digest=initial.digest,
                                             artifact_ref=initial.artifact_ref)
            self.assertEqual(again.pk, initial.pk)
            self.assertTrue(worker.fail(job.pk, token, "fixture_interruption", "fixture interruption", now))
            self.assertTrue(worker.requeue(job.pk))
            token = worker.claim(job.pk, now)
            done = worker.checkpoint_keys(job)
            for part in self.parts:
                if window_checkpoint_key(self.scope, part) not in done:
                    persist(part)
            artifacts = []
            for checkpoint in job.checkpoints.order_by("-created_at"):
                artifact = (Path(storage) / checkpoint.artifact_ref).read_bytes()
                self.assertEqual(sha256(artifact).hexdigest(), checkpoint.digest)
                artifacts.append(deserialize_window(artifact))
            resumed = merge_windows(self.scope, self.grid, [*artifacts, artifacts[0]], block_size=2)
        self.assertTrue(worker.finish(job.pk, token, {"counties": len(resumed)}, now))
        self.assertEqual(processed, [0, 1, 2, 3])
        self.assertEqual(job.checkpoints.count(), 4)
        self.assertEqual(resumed, self.tally(next(iter_windows(self.grid))).counties)
