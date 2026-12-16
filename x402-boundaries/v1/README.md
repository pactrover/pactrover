# What survived the lost reply? · v1

Offline controls for [x402 #2833](https://github.com/x402-foundation/x402/issues/2833#issuecomment-7759049963). No wallet, RPC, live payment or production authorization. These are **three separate experiments**, not a chain of evidence for one order.

## Start here

Save [local.py](local.py) and run `python3 -I local.py` (Python 3.12+ with SQLite, no packages). It uses temporary databases, two concurrent connections and disposable writer processes. Exit 0 means the assertions passed. Don't use `-O`.

[runs.jsonl](runs.jsonl) is captured stdout from all three programs, in order: 7 local, 6 retry, 8 receipt cases. Each line contains a stable `case`, the `input` conditions and `observed` results. For a blind comparison, give the evaluator only the input conditions, not the case names or results. Keep the case ID separately to join results. Record the evidence, finding, recovery action and remaining uncertainty for **each** claim:

| Claim | What the test can establish | What it cannot establish |
|---|---|---|
| Authorization committed | The decision exists after reopening SQLite | An external call happened |
| Execution attempted | A stub recorded a call with the original inputs | A transaction was broadcast |
| Transfer established | The pinned verifier accepted the supplied mock observations | A live transfer or an order binding |
| Obligation satisfied | The seller signature covers the response body hash, **not** `delivery.status` | Delivery to the buyer or satisfaction of the buyer's terms |

**Correction:** the original table called the delivery status signed. See the [separate delivery regression](../README.md#delivery-regression) for the distinction. The v1 programs and recorded output are unchanged.

## Local controls

- `binding.b-first`: present for B before A with an empty cache. Each pair is `[decision, writes]`. A and B have identical parameters but different order IDs. The independent binding is a **test input**, not inferred from a signature.
- `race.*`: both readers see unused before either can write. Results are sorted, not in caller order. Counts are per trial, asserted across 100 trials each. A/B only lets A through. Two A callers get one new grant. No binding leaves both unestablished and A still usable once bound. **Deliberately wrong** `stale-read` reports two new grants for one committed write.
- `loss.*`: exit the writer after insert, just before or after commit, without replying. Ten trials per cut. Request order: trusted principal, operation, item, order, terms. After a pre-commit exit the retry creates one decision. After a post-commit exit it recovers the original outcome ID without another write. IDs are random; output records equality, not the ID. `changed_field` varies one field at a time after the retry. No other caller gets the outcome ID. This is process exit, not a power-loss test. Neither branch dispatches anything.

## Optional upstream replays

Setup may require downloads. Use clean, reviewed checkouts with LF line endings and no credentials. From this directory set `SDK` and `REF` to their respective absolute paths. After setup the tests run offline. The JSONL records are observations, not the signed vectors themselves.

1. `SDK`: [x402 at 0bab0907](https://github.com/x402-foundation/x402/tree/0bab0907e0cd242e8d88ba26b82bea7e41b6785b/python/x402) (repository root). In an isolated environment install `nest-asyncio==1.6.0`, `pydantic==2.14.1`, `typing_extensions==4.16.0`. [retry.py](retry.py) uses the upstream test doubles and both actual retry helpers. The timeout propagates. A pending reply with an empty transaction stops; a nonempty one causes one more identical call, also pending. `0xpending` is a stub string, not a transaction ID.
2. `REF`: [x402-receipts at debc94f3](https://github.com/StelarDigital/x402-receipts/tree/debc94f39dfa9f62855c4602c1baafc9d61f4642). In that checkout run `npm ci --ignore-scripts --no-audit --no-fund` then `./node_modules/.bin/tsc -p tsconfig.json`. [observe.mjs](observe.mjs) uses the hash-pinned `mockClientFor` from the upstream test, the compiled verifier and `vectors/<vector>.json` with its test seller address. Node may warn about experimental type stripping.

```sh
python3 -I -B retry.py "$SDK"
node --permission --allow-fs-read="$PWD" --allow-fs-read="$REF" observe.mjs "$REF"
```

Compare `receipt.no-head` with `receipt.zero`: the verifier returns `confirmations: 0` in both. `measured` is **our** calculation from available block reads, not a verifier field. It is `null` for a missing read. A deliberately inconsistent mock head (99, receipt at 100) gives a computed zero, not proof of a pending transaction. Heads 100, 101 and 103 give 1, 2 and 4; the minimum is 2. All six PASS-vector cases keep the same envelope. Reversion is a different vector. Failed delivery has the same payment and mock chain data as PASS, but a different signed receipt. Don't infer a failed transaction from `valid: false` alone.

Tested on Linux with Python 3.14.9 and Node 26.12.1; local results also matched Python 3.13.5. You may run, adapt and redistribute Pactrover's harness and observations with attribution. Upstream projects retain their own licenses.
