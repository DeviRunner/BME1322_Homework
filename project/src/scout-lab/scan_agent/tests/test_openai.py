"""Deterministic contract tests. No real key, Windows vault entry, or external request."""
import ctypes as ct
import json
import os
import time
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from .. import credentials as vault
from .. import openai_intent as ai


def fixture_key():
    return 'sk-' + 'test_only_' * 4


def completed(targets, decision='suggest', **extra):
    active = decision in ('whole', 'suggest')
    view = {'plane': 'coronal' if active else 'none', 'side': 'none',
            'reason': 'cross_section' if active else 'none'}
    content = {'type': 'output_text', 'text': json.dumps(
        {'decision': decision, 'targets': targets, **view, **extra})}
    return json.dumps({'status': 'completed', 'output': [
        {'type': 'reasoning'}, {'type': 'message', 'content': [content]}]}).encode()


class FixtureConnection:
    """Replace the TLS transport only. Exercise the actual request and response code."""
    def __init__(self, server, timeout):
        assert server == 'api.openai.com' and 0 < timeout <= 30

    def request(self, method, path, body, headers):
        assert method == 'POST' and path == '/v1/responses'
        assert headers['Authorization'] == 'Bearer ' + fixture_key()
        assert fixture_key().encode() not in body
        req = json.loads(body)
        name = req['input']
        assert isinstance(name, str) and len(name) <= 240
        assert set(req) == {'model', 'input', 'instructions', 'text', 'store', 'max_output_tokens', 'reasoning'}
        assert req['reasoning'] == {'effort': 'low'} and req['model'] in ai.MODELS
        assert req['store'] is False and req['text']['format']['strict'] is True
        assert req['instructions'] == ai.INSTRUCTIONS
        assert req['text']['format']['schema'] == ai.SCHEMA
        self.status = 200
        if name == '模拟超时':
            raise TimeoutError(fixture_key())
        if name == '模拟断网':
            raise OSError(fixture_key())
        if name in ('模拟拒绝密钥', '模拟额度不足', '模拟限速', '模拟无权限', '模拟重定向'):
            self.status = {'模拟拒绝密钥': 401, '模拟额度不足': 429, '模拟限速': 429,
                           '模拟无权限': 403, '模拟重定向': 302}[name]
            self.body = json.dumps({'error': {'message': fixture_key(),
                'code': 'insufficient_quota' if name == '模拟额度不足' else 'other'}}).encode()
        elif name == '模拟无效':
            self.body = completed(['outsideAtlas'])
        elif name == '研究这个':
            self.body = completed([], 'clarify')
        elif '静脉窦' in name:
            self.body = completed(['sss'], plane='sagittal', reason='midline')
        elif '夜间分泌' in name:
            self.body = completed(['pineal', 'hypothalamus'], plane='sagittal', reason='midline')
        elif name == ai.PROBE:
            self.body = completed(['hippocampus'], side='left', reason='requested')
        elif name == '丘脑':
            self.body = completed(['thalamus'], side='both', reason='bilateral')
        elif name == '左侧丘脑冠状位':
            self.body = completed(['thalamus'], plane='axial', side='right', reason='overview')
        elif name == '冠状位':
            self.body = completed([], 'whole', plane='none', reason='none')
        elif '模拟慢响应' in name:
            time.sleep(.7)
            self.body = completed(['putamen'])
        else:
            self.body = completed(['hippocampus', 'parahippocampal', 'amygdala'])

    def getresponse(self):
        return self

    def read(self, limit):
        return self.body[:limit]

    def close(self):
        pass


@contextmanager
def fake_openai():
    # Override BOTH credential paths. The GUI's configure button cannot launch a process here.
    state = {'value': ''}

    def configure():
        state['value'] = fixture_key() if not state['value'] else ''
        return ai.settings()

    with patch.dict(os.environ, {'OPENAI_API_KEY': ''}), \
            patch.object(vault, '_read', lambda: state['value']), \
            patch.object(ai, 'configure', configure), \
            patch.object(ai, 'getproxies', return_value={}), \
            patch.object(ai.http.client, 'HTTPSConnection', FixtureConnection):
        yield


