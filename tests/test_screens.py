import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.client import RemoteDisconnected

from tests.fixtures import FestivalTest, request, sample


class ScreenTests(FestivalTest):
    def setUp(self):
        super().setUp()
        self.bundle = self.issued_sample()
        self.festival.screen('main')
        self.festival.screen('side')
        self.main_loaded = self.load('main', self.bundle, 'original')
        self.side_loaded = self.load('side', self.bundle, 'translation')

    def test_independent_display(self):
        self.assertEqual(self.main_loaded['frame']['kind'], 'black')
        self.assertEqual(self.side_loaded['frame']['kind'], 'black')
        self.assertEqual(self.main_loaded['available_pages'], [1, 2])
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 0)
        html = self.call('main', '/display', {
            'operation_id': 'main-first', 'release_id': self.bundle['release_id'], 'page': 1,
        }, form=True)
        self.assertIn('河埠口灯亮了。', html)
        left = self.call('main', '/api/receipt?operation_id=main-first')
        side = self.show('side', 'side-first', self.bundle, 2)
        self.assertEqual((left['sequence'], side['sequence']), (1, 1))
        self.assertEqual((left['screen'], side['screen']), ('main', 'side'))
        self.assertEqual(left['frame']['column'], 'original')
        self.assertEqual(side['frame']['column'], 'translation')
        self.assertEqual([row['text'] for row in left['frame']['rows']], [row['original'] for row in sample()['rows'][:4]])
        self.assertEqual(side['frame']['rows'], [{
            'line': 110, 'text': 'Please take a seat by the river.', 'source': sample()['rows'][4]['source'],
        }])
        self.assertEqual(self.call('main', '/api/frame')['frame'], left['frame'])
        self.assertEqual(self.call('side', '/api/frame')['frame'], side['frame'])

    def test_load_guard(self):
        saved = self.show('side', 'side-first', self.bundle, 2)
        changed = deepcopy(self.bundle)
        changed['pages'][1]['rows'][0]['translation'] = 'Unissued replacement text.'
        bad_order = deepcopy(self.bundle)
        bad_order['pages'].reverse()
        for bundle, column in ((changed, 'translation'), (bad_order, 'original'), (self.bundle, 'both')):
            with self.subTest(column=column, bundle=bundle):
                self.call('side', '/api/load', {'bundle': bundle, 'column': column}, status=422)
                self.assertEqual(self.call('side', '/api/frame')['frame'], saved['frame'])
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 1)
        html = self.call('side', '/load', {'bundle': json.dumps(self.bundle), 'column': 'translation'}, form=True)
        self.assertIn('黑屏', html)
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 1)
        self.assertEqual(self.call('side', '/api/receipt?operation_id=side-first'), saved)

    def test_wrong_release(self):
        older = self.bundle
        newer = self.issued_sample()
        self.load('main', newer, 'original')
        first = self.show('main', 'valid', newer, 1)
        self.call('main', '/display', {
            'operation_id': 'old-form', 'release_id': older['release_id'], 'page': 1,
        }, status=409, form=True)
        self.assertEqual(self.call('main', '/api/frame')['frame'], first['frame'])
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 1)
        self.assertEqual(self.call('main', '/api/receipts?after=0&through=1')['receipts'], [first])
        self.call('main', '/api/receipt?operation_id=old-form', status=404)

    def test_bad_page(self):
        first = self.show('side', 'only', self.bundle, 1)
        self.show('side', 'bad', self.bundle, 3, status=409)
        self.assertEqual(self.call('side', '/api/frame')['frame'], first['frame'])
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 1)
        self.call('side', '/api/receipt?operation_id=bad', status=404)

    def test_retry_after_lost_reply(self):
        gate = self.festival.gate('side')
        gate.drop_paths.add('/api/display')
        command = {'operation_id': 'lost', 'release_id': self.bundle['release_id'], 'page': 2}
        with self.assertRaises(RemoteDisconnected):
            request(self.festival.url('side-gate'), '/api/display', command)
        self.assertEqual(gate.discarded, [('/api/display', 200)])
        original = self.call('side', '/api/receipt?operation_id=lost')
        self.festival.stop('side')
        self.festival.screen('side')
        self.assertEqual(self.call('side', '/api/display', command), original)
        self.call('side', '/api/display', {**command, 'page': 1}, status=409)
        self.assertEqual(self.call('side', '/api/receipts?after=0&through=1')['receipts'], [original])
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 1)
        self.assertEqual(self.call('side', '/api/frame')['frame'], original['frame'])

    def test_after_reload(self):
        original = self.show('main', 'first', self.bundle, 2)
        newer = self.issued_sample()
        self.load('main', newer, 'original')
        current = self.show('main', 'new', newer, 1)
        self.assertEqual(self.show('main', 'first', self.bundle, 2), original)
        self.show('main', 'first', newer, 2, status=409)
        self.assertEqual(self.call('main', '/api/frame')['frame'], current['frame'])
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 2)
        self.assertEqual(self.call('main', '/api/receipt?operation_id=first'), original)
        self.call('main', '/api/receipt?operation_id=unknown', status=404)

    def test_black_and_return_in_native_order(self):
        before = self.show('side', 'first', self.bundle, 2)
        clock = self.festival.clock
        self.assertEqual(clock(), 0)
        clock.advance(2)
        dark = self.show('side', 'black', self.bundle, None)
        self.assertEqual(self.call('side', '/api/frame')['frame']['kind'], 'black')
        clock.advance(0.25)
        self.assertEqual(clock(), 2.25)
        after = self.show('side', 'return', self.bundle, 2)
        self.assertEqual(before['frame'], after['frame'])
        records = self.call('side', '/api/receipts?after=0&through=3')['receipts']
        self.assertEqual(records, [before, dark, after])
        self.assertEqual([event['sequence'] for event in records], [1, 2, 3])
        self.assertEqual(dark['frame']['page'], None)

    def test_bad_range(self):
        self.show('main', 'first', self.bundle, 1)
        for query in ('after=-1&through=1', 'after=1&through=0', 'after=0&through=2', 'after=0'):
            with self.subTest(query=query):
                self.call('main', '/api/receipts?' + query, status=422)
        self.assertEqual(self.call('main', '/api/receipts?after=1&through=1')['receipts'], [])

    def test_concurrent_replay(self):
        command = {'operation_id': 'race', 'release_id': self.bundle['release_id'], 'page': 1}
        url = self.festival.url('main')
        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(request, url, '/api/display', command)
            second = workers.submit(request, url, '/api/display', command)
            left, right = first.result(), second.result()
        self.assertEqual(left[0], 200)
        self.assertEqual(left, right)
        self.assertEqual(self.call('main', '/api/receipts?after=0&through=1')['receipts'], [left[1]])
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 1)
