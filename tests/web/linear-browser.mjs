// Frozen cross-client cases. This uses a separate real worker through the
// application client while the page's ordinary decoder stays undisturbed.
import assert from "node:assert/strict";

const step = (operation, args = {}) => ({operation, revision: 1, arguments: args});
const d = step("hex.decode"), e = step("hex.encode");
const t = step("text.decode"), b = step("text.encode");
const upper = step("hex.encode", {case: "upper"});
const xor = number => step("bytes.xor", {mask: number});

function flags(steps) {
    return ["--recipe", ...steps.map(item => {
        const [option] = Object.values(item.arguments);
        return item.operation + "@1" + (option === undefined ? "" : "=" + option);
    })];
}

export async function connect(page) {
    await page.evaluate(async () => {
        const {LocalEngineClient} = await import("/client.mjs");
        await new Promise((resolve, reject) => {
            let publish = null;
            const progress = [];
            const client = new LocalEngineClient({
                ready: resolve,
                progress(event) { progress.push(event); },
                result(frame) { publish(frame); },
                failed(reason) {
                    if (publish) publish({type:"failed", reason});
                    else reject(new Error("Second worker failed"));
                },
            });
            window.linearTest = {
                progress,
                close: () => client.close(),
                send(steps, source, generation) {
                    return new Promise(done => {
                        publish = done;
                        const buffer = new Uint8Array(source).buffer;
                        if (!client.runRecipe(steps, buffer, generation)) done({type:"refused", detached: buffer.detached});
                        else if (!buffer.detached) done({type:"retained"});
                    });
                },
            };
            client.start();
        });
    });
}

async function submit(page, steps, input, generation) {
    return page.evaluate(async ([steps, data, generation]) => {
        const frame = await window.linearTest.send(steps, data, generation);
        if (frame.bytes) frame.bytes = Array.from(new Uint8Array(frame.bytes));
        return frame;
    }, [steps, Array.from(Buffer.from(input)), generation]);
}

export async function linearRecipes({context, opened, native, traffic}) {
    const page = await opened(context);
    await connect(page);
    const start = traffic.length;
    await context.setOffline(true);
    let generation = 1;
    const cases = [
        [[d,t], "48656c6c6f", "Hello", "Utf8"],
        [[d,t,b,xor(32),upper], "48656c6c6f", "68454C4C4F"],
        [[e,d,t,b], "\0\ufeffé", "\0\ufeffé"],
        [[e,d,xor(3),t], "", "", "Utf8"],
        [[d,d,d], "33343331", "A"],
        [[t,b,t], "𐍈Γøa\u0301".repeat(800), "𐍈Γøa\u0301".repeat(800), "Utf8"],
        [[e,d,t], "a".repeat(4095)+"🦀", "a".repeat(4095)+"🦀", "Utf8"],
        [[upper], Buffer.alloc(32768, 0xab), "AB".repeat(32768)],
        [[e,d], "X".repeat(16384), "X".repeat(16384)],
        [[xor(255)], Buffer.from([0,1,255]), Buffer.from([255,254,0])],
        [Array(16).fill(xor(0)), "abc", "abc"],
        [Array(16).fill(xor(1)), "x".repeat(4094), "x".repeat(4094)],
        [[xor(1),xor(1)], "x".repeat(32763), "x".repeat(32763)],
        [[t,b], "a".repeat(26210), "a".repeat(26210)],
    ];
    for (const [steps, input, bytes, kind="Bytes"] of cases) {
        const cli = native(input, flags(steps));
        assert.equal(cli.status, 0);
        assert.equal(cli.stderr.length, 0);
        assert.ok(cli.stdout.equals(Buffer.from(bytes)));
        const frame = await submit(page, steps, input, generation++);
        assert.equal(frame.type, "output", JSON.stringify({...frame, bytes: undefined}));
        assert.equal(frame.kind, kind);
        assert.ok(Buffer.from(frame.bytes).equals(cli.stdout));
        assert.equal(frame.consumed, Buffer.byteLength(input));
        assert.equal(frame.length, cli.stdout.length);
    }
    for (const [steps,input,code,index,offset=null] of [
        [[d,t,b], "41F09080", "invalid_utf8", 1, 1],
        [[d,d,t], "34313267", "invalid_digit", 1, 3],
        [[t,b], Buffer.from([0,0xed,0xa0,0x80]), "invalid_utf8", 0, 1],
        [[t,d], "0x", "incompatible_type", 1],
        [[d], "F", "out_of_range", 0],
        [[e,d], "x".repeat(16385), "out_of_range", 1],
        [[xor(1),xor(2)], "x".repeat(32768), "limit_exceeded", 1],
        [[xor(1),xor(1)], "x".repeat(32764), "limit_exceeded", 1],
        [[t,b], "a".repeat(26211), "limit_exceeded", 1],
        [[t,b], Buffer.alloc(32768,255), "limit_exceeded", 1],
        [Array(16).fill(xor(1)), "x".repeat(4095), "limit_exceeded", 15],
    ]) {
        const cli = native(input, flags(steps));
        assert.equal(cli.status, 1);
        assert.equal(cli.stdout.length, 0);
        assert.equal(cli.stderr.toString(), code+" step="+index+(offset === null ? "" : " byte="+offset)+"\n");
        const out = await submit(page, steps, input, generation++);
        assert.deepEqual(out, {v:2, run:generation-1, generation:generation-1, type:"error", code, step:index, offset});
    }
    for (const steps of [[],[xor(-1)],[xor(256)],[xor("0")],[{...d,revision:2}],
        [step("hex.encode",{case:"Upper"})],[{...e, label:"private"}],Array(17).fill(d)]) {
        const result = await submit(page,steps,"unused",generation);
        assert.deepEqual(result, {type:"refused", detached:false});
    }
    assert.equal((await submit(page, [d], "41", generation)).type,"output");
    assert.equal(await page.locator("#input").inputValue(), "48656c6c6f");
    assert.ok(await page.locator("#result").isHidden());
    assert.deepEqual(traffic.slice(start), []);
    await page.evaluate(() => window.linearTest.close());
    await context.setOffline(false);
    await page.close();
    console.log("CLI and offline dedicated Wasm worker match on linear runs, errors and max expansion");
}