class OpenAITests(unittest.TestCase):
    def test_vault_roundtrip_without_storage(self):
        class Memory:
            released = False

            def CredWriteW(self, ptr, flags):
                entry = ptr._obj
                assert (entry.target, entry.kind, entry.persist) == (vault.TARGET, 1, 2)
                self.data = ct.create_string_buffer(ct.string_at(entry.blob, entry.size))
                return True

            def CredReadW(self, name, kind, flags, out):
                assert name == vault.TARGET and kind == 1
                self.entry = vault.Credential(size=ct.sizeof(self.data)-1, blob=ct.addressof(self.data))
                out._obj.contents = self.entry
                return True

            def CredFree(self, ptr):
                self.released = True
        memory = Memory()
        with patch.object(vault, '_vault', return_value=memory), patch.object(vault.sys, 'platform', 'win32'):
            vault._save(fixture_key())
            self.assertEqual(vault._read(), fixture_key())
            self.assertTrue(memory.released)
            with self.assertRaises(ValueError):
                vault._save('not a credential')

    def test_env_and_key_isolation(self):
        with patch.dict(os.environ, {'OPENAI_API_KEY': fixture_key()}), patch.object(vault, '_read') as read:
            status = ai.settings()
            self.assertTrue(status['configured'])
            self.assertEqual(status['source'], 'env')
            self.assertFalse(status['canConfigure'])
            self.assertNotIn(fixture_key(), json.dumps(status))
            read.assert_not_called()

    def test_status_probe_and_routes(self):
        service = ai.SemanticService()
        with fake_openai():
            self.assertFalse(service.action('/api/ai/status', {})['configured'])
            with self.assertRaisesRegex(ValueError, '尚未配置'):
                service.action('/api/ai/test', {})
            self.assertTrue(service.action('/api/ai/configure', {})['configured'])
            self.assertTrue(service.action('/api/ai/test', {})['ok'])
            for model in ai.MODELS:
                self.assertEqual(service.action('/api/ai/test', {'model': model})['model'], model)
                answer = service.action('/api/ai/interpret', {'question': ai.PROBE, 'model': model})
                self.assertEqual((answer['model'], answer['side'], answer['plane']), (model, 'left', 'coronal'))
            with self.assertRaisesRegex(ValueError, '模型'):
                service.action('/api/ai/interpret', {'question': '海马', 'model': 'unauthorized-model'})
            self.assertEqual(service.action('/api/ai/interpret', {'question': ai.PROBE})['targets'], ['hippocampus'])
            for data in ({}, {'question': '海马', 'image': 'dummy'}, {'question': ['xx']},
                         {'question': fixture_key()}, {'question': 'a'*241}, {'question': '  '}):
                with self.assertRaises(ValueError):
                    service.action('/api/ai/interpret', data)
            with service.lock, self.assertRaisesRegex(ValueError, '上一次'):
                service.action('/api/ai/test', {})
            self.assertFalse(service.action('/api/ai/configure', {})['configured'])

    def test_errors_are_sanitized(self):
        with fake_openai():
            ai.configure()
            for q, message in [('模拟拒绝密钥','验证失败'),('模拟限速','过于频繁'),
                               ('模拟额度不足','额度不足'),('模拟无权限','无法访问'),
                               ('模拟超时','超时'),('模拟断网','无法连接'),('模拟重定向','暂不可用'),
                               ('模拟无效','图谱目标')]:
                with self.subTest(q=q), self.assertRaisesRegex(ValueError, message) as err:
                    ai.infer(q)
                self.assertNotIn(fixture_key(), str(err.exception))

    def test_closed_contract(self):
        self.assertEqual(set(ai.SCHEMA['properties']['targets']['items']['enum']), set(ai.MASKS) | set(ai.RECIPES))
        for k in ai.RECIPES:
            self.assertEqual(ai.parse_result(completed([k]))['targets'], [k])
        for raw in [b'{}', b'not json', b'{"status":"incomplete"}',
                    b'{"status":"completed","output":[{"type":"message","content":[{"type":"refusal"}]}]}',
                    completed(['x']), completed([]), completed(['sss']*2), completed([None]),
                    completed(['hippocampus'], plane='none'), completed(['cortex'], plane='diagonal'),
                    completed(['hippocampus'], side='bad'), completed(['hippocampus'], reason='unsafe'),
                    completed([], 'unsupported', plane='coronal'), completed([], 'whole', side='right'),
                    completed(['hippocampus'], coordinates=[0,0,0]), completed(['sss'], 'whole'),
                    completed(['cortex','putamen','thalamus','caudate']), completed([], 'unknown')]:
            with self.assertRaisesRegex(ValueError, '图谱目标'):
                ai.parse_result(raw)
        for decision in ('whole','clarify','unsupported','measurement'):
            self.assertEqual(ai.parse_result(completed([], decision))['decision'], decision)

    def test_os_proxy_only_loopback_tls(self):
        with patch.object(ai, 'proxy_bypass', return_value=False), \
                patch.object(ai.http.client, 'HTTPSConnection') as connection:
            with patch.object(ai, 'getproxies', return_value={'https': 'http://127.0.0.1:9080'}):
                ai._connection()
                self.assertEqual(connection.call_args.args, ('127.0.0.1', 9080))
                self.assertTrue(connection.call_args.kwargs['context'].check_hostname)
                connection.return_value.set_tunnel.assert_called_once_with('api.openai.com', 443)
            for proxy in ('http://example.org:8000', 'http://user@127.0.0.1:8000',
                          'http://127.0.0.1:0', 'http://localhost:80/path', 'invalid'):
                connection.reset_mock()
                with patch.object(ai, 'getproxies', return_value={'https': proxy}):
                    ai._connection()
                    connection.assert_called_once_with(ai.HOST, timeout=25)
                    connection.return_value.set_tunnel.assert_not_called()


if __name__ == '__main__':
    unittest.main()
