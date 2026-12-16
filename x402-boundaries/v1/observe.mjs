// Offline probes of the pinned x402-receipts verifier and its own vector client.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

assert.equal(process.argv.length, 3, 'pass the built x402-receipts checkout');
assert(process.permission && !process.permission.has('net') && !process.permission.has('child'));
const root = resolve(process.argv[2]);
const read = path => readFileSync(resolve(root, path));
const sha = data => createHash('sha256').update(data).digest('hex');
assert.equal(sha(read('src/settlement.ts')), '90834326324a83da19d6a6016b67af31e986454d3a0d80ca9584fc5e2ce02d53');
const tests = read('test/vectors.test.ts').toString('utf8');
assert.equal(sha(tests), 'a9d650b57696f0ea79bef693e1d8d7ecd291c4fcc843f5340c01c2fe8b13eed1');
// Import ONLY mockClientFor (lines 55–87) from that hash-pinned test without vitest.
const js = stripTypeScriptTypes('export ' + tests.split('\n').slice(54, 87).join('\n'));
const { mockClientFor } = await import('data:text/javascript;charset=utf-8,' + encodeURIComponent(js));
const built = name => import(pathToFileURL(resolve(root, `dist/${name}.js`)).href);
const { verifyReceiptFull } = await built('settlement');
const { verifySellerSig } = await built('sign');
const { envelopeDigest } = await built('receipt');

function load(id, hash) {
  const raw = read(`vectors/${id}.json`);
  assert.equal(sha(raw), hash);
  const v = JSON.parse(raw);
  assert.equal(v.id, id);
  assert(tests.includes(`"${id}": "${envelopeDigest(v.receipt)}"`));
  return v;
}
const pass = load('pass-settled-delivered', '1cc08cda42958911d4bc0789bfc59d16557762a9c81791c76c7faaae52bfa445');
const revert = load('neg-delivered-not-settled', '230729f8880ad06e142b183b747316b8513e75460d670773acbaaea8ee6fbb68');
const fail = load('neg-funded-not-delivered', '17463e6d2d593f12d41a42ff5fe75e833180e292d4edb9259aa2d3557c695f6f');
assert.deepEqual(pass.receipt.payment, fail.receipt.payment);
assert.deepEqual(pass.mockOnChain, fail.mockOnChain);
assert.notEqual(pass.receipt.payment.tx_hash, revert.receipt.payment.tx_hash);

async function probe(label, v, head, withheld, expected, reason) {
  const before = JSON.stringify(v);
  const reads = [];
  const original = mockClientFor(v);
  const client = Object.fromEntries(Object.entries(original).map(([name, call]) => [name, async (...args) => {
    reads.push(name);
    if (args.length) assert.equal(args[0].hash, v.receipt.payment.tx_hash);
    if (name === withheld) throw new Error('test: withheld ' + name);
    return name === 'getBlockNumber' && head !== null ? BigInt(head) : call(...args);
  }]));
  const signature = await verifySellerSig(v.receipt, v.vectorSellerAddress);
  assert.equal(signature, true);
  const r = await verifyReceiptFull(v.receipt, {sellerAddress: v.vectorSellerAddress, client, minConfirmations: 2});
  const calls = ['getChainId', 'getTransaction', 'getTransactionReceipt'];
  if (withheld !== 'getTransactionReceipt') calls.push('getBlockNumber');
  assert.deepEqual(reads, calls);
  assert.equal(JSON.stringify(v), before);
  const { settled, confirmations } = r.settlement;
  assert.deepEqual([settled, r.valid, confirmations], expected);
  if (reason) assert.match(r.errors.join(), reason);
  else assert.deepEqual(r.errors, []);
  // Availability comes from the controlled read trace, NOT from the numeric field.
  const input = {vector: v.id, envelope: envelopeDigest(v.receipt), min: 2, withheld,
    block: withheld === 'getTransactionReceipt' ? null : v.mockOnChain.blockNumber,
    head: withheld ? null : head ?? v.mockOnChain.currentBlock};
  const measured = input.head === null ? null : Math.max(0, input.head - input.block + 1);
  if (measured !== null) assert.equal(measured, confirmations);
  const observed = {signature, reads, confirmations, measured, settled, valid: r.valid, errors: r.errors};
  console.log(JSON.stringify({case: 'receipt.' + label, input, observed}));
}
await probe('no-receipt', pass, null, 'getTransactionReceipt', [false,false,0], /withheld getTransactionReceipt/);
await probe('no-head', pass, null, 'getBlockNumber', [false,false,0], /confirmations unknown/);
const block = pass.mockOnChain.blockNumber;
await probe('zero', pass, block - 1, null, [false,false,0], /insufficient confirmations: 0/);
await probe('one', pass, block, null, [false,false,1], /insufficient confirmations: 1/);
await probe('threshold', pass, block + 1, null, [true,true,2], null);
await probe('restored', pass, null, null, [true,true,4], null);
await probe('reverted', revert, null, null, [false,false,4], /reverted/);
await probe('failed-delivery', fail, null, null, [true,false,4], /delivery.status is "failed"/);
