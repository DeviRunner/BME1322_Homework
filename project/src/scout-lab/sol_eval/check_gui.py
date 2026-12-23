"""Offline replay against an unmodified browser app. Uses no keys, images or new completions."""
from pathlib import Path
import json
import os
import subprocess
import threading
from unittest.mock import patch

from scan_agent.app import App
from .run import api, MODEL, HERE, OUT, prepare, cached, read, SEAL, sha


def run():
    rows = prepare()
    answers = cached(rows)
    assert all(sha(OUT / p) == v for p,v in read(SEAL).items())
    allowed = {r['query']: answers[r['id']] for r in rows if not r['gate']}
    calls = []
    def replay(question,model):
        assert model == MODEL and question in allowed
        calls.append(question)
        return allowed[question]
    env = dict(os.environ)
    node = Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules'
    if node.is_dir():
        env['NODE_PATH'] = str(node)
    with patch.object(api,'infer',replay), patch.object(api,'_connection',side_effect=RuntimeError), \
            patch.object(api.credentials,'get_key',side_effect=RuntimeError), \
            App(0,inputs=[None],start_model=MODEL) as app:
        threading.Thread(target=app.serve_forever,daemon=True).start()
        try:
            result = subprocess.run(['node',str(HERE/'check_gui.cjs'),'http://'+app.host+'/'],
                     input=json.dumps([dict(id=r['id'],request=r['request']) for r in rows]),
                     stdout=subprocess.PIPE, encoding='utf8', check=True, env=env, timeout=180)
        finally:
            app.shutdown()
        assert not app.sessions
    assert calls == [r['query'] for r in rows if not r['gate']]
    actual = json.loads(result.stdout)
    predicted = {r['id']:r for r in read(OUT/'decisions.json')}
    assert len(actual)==2*len(rows)==len({(r['method'],r['id']) for r in actual})
    for row in actual:
        expected=predicted[row['id']][row['method']]
        assert row['raw'] == expected['raw'], (row,expected)
        if row['raw']=='stop':
            assert expected['detail'] in row['message'], (row,expected)
        else:
            assert row['basis']==expected['basis'] and row['key']==(expected['key'] or '')
    result = dict(questions=len(rows), paths=len(actual), online_replayed=len(calls),
                  preflight_stops=len(rows)-len(calls), new_api_requests=0,
                  all_directions_and_messages_match=True, prediction_sha256=sha(OUT/'decisions.json'))
    (OUT/'browser_check.json').write_text(json.dumps(result,indent=1)+'\n',encoding='utf8')
    print(result)


if __name__ == '__main__':
    run()
