"""Offline checks of the DigitalMate participant against the pinned checkout, run with the driver's Python
once manage.py digitalmate has fetched it. A local fake provider answers; no paid model is called."""
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
HERE = ROOT / 'catalogue/benchmarks/orbit-paired-continuity'
PINS = json.loads((HERE / 'digitalmate.json').read_text())
VERSION = os.environ.get('NULLIUS_OPTION_DIGITALMATE_VERSION', PINS['default'])
POINTER = HERE / '.local' / PINS['versions'][VERSION]['tested']
SOURCE = POINTER.read_text().strip() if POINTER.exists() else ''


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def conversation(name, title, seconds_ago, status='completed'):
    return {'name': name, 'title': title, 'seconds_ago': seconds_ago, 'status': status,
            'turns': [{'person': f'about {title}', 'assistant': f'Settled for {title}: done.'}]}


CASE = {'conversations': [conversation('conv-001', 'the move', 400), conversation('conv-002', 'the taxes', 100, 'running')],
        'asks': ['and the boxes?'], 'base_url': '', 'key': 'fake-key', 'model': 'fake-model', 'seed': 'u0123456789ab'}


class Provider(BaseHTTPRequestHandler):
    """Answers each chat call with the next reply of ``replies``, and keeps what it was sent."""
    replies, seen = [], []

    def log_message(self, *_):
        pass

    def do_POST(self):
        Provider.seen.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
        if self.path.startswith('/disconnect/'):
            return
        if self.path.startswith('/stall/'):
            return time.sleep(2)
        if self.path.startswith('/partial/'):
            self.send_response(200)
            self.send_header('Content-Length', '20')
            self.end_headers()
            return self.wfile.write(b'{')
        if self.path.startswith('/refuse/'):
            self.send_response(402)
            self.end_headers()
            self.wfile.write(b'{"error": "the spending cap of 0.10 USD is reached"}')
            return
        said = Provider.replies[min(len(Provider.seen) - 1, len(Provider.replies) - 1)]
        body = json.dumps({'choices': [{'message': said}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def tool(name, args):
    return {'content': '', 'tool_calls': [{'id': 'call-1', 'type': 'function',
                                           'function': {'name': name, 'arguments': json.dumps(args)}}]}


class RouterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.router = load('dm_router', HERE / 'dm_router.py')
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Provider)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()


class RelayProtocol(RouterTest):
    def assert_single_post(self, path, error):
        Provider.seen = []
        budget = SimpleNamespace(timeout_seconds=0.2, max_tokens=123)
        with self.assertRaisesRegex(RuntimeError, error):
            self.router.call({**CASE, 'base_url': self.base + path}, [], budget, [])
        self.assertEqual(len(Provider.seen), 1)

    def test_a_lost_reply_does_not_repeat_a_billable_post(self):
        for loss in ('/disconnect', '/partial'):
            with self.subTest(loss=loss):
                self.assert_single_post(loss, 'no complete reply')

    def test_a_stalled_call_is_not_duplicated_while_the_relay_is_waiting(self):
        self.assert_single_post('/stall', 'no reply after 0.2 s .*max_tokens=123')

    def test_decisive_calls_require_json_object_arguments(self):
        for name in ('create_bee', 'ask_choice', 'dispatch'):
            for raw in (None, '{', 'null', '[]', '"text"', '{"id":"bee","n":NaN}', '{"id":"x","id":"bee"}'):
                with self.subTest(name=name, raw=raw):
                    message = tool(name, {})
                    function = message['tool_calls'][0]['function']
                    if raw is None:
                        del function['arguments']
                    else:
                        function['arguments'] = raw
                    reply = {'choices': [{'message': message}]}
                    answer = self.router.decide(lambda _: reply, 'ask', '', {}, [], {'bee': 'conv-001'})
                    self.assertEqual(answer, (f'unknown:{name}', name))


@unittest.skipUnless(SOURCE, f'Run app/orbit_bench/manage.py digitalmate --version {VERSION}')
class Beebou(RouterTest):
    def run_with(self, replies, case=None):
        Provider.replies, Provider.seen = replies, []
        return self.router.main({**(case or CASE), 'base_url': self.base, 'source': SOURCE})

    def test_a_dispatch_names_the_conversation_its_task_belongs_to(self):
        roster, _, back = self.router.world(CASE, 'hint')
        task = roster['active'][0]['tasks'][0]['task_ref']
        said = self.run_with([tool('list_bees', {}), tool('dispatch', {'task_ref': task})])
        self.assertEqual(said, [{'outcome': back[task], 'source': 'dispatch'}])
        self.assertIn(back[task], ('conv-001', 'conv-002'))
        self.assertEqual([body['max_tokens'] for _, body in Provider.seen], [4096, 4096])
        self.assertEqual(Provider.seen[1][1]['messages'][-1]['role'], 'tool')

    def test_its_own_instruction_and_tools_are_the_pinned_checkouts(self):
        instruction, tools, hint, budget = self.router.beebou(SOURCE)
        self.assertGreater(len(instruction), 5000)
        self.assertIn('list_bees', [t['function']['name'] for t in tools])
        self.assertTrue(hint)
        self.assertEqual((budget.max_tokens, budget.timeout_seconds), (4096, 90))

    def test_the_roster_and_the_home_history_hide_the_benchs_own_names(self):
        roster, history, back = self.router.world(CASE, 'hint')
        text = json.dumps([roster, history], ensure_ascii=False)
        for name in ('conv-001', 'conv-002'):
            self.assertNotIn(name, text)
        self.assertEqual(sorted(set(back.values())), ['conv-001', 'conv-002'])
        self.assertEqual([bee['profile']['name'] for bee in roster['active']], ['the move', 'the taxes'])
        self.assertEqual([t['task_ref'] for t in roster['finished']], [roster['active'][0]['tasks'][0]['task_ref']])
        self.assertEqual([t['asked'] for t in roster['finished']], ['about the move'])   # the running one is not finished

    def test_a_new_bee_is_new_a_question_is_clarify_and_a_plain_reply_is_read(self):
        for replies, outcome, source in (([tool('create_bee', {'name': 'boxes'})], 'new', 'create_bee'),
                                         ([tool('ask_choice', {'options': ['a', 'b']})], 'clarify', 'ask_choice'),
                                         ([{'content': 'Which one do you mean?'}], 'clarify', 'text'),
                                         ([{'content': 'Starting that now.'}], 'new', 'text')):
            with self.subTest(source=source):
                self.assertEqual(self.run_with(replies), [{'outcome': outcome, 'source': source}])

    def test_invalid_replies_never_receive_credit_for_new_work(self):
        broken = tool('dispatch', {})
        broken['tool_calls'][0]['function']['arguments'] = '{'
        for reply in ({'content': None}, {'content': ' ', 'refusal': 'denied'}, broken,
                      tool('dispatch', {'task_ref': ['bad']}), tool('dispatch', {'id': 'x\nANSWER 2: new'})):
            with self.subTest(reply=reply):
                outcome = self.run_with([reply])[0]['outcome']
                self.assertTrue(outcome.startswith('unknown:'))
                self.assertEqual(len(outcome.splitlines()), 1)

    def test_an_unknown_reference_is_said_and_never_passes_as_a_conversation(self):
        said = self.run_with([tool('dispatch', {'task_ref': 'task-nothing'})])
        self.assertEqual(said, [{'outcome': 'unknown:task-nothing', 'source': 'dispatch'}])

    def test_each_request_is_asked_on_its_own_with_the_case_and_the_chosen_model(self):
        two = {**CASE, 'asks': ['and the boxes?', 'what did the taxes cost?']}
        said = self.run_with([tool('create_bee', {'name': 'x'})], two)
        self.assertEqual(len(said), 2)
        self.assertEqual({path for path, _ in Provider.seen}, {'/chat/completions'})
        for _, sent in Provider.seen:
            self.assertEqual((sent['model'], sent['temperature']), ('fake-model', 0))
            self.assertEqual(sent['messages'][-1]['role'], 'user')
        self.assertEqual([sent['messages'][-1]['content'] for _, sent in Provider.seen], two['asks'])

    def test_a_truncated_dispatch_is_never_an_answer(self):
        replies = [{'choices': [{'message': tool('list_bees', {})}]},
                   {'choices': [{'finish_reason': 'length', 'message': tool('create_bee', {})}]}]
        with patch.object(self.router, 'call', side_effect=replies):
            decision = self.router.main({**CASE, 'source': SOURCE})
        self.assertEqual(decision, [{'outcome': 'unknown:incomplete', 'source': 'length'}])

    def test_a_wrapped_timeout_is_not_retried(self):
        error = self.router.urllib.error.URLError(TimeoutError())
        with patch.object(self.router.urllib.request, 'urlopen', side_effect=error) as send:
            with self.assertRaisesRegex(RuntimeError, 'no reply after'):
                self.router.main({**CASE, 'source': SOURCE, 'base_url': self.base})
            send.assert_called_once()

    def test_a_refusal_is_said_at_once_and_never_tried_again(self):
        """The spending cap's 402, a bad key, an unknown model: trying again cannot help."""
        Provider.seen = []
        with self.assertRaisesRegex(RuntimeError, '402.*the spending cap'):
            self.router.main({**CASE, 'base_url': self.base + '/refuse', 'source': SOURCE})
        self.assertEqual(len(Provider.seen), 1)

    def test_a_decision_that_never_comes_is_said_and_the_loop_ends(self):
        said = self.run_with([tool('list_bees', {})])
        self.assertEqual(said, [{'outcome': 'unknown:no decision', 'source': 'loop'}])
        self.assertEqual(len(Provider.seen), self.router.STEPS)


if __name__ == '__main__':
    unittest.main()
