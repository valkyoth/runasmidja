// Local application client for search, hex.decode and approved linear runs. No DOM or HTTP fallback.
import {Receiver} from "./transfer.mjs";
import {plan} from "./linear.mjs";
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
                    if (owner === this.#worker) this.#fail("stopped");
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

    // The host calls this only after explicit user approval of these steps and input.
    runRecipe(steps, bytes, generation) {
        if (!(bytes instanceof ArrayBuffer)) return false;
        const checked = plan(steps, bytes.byteLength);
        return !!checked && this.#submit("linear", bytes, generation, checked);
    }

    #submit(type, bytes, generation, checked) {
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
        const current = {type, run, generation, length, plan: checked, deadline: performance.now() + DEADLINE};
        if (checked) current.receiver = new Receiver(current);
        this.#job = current;
        this.#timer = setTimeout(() => {
            if (current === this.#job) this.#fail("timeout");
        }, DEADLINE);
        try {
            const frame = checked ? {v: 2, type, run, generation, length, bytes, steps: checked.recipe}
                : {v: 1, type, run, generation, length, bytes};
            this.#worker.postMessage(frame, [bytes]);
            if (checked && !bytes.detached) throw new Error("Input transfer");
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
        const current = this.#job;
        if (!current) return this.#fail("stopped");
        if (performance.now() >= current.deadline) return this.#fail("timeout");
        if (current.receiver) {
            const event = current.receiver.receive(data);
            if (event.ack) {
                this.#events.progress?.(event.progress);
                if (current !== this.#job) return;
                if (performance.now() >= current.deadline) return this.#fail("timeout");
                this.#worker.postMessage(event.ack);
                return;
            }
            data = event.result;
        } else if (!terminal(data, current)) return this.#fail("stopped");
        if (performance.now() >= current.deadline) return this.#fail("timeout");
        clearTimeout(this.#timer);
        this.#job = undefined;
        this.#events.result(data);
    }
}
