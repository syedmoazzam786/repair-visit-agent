"""Offline acceptance tests, with an extra graph parity test when installed."""
import json
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from agent import Details, ROOT, build_graph, run_offline
from demo import BASE, seed, simulate, apply


def call(key='1', reply=BASE+'10:00', **kwargs):
    return run_offline(dict(visit=seed()[0], key=key, reply=reply, schedule=seed(), **kwargs))


class DispatchTests(unittest.TestCase):
    def test_scenarios(self):
        batch = simulate(run_offline)
        self.assertTrue(all(x['passed'] for x in batch['logs']))
        reasons = ['Invalid keypad', 'No answer', 'contradicted', 'ambiguous',
                   'full', 'Urgent', 'FAQ', 'Do-not-call']
        for index, phrase in enumerate(reasons):
            row = batch['logs'][index]
            with self.subTest(case=index+1):
                self.assertTrue(row['human'])
                self.assertIn(phrase, row['reason'])
                self.assertIn('hold', row['messages'][-1])
        self.assertTrue(batch['logs'][7]['opt_out'])
        self.assertTrue(batch['logs'][5]['details']['urgent'])
        self.assertEqual(batch['logs'][8]['details']['landmark'], 'पार्क के पास')
        self.assertIsNone(batch['logs'][1]['call_responses'][0]['key'])
        self.assertEqual(batch['logs'][0]['call_responses'][0]['key'], '7')

    def test_waitlist(self):
        batch = simulate(run_offline)
        self.assertEqual([p['customer'] for p in batch['promotions']], ['W01'])
        self.assertEqual(len(batch['remaining_waitlist']), 3)
        self.assertEqual(len({(v['technician'], v['slot']) for v in batch['schedule']}), 10)
        self.assertEqual(sum(v['status']=='held' for v in batch['schedule']), 8)

    def test_retry_and_retrieval(self):
        r = call('7', retry_key='1', question='What is the inspection fee?')
        self.assertEqual([x['status'] for x in r['call_responses']], ['wrong_key', 'confirmed'])
        self.assertEqual(r['sources'], ['F1'])
        self.assertIn('299', r['answer'])
        self.assertEqual(call(question='भुगतान कैसे करें?')['sources'], ['F2'])

    def test_unlisted_price(self):
        for question in ('How much will the repair cost?', 'Visit fee and repair price?'):
            result = call(question=question)
            self.assertTrue(result['human'])
            self.assertFalse(result['sources'])
            self.assertNotIn('299', result['answer'])

    def test_move(self):
        schedule = seed()
        r = call('3', BASE+'15:00')
        self.assertEqual(r['action'], 'rescheduled')
        self.assertEqual(apply(schedule, dict(schedule[0]), r), ('T1','10:00'))
        self.assertEqual(schedule[0]['technician'], 'T2')
        self.assertEqual(schedule[0]['slot'], '15:00')
        self.assertTrue(call('3')['human'])

    def test_consent_and_safety(self):
        self.assertTrue(call(reply='दोबारा फोन मत कीजिए')['opt_out'])
        self.assertTrue(call(reply='smoking, do not call again')['opt_out'])
        self.assertTrue(call(reply='do not cancel')['human'])
        self.assertTrue(call(reply=BASE+'10:00 or 11:00')['human'])

    def test_free_text(self):
        for message in ['Fridge not cooling. Near park. 10 AM.',
                        'मशीन नहीं चल रही। पार्क के पास। सुबह 10 बजे।']:
            self.assertEqual(call(reply=message)['action'], 'confirmed')

    def test_model_outage(self):
        with patch('agent.extract', side_effect=TimeoutError):
            self.assertTrue(call(use_llm=True)['human'])
            self.assertTrue(call(reply='Do not call again', use_llm=True)['opt_out'])

    def test_samples(self):
        lines = (ROOT/'training_examples.jsonl').read_text(encoding='utf8').splitlines()
        self.assertEqual(len(lines), 10)
        for line in lines:
            messages = json.loads(line)['messages']
            self.assertEqual([m['role'] for m in messages], ['system','user','assistant'])
            Details.model_validate_json(messages[-1]['content'])

    @unittest.skipUnless(find_spec('langgraph'), 'Install graph dependencies for parity')
    def test_graph(self):
        self.assertEqual(simulate(build_graph().invoke), simulate(run_offline))


if __name__ == '__main__':
    unittest.main()

