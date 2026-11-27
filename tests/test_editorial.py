import json

from tests.fixtures import FestivalTest, sample, scenario


class EditorialTests(FestivalTest):
    def test_five_rows(self):
        draft = sample()
        html = self.call('editor', '/revision', {
            'manuscript': 'river', 'rows': json.dumps(draft['rows'], ensure_ascii=False),
        }, status=201, form=True)
        self.assertIn('修订 1', html)
        proof = self.proof({'revision_id': 1})
        expected = [[10, 20, 40, 90], [110]]
        actual = [[row['line'] for row in page['rows']] for page in proof['pages']]
        self.assertEqual(actual, expected)
        self.assertEqual([page['number'] for page in proof['pages']], [1, 2])
        self.assertEqual([page['missing'] for page in proof['pages']], [[], []])
        html = self.call('editor', f'/proof?proof_id={proof["proof_id"]}')
        self.assertIn('签发所审校样', html)
        self.assertIn('上游记录 A10', html)
        html = self.call('editor', '/release', {'proof_id': proof['proof_id']}, status=201, form=True)
        self.assertIn('发行 1', html)
        bundle = self.call('editor', '/api/release?release_id=1')
        downstream = [page['rows'] for page in bundle['pages']]
        downstream_expected = [draft['rows'][:4], draft['rows'][4:]]
        self.assertEqual([page['rows'] for page in proof['pages']], downstream_expected)
        self.assertEqual(downstream, downstream_expected)
        scenario('v1', draft, expected, actual, downstream_expected, downstream,
                 ['texts/import_lines.py', 'proofs/paginate.py', 'releases/bundles.py', 'releases/approve.py'],
                 '按样例录入次序手数 4+1，并逐行与原录入的原译文和出处核对。')

    def test_invalid_revision(self):
        initial = self.revision()
        for rows in ([], [sample()['rows'][0], sample()['rows'][0]]):
            with self.subTest(rows=rows):
                self.call('editor', '/api/revision', {'manuscript': 'river', 'rows': rows}, status=422)
        self.assertEqual(self.call('editor', '/api/revision?revision_id=1'), initial)
        self.assertEqual(self.revision()['revision_id'], 2)

    def test_repeat_proof(self):
        draft = sample()
        draft['rows'].reverse()
        revision = self.revision(draft)
        old = self.proof(revision)
        new = self.proof(revision, base_proof_id=old['proof_id'])
        self.assertNotEqual(old['proof_id'], new['proof_id'])
        self.assertEqual(old['pages'], new['pages'])
        self.assertEqual(new['comparison']['changes'], [])
        self.assertEqual([row['line'] for row in new['pages'][0]['rows']], [110, 90, 40, 20])
        self.assertEqual(new['pages'][1]['rows'][0]['line'], 10)

    def test_missing_translation(self):
        for absent in ('missing', None, '  \t'):
            with self.subTest(absent=absent):
                draft = sample()
                if absent == 'missing':
                    del draft['rows'][1]['translation']
                else:
                    draft['rows'][1]['translation'] = absent
                proof = self.proof(self.revision(draft))
                self.assertEqual(proof['pages'][0]['missing'], [20])
                self.assertEqual([row['line'] for row in proof['pages'][0]['rows']], [10, 20, 40, 90])
                row = proof['pages'][0]['rows'][1]
                self.assertIsNone(row['translation'])
                self.assertEqual(row['source'], draft['rows'][1]['source'])
                html = self.call('editor', f'/proof?proof_id={proof["proof_id"]}')
                self.assertIn('缺译', html)
                self.assertNotIn('签发所审校样', html)
                rejection = self.call('editor', '/api/release', {'proof_id': proof['proof_id']}, status=409)
                self.assertEqual(rejection['details']['missing'], [{'page': 1, 'lines': [20]}])
                self.assertEqual(self.call('editor', f'/api/proof?proof_id={proof["proof_id"]}'), proof)
        self.call('editor', '/api/release?release_id=1', status=404)
        self.assertEqual(self.issued_sample()['release_id'], 1)

    def test_release_after_revision(self):
        draft = sample()
        old = self.proof(self.revision(draft))
        original = self.release(old)
        draft['rows'][4]['original'] = '请靠近放映台落座。'
        draft['rows'][4]['source']['locator'] = '次日底稿 E110'
        revised = self.revision(draft)
        new = self.proof(revised, base_proof_id=old['proof_id'])
        self.assertEqual(new['comparison']['changes'], [{'page': 2, 'kind': 'changed', 'lines': [110]}])
        self.assertEqual(new['pages'][0], old['pages'][0])
        self.assertEqual(new['pages'][1]['rows'], [draft['rows'][4]])
        self.festival.stop('editor')
        self.festival.editor()
        self.assertEqual(self.call('editor', '/api/revision?revision_id=2'), revised)
        self.assertEqual(self.call('editor', '/api/proof?proof_id=2'), new)
        retrieved = self.call('editor', '/api/release?release_id=1')
        self.assertEqual(retrieved, original)
        self.assertEqual(retrieved['pages'][1]['rows'], [sample()['rows'][4]])
        self.assertEqual(self.release(old)['pages'], old['pages'])

    def test_provenance_delta(self):
        old = self.proof(self.revision())
        draft = sample()
        draft['rows'][1]['source']['locator'] = '核对后的访谈 B20'
        new = self.proof(self.revision(draft), base_proof_id=old['proof_id'])
        self.assertEqual(new['comparison']['changes'], [{'page': 1, 'kind': 'changed', 'lines': [20]}])
        self.assertEqual(new['pages'][0]['rows'][1]['original'], old['pages'][0]['rows'][1]['original'])
        short = sample()
        short['rows'].pop()
        shortened = self.proof(self.revision(short), base_proof_id=old['proof_id'])
        self.assertEqual(shortened['comparison']['changes'], [{'page': 2, 'kind': 'removed', 'lines': [110]}])
        extended = self.proof(self.revision(), base_proof_id=shortened['proof_id'])
        self.assertEqual(extended['comparison']['changes'], [{'page': 2, 'kind': 'added', 'lines': [110]}])

    def test_unknown_ids(self):
        for path in ('/api/revision?revision_id=99', '/api/proof?proof_id=99', '/api/release?release_id=99'):
            with self.subTest(path=path):
                self.call('editor', path, status=404)
        self.call('editor', '/api/proof', {'revision_id': 99}, status=404)
        revision = self.revision()
        self.call('editor', '/api/proof', {'revision_id': revision['revision_id'], 'base_proof_id': 99}, status=404)
        self.call('editor', '/api/release', {'proof_id': 99}, status=404)
        self.assertEqual(self.proof(revision)['proof_id'], 1)
