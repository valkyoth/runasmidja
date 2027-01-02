import test from "node:test";
import assert from "node:assert/strict";
import {LIMIT, accepts, encode, next, preview, ready, terminal} from "../../web/protocol.mjs";
import {LocalEngineClient} from "../../web/client.mjs";

const job = {type: "decode", run: 1, generation: 2, length: 2};
const request = {v: 1, ...job, bytes: encode("41")};
const answer = {v: 1, type: "done", run: 1, generation: 2, consumed: 2, length: 1, bytes: encode("A")};
const bad = [null, 0, -0, -1, 1.5, 2 ** 32, NaN, Infinity, "1", true, undefined, 1n];

test("UTF-8 length, identifiers and inert byte views", () => {
    assert.equal(next(0), 1);
    assert.equal(next(0xfffffffe), 0xffffffff);
    for (const n of [...bad.slice(2), 0xffffffff]) assert.throws(() => next(n));
    assert.equal(encode("🛠".repeat(LIMIT / 4)).byteLength, LIMIT);
    assert.equal(encode("x".repeat(LIMIT + 1)), null);
    assert.equal(encode("🛠".repeat(LIMIT / 4) + "a"), null);
    assert.equal(preview(new Uint8Array([0xff])).text, null);
    assert.deepEqual(preview(new Uint8Array([0, 65])), {hex: "00 41", text: "\\u{0}A"});
    assert.equal(preview(new Uint8Array(encode("\u202ehello\n"))).text, "\\u{202e}hello\\u{a}");
    assert.throws(() => preview(new Uint8Array(LIMIT / 2 + 1)));
});

test("reject ambiguous, excess or mismatched envelopes", () => {
    assert.ok(ready({v: 1, type: "ready"}));
    assert.ok(accepts(request, 0, 1));
    assert.ok(terminal(answer, job));
    assert.ok(!accepts(request, 1, 1));
    assert.ok(!accepts(request, 0, 3));
    for (const fault of [{v: 2}, {type: "other"}, {extra: 1}, {length: 4}, {bytes: null},
        ...["v", "length", "run", "generation"].flatMap(k => bad.map(v => ({[k]: v})))]) {
        assert.ok(!accepts({...request, ...fault}, 0, 0));
        assert.ok(!terminal({...answer, ...fault}, job));
    }
    for (const input of [null, true, undefined, [], "decode", Object.create(request)]) {
        assert.ok(!accepts(input, 0, 0));
        assert.ok(!terminal(input, job));
        assert.ok(!ready(input));
    }
    for (const bytes of [new Uint8Array(2), new SharedArrayBuffer(2),
        new ArrayBuffer(2, {maxByteLength: 4}), new ArrayBuffer(1)]) {
        assert.ok(!accepts({...request, bytes}, 0, 0));
    }
    const detached = new ArrayBuffer(0);
    structuredClone(detached, {transfer: [detached]});
    assert.ok(!accepts({...request, bytes: detached, length: 0}, 0, 0));
    assert.ok(!accepts({...request, bytes: new ArrayBuffer(LIMIT + 1), length: LIMIT + 1}, 0, 0));
    for (const fault of [{consumed: 0}, {run: 2}, {generation: 1}, {bytes: new ArrayBuffer(2)}]) {
        assert.ok(!terminal({...answer, ...fault}, job));
    }
});

test("lookup accepts only a bounded term and the matching response type", () => {
    const lookup = {...job, type: "find"};
    const query = {...request, type: "find"};
    const result = {v: 1, type: "catalogue", run: 1, generation: 2, operation: "hex.decode", revision: 1};
    const invalid = {v: 1, type: "invalid-query", run: 1, generation: 2};
    assert.ok(accepts(query, 0, 1));
    assert.ok(terminal(result, lookup));
    assert.ok(terminal({...result, operation:"hex.encode"}, lookup));
    assert.ok(!terminal({...result, operation:"hex.encode", revision:2}, lookup));
    assert.ok(terminal(invalid, lookup));
    assert.ok(terminal({...result, operation: null, revision: null}, lookup));
    assert.ok(!terminal(result, job));
    assert.ok(!terminal(invalid, job));
    assert.ok(!terminal(answer, lookup));
    assert.ok(!accepts(query, 1, 1));
    assert.ok(!accepts(query, 0, 3));
    for (const n of [0, 129, LIMIT]) {
        assert.ok(!accepts({...query, length: n, bytes: new ArrayBuffer(n)}, 0, 1));
        assert.ok(!terminal(result, {...lookup, length: n}));
    }
    for (const edit of [{revision: "1"}, {revision: 2}, {revision: null}, {operation: null},
        {operation: "other"}, {snippet: "text"}, {bytes: encode("A")}, {generation: 1}, {run: 2}]) {
        assert.ok(!terminal({...result, ...edit}, lookup));
        assert.ok(!terminal({...invalid, ...edit}, lookup));
    }
});

test("only classified, in-range errors are renderable", () => {
    const current = {...job, length: 3};
    const issue = {...current, v: 1, type: "problem", offset: 2, reason: "missing"};
    assert.ok(terminal(issue, current));
    assert.ok(terminal({...issue, offset: 0, reason: "invalid"}, current));
    for (const edit of [{offset: 0}, {offset: 3}, {reason: "host text"},
        {offset: "2"}, {bytes: new ArrayBuffer(0)}, {generation: 1}]) {
        assert.ok(!terminal({...issue, ...edit}, current));
    }
    assert.ok(!terminal({...issue, length: 2, offset: 1}, job));
});

test("a previous worker cannot complete a later run", t => {
    const created = [];
    globalThis.Worker = class {
        constructor(path) {
            assert.equal(path, "/worker.mjs");
            created.push(this);
        }
        terminate() { this.closed = true; }
        postMessage(data, transfer) { this.job = structuredClone(data, {transfer}); }
        send(data) { this.onmessage({data}); }
    };
    const seen = [];
    const client = new LocalEngineClient({
        failed: code => seen.push(code),
        ready: () => seen.push("ready"),
        result: data => seen.push(data.type),
    });
    t.after(() => { client.close(); delete globalThis.Worker; });
    assert.ok(!client.decodeHex(encode("00"), 1));
    client.start();
    client.start();
    assert.equal(created.length, 1);
    const first = created[0];
    first.send({v: 1, type: "ready"});
    const source = encode("41");
    assert.ok(client.decodeHex(source, 2));
    assert.equal(source.byteLength, 0);
    assert.ok(!client.decodeHex(encode("42"), 2));
    client.close();
    assert.ok(first.closed);
    client.start();
    const current = created[1];
    current.send({v: 1, type: "ready"});
    assert.ok(!client.decodeHex(encode("42"), 1));
    assert.ok(client.decodeHex(encode("42"), 3));
    first.send(answer);
    assert.deepEqual(seen, ["ready", "ready"]);
    assert.ok(client.running);
    current.send({...answer, run: 2, generation: 3});
    assert.ok(!client.running);
    current.send(answer);
    assert.deepEqual(seen, ["ready", "ready", "done", "stopped"]);
    assert.ok(current.closed);
});
