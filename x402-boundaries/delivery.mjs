// Offline regression for the documented signature scope in x402-receipts debc94f3.
// Public test vectors only. No signing, settlement, body download or live RPC.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

assert.equal(process.argv.length, 3, 'pass the built reference checkout');
assert(process.permission && !process.permission.has('net') && !process.permission.has('child'));
const root = resolve(process.argv[2]);
function pinned(name, digest) {
  const bytes = readFileSync(resolve(root, name));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), digest, name);
  return bytes;
}
pinned('src/sign.ts', '5898706a9257b4848709ec9638314c4139d2971f14eed8c81c394ff817fe60d4');
pinned('src/verify.ts', '2ee896e596c33b55ded7be1320228e8eef8c7fb7a3871c493ab402a3f2c5df2e');
pinned('src/receipt.ts', 'f7a73767f72f6f4f537c04c4d8015e153ff41dc70d532f252ce6052e7a7482a8');
const pass = JSON.parse(pinned('vectors/pass-settled-delivered.json',
  '1cc08cda42958911d4bc0789bfc59d16557762a9c81791c76c7faaae52bfa445'));
const other = JSON.parse(pinned('vectors/neg-funded-not-delivered.json',
  '17463e6d2d593f12d41a42ff5fe75e833180e292d4edb9259aa2d3557c695f6f'));
const built = name => import(pathToFileURL(resolve(root, `dist/${name}.js`)).href);
const { verifySellerSig } = await built('sign');
const { deliveryStatusOk, verifyReceipt } = await built('verify');
const { envelopeDigest } = await built('receipt');
const rows = [];
async function probe(label, source, receipt, expected, error) {
  const before = structuredClone(receipt);
  const sellerAddress = source.vectorSellerAddress;
  const signature = await verifySellerSig(receipt, sellerAddress);
  const ok = deliveryStatusOk(receipt);
  const { valid, errors } = await verifyReceipt(receipt, { sellerAddress });
  assert.deepEqual(receipt, before);
  assert.equal(receipt.seller.sig, source.receipt.seller.sig);
  assert.deepEqual([signature, ok, valid], expected, label);
  if (error) {
    assert.equal(errors.length, 1);
    assert.match(errors[0], error);
  } else assert.deepEqual(errors, []);
  rows.push({case: label, vector: source.id, delivery: receipt.delivery?.status ?? null,
    goods: !!receipt.goods, envelope: envelopeDigest(receipt),
    verifySellerSig: signature, deliveryStatusOk: ok, receiptValid: valid, errors});
}

// Four alternatives, each starting from the same vector, with no goods attached.
const original = pass.receipt;
assert.equal(original.delivery.status, 'delivered');
assert(!original.goods && !original.anchor && !original.buyer.countersig);
for (const status of ['delivered', null, 'partial', 'failed']) {
  const r = structuredClone(original);
  if (status === null) delete r.delivery;
  else r.delivery.status = status;
  assert.deepEqual({...r, delivery: original.delivery}, original);
  await probe(status ?? 'absent', pass, r, [true, status === null || status === 'delivered', true]);
}
// Signed-field sensitivity controls: declaration stays 'delivered' in both.
for (const key of ['status', 'body_sha256']) {
  const r = structuredClone(original);
  assert.notEqual(original.response[key], other.receipt.response[key]);
  r.response[key] = other.receipt.response[key];
  await probe('response.' + key, pass, r, [false, true, false], /^seller signature invalid$/);
}
// Context only: this other vector is NOT a one-field comparison with PASS.
assert(other.receipt.goods && other.receipt.delivery.status === 'failed');
await probe('original-negative', other, other.receipt, [true, false, false], /goods present but delivery\.status is "failed"/);
assert.equal(new Set(rows.map(r => r.envelope)).size, rows.length);
for (const row of rows) console.log(JSON.stringify(row));
