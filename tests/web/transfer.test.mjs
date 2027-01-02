import assert from "node:assert/strict";
import test from "node:test";
import {LocalEngineClient} from "../../web/client.mjs";
import {plan} from "../../web/linear.mjs";
import {Sender, Receiver, MAX_CREDITS, PAGE} from "../../web/transfer.mjs";

const steps = [{operation:"hex.encode", revision:1, arguments:{}}];
const job = length => ({v:2, run:1, generation:2, type:"linear", length, steps,
    bytes:new ArrayBuffer(length)});
const client = request => new Receiver({...request, plan:plan(request.steps, request.length)});
const hooks = {
    step:()=>0, push:()=>0, read:i=>i & 255,
    finish:n=>n*2,
};

function transcript(length, wasm=hooks) {
    const m = job(length);
    const sender = new Sender(m, wasm);
    const receiver = client(m);
    const frames = [];
    const credits = [];
    let ack;
    for (let n = 1; n <= MAX_CREDITS + 1; n++) {
        const f = sender.next(ack);
        assert.equal(f.seq,n);
        frames.push(f);
        const event = receiver.receive(f);
        if (event.result) {
            assert.throws(() => receiver.receive(f));
            assert.throws(() => sender.next(ack));
            return {frames, credits, result:event.result};
        }
        assert.equal(event.progress.seq,n);
        assert.equal(event.progress.stage,f.type);
        assert.deepEqual(Object.keys(event.progress).sort(),
            ["generation","position","run","seq","stage","total","type","v"]);
        assert.ok(event.progress.position <= event.progress.total);
        assert.ok(!f.bytes || (f.type === "page" && f.bytes.byteLength <= PAGE));
        ack = event.ack;
        credits.push(ack);
    }
    assert.fail("Unbounded transcript");
}

test("all byte and page boundaries have a single private terminal result", () => {
    for (const n of [0,1,2047,2048,2049,4095,4096,4097,16384,32767,32768]) {
        const {result, frames, credits} = transcript(n);
        assert.equal(result.type, "output");
        assert.equal(result.bytes.byteLength,n*2);
        assert.ok(new Uint8Array(result.bytes).every((b,i)=>b===(i&255)));
        assert.equal(credits.length, Math.max(1,Math.ceil(n/PAGE)) + 1 + Math.ceil(2*n/PAGE));
        assert.equal(frames.at(-1).type,"complete");
        assert.equal(frames.length,credits.length+1);
        assert.ok(credits.length <= MAX_CREDITS);
        if (n === 32768) assert.equal(credits.length, MAX_CREDITS);
    }
});

const edits = [{v:1}, {v:3}, {run:0}, {run:2}, {generation:1}, {generation:3},
    {seq:0}, {seq:-0}, {seq:NaN}, {extra:1}, {type:"linear"}];

test("sender rejects missing, stale, cross-stage and repeated credit", () => {
    const {credits} = transcript(4097);
    for (const [i, ack] of credits.entries()) {
        for (const edit of [...edits, {stage:"progress"}, {seq:ack.seq+1}, {seq:ack.seq-1}]) {
            const sender = new Sender(job(4097),hooks);
            sender.next();
            for (const earlier of credits.slice(0,i)) sender.next(earlier);
            assert.throws(()=>sender.next({...ack,...edit}));
            assert.throws(()=>sender.next(ack));
        }
    }
    const waiting = new Sender(job(0),hooks);
    waiting.next();
    assert.throws(()=>waiting.next());
    assert.throws(()=>new Sender(job(1),{...hooks, step:()=>-1}));
    for (const change of [{push:()=>-1},{finish:()=>1},{finish:()=>-1},{read:()=>-1},{read:()=>256}]) {
        assert.throws(()=>transcript(1,{...hooks,...change}));
    }
});

test("no partial output after gaps, replay, bad positions or wrong frame shape", () => {
    const {frames} = transcript(4097);
    for (const [i,f] of frames.entries()) {
        const bad = [...edits, {seq:f.seq+1}, {seq:f.seq-1}, {type:"output"}];
        if (f.type==="read") bad.push({position:f.position-1}, {position:4098});
        if (f.type==="computed") bad.push({length:0},{kind:"Utf8"},{length:65537});
        if (f.type==="page") bad.push({start:f.start+1},{start:-0},
            {bytes:new ArrayBuffer(4097)}, {bytes:new ArrayBuffer(0)},
            {bytes:new ArrayBuffer(f.bytes.byteLength,{maxByteLength:8192})},
            {bytes:new Uint8Array(f.bytes.byteLength)});
        for (const edit of bad) {
            const receiver = client(job(4097));
            for (const earlier of frames.slice(0,i)) assert.ok(!receiver.receive(earlier).result);
            assert.throws(()=>receiver.receive({...f,...edit}));
            assert.throws(()=>receiver.receive(f));
        }
    }
});

test("no credits reach a replacement worker when progress closes a job", t => {
    const workers = [];
    globalThis.Worker = class {
        constructor() { workers.push(this); }
        terminate() { this.closed = true; }
        postMessage(frame, transfer) {
            this.sent = structuredClone(frame, {transfer});
        }
        send(data) { this.onmessage({data}); }
    };
    const seen = [];
    const api = new LocalEngineClient({
        ready:()=>seen.push("ready"), result:()=>seen.push("result"), failed:()=>seen.push("failed"),
        progress:()=>{ api.close(); api.start(); throw new Error("old callback"); },
    });
    t.after(()=>{api.close();delete globalThis.Worker;});
    api.start();
    workers[0].send({v:1,type:"ready"});
    assert.ok(api.runRecipe(steps,new ArrayBuffer(8),2));
    const {frames} = transcript(8);
    workers[0].send(frames[0]);
    assert.ok(workers[0].closed);
    workers[1].send({v:1,type:"ready"});
    workers[0].send(frames[1]);
    assert.equal(workers[1].sent,undefined);
    assert.deepEqual(seen,["ready","ready"]);
    assert.ok(api.available);
});
