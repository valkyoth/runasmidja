import assert from "node:assert/strict";
import {connect} from "./linear-browser.mjs";

async function monitor(worker) {
    await worker.evaluate(() => {
        const sample = self.counts = {push:0, read:0, calls:0, pages:0, detached:0,
            bytes:0, peak:0, frames:0, tasks:0, outstanding:0, max:0, memory:0};
        const incoming = self.onmessage;
        const post = self.postMessage.bind(self);
        self.onmessage = event => {
            sample.tasks++;
            if (event.data.type==="ack") sample.outstanding--;
            incoming(event);
        };
        self.postMessage = (data, list) => {
            sample.frames++;
            if (data.type!=="complete") {
                sample.outstanding++;
                sample.max = Math.max(sample.max,sample.outstanding);
            }
            if (data.type==="page") {
                sample.pages++;
                sample.bytes += data.bytes.byteLength;
                sample.peak = Math.max(sample.peak, data.bytes.byteLength);
            }
            post(data, list);
            if (data.bytes?.detached) sample.detached++;
        };
        // Count actual ABI calls. Keep the original module and all functions.
        const Instance = WebAssembly.Instance;
        WebAssembly.Instance = new Proxy(Instance, {
            construct(Target,args) {
                const instance = Reflect.construct(Target,args);
                const exports = {...instance.exports};
                sample.memory = exports.memory.buffer.byteLength;
                for (const [name,fn] of Object.entries(exports)) {
                    const key = name.endsWith("seed_push") ? "push" :
                        name.endsWith("seed_read") ? "read" : name.endsWith("linear_finish") ? "calls" : null;
                    if (key) exports[name] = (...argv) => {sample[key]++;return fn(...argv);};
                }
                return {exports};
            }
        });
    });
}

async function start(page) {
    const next = page.waitForEvent("worker");
    await connect(page);
    return next;
}

async function pauseAndMeasure({context,opened,traffic}) {
    const page = await opened(context);
    const worker = await start(page);
    await monitor(worker);
    const baseline = traffic.length;
    await context.setOffline(true);
    await page.evaluate(() => {
        const send = Worker.prototype.postMessage;
        Worker.prototype.postMessage = function(frame, list) {
            if (frame.type==="ack" && frame.stage==="page" && !window.resume) {
                window.resume = () => send.call(this,frame,list);
                return;
            }
            return send.call(this, frame, list);
        };
        window.pending = window.linearTest.send([{operation:"hex.encode",revision:1,arguments:{}}],
            new Uint8Array(32768).fill(0xab), 1).then(result => {window.returned=true;return result;});
    });
    await page.waitForFunction(()=>!!window.resume);
    const paused = await worker.evaluate(()=>self.counts);
    assert.equal(paused.push,32768);
    assert.equal(paused.calls,1);
    assert.equal(paused.read,4096);
    assert.equal(paused.outstanding,1);
    // Allow multiple event-loop turns. With no credit the worker cannot send.
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
    assert.deepEqual(await worker.evaluate(()=>self.counts),paused);
    assert.ok(!await page.evaluate(()=>window.returned));
    const progress = await page.evaluate(async () => {
        window.resume();
        const out = await window.pending;
        if (out.type !== "output" || !new Uint8Array(out.bytes).every((b,i)=>b===97+i%2)) {
            throw new Error("Missing or corrupt terminal output");
        }
        return window.linearTest.progress;
    });
    assert.equal(progress.length,25);
    for (const [i,event] of progress.entries()) {
        assert.equal(event.seq,i+1);
        assert.equal(event.stage,i<8 ? "read" : i===8 ? "computed" : "page");
        assert.ok(!("bytes" in event));
    }
    const counts = await worker.evaluate(()=>self.counts);
    assert.deepEqual(counts, {push:32768, read:65536, calls:1, pages:16, detached:16,
        bytes:65536, peak:4096, frames:26, tasks:26, outstanding:0, max:1, memory:2097152});
    assert.deepEqual(traffic.slice(baseline),[]);
    console.log("Max linear run measured in actual Wasm", JSON.stringify(counts));
    await page.evaluate(()=>window.linearTest.close());
    await context.setOffline(false);
    await page.close();
}

async function corrupt({context,opened}) {
    const page = await opened(context);
    for (const fault of ["generation","version","gap","replay","cross-command","oversize",
        "duplicate","early","bad-page","hold"]) {
        const worker = await start(page);
        const closed = worker.waitForEvent("close",{timeout:5000});
        if (fault==="bad-page") {
            await worker.evaluate(()=>{
                const post = self.postMessage.bind(self);
                self.postMessage=(data,list)=>{
                    if (data.type==="page") data.start++;
                    post(data,list);
                };
            });
        }
        const startTime = performance.now();
        const result = await page.evaluate(async which => {
            const send = Worker.prototype.postMessage;
            Worker.prototype.postMessage = function(frame,list) {
                if (frame.type === "linear" && which==="oversize") {
                    frame.steps=Array(17).fill(frame.steps[0]);
                }
                if (frame.type==="ack") {
                    if (which==="generation") frame.generation++;
                    if (which==="version") frame.v=1;
                    if (which==="gap") frame.seq++;
                    if (which==="replay" && frame.seq===2) frame.seq=1;
                    if (which==="cross-command") frame.type="decode";
                    if (which==="duplicate" && frame.seq===1) send.call(this,frame);
                    if (which==="early") frame.stage="page";
                    if (which==="hold" && frame.stage==="page") return;
                }
                return send.call(this,frame,list);
            };
            try {
                const out = await window.linearTest.send([{operation:"hex.encode",revision:1,arguments:{}}],
                    new Uint8Array(4097), 3);
                return [out.type,out.reason,!!out.bytes];
            } finally { Worker.prototype.postMessage = send; }
        },fault);
        assert.deepEqual(result,["failed",fault==="hold" ? "timeout":"stopped",false],fault);
        if (fault==="hold") assert.ok(performance.now()-startTime >= 1900);
        await closed;
    }
    await page.close();
    console.log("Actual worker rejected stale, cross-command, repeated and missing credits without publication");
}

export async function transfers(harness) {
    await pauseAndMeasure(harness);
    await corrupt(harness);
}
