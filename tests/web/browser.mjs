// Real browser checks are opt-in, separate from the code-only CI job.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {chromium} from "../../.local/browser-driver/node_modules/playwright-core/index.mjs";

const [executablePath, origin, binary] = process.argv.slice(2);
const browser = await chromium.launch({executablePath, headless: true, chromiumSandbox: true});
const errors = [];
const traffic = [];
const headers = new Map();

function native(value) {
    const child = spawnSync(binary, [], {input: value, timeout: 5000, maxBuffer: 65536});
    assert.ifError(child.error);
    return child;
}

async function opened(context) {
    const page = await context.newPage();
    page.setDefaultTimeout(5000);
    page.on("pageerror", e => errors.push(e.name));
    page.on("response", r => headers.set(new URL(r.url()).pathname, r.headers()));
    await page.goto(origin);
    await page.locator("#run:enabled").waitFor();
    assert.equal(page.workers().length, 1);
    const worker = page.workers()[0];
    assert.equal(worker.url(), origin + "worker.mjs");
    assert.ok(await page.evaluate(() => window.crossOriginIsolated));
    assert.ok(await worker.evaluate(() => self instanceof DedicatedWorkerGlobalScope &&
        self.crossOriginIsolated && typeof document === "undefined"));
    return page;
}

async function ordinary(context) {
    const page = await opened(context);
    const input = page.locator("#input");
    const result = page.locator("#result");
    const worker = page.workers()[0];
    for (const path of ["/", "/app.mjs", "/worker.mjs", "/protocol.mjs", "/client.mjs"]) {
        const h = headers.get(path);
        assert.ok(h, path);
        assert.match(h["content-security-policy"], /connect-src 'none'/);
        assert.match(h["content-security-policy"], /require-trusted-types-for 'script'/);
        assert.ok(h["content-security-policy"].includes(path === "/worker.mjs" ?
            "worker-src 'none'" : "worker-src 'self'"));
        assert.equal(h["cross-origin-embedder-policy"], "require-corp");
        assert.equal(h["cross-origin-opener-policy"], "same-origin");
        assert.equal(h["cross-origin-resource-policy"], "same-origin");
        assert.equal(h["cache-control"], "no-store");
    }
    assert.ok(await result.isHidden());
    assert.equal(await input.inputValue(), "48656c6c6f");
    const baseline = traffic.length;
    const history = await page.evaluate(() => window.history.length);
    await context.setOffline(true);
    await input.focus();
    await page.keyboard.press("Control+Enter");
    await result.waitFor();
    assert.equal(await page.locator("#plain").textContent(), "Hello");
    assert.equal(await page.locator("#hex").textContent(), "48 65 6c 6c 6f");
    await page.locator("#reset").focus();
    await page.keyboard.press("Enter");
    assert.equal(await input.inputValue(), "");
    assert.ok(await result.isHidden());
    assert.equal(await page.locator("#plain").textContent(), "");
    await page.locator("#example").click();
    assert.equal(await input.inputValue(), "48656c6c6f");
    assert.ok(await result.isHidden());

    const sentinel = "<img src='/sample-check' onerror='alert(1)'>local-only-42";
    for (const text of ["", "48656c6c6f", "00FfaF", "e282ac", "ff", "00",
        Buffer.from(sentinel).toString("hex"), "Fe".repeat(2048), "9b".repeat(16384)]) {
        const expected = native(text);
        assert.equal(expected.status, 0);
        await input.fill(text);
        await page.locator("#run").click();
        await result.waitFor();
        const hex = await page.locator("#hex").textContent();
        assert.equal(hex, Array.from(expected.stdout, value => value.toString(16).padStart(2, "0")).join(" ") || "—");
        assert.equal(await page.locator("#plain *").count(), 0);
        if (text === "ff") assert.match(await page.locator("#plain").textContent(), /Binary/);
        if (text === "00") assert.equal(await page.locator("#plain").textContent(), "\\u{0}");
        if (expected.stdout.toString() === sentinel) assert.equal(await page.locator("#plain").textContent(), sentinel);
    }
    for (const text of ["48656c6c6", "0x41", "00 11", "00\n", "aZ", "00🪶", "AA".repeat(2048) + "G0"]) {
        const expected = native(text);
        assert.equal(expected.status, 1);
        assert.equal(expected.stdout.length, 0);
        const offset = Number(/at byte (\d+)/.exec(expected.stderr.toString())[1]);
        await input.fill(text);
        await page.locator("#run").click();
        await page.locator("#input[aria-invalid=true]").waitFor();
        assert.ok(await result.isHidden());
        assert.equal(await input.evaluate(e => e.selectionStart), offset);
        assert.equal(await input.evaluate(e => e.selectionEnd), offset + (text.includes("🪶") ? 2 : 1));
        assert.match(await page.locator("#problem").textContent(), text === "48656c6c6" ? /partner/ : /0–9/);
    }
    for (const oversized of ["0".repeat(32769), "é".repeat(16385)]) {
        await input.fill(oversized);
        await page.locator("#run").click();
        assert.match(await page.locator("#problem").textContent(), /32,768/);
        assert.ok(await result.isHidden());
    }
    await page.locator("#help").click();
    await page.keyboard.press("Escape");
    assert.ok(await page.locator("#guide").isHidden());
    assert.equal(await page.evaluate(() => window.history.length), history);
    assert.ok(await page.evaluate(async () => !localStorage.length && !sessionStorage.length &&
        !document.cookie && !(await indexedDB.databases()).length && !(await caches.keys()).length &&
        !(await navigator.serviceWorker.getRegistrations()).length));
    assert.equal(page.url(), origin);
    assert.deepEqual(traffic.slice(baseline), []);
    await context.setOffline(false);
    for (const scope of [page, worker]) {
        assert.ok(await scope.evaluate(async () => {
            try { await fetch("/forbidden"); return false; } catch { return true; }
        }));
    }
    assert.ok(await page.evaluate(() => {
        try { new Worker("/worker.mjs"); return false; } catch (e) { return e.name === "TypeError"; }
    }));
    assert.deepEqual(traffic.slice(baseline), []);
    for (const width of [320, 390, 768, 1024, 1440]) {
        await page.setViewportSize({width, height: 800});
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
    await page.close();
    console.log("Native parity, keyboard, errors, inert rendering, isolation, offline and no requests passed");
}

try {
    const context = await browser.newContext();
    context.on("request", r => traffic.push([r.method(), r.url()]));
    console.log("Sandboxed browser", browser.version());
    await ordinary(context);
    await faults(context);
    await rejectedRequests(context);
    assert.deepEqual(errors, []);
    const allowed = new Set(["", "app.mjs", "protocol.mjs", "client.mjs", "styles.css",
        "sky.svg", "rune.svg", "worker.mjs"]);
    for (const [method, url] of traffic) {
        assert.equal(method, "GET");
        assert.ok(url.startsWith(origin) && allowed.has(url.slice(origin.length)));
    }
} finally {
    await browser.close();
}

async function faults(context) {
    const page = await opened(context);
    const input = page.locator("#input");
    const submit = page.locator("#run");
    const retry = page.locator("#retry");
    for (const fault of ["stale", "generation", "malformed", "failure", "cancel", "timeout"]) {
        const worker = page.workers()[0];
        await worker.evaluate(which => {
            self.onmessage = ({data}) => {
                if (which === "stale") self.postMessage({...data, type: "done", run: data.run + 1,
                    length: 5, consumed: 10, bytes: new ArrayBuffer(5)});
                if (which === "malformed") self.postMessage({...data, type: "done", length: 5, consumed: 10});
                if (which === "generation") self.postMessage({...data, type: "done", generation: data.generation - 1,
                    length: 5, consumed: 10, bytes: new ArrayBuffer(5)});
                if (which === "failure") self.postMessage({type: "failed", v: 1});
                if (which === "timeout") {
                    const end = performance.now() + 4500;
                    while (performance.now() < end) { /* simulate a blocked provider */ }
                }
            };
        }, fault);
        const closed = worker.waitForEvent("close", {timeout: 5000});
        const start = performance.now();
        await submit.click();
        if (fault === "cancel") await input.fill("42");
        await retry.waitFor();
        await closed;
        if (fault === "timeout") {
            assert.ok(performance.now() - start >= 1900 && performance.now() - start < 4200);
            assert.match(await page.locator("#problem").textContent(), /Time limit/);
        }
        assert.ok(await page.locator("#result").isHidden());
        assert.equal(await page.locator("#plain").textContent(), "");
        await retry.click();
        await page.locator("#run:enabled").waitFor();
        await page.locator("#example").click();
        await submit.click();
        await page.locator("#result").waitFor();
        assert.equal(await page.locator("#plain").textContent(), "Hello");
    }
    await page.close();
    console.log("Wrong run/generation, malformed result, worker failure, edit, hard timeout and recovery passed");
}

async function rejectedRequests(context) {
    for (const fault of ["revision", "oversize", "length", "extra", "zero", "replay"]) {
        const page = await opened(context);
        await page.evaluate(which => {
            const send = Worker.prototype.postMessage;
            Worker.prototype.postMessage = function(frame, transfer) {
                switch (which) {
                    case "revision": frame.v = 7; break;
                    case "length": frame.length += 1; break;
                    case "oversize":
                        frame.bytes = new ArrayBuffer(32769);
                        frame.length = 32769;
                        transfer = [frame.bytes];
                        break;
                    case "extra": frame.unknown = true; break;
                    case "zero": frame.generation = 0; break;
                    case "replay": frame.run = 1; break;
                }
                return send.call(this, frame, transfer);
            };
        }, fault);
        const run = page.locator("#run");
        if (fault === "replay") {
            await run.click();
            await page.locator("#result").waitFor();
        }
        await run.click();
        await page.locator("#retry").waitFor();
        assert.ok(await page.locator("#result").isHidden());
        assert.equal(await page.locator("#hex").textContent(), "");
        await page.close();
    }
    console.log("Real worker rejected unknown version, oversize, wrong length, extra field, zero ID and replay");
}
