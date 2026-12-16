# What changes when the buyer requires a recipient acknowledgment?

Start with `wrong-order`. Both signatures verify. The seller said it delivered **A**. The recipient acknowledged **B**, for the same envelope. A consumer that records only “recipient signature valid” loses the reason to hold A.

This [comparison for x402 #2833](https://github.com/x402-foundation/x402/issues/2833#issuecomment-7777179125) applies two alternative rules to **one observation per row**. Treat each rule as fixed in advance for its own hypothetical buyer. Both require the original receipt and seller signature checks to pass and the envelope to say `delivered`. Then:

- `either/1` accepts a matching seller declaration **or** recipient acknowledgment.
- `recipient/1` accepts only a matching recipient acknowledgment.

Matching requires the right test key for the claim, order A and the exact envelope digest. An unrelated acknowledgment does not cancel a matching seller declaration. Neither rule treats the [unsigned status](../#delivery-regression) alone as an authenticated statement.

| Evidence | `either/1` | `recipient/1` |
|---|---|---|
| Each of the seven original rows, no separate statement | hold | hold |
| `seller-only` | met | hold |
| `wrong-order`, `wrong-envelope`, `wrong-role`: seller statement plus a nonmatching acknowledgment | met | hold |
| `both`, `recipient-only`: matching recipient acknowledgment | met | met |

`met` means only that this test's evidence requirement was met. `hold` does not mean delivery failed. There are no real orders, goods, buyer agreements or payment instructions here. In particular, two different test keys do **not** establish that two independent parties control them.

## Replay without a network or packages

From `x402-boundaries`, run `node policy/compare.mjs` and compare stdout with [results.jsonl](results.jsonl). Tested on Node 26.12.1. Preserve LF endings for the pinned inputs. The program reads [delivery.jsonl](../delivery.jsonl) as recorded observations, not live verification; [delivery.mjs](../delivery.mjs) reproduces the upstream checks separately.

For your own evaluator, start with those seven rows. Then reuse only the `delivered` row with each list in [statements.json](statements.json) → `trials`. Each signature covers the UTF-8 bytes of the compact JSON `message` array, no trailing newline. Verify Ed25519 against both public keys (base64 DER SPKI, base64 signatures). The seller key is allowed to say `delivered`, the recipient key `received`. These disposable test keys model trusted role assignments. They are **not** the original vector's keys, and these statements are not part of the receipt format.

Compare the `facts` object before comparing `decisions`. `signedStatus` refers only to the original receipt signature. `verifiedBy` identifies the key even when the role or target is wrong. `facts.id` is SHA-256 over compact JSON `[order, spki, originalRow, statementsInTrialOrder]` in file key order, without the policy or result. It's a comparison label, not a proof of provenance. The replay reverses policy order and checks that neither observations nor decisions change.
