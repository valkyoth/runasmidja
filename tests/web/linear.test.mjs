import test from "node:test";
import assert from "node:assert/strict";
import {accepts, terminal} from "../../web/protocol.mjs";
import {plan, diagnostic} from "../../web/linear.mjs";
import {catalogue} from "../../web/operations.mjs";

const hex = {operation: "hex.decode", revision: 1, arguments: {}};
const utf8 = {...hex, operation: "text.decode"};
const xor = {...hex, operation: "bytes.xor", arguments: {mask: 32}};
const ids = {run: 2, generation: 1};
const job = {type: "linear", ...ids, length: 4, plan: plan([hex, utf8], 4)};
const request = {...ids, v: 2, type: "linear", steps: [hex, utf8], length: 4, bytes: new ArrayBuffer(4)};
const answer = {...ids, v: 2, type: "output", kind: "Utf8", consumed: 4, length: 2, bytes: new ArrayBuffer(2)};
const failure = {...ids, v: 2, ...diagnostic(0x02020002)};

test("preflight includes window, validation and admission work before execution", () => {
    const encode = {...hex,operation:"text.encode"};
    for (const [steps, last, step] of [
        [[utf8,encode],26210,1], [[xor,xor],32763,1], [Array(16).fill(xor),4094,15],
    ]) {
        assert.equal(plan(steps,last).invalid,null);
        assert.deepEqual(plan(steps,last+1).invalid,{code:"limit_exceeded",step});
    }
    assert.equal(plan(Array(16).fill(xor),4095).work,131073);
    assert.equal(plan([utf8,encode],0).work,6);
    assert.equal(plan([hex],4098).work,2+4098+2049+2);
    assert.equal(plan([{...hex,operation:"hex.encode"}],2049).work,2+2049+4098+2);
    assert.equal(plan([xor,xor,encode],32768).invalid.code,"incompatible_type");
    const bad = {...job, plan:plan([xor,xor],32768), length:32768};
    const limit = {...failure, code:"limit_exceeded",step:1,offset:null};
    assert.ok(terminal(limit,bad));
    assert.ok(!terminal({...limit, step:0},bad));
});

test("snapshot exact public arguments and reject extra input before transfer", () => {
    assert.ok(Object.isFrozen(catalogue) && Object.isFrozen(catalogue[1].argument.values));
    assert.ok(accepts(request, 1, 1));
    assert.ok(!accepts(request, 2, 1));
    assert.ok(!accepts(request, 1, 2));
    assert.ok(!accepts({...request, v:1}, 0, 0));
    const steps = [structuredClone(xor)];
    const snapshot = plan(steps, 0);
    steps[0].arguments.mask = 0;
    assert.equal(snapshot.recipe[0].arguments.mask, 32);
    assert.equal(snapshot.slots[0][3], 33);
    assert.ok(plan(Array(16).fill(utf8),32768).invalid);
    for (const bad of [null, [], Array(17).fill(xor), Array(2), [xor,,hex], [null],
        Object.assign([hex], {extra: "hidden"}), [Object.create(hex)], [{...hex, revision: 2}],
        [{...hex, title: "user"}], [{...hex, operation:"unknown.step"}],
        [{...xor, arguments:{}}], [{...xor, arguments:{mask:1, extra:0}}],
        [{...hex, arguments: {get x() {throw Error();}}}], [{...hex, arguments: []}]]) {
        assert.equal(plan(bad,2),null);
        assert.ok(!accepts({...request, steps:bad},0,0));
    }
    for (const mask of [-0, -1, 256, "1", false, {}, null, NaN, 1.1, 1n]) {
        assert.equal(plan([{...xor,arguments:{mask}}],0),null);
    }
    for (const mask of [0,1,254,255]) {
        assert.equal(plan([{...xor,arguments:{mask}}],0).slots[0][3], mask + 1);
    }
});

test("linear output binds step input size, type and exact request identities", () => {
    assert.ok(terminal(answer,job));
    assert.ok(terminal(failure,job));
    for (const change of [{v:1}, {run:1}, {generation:0}, {extra:1}, {generation:2}, {type:"done"}]) {
        assert.ok(!terminal({...answer,...change},job));
        assert.ok(!terminal({...failure,...change},job));
    }
    for (const change of [{kind:"Bytes"}, {consumed:2}, {length:1}, {bytes:new ArrayBuffer(1)},
        {bytes:new Uint8Array([0xff,0xff]).buffer}, {bytes:new ArrayBuffer(2,{maxByteLength:32})}]) {
        assert.ok(!terminal({...answer,...change},job));
    }
    for (const change of [{code:"invalid_digit"}, {offset:2}, {step:2}, {step:null},
        {step:-0}, {step:0}, {code:"other"}, {offset:null}, {bytes:new ArrayBuffer(0)}]) {
        assert.ok(!terminal({...failure,...change},job));
    }
    assert.throws(()=>diagnostic(0xff000000));
    const invalid = {...job, plan:plan([utf8,hex], 4)};
    assert.ok(!terminal(answer,invalid));
    assert.ok(!terminal(failure,invalid));
    assert.ok(terminal({...ids,v:2,...diagnostic(0x03020000)},invalid));
    assert.ok(!terminal({...ids,v:2,...diagnostic(0x03010000)},invalid));
});
