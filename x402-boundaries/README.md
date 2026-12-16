# Did the old decision survive the next observation?

A companion to the [v1 controls](v1/) for [x402 #2833](https://github.com/x402-foundation/x402/issues/2833#issuecomment-7762089188). The v1 programs and recorded output are unchanged. This is an open comparison, not a blind test.

**Correction to the v1 table:** I called the delivery status signed. In the [pinned type definition](https://github.com/StelarDigital/x402-receipts/blob/debc94f39dfa9f62855c4602c1baafc9d61f4642/src/receipt.ts#L104-L111), `delivery.status` is explicitly **outside** the seller signature. The [signed response](https://github.com/StelarDigital/x402-receipts/blob/debc94f39dfa9f62855c4602c1baafc9d61f4642/src/sign.ts#L27-L33) includes a body hash. The full envelope has a digest, but that doesn't make every field signed. A signed delivery assertion would need its own evidence here. Independent delivery and satisfaction of the buyer's terms are also unestablished. Check each claim against the actual obligation.

## Delivery regression

**A missing declaration and `delivered` produced the same three booleans.** Preserve whether there was a claim before interpreting a check. This [separate experiment](https://github.com/x402-foundation/x402/issues/2833#issuecomment-7762852807) uses the upstream `pass-settled-delivered` test vector with no `goods`, buyer countersignature or anchor. Each of the first four cases keeps the same seller signature and response. The full envelope digest differs in every row.

| Input | `verifySellerSig` | `deliveryStatusOk` | `verifyReceipt().valid` |
|---|:---:|:---:|:---:|
| Original `delivered` | true | true | true |
| `delivery` omitted | true | true | true |
| `partial` | true | false | true |
| `failed` | true | false | true |
| Different HTTP `response.status` only | false | true | false |
| Different `response.body_sha256` only | false | true | false |

The last two rows each start from the original, retaining `delivered`. Each substitutes one signed field from `neg-funded-not-delivered`. A seventh row runs that other vector **as published**: it has `goods` and `failed`, so receipt validity is false even with a valid test signature. It differs in several fields; it isn't a status-only control.

This follows the [documented optional-field behavior](https://github.com/StelarDigital/x402-receipts/blob/debc94f39dfa9f62855c4602c1baafc9d61f4642/src/verify.ts#L114-L134). For compatibility, `deliveryStatusOk` returns true even when no claim is present. Neither `true` there nor a valid receipt establishes a signed declaration or buyer acceptance. No response bytes, settlement or live delivery were checked.

Use the [v1 REF setup](v1/README.md#optional-upstream-replays) only, at `debc94f39dfa9f62855c4602c1baafc9d61f4642`. From the directory containing [delivery.mjs](delivery.mjs), compare stdout with [delivery.jsonl](delivery.jsonl). In the output, `delivery: null` denotes an omitted block. Tested offline on Node 26.12.1 after setup.

```sh
node --permission --allow-fs-read="$PWD" --allow-fs-read="$REF" delivery.mjs "$REF"
```

## Run the timeline

Save [timeline.py](timeline.py), [windows.json](windows.json) and [v1/runs.jsonl](v1/runs.jsonl) in that layout with LF endings. Run `python3 -I timeline.py` (standard library with SQLite, no `-O`). Compare stdout with [timeline.jsonl](timeline.jsonl). No network, wallet, live payment or external side effects. Tested with Python 3.13.5 and 3.14.9.

For an independent evaluation, start with the input windows. Join each `row` to `case` in the [recorded v1 data](v1/runs.jsonl). Follow `parent` **within one branch**, not file order. The three w5 windows are alternatives, not successive events. Compare the earlier finding, the current basis for relying on the **original inclusion**, and the evidence of any action separately.

## One envelope, three possible histories at the same head

The signature check, heights and `v1_settled` are recorded v1 observations, not recomputed by Python. The [v1 replay instructions](v1/README.md#optional-upstream-replays) cover those. The [mock receipt](https://github.com/StelarDigital/x402-receipts/blob/debc94f39dfa9f62855c4602c1baafc9d61f4642/test/vectors.test.ts#L76-L86) gives a block **number**, not its identity. We add hypothetical evidence: block A originally contained the transaction at height 100. In each closed window, two separately named test sources, east and west, give the canonical identity at that height for the same chain. B is a different block. These are fixture labels, not real hashes, observations of a fork, or evidence that two real providers are independent.

| Window | Head | East / west | Finding under `original-inclusion/1` |
|---|---:|:---:|---|
| w1, w2, w3 | missing, 99, 100 | A / A | Unavailable, inconsistent, then below threshold |
| w4 | 101 | A / A | Supported at the two-confirmation threshold |
| w5a | 103 | A / A | Still supported by a **new** evaluation |
| w5b | 103 | B / B | Original block displaced; inclusion elsewhere unknown |
| w5c | 103 | A / B | Conflict; neither source wins by arrival order |
| w6, after w5c only | 103 | A / A | Fresh agreement supports A again; the w5c conflict stays in history |

All w5 branches reuse the same `receipt.restored` row, including its **numeric** depth of four. That's not four confirmations of a canonical inclusion once A is in doubt. The policy requires a sufficient v1 observation and both current reports naming A. It is an example, not a finality rule. It doesn't establish that a transfer failed or that a replacement block lacks the transaction.

Each evaluation ID hashes the window, v1 row, policy inputs, finding and parent ID (SHA-256 of sorted compact JSON in this fixture). Output `parent` is that prior evaluation ID. Replaying the prefix must reproduce its bytes; only the tip of the supplied history can pass `gate`. This relies on the test supplying the complete ordered branch. The hashes don't authenticate providers, prevent history truncation, or tell you which tip is freshest.

## Separate action control

For each branch after w4, compare three views of an isolated SQLite ledger. In this toy system the one possible effect **is** a committed `demo` row, not a claim about a remote action. The script checks an empty ledger, inserts a row referring to w4, then checks again. It also withholds access both before and after the insert.

- **Complete, empty:** `hold` if the current evidence fails; `gate-only` otherwise. Passing the evidence check is not authorization to act.
- **Recorded:** `do-not-repeat`, even after conflict and recovery. The row still names w4. Reconcile any adverse change separately.
- **Withheld:** `unknown-reconcile` in both worlds. No visible row is not the same as a complete empty ledger.

This does not test remote execution, dispatch, or exactly-once delivery. You may run, adapt and redistribute Pactrover's controls and observations with attribution. Upstream projects retain their own licenses.
