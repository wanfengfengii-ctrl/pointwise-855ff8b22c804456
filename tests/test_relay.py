import json

from tests.fixtures import FestivalTest, scenario


class RelayTests(FestivalTest):
    def setUp(self):
        super().setUp()
        self.bundle = self.issued_sample()
        self.festival.screen('main')
        self.festival.screen('side')
        self.main_gate = self.festival.gate('main')
        self.side_gate = self.festival.gate('side')
        self.clients = {
            'main': self.festival.url('main-gate'),
            'side': self.festival.url('side-gate'),
        }
        self.festival.shifts(self.clients)
        self.load('main', self.bundle, 'original')
        self.load('side', self.bundle, 'translation')
        self.show('main', 'main-page-one', self.bundle, 1)
        self.show('side', 'side-page-one', self.bundle, 1)
        self.opening = self.call('shifts', '/api/open', {
            'shift_id': 'evening', 'primary': 'main', 'secondary': 'side',
        })

    def relay_request(self, **overrides):
        request = {
            'relay_id': 'river-next',
            'primary': 'main',
            'secondary': 'side',
            'release_id': self.bundle['release_id'],
            'release_digest': self.bundle['digest'],
            'old_page': 1,
            'primary_sequence': 1,
            'secondary_sequence': 1,
            'target_page': 2,
        }
        request.update(overrides)
        return request

    def restart_desk(self):
        self.festival.stop('shifts')
        self.festival.shifts(self.clients)

    def stream(self, screen, after, through):
        return self.call(screen, f'/api/receipts?after={after}&through={through}')['receipts']

    def test_side_first_relay(self):
        preview = self.call('shifts', '/api/relay/preview?primary=main&secondary=side')
        self.assertEqual(preview, {
            'primary': 'main', 'secondary': 'side',
            'release_id': self.bundle['release_id'],
            'release_digest': self.bundle['digest'],
            'old_page': 1, 'primary_sequence': 1, 'secondary_sequence': 1,
            'available_pages': [1, 2],
        })
        order = self.call('shifts', '/api/relay', self.relay_request())
        self.assertEqual(order['relay_id'], 'river-next')
        self.assertEqual(order['request'], self.relay_request())
        self.assertEqual(order['status'], 'completed')
        self.assertIsNone(order['reason'])
        steps = order['steps']
        self.assertEqual([step['screen'] for step in steps], ['side', 'main', 'side'])
        self.assertEqual([step['sequence'] for step in steps], [2, 2, 3])
        self.assertEqual([step['operation_id'] for step in steps],
                         ['river-next.relay.1', 'river-next.relay.2', 'river-next.relay.3'])
        self.assertEqual((steps[0]['frame']['kind'], steps[0]['frame']['page']), ('black', None))
        for step in steps[1:]:
            self.assertEqual((step['frame']['kind'], step['frame']['page']), ('page', 2))
            self.assertEqual([row['line'] for row in step['frame']['rows']], [110])
            self.assertEqual([row['source']['locator'] for row in step['frame']['rows']], ['底稿 E110'])
        for screen in ('main', 'side'):
            frame = self.call(screen, '/api/frame')['frame']
            self.assertEqual((frame['kind'], frame['page']), ('page', 2))
        # 按号查看已核实步骤及原首执
        self.assertEqual(self.call('shifts', '/api/relay?relay_id=river-next'), order)
        for step in steps:
            receipt = self.call(step['screen'], f'/api/receipt?operation_id={step["operation_id"]}')
            self.assertEqual(receipt, step)
        # 同参复领、改参冲突
        self.assertEqual(self.call('shifts', '/api/relay', self.relay_request()), order)
        self.call('shifts', '/api/relay', self.relay_request(primary_sequence=7), status=409)
        # 迟到的原接力步骤不再出画
        late = self.show('side', 'river-next.relay.1', self.bundle, None)
        self.assertEqual(late, steps[0])
        self.assertEqual(self.call('side', '/api/frame')['frame']['page'], 2)
        # 服务重开后原样领取
        self.restart_desk()
        self.assertEqual(self.call('shifts', '/api/relay?relay_id=river-next'), order)
        # 普通操作恢复后，可再办返回第 1 页的接力
        follow = self.relay_request(
            relay_id='river-back', old_page=2,
            primary_sequence=2, secondary_sequence=3, target_page=1,
        )
        preview = self.call('shifts', '/api/relay/preview?primary=main&secondary=side')
        self.assertEqual((preview['old_page'], preview['primary_sequence'],
                          preview['secondary_sequence']), (2, 2, 3))
        returned = self.call('shifts', '/api/relay', follow)
        self.assertEqual(returned['status'], 'completed')
        self.assertEqual([step['screen'] for step in returned['steps']], ['side', 'main', 'side'])
        self.assertEqual([step['sequence'] for step in returned['steps']], [4, 3, 5])
        self.show('main', 'main-next', self.bundle, 2)
        # 原收场入口按屏号和原生序号核录接力与随后普通动作
        handover = self.call('shifts', '/api/close', {'shift_id': 'evening'})
        events = {item['screen']: item['events'] for item in handover['screens']}
        self.assertEqual([(item['after'], item['through']) for item in handover['screens']],
                         [(1, 4), (1, 5)])
        self.assertEqual([event['operation_id'] for event in events['main']],
                         ['river-next.relay.2', 'river-back.relay.2', 'main-next'])
        self.assertEqual([event['operation_id'] for event in events['side']],
                         ['river-next.relay.1', 'river-next.relay.3',
                          'river-back.relay.1', 'river-back.relay.3'])
        self.assertEqual([event['sequence'] for event in events['main']], [2, 3, 4])
        self.assertEqual([event['sequence'] for event in events['side']], [2, 3, 4, 5])
        self.assertEqual(events['main'][0]['frame']['rows'][0]['source']['locator'], '底稿 E110')
        expected_steps = [('side', 2, None), ('main', 2, 2), ('side', 3, 2)]
        actual_steps = [(step['screen'], step['sequence'], step['frame']['page']) for step in steps]
        self.assertEqual(actual_steps, expected_steps)
        expected_events = {'main': [2, 3, 4], 'side': [2, 3, 4, 5]}
        actual_events = {screen: [event['sequence'] for event in items]
                         for screen, items in events.items()}
        self.assertEqual(actual_events, expected_events)
        frames = {screen: self.call(screen, '/api/frame')['frame'] for screen in ('main', 'side')}
        print(json.dumps({'relay_id': 'river-next', 'steps': steps,
                          'follow_up': returned['steps'], 'frames': frames}, ensure_ascii=False))
        scenario('relay-v1', {'request': self.relay_request(), 'follow_up': follow},
                 expected_steps, actual_steps, expected_events, actual_events,
                 ['shifts/relay.py', 'shifts/relay_archive.py', 'shifts/screen_client.py',
                  'screens/guard.py', 'screens/display.py'],
                 '按接力规则手排 (1,1)→(1,空)→(2,空)→(2,2)，以原生序号和第 110 行出处核对每步首执，收场按屏号原序核录。')

    def test_primary_first_relay(self):
        order = self.call('shifts', '/api/relay', self.relay_request(first='primary'))
        self.assertEqual(order['status'], 'completed')
        self.assertEqual(order['request']['first'], 'primary')
        steps = order['steps']
        self.assertEqual([step['screen'] for step in steps], ['main', 'side', 'main'])
        self.assertEqual([step['sequence'] for step in steps], [2, 2, 3])
        self.assertEqual([step['operation_id'] for step in steps],
                         ['river-next.relay.1', 'river-next.relay.2', 'river-next.relay.3'])
        self.assertEqual(steps[0]['frame']['kind'], 'black')
        for step in steps[1:]:
            self.assertEqual(step['frame']['page'], 2)
            self.assertEqual([row['source']['locator'] for row in step['frame']['rows']], ['底稿 E110'])
        for screen in ('main', 'side'):
            self.assertEqual(self.call(screen, '/api/frame')['frame']['page'], 2)
        self.assertEqual(self.call('shifts', '/api/relay?relay_id=river-next'), order)

    def test_stale_start_rejected(self):
        # 保留预览表单，从普通入口改变侧屏实显后提交旧表单
        self.show('side', 'side-normal', self.bundle, 2)
        order = self.call('shifts', '/api/relay', self.relay_request(), status=409)
        self.assertEqual(order['status'], 'rejected')
        self.assertEqual(order['steps'], [])
        self.assertEqual(order['request'], self.relay_request())
        self.assertTrue(order['reason'])
        # 两屏均无本单新首执
        self.assertEqual(self.stream('main', 1, 1), [])
        side_stream = [event['operation_id'] for event in self.stream('side', 1, 2)]
        self.assertEqual(side_stream, ['side-normal'])
        # 保护已归还，普通操作不受阻
        self.show('main', 'main-normal', self.bundle, 2)
        # 同号同参复领拒办结局，同号改参冲突
        self.assertEqual(self.call('shifts', '/api/relay', self.relay_request(), status=409), order)
        self.call('shifts', '/api/relay', self.relay_request(secondary_sequence=2), status=409)
        self.assertEqual(self.call('shifts', '/api/relay?relay_id=river-next'), order)
        frames = {screen: self.call(screen, '/api/frame')['frame']['page'] for screen in ('main', 'side')}
        self.assertEqual(frames, {'main': 2, 'side': 2})
        print(json.dumps({'relay_id': 'river-next', 'order': order,
                          'side_stream': side_stream, 'frames': frames}, ensure_ascii=False))
        scenario('relay-v3', {'request': self.relay_request(), 'interference': ['side', 'side-normal', 2]},
                 'rejected', order['status'], ['side-normal'], side_stream,
                 ['shifts/relay.py', 'shifts/relay_archive.py', 'screens/guard.py'],
                 '旧表单的起点序号与屏端实显不符即拒办，不添本单实显，保护归还后普通出画照常。')

    def test_guard_blocks_normal_operations(self):
        # 暂黑提交后扣留应答，接力停在暂黑阶段
        self.side_gate.drop_paths.add('/api/display')
        order = self.call('shifts', '/api/relay', self.relay_request(), status=202)
        self.assertEqual(order['status'], 'pending')
        self.assertEqual(order['steps'], [])
        self.assertEqual(self.call('side', '/api/frame')['frame']['kind'], 'black')
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 2)
        self.assertEqual(self.call('main', '/api/frame')['frame']['page'], 1)
        html = self.call('side', '/')
        self.assertIn('接力保护中', html)
        # 向暂黑屏补投旧页表单，向唯一可读屏投普通黑屏或重装，均被拦
        self.show('side', 'side-old-page', self.bundle, 1, status=409)
        self.show('main', 'main-black', self.bundle, None, status=409)
        self.call('main', '/api/load', {'bundle': self.bundle, 'column': 'original'}, status=409)
        # 现画连续
        self.assertEqual(self.call('side', '/api/frame')['frame']['kind'], 'black')
        self.assertEqual(self.call('main', '/api/frame')['frame']['page'], 1)
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 1)
        # 另一个换页号此时无法受理
        self.call('shifts', '/api/relay', self.relay_request(relay_id='other-relay'), status=409)
        # 原号同参复领旧普通首执照常，且不改动现画
        replay = self.show('side', 'side-page-one', self.bundle, 1)
        self.assertEqual(replay['sequence'], 1)
        self.assertEqual(self.call('side', '/api/frame')['frame']['kind'], 'black')
        self.call('side', '/api/receipt?operation_id=side-page-one')
        # 以原库重开值班台后续办办结，暂黑首执即首次提交的原首执
        self.side_gate.drop_paths.clear()
        self.restart_desk()
        order = self.call('shifts', '/api/relay', self.relay_request())
        self.assertEqual(order['status'], 'completed')
        self.assertEqual([step['sequence'] for step in order['steps']], [2, 2, 3])
        self.assertEqual(order['steps'][0]['operation_id'], 'river-next.relay.1')
        self.assertEqual(order['steps'][0]['frame']['kind'], 'black')

    def test_lost_reply_continuation(self):
        request = self.relay_request()
        # 暂黑提交后扣留应答
        self.side_gate.drop_paths.add('/api/display')
        order = self.call('shifts', '/api/relay', request, status=202)
        self.assertEqual((order['status'], order['steps']), ('pending', []))
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 2)
        self.side_gate.drop_paths.clear()
        self.restart_desk()
        # 另一屏首次到达目标的提交后扣留应答
        self.main_gate.drop_paths.add('/api/display')
        order = self.call('shifts', '/api/relay', request, status=202)
        self.assertEqual([step['operation_id'] for step in order['steps']], ['river-next.relay.1'])
        self.assertEqual(order['steps'][0]['sequence'], 2)
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 2)
        self.main_gate.drop_paths.clear()
        self.restart_desk()
        # 最后一屏到达目标的提交后扣留应答
        self.side_gate.drop_paths.add('/api/display')
        order = self.call('shifts', '/api/relay', request, status=202)
        self.assertEqual([step['operation_id'] for step in order['steps']],
                         ['river-next.relay.1', 'river-next.relay.2'])
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 3)
        self.side_gate.drop_paths.clear()
        self.restart_desk()
        # 原号原参续办办结
        order = self.call('shifts', '/api/relay', request)
        self.assertEqual(order['status'], 'completed')
        self.assertEqual([step['sequence'] for step in order['steps']], [2, 2, 3])
        # 每步唯一首执，按首次结果核回
        side_stream = self.stream('side', 0, 3)
        main_stream = self.stream('main', 0, 2)
        self.assertEqual(order['steps'][0], side_stream[1])
        self.assertEqual(order['steps'][1], main_stream[1])
        self.assertEqual(order['steps'][2], side_stream[2])
        # 同号改参拒绝
        self.call('shifts', '/api/relay', self.relay_request(old_page=2, target_page=1), status=409)
        # 办结后在原展次办理普通换画
        self.show('main', 'main-next', self.bundle, 1)
        self.show('side', 'side-next', self.bundle, 1)
        # 再投迟到的原接力步骤，普通画面和原单均保留
        late = self.show('side', 'river-next.relay.3', self.bundle, 2)
        self.assertEqual(late, order['steps'][2])
        self.assertEqual(self.call('side', '/api/frame')['frame']['page'], 1)
        self.assertEqual(self.call('shifts', '/api/relay?relay_id=river-next'), order)
        # 原收场入口核录接力与随后普通动作
        handover = self.call('shifts', '/api/close', {'shift_id': 'evening'})
        events = {item['screen']: [event['operation_id'] for event in item['events']]
                  for item in handover['screens']}
        self.assertEqual(events['main'], ['river-next.relay.2', 'main-next'])
        self.assertEqual(events['side'], ['river-next.relay.1', 'river-next.relay.3', 'side-next'])
        expected_steps = [('side', 2, None), ('main', 2, 2), ('side', 3, 2)]
        actual_steps = [(step['screen'], step['sequence'], step['frame']['page'])
                        for step in order['steps']]
        self.assertEqual(actual_steps, expected_steps)
        print(json.dumps({'relay_id': 'river-next', 'order': order,
                          'handover_events': events}, ensure_ascii=False))
        scenario('relay-v2', {'request': request, 'dropped_replies': 3},
                 expected_steps, actual_steps,
                 {'main': ['river-next.relay.2', 'main-next'],
                  'side': ['river-next.relay.1', 'river-next.relay.3', 'side-next']}, events,
                 ['shifts/relay.py', 'shifts/relay_archive.py', 'shifts/screen_client.py',
                  'screens/guard.py', 'screens/display.py'],
                 '三笔实显各丢一次应答后以原号原参续办，按首次结果核回唯一首执，迟到步骤不再出画。')

    def test_rejection_protection_return_pending(self):
        # 起点过期，且归还主屏保护的应答被扣留：先待核，续办后拒办
        self.show('side', 'side-normal', self.bundle, 2)
        self.main_gate.drop_paths.add('/api/guard/release')
        order = self.call('shifts', '/api/relay', self.relay_request(), status=202)
        self.assertEqual(order['status'], 'pending')
        self.assertEqual(order['steps'], [])
        self.assertIn('保护归还未核实', order['reason'])
        self.assertIn(('/api/guard/release', 200), self.main_gate.discarded)
        self.main_gate.drop_paths.clear()
        self.restart_desk()
        order = self.call('shifts', '/api/relay', self.relay_request(), status=409)
        self.assertEqual(order['status'], 'rejected')
        self.assertEqual(order['steps'], [])
        self.assertTrue(order['reason'])
        # 保护已归还，拒办不添实显
        self.show('main', 'main-normal', self.bundle, 2)
        self.assertEqual([event['operation_id'] for event in self.stream('main', 1, 2)],
                         ['main-normal'])
        self.assertEqual([event['operation_id'] for event in self.stream('side', 1, 2)],
                         ['side-normal'])
        self.assertEqual(self.call('shifts', '/api/relay?relay_id=river-next'), order)

    def test_guard_acquisition_loss(self):
        # 侧屏保护登记的应答被扣留：两屏保护实际已在办，续办确认后办结
        self.side_gate.drop_paths.add('/api/guard')
        order = self.call('shifts', '/api/relay', self.relay_request(), status=202)
        self.assertEqual(order['status'], 'pending')
        self.assertEqual(order['steps'], [])
        self.show('main', 'main-normal', self.bundle, 2, status=409)
        self.show('side', 'side-normal', self.bundle, 2, status=409)
        self.side_gate.drop_paths.clear()
        self.restart_desk()
        order = self.call('shifts', '/api/relay', self.relay_request())
        self.assertEqual(order['status'], 'completed')
        self.assertEqual([step['sequence'] for step in order['steps']], [2, 2, 3])

    def test_completion_release_loss(self):
        # 办结前归还保护的应答被扣留：先待核，续办按到达核实办结
        self.side_gate.drop_paths.add('/api/guard/release')
        order = self.call('shifts', '/api/relay', self.relay_request(), status=202)
        self.assertEqual(order['status'], 'pending')
        self.assertEqual(len(order['steps']), 3)
        self.assertIn('保护归还未核实', order['reason'])
        self.side_gate.drop_paths.clear()
        self.restart_desk()
        order = self.call('shifts', '/api/relay', self.relay_request())
        self.assertEqual(order['status'], 'completed')
        self.assertEqual([step['sequence'] for step in order['steps']], [2, 2, 3])
        self.show('main', 'main-next', self.bundle, 1)
        self.show('side', 'side-next', self.bundle, 1)

    def test_preview_conditions(self):
        # 侧屏黑屏不满足起点
        self.show('side', 'side-black', self.bundle, None)
        self.call('shifts', '/api/relay/preview?primary=main&secondary=side', status=409)
        # 两屏页码不同不满足起点
        self.show('side', 'side-page-two', self.bundle, 2)
        self.call('shifts', '/api/relay/preview?primary=main&secondary=side', status=409)
        # 恢复同页后可查
        self.show('main', 'main-page-two', self.bundle, 2)
        preview = self.call('shifts', '/api/relay/preview?primary=main&secondary=side')
        self.assertEqual(preview['old_page'], 2)
        self.assertEqual((preview['primary_sequence'], preview['secondary_sequence']), (2, 3))
        # 屏号相同或未配置
        self.call('shifts', '/api/relay/preview?primary=main&secondary=main', status=422)
        self.call('shifts', '/api/relay/preview?primary=main&secondary=booth', status=422)
        # 屏端失答暂时查不实
        self.festival.stop('side')
        self.call('shifts', '/api/relay/preview?primary=main&secondary=side', status=409)
        self.festival.screen('side')
        # 预览只读，序号未变
        self.assertEqual(self.call('main', '/api/sequence')['sequence'], 2)
        self.assertEqual(self.call('side', '/api/sequence')['sequence'], 3)

    def test_target_unavailable(self):
        order = self.call('shifts', '/api/relay', self.relay_request(target_page=3), status=409)
        self.assertEqual(order['status'], 'rejected')
        self.assertEqual(order['steps'], [])
        self.show('main', 'main-normal', self.bundle, 2)
        self.show('side', 'side-normal', self.bundle, 2)

    def test_web_relay(self):
        html = self.call('shifts', '/')
        self.assertIn('查看接力起点', html)
        self.assertIn('按号查单', html)
        html = self.call('shifts', '/relay/preview?primary=main&secondary=side')
        self.assertIn('申请接力翻页', html)
        self.assertIn(self.bundle['digest'], html)
        html = self.call('shifts', '/relay', self.relay_request(), form=True)
        self.assertIn('已办结', html)
        self.assertIn('底稿 E110', html)
        html = self.call('shifts', '/relay?relay_id=river-next')
        self.assertIn('已办结', html)
        # 待核时可从原单页面按原参数续办
        pending = self.relay_request(
            relay_id='river-back', old_page=2,
            primary_sequence=2, secondary_sequence=3, target_page=1,
        )
        self.side_gate.drop_paths.add('/api/display')
        html = self.call('shifts', '/relay', pending, form=True, status=202)
        self.assertIn('待核', html)
        self.assertIn('按原参数续办', html)
        html = self.call('shifts', '/relay?relay_id=river-back')
        self.assertIn('按原参数续办', html)
        self.side_gate.drop_paths.clear()
        html = self.call('shifts', '/relay', pending, form=True)
        self.assertIn('已办结', html)
        html = self.call('shifts', '/relay?relay_id=river-back')
        self.assertIn('已办结', html)

    def test_unknown_relay(self):
        self.call('shifts', '/api/relay?relay_id=ghost', status=404)
