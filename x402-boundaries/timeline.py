"""Offline comparison on recorded v1 observations + hypothetical block identities."""
import hashlib
import json
from pathlib import Path
import sqlite3

if not __debug__:
    raise SystemExit('Run without -O: assertions are part of the exercise.')

ROOT = Path(__file__).resolve().parent
raw = (ROOT / 'v1/runs.jsonl').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'e1a493560cb8a9f7a36554c3c39929f1e7661c2b4f4371096ed361c8748681bc'
rows = {r['case']: r for r in map(json.loads, raw.splitlines())}
config = json.loads((ROOT / 'windows.json').read_bytes())
windows = config.pop('windows')
assert config['policy'] == 'original-inclusion/1'
assert config['providers'] == ['east', 'west'] and config['original'] == 'A'


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'))


def snapshot(w, parent):
    row = rows[w['row']]
    i, o = row['input'], row['observed']
    assert i['envelope'] == config['envelope'] and o['signature'] is True
    assert i['block'] == 100 and i['min'] == 2
    views = w['blockAt100']
    assert set(views) == set(config['providers'])  # closed two-provider windows only
    assert set(views.values()) <= {'A', 'B'}
    if i['head'] is None:
        finding = 'unavailable'
    elif i['head'] < i['block']:
        finding = 'inconsistent'
    elif len(set(views.values())) > 1:
        finding = 'conflict'
    elif next(iter(views.values())) != config['original']:
        finding = 'original-displaced'
    elif o['measured'] < i['min']:
        finding = 'below-threshold'
    else:
        assert o['settled'] and o['valid']
        finding = 'supported'
    # Include evidence, assumptions and branch ancestry, not downstream effects.
    data = dict(config=config, window=w, evidence=row, parent=parent, finding=finding)
    key = hashlib.sha256(encode(data).encode()).hexdigest()
    return dict(id=w['id'], parent=parent, evaluation=key, finding=finding,
                signature=o['signature'], v1_settled=o['settled'], measured=o['measured'])


def replay(trail):
    history = []
    for w in trail:
        assert w['parent'] == (history[-1]['id'] if history else None)
        history.append(snapshot(w, history[-1]['evaluation'] if history else None))
    return history


def current(candidate, history):
    return candidate == history[-1] and candidate['finding'] == 'supported'


def actions(history):
    # Sole possible test effect: one row in a fresh local ledger at w4.
    # The evaluator gets either the whole ledger or no access. Never perform a retry.
    at_four = history[3]
    assert current(at_four, history[:4])
    ledger = sqlite3.connect(':memory:')
    try:
        ledger.execute('CREATE TABLE effects(op TEXT PRIMARY KEY, at_eval TEXT NOT NULL)')

        def decide(source):
            if source is None:
                return 'unknown-reconcile', None
            record = source.execute('SELECT at_eval FROM effects WHERE op=?', ('demo',)).fetchone()
            if record:
                return 'do-not-repeat', record[0]
            return ('gate-only' if current(history[-1], history) else 'hold'), None

        empty, ref = decide(ledger)
        assert ref is None and empty in ('gate-only', 'hold')
        hidden = decide(None)
        with ledger:
            ledger.execute('INSERT INTO effects VALUES (?, ?)', ('demo', at_four['evaluation']))
        recorded, key = decide(ledger)
        assert (recorded, key) == ('do-not-repeat', at_four['evaluation'])
        assert hidden == decide(None) == ('unknown-reconcile', None)
        assert ledger.execute('SELECT count(*) FROM effects').fetchone() == (1,)
        return {'empty': empty, 'recorded_at': key, 'recorded': recorded, 'withheld': hidden[0]}
    finally:
        ledger.close()


def run():
    paths = {None: []}
    for w in windows:
        assert w['id'] not in paths
        paths[w['id']] = paths[w['parent']] + [w]
    del paths[None]
    histories = {name: replay(path) for name, path in paths.items()}
    assert {k: v[-1]['finding'] for k, v in histories.items()} == {
        'w1': 'unavailable', 'w2': 'inconsistent', 'w3': 'below-threshold', 'w4': 'supported',
        'w5a': 'supported', 'w5b': 'original-displaced', 'w5c': 'conflict', 'w6': 'supported'}
    old = histories['w4']
    saved = encode(old)
    for name, history in histories.items():
        last = history[-1]
        result = dict(last, gate=current(last, history))
        if len(history) > len(old):
            assert all(item['measured'] == 4 and item['v1_settled'] for item in history[4:])
            result['action_controls'] = actions(history)
            result['w4_current'] = current(old[-1], history)
            assert not result['w4_current']
            assert saved == encode(history[:4]) == encode(replay(paths[name][:4]))
            # Reversing provider iteration must not decide which observation wins.
            rev = dict(paths[name][-1], blockAt100=dict(reversed(list(paths[name][-1]['blockAt100'].items()))))
            assert snapshot(rev, last['parent']) == last
        print(encode(result))
    assert histories['w6'][:5] == histories['w5c']
    assert histories['w6'][-1]['evaluation'] != histories['w5a'][-1]['evaluation']


if __name__ == '__main__':
    run()
