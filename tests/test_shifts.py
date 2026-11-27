from copy import deepcopy

from shifts.evidence import verify_screen_evidence
from tests.fixtures import FestivalTest, sample, scenario


class ShiftTests(FestivalTest):
    def setUp(self):
        super().setUp()
        self.bundle = self.issued_sample()
        self.festival.screen('main')
        self.festival.screen('side')
        self.side_gate = self.festival.gate('side')
        self.clients = {'main': self.festival.url('main'), 'side': self.festival.url('side-gate')}
        self.festival.shifts(self.clients)
        self.load('main', self.bundle, 'original')
        self.load('side', self.bundle, 'translation')

    def opening(self, shift_id='evening', *, status=200):
        return self.call('shifts', '/api/open', {
            'shift_id': shift_id, 'primary': 'main', 'secondary': 'side',
        }, status=status)

    def close(self, shift_id='evening', *, status=200):
        return self.call('shifts', '/api/close', {'shift_id': shift_id}, status=status)

    def test_native_sequence(self):
        for screen, count in (('main', 3), ('side', 7)):
            for index in range(1, count + 1):
                self.show(screen, f'prior-{index}', self.bundle, 1)
        html = self.call('shifts', '/open', {
            'shift_id': 'evening', 'primary': 'main', 'secondary': 'side',
        }, form=True)
        self.assertIn('屏 main · 3', html)
        self.assertIn('屏 side · 7', html)
        records = [self.show('main', 'main-p2', self.bundle, 2)]
        records.append(self.show('side', 'side-p2', self.bundle, 2))
        records.append(self.show('side', 'side-black', self.bundle, None))
        html = self.call('shifts', '/close', {'shift_id': 'evening'}, form=True)
        self.assertIn('交班已签存', html)
        self.assertIn('第 9 笔 · 黑屏', html)
        self.assertIn('底稿 E110', html)
        self.assertNotIn('prior-', html)
        handover = self.call('shifts', '/api/handover?shift_id=evening')
        evidence = handover['screens']
        expected = {'main': [4], 'side': [8, 9]}
        actual = {item['screen']: [event['sequence'] for event in item['events']] for item in evidence}
        self.assertEqual(actual, expected)
        self.assertEqual([(item['after'], item['through']) for item in evidence], [(3, 4), (7, 9)])
        frozen = [event for item in evidence for event in item['events']]
        self.assertEqual(frozen, records)
        summary = [{
            'operation': event['operation_id'], 'kind': event['frame']['kind'],
            'page': event['frame']['page'],
            'rows': [row['line'] for row in event['frame']['rows']],
            'locators': [row['source']['locator'] for row in event['frame']['rows']],
        } for event in frozen]
        expected_summary = [
            {'operation': 'main-p2', 'kind': 'page', 'page': 2, 'rows': [110], 'locators': ['底稿 E110']},
            {'operation': 'side-p2', 'kind': 'page', 'page': 2, 'rows': [110], 'locators': ['底稿 E110']},
            {'operation': 'side-black', 'kind': 'black', 'page': None, 'rows': [], 'locators': []},
        ]
        self.assertEqual(summary, expected_summary)
        scenario('v7', {'opening': {'main': 3, 'side': 7},
                        'operations': [['main', 'main-p2', 2], ['side', 'side-p2', 2], ['side', 'side-black', None]]},
                 expected, actual, expected_summary, summary,
                 ['screens/display.py', 'screens/receipts.py', 'shifts/intake.py', 'shifts/evidence.py', 'shifts/seal.py'],
                 '从各屏开场序号手数新增原单；用样例原行 110 及其录入出处核对亮页，另保留黑屏原单。')

    def test_missing_screen_then_seal(self):
        self.opening()
        main_first = self.show('main', 'first', self.bundle, 1)
        side_first = self.show('side', 'first', self.bundle, 2)
        self.festival.stop('side')
        pending = self.close(status=409)
        self.assertEqual(pending['details']['cutoffs'], {'main': 1})
        self.call('shifts', '/api/handover?shift_id=evening', status=409)
        html = self.call('shifts', '/handover?shift_id=evening', status=409)
        self.assertIn('交班待核', html)
        self.assertIn('核录并签存', html)
        self.show('main', 'late', self.bundle, 2)
        self.festival.screen('side')
        sealed = self.close()
        self.assertEqual([item['events'] for item in sealed['screens']], [[main_first], [side_first]])
        for key in ('main', 'side', 'shifts'):
            self.festival.stop(key)
        self.festival.shifts(self.clients)
        self.assertEqual(self.call('shifts', '/api/handover?shift_id=evening'), sealed)
        self.assertEqual(self.close(), sealed)

    def test_fixed_upper_bound(self):
        self.opening()
        main = self.show('main', 'first', self.bundle, 1)
        side = self.show('side', 'first', self.bundle, 2)
        self.side_gate.drop_paths.add('/api/receipts')
        pending = self.close(status=409)
        self.assertIn(('/api/receipts', 200), self.side_gate.discarded)
        self.assertEqual(pending['details']['cutoffs'], {'main': 1, 'side': 1})
        self.call('shifts', '/api/handover?shift_id=evening', status=409)
        self.festival.stop('shifts')
        self.festival.shifts(self.clients)
        self.show('main', 'late', self.bundle, 2)
        self.show('side', 'late', self.bundle, None)
        self.side_gate.drop_paths.clear()
        result = self.close()
        self.assertEqual([item['events'] for item in result['screens']], [[main], [side]])
        self.assertEqual([item['through'] for item in result['screens']], [1, 1])

    def test_empty_or_unavailable(self):
        self.opening()
        self.side_gate.drop_paths.add('/api/receipts')
        pending = self.close(status=409)
        self.assertEqual(pending['details']['cutoffs'], {'main': 0, 'side': 0})
        self.call('shifts', '/api/handover?shift_id=evening', status=409)
        self.side_gate.drop_paths.clear()
        result = self.close()
        self.assertEqual([item['events'] for item in result['screens']], [[], []])
        self.assertEqual([(item['after'], item['through']) for item in result['screens']], [(0, 0), (0, 0)])

    def test_opening_requires_both_screens(self):
        self.side_gate.drop_paths.add('/api/sequence')
        self.opening(status=409)
        self.call('shifts', '/api/handover?shift_id=evening', status=404)
        self.side_gate.drop_paths.clear()
        first = self.opening()
        self.show('main', 'after-opening', self.bundle, 1)
        repeated = self.opening()
        self.assertEqual(first['starts'], {'main': 0, 'side': 0})
        self.assertEqual(repeated['starts'], first['starts'])
        self.call('shifts', '/api/open', {
            'shift_id': 'evening', 'primary': 'side', 'secondary': 'main',
        }, status=409)

    def test_frozen_origins(self):
        self.opening()
        projection = self.show('side', 'old-page', self.bundle, 2)
        edited = sample()
        edited['rows'][4]['translation'] = 'Please sit near the booth.'
        edited['rows'][4]['source']['locator'] = '更正版 E110'
        updated = self.release(self.proof(self.revision(edited)))
        self.load('side', updated, 'translation')
        newer = self.show('side', 'new-page', updated, 2)
        result = self.close()
        events = result['screens'][1]['events']
        self.assertEqual(events, [projection, newer])
        self.assertEqual([event['frame']['rows'][0]['source']['locator'] for event in events],
                         ['底稿 E110', '更正版 E110'])
        self.assertEqual([event['frame']['edition']['release_id'] for event in events], [1, 2])
        self.assertEqual(result['screens'][0]['events'], [])

    def test_evidence_rejects_incomplete_or_changed_origins(self):
        original = self.show('side', 'page', self.bundle, 1)
        dark = self.show('side', 'black', self.bundle, None)
        receipts = self.call('side', '/api/receipts?after=0&through=2')['receipts']
        self.assertEqual(verify_screen_evidence('side', 0, 2, receipts)['events'], [original, dark])
        changed = deepcopy(receipts)
        changed[0]['frame']['rows'][0]['source']['locator'] = '错误出处'
        with self.assertRaisesRegex(ValueError, '原装载'):
            verify_screen_evidence('side', 0, 2, changed)
        with self.assertRaisesRegex(ValueError, '不完整'):
            verify_screen_evidence('side', 0, 2, [dark])
        with self.assertRaisesRegex(ValueError, '原生序号'):
            verify_screen_evidence('side', 0, 2, [dark, original])

    def test_unknown_shift(self):
        self.call('shifts', '/api/handover?shift_id=unknown', status=404)
        self.close('unknown', status=404)
