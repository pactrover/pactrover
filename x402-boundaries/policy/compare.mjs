// Offline fixture replay, not an x402 verifier or a source of payment authority.
import assert from 'node:assert/strict';
import { createHash, createPublicKey, verify } from 'node:crypto';
import { readFileSync } from 'node:fs';

const sha = bytes => createHash('sha256').update(bytes).digest('hex');
function pinned(name, digest) {
  const bytes = readFileSync(new URL(name, import.meta.url));
  assert.equal(sha(bytes), digest, name);
  return bytes.toString('utf8');
}
const { order, spki, policies, statements, trials } = JSON.parse(pinned('statements.json',
  '0cb96bd5a9f77358915c326e027462c5f0703423ec83f444998d95f38cb8c6a5'));
const keys = Object.entries(spki).map(([role, der]) => [role,
  createPublicKey({key: Buffer.from(der, 'base64'), format: 'der', type: 'spki'})]);
assert(!keys[0][1].equals(keys[1][1]));
const rows = pinned('../delivery.jsonl', '16cdccdec8da3b0ffc9f9b16959078851860d06015623430ba435e9da92a6c38')
  .trimEnd().split('\n').map(line => JSON.parse(line));

function check({message, signature}, expectedEnvelope) {
  const [domain, claim, target, envelope] = message;
  assert.equal(domain, 'delivery-test/1');
  const data = Buffer.from(JSON.stringify(message));
  const verifiedBy = keys.filter(([, key]) => verify(null, data, key, Buffer.from(signature, 'base64')))
    .map(([role]) => role);
  const role = {delivered: 'seller', received: 'recipient'}[claim];
  const roleOK = verifiedBy.length === 1 && verifiedBy[0] === role;
  return {claim, verifiedBy, roleOK, orderOK: target === order, envelopeOK: envelope === expectedEnvelope};
}
function observe(row, ids) {
  const checks = ids.map(id => check(statements[id], row.envelope));
  const matched = checks.filter(c => c.roleOK && c.orderOK && c.envelopeOK).map(c => c.verifiedBy[0]);
  const evidence = [order, spki, row, ids.map(id => statements[id])];
  return {id: sha(JSON.stringify(evidence)), source: row.case, envelope: row.envelope,
    declaration: row.delivery, signedStatus: false, sellerSig: row.verifySellerSig,
    statusOK: row.deliveryStatusOk, receiptValid: row.receiptValid, checks, matched};
}
function decide(facts, allowed) {
  return facts.sellerSig && facts.receiptValid && facts.declaration === 'delivered' &&
    facts.matched.some(role => allowed.includes(role)) ? 'met' : 'hold';
}
const policyList = Object.entries(policies);
const base = rows.find(row => row.case === 'delivered');
const inputs = [...rows.map(row => [row.case, row, []]),
  ...Object.entries(trials).map(([name, ids]) => [name, base, ids])];
const results = inputs.map(([name, row, ids]) => {
  const facts = observe(row, ids);
  const before = JSON.stringify(facts);
  const apply = list => Object.fromEntries(list.map(([id, allowed]) => [id, decide(facts, allowed)]));
  const decisions = apply(policyList);
  assert.deepEqual(apply([...policyList].reverse()), decisions);
  assert.equal(JSON.stringify(facts), before);
  return {case: name, facts, decisions};
});
assert.equal(new Set(results.map(r => r.facts.id)).size, results.length);
const passes = id => results.filter(r => r.decisions[id] === 'met').map(r => r.case);
assert.deepEqual(passes('either/1'), Object.keys(trials));
assert.deepEqual(passes('recipient/1'), ['both', 'recipient-only']);
const byCase = Object.fromEntries(results.map(r => [r.case, r.facts]));
for (const [name, flag] of [['wrong-role','roleOK'], ['wrong-order','orderOK'], ['wrong-envelope','envelopeOK']]) {
  const ack = byCase[name].checks[1];
  assert.equal(ack.verifiedBy.length, 1);
  assert.deepEqual(['roleOK','orderOK','envelopeOK'].filter(k => !ack[k]), [flag]);
}
assert.equal(byCase.absent.declaration, null);
assert.equal(byCase.absent.statusOK, true);
for (const result of results) console.log(JSON.stringify(result));
