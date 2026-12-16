"""Offline local decision controls. Python 3.12+, SQLite. Run: python3 -I local.py"""
import json
import multiprocessing
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

if not __debug__:
    raise SystemExit('Run without -O: assertions are part of the test.')


def emit(case, inputs, **observed):
    print(json.dumps(dict(case=case, input=inputs, observed=observed)), flush=True)


def connect(path):
    db = sqlite3.connect(path, timeout=10, autocommit=True)
    db.execute('PRAGMA synchronous=FULL')
    return closing(db)


# One evidence item. A and B have identical request parameters, distinct IDs.
# Only an independent (trusted test) binding distinguishes them.
READ = 'SELECT binding, used FROM item WHERE id=1'
TAKE = 'UPDATE item SET used=1 WHERE id=1 AND binding=? AND used=0'


def present(path, order, gate=None, faulty=False):
    with connect(path) as db:
        [(binding, used)] = db.execute(READ).fetchall()
        if gate is not None:
            assert used == 0 and not db.in_transaction
            gate.wait(timeout=10)  # Neither writer can go first until both have read 0.
        if binding is None:
            return 'unestablished', 0
        if order != binding:
            return 'mismatch', 0
        if used:
            return 'already-used', 0
        changed = db.execute(TAKE, (order,)).rowcount
        assert not db.in_transaction and changed in (0, 1)
        # Negative control ONLY: decide from the stale read, ignoring the write.
        return ('new' if faulty or changed else 'already-used'), changed


def contention(path):
    with connect(path) as db, ThreadPoolExecutor(max_workers=2) as pool:
        db.execute('CREATE TABLE item(id INTEGER PRIMARY KEY, binding TEXT, used INTEGER NOT NULL)')
        db.execute("INSERT INTO item VALUES(1, 'A', 0)")
        seq = [present(path, o) for o in 'BAA']
        assert seq == [('mismatch', 0), ('new', 1), ('already-used', 0)]
        emit('binding.b-first', dict(binding='A', sequence='BAA'), decisions=seq)

        for label, pin, orders, bad, expected in [
            ('ab', 'A', 'AB', False, ['mismatch', 'new']),
            ('aa', 'A', 'AA', False, ['already-used', 'new']),
            ('unbound', None, 'AB', False, ['unestablished', 'unestablished']),
            ('stale-read', 'A', 'AA', True, ['new', 'new']),
        ]:
            for i in range(100):
                db.execute('UPDATE item SET binding=?, used=0', (pin,))
                start = orders if i % 2 == 0 else orders[::-1]
                gate = Barrier(2)
                jobs = [pool.submit(present, path, o, gate, bad) for o in start]
                results = [job.result(timeout=25) for job in jobs]
                answers = sorted(a for a, _ in results)
                assert answers == expected
                if 'B' in start:
                    assert results[start.index('B')] == (expected[0], 0)
                if not bad:
                    assert all((a == 'new') == (n == 1) for a, n in results)
                updates = sum(n for _, n in results)
                assert db.execute(READ).fetchall() == [(pin, updates)]
                assert updates == int(pin is not None)
                if pin is None:
                    db.execute("UPDATE item SET binding='A'")
                    assert present(path, 'A') == ('new', 1)
                assert present(path, 'A') == ('already-used', 0)
            emit('race.' + label, dict(binding=pin, simultaneous=orders, faulty=bad),
                 trials=i + 1, decisions=answers, new_reports=answers.count('new'), writes=updates)


# Separate experiment. A decision row *is* consumption. The authenticated
# principal, eligibility of both items and their binding to A are test givens.
REQUEST = ('principal-1', 'op-1', 'item-1', 'A', 'terms-1')


def consume(path, request, cut=None):
    who, op, item, order, terms = request
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT item,ord,terms,outcome FROM decisions WHERE who=? AND op=?',
                         (who, op)).fetchone()
        if row:
            db.execute('ROLLBACK')
            if row[:3] != (item, order, terms):
                return 'conflict', None, 0
            return 'recovered', row[3], 0
        assert item in ('item-1', 'item-2') and order == 'A' and terms == 'terms-1'
        changed = db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,hex(randomblob(16))) '
                             'ON CONFLICT(item) DO NOTHING', request).rowcount
        if not changed:
            db.execute('ROLLBACK')
            return 'already-used', None, 0
        outcome, = db.execute('SELECT outcome FROM decisions WHERE item=?', (item,)).fetchone()
        if cut == 'before':
            os._exit(41)  # writer process only; no normal cleanup or reply
        db.execute('COMMIT')
        if cut == 'after':
            os._exit(42)
        return 'new', outcome, changed


def reopen(path):
    with connect(path) as db:
        assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        return db.execute('SELECT * FROM decisions').fetchall()


def lost(path, cut):
    with connect(path) as db:
        db.execute('CREATE TABLE decisions(who TEXT NOT NULL, op TEXT NOT NULL, '
                   'item TEXT UNIQUE NOT NULL, ord TEXT NOT NULL, terms TEXT NOT NULL, '
                   'outcome TEXT UNIQUE NOT NULL, PRIMARY KEY(who,op))')
    child = multiprocessing.get_context('spawn').Process(target=consume, args=(path, REQUEST, cut))
    child.start()
    child.join(15)
    if child.is_alive():
        child.kill()
        child.join()
        raise TimeoutError('writer did not reach cut')
    assert child.exitcode == {'before': 41, 'after': 42}[cut]
    child.close()
    original = reopen(path)
    assert len(original) == int(cut == 'after')
    first, outcome, writes = consume(path, REQUEST)
    assert (first, writes) == (('new', 1) if cut == 'before' else ('recovered', 0))
    assert len(outcome) == 32
    expected = [(*REQUEST, outcome)]
    if original:
        assert original == expected  # same ID; don't report another new grant
    assert reopen(path) == expected
    assert consume(path, REQUEST) == ('recovered', outcome, 0)
    changes = dict(principal='principal-2', op='op-2', item='item-2', order='B', terms='terms-2')
    other = {}
    for pos, (key, value) in enumerate(changes.items()):
        modified = list(REQUEST)
        modified[pos] = value
        result = consume(path, modified)
        assert result == ('already-used' if pos < 2 else 'conflict', None, 0)
        assert reopen(path) == expected
        other[key] = result[0]
    assert consume(path, REQUEST) == ('recovered', outcome, 0)
    assert reopen(path) == expected
    return dict(rows_on_reopen=len(original), retry=first, retry_writes=writes,
                preserved_original_id=(original[0][-1] == outcome) if original else None,
                changed_field=other, final_rows=len(expected))


if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('Usage: python3 -I local.py')
    with TemporaryDirectory() as tmp:
        home = Path(tmp)
        contention(home / 'race.db')
        for cut in ('before', 'after'):
            rows = [lost(home / f'{cut}-{n}.db', cut) for n in range(10)]
            assert all(row == rows[0] for row in rows)
            emit('loss.' + cut, dict(exit_relative_to_commit=cut, request=REQUEST),
                 trials=len(rows), **rows[0])
