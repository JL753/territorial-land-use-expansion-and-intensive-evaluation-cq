from contextlib import closing
from io import BytesIO
from zipfile import ZipFile

from apps.analysis.tests.run_fixture import CODES, RUNS, AnalysisFixture


class ReportProjectionTests(AnalysisFixture):
    def setUp(self):
        super().setUp()
        self.prepare()

    def test_report_filters_apply_before_pagination_and_only_to_owned_runs(self):
        published = self.execute('expansion', self.expansion_params())
        detail = self.detail(published)
        # The only successful report is older than the entire first page of queued runs.
        for _ in range(21):
            self.assertEqual(self.create('expansion', self.expansion_params()).status_code, 202)
        filters = {'status': 'succeeded', 'kind': 'expansion', 'snapshot_id': self.snapshot_id,
                   'boundary_edition_id': self.edition_id, 'year': 2020, 'region_code': CODES[0],
                   'method_version': detail['method_version']}
        response = self.alice.get(RUNS, filters)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 1)
        self.assertIsNone(response.json()['next'])
        self.assertEqual([run['run_id'] for run in response.json()['results']], [published])
        self.assertEqual(self.bob.get(RUNS, filters).json()['count'], 0)
        for field, value in {'year': 2022, 'region_code': '500999', 'boundary_edition_id': 999,
                             'method_version': 'absent-method'}.items():
            with self.subTest(field=field):
                self.assertEqual(self.alice.get(RUNS, {**filters, field: value}).json()['count'], 0)

    def test_rejects_invalid_run_filters(self):
        for query in ({'status': 'invented'}, {'region_code': '1'}, {'year': 'NaN'},
                      {'boundary_edition_id': '0'}, {'method_version': 'x' * 65}):
            with self.subTest(query=query):
                self.assertEqual(self.alice.get(RUNS, query).status_code, 400)

    def test_zip_contains_only_the_same_registered_exports(self):
        run_id = self.execute('expansion', self.expansion_params())
        endpoint = f'{RUNS}/{run_id}/export'
        self.assertEqual(self.client.get(f'{endpoint}/zip').status_code, 401)
        self.assertNotEqual(self.bob.get(f'{endpoint}/zip').status_code, 200)
        pending = self.create('expansion', self.expansion_params()).json()['run_id']
        self.assertEqual(self.alice.get(f'{RUNS}/{pending}/export/zip').status_code, 409)
        with closing(self.alice.get(f'{endpoint}/zip')) as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'application/zip')
            self.assertIn('no-store', response['Cache-Control'])
            data = BytesIO(b''.join(response.streaming_content))
        with ZipFile(data) as bundled:
            self.assertEqual(set(bundled.namelist()), {'metrics.csv', 'metrics.geojson', 'report.md'})
            for name, fmt in (('metrics.csv', 'csv'), ('metrics.geojson', 'geojson'), ('report.md', 'report')):
                with closing(self.alice.get(f'{endpoint}/{fmt}')) as original:
                    self.assertEqual(bundled.read(name), b''.join(original.streaming_content))
