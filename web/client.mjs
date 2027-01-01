// Local application client for search and hex.decode. No DOM or HTTP fallback.
import {DEADLINE, LIMIT, QUERY_LIMIT, next, ready, terminal} from "./protocol.mjs";

const workerPath = "/worker.mjs";
let policy;
function staticWorkerUrl() {
    if (!globalThis.trustedTypes) return workerPath;
    policy ??= trustedTypes.createPolicy("runasmidja-static", {
        createScriptURL(value) {
            if (value !== workerPath) throw new TypeError("Worker path");
            return workerPath;
        },
    });
    return policy.createScriptURL(workerPath);
}

export class LocalEngineClient {
    #worker;
    #timer;
    #job;
    #events;
    #runId = 0;
    #lastGeneration = 0;
    #ready = false;

    constructor(events) {
        this.#events = events;
    }

    get active() { return !!this.#worker; }
    get available() { return this.#ready; }
    get running() { return !!this.#job; }
    get searching() { return this.#job?.type === "find"; }

    start() {
        if (this.active) return;
        try {
            const owner = new Worker(staticWorkerUrl(), {type: "module", name: "Runasmidja hex"});
            this.#worker = owner;
            owner.onmessage = event => {
                if (owner !== this.#worker) return;
                try {
                    this.#receive(event.data);
                } catch {
                    this.#fail("stopped");
                }
            };
            owner.onmessageerror = owner.onerror = event => {
                event.preventDefault();
                if (owner === this.#worker) this.#fail("stopped");
            };
            this.#timer = setTimeout(() => {
                if (owner === this.#worker && !this.#ready) this.#fail("startup");
            }, 5000);
        } catch {
            this.#fail("startup");
        }
    }

    // Ownership of the exact source buffer moves to the worker on success.
    decodeHex(bytes, generation) {
        return this.#submit("decode", bytes, generation);
    }

    findOperation(bytes, generation) {
        if (!(bytes instanceof ArrayBuffer) || !bytes.byteLength || bytes.byteLength > QUERY_LIMIT) return false;
        return this.#submit("find", bytes, generation);
    }

    #submit(type, bytes, generation) {
        if (!this.#ready || this.#job || !Number.isSafeInteger(generation) ||
            generation < 1 || generation > 0xffffffff || generation < this.#lastGeneration ||
            !(bytes instanceof ArrayBuffer) || bytes.detached || bytes.resizable || bytes.byteLength > LIMIT) {
            return false;
        }
        try {
            this.#runId = next(this.#runId);
        } catch {
            this.#fail("exhausted");
            return false;
        }
        this.#lastGeneration = generation;
        const run = this.#runId;
        const length = bytes.byteLength;
        const current = {type, run, generation, length, deadline: performance.now() + DEADLINE};
        this.#job = current;
        this.#timer = setTimeout(() => {
            if (current === this.#job) this.#fail("timeout");
        }, DEADLINE);
        try {
            this.#worker.postMessage({v: 1, type, run, generation, length, bytes}, [bytes]);
            return true;
        } catch {
            this.#fail("stopped");
            return false;
        }
    }

    close() {
        clearTimeout(this.#timer);
        this.#worker?.terminate();
        this.#worker = undefined;
        this.#job = undefined;
        this.#ready = false;
    }

    #fail(reason) {
        this.close();
        this.#events.failed(reason);
    }

    #receive(data) {
        if (!this.#ready) {
            if (!ready(data)) return this.#fail("startup");
            clearTimeout(this.#timer);
            this.#ready = true;
            this.#events.ready();
            return;
        }
        if (!this.#job || !terminal(data, this.#job)) return this.#fail("stopped");
        if (performance.now() >= this.#job.deadline) return this.#fail("timeout");
        clearTimeout(this.#timer);
        this.#job = undefined;
        this.#events.result(data);
    }
}
