"""Offline x402 helper probes, not broadcasts. Pass the pinned repository root."""
import asyncio
import hashlib
import json
import sys
from pathlib import Path

if not __debug__ or len(sys.argv) != 2:
    raise SystemExit('Usage: python3 -I -B retry.py /path/to/x402 (no -O)')


def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'subprocess.Popen', 'os.system'):
        raise AssertionError('external call in offline test')


sys.addaudithook(offline)
root = Path(sys.argv[1]).resolve() / 'python'
for name, digest in {
    'server_base.py': '72ffa208a3eec70cb47b1f221c6f9238f6487fa3b1e778a8d24b226d0be0d435',
    'tests/unit/core/test_settle_pending_retry.py': 'db65cc0c5e2f8605aba814935c6cf338574a56dae8f9a07d2381a7004062f1b2',
    'pending_settlement_store.py': 'd986d4925b5fcf0bf478f045df117930d4fe378101c1926c86800d5c6746da1e',
}.items():
    assert hashlib.sha256((root / 'x402' / name).read_bytes()).hexdigest() == digest, name
sys.path.insert(0, str(root))
from x402 import server_base as srv
from x402.tests.unit.core import test_settle_pending_retry as t

assert Path(srv.__file__).resolve() == root / 'x402/server_base.py'


class LostSync(t._StubSyncFacilitatorClient):
    def settle(self, payload, requirements):
        super().settle(payload, requirements)
        raise TimeoutError('no reply to caller')


class LostAsync(t._StubAsyncFacilitatorClient):
    async def settle(self, payload, requirements):
        await super().settle(payload, requirements)
        raise TimeoutError('no reply to caller')


async def test():
    for mode in ('sync', 'async'):
        for variant in ('timeout', 'empty', 'present'):
            payload, req = object(), object()
            pending = t._pending_response('') if variant == 'empty' else t._pending_response()
            if variant == 'timeout':
                cls = LostSync if mode == 'sync' else LostAsync
            else:
                cls = t._StubSyncFacilitatorClient if mode == 'sync' else t._StubAsyncFacilitatorClient
            client = cls([pending, pending])
            try:
                if mode == 'sync':
                    result = srv.settle_with_pending_retry(client, payload, req)
                else:
                    result = await srv.settle_with_pending_retry_async(client, payload, req)
            except TimeoutError as error:
                assert variant == 'timeout' and str(error) == 'no reply to caller'
                disposition = type(error).__name__
            else:
                assert variant != 'timeout' and result is pending
                disposition = result.error_reason
                assert disposition == 'settlement_pending'
            assert client.calls == [(payload, req)] * (2 if variant == 'present' else 1)
            print(json.dumps(dict(case=f'retry.{mode}.{variant}', input=dict(
                mode=mode, stub=variant, transaction=None if variant == 'timeout' else pending.transaction),
                observed=dict(calls=len(client.calls), outcome=disposition))))


asyncio.run(test())
