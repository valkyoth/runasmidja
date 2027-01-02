// v2 transport. Every hand-off is a message task. Never replenish the
// total deadline on progress. There is only one outstanding frame per job.
import {OUTPUT_LIMIT, completed, diagnostic, plan} from "./linear.mjs";

export const PAGE = 4096;
export const MAX_CREDITS = 8 + 1 + OUTPUT_LIMIT / PAGE;

function requireFrame(ok) {
    if (!ok) throw new RangeError("Invalid transfer");
}

function header(frame, ids, n) {
    requireFrame(frame !== null && typeof frame === "object" &&
        Object.getPrototypeOf(frame) === Object.prototype && frame.v === 2 &&
        frame.run === ids.run && frame.generation === ids.generation &&
        frame.seq === n && n >= 1 && n <= MAX_CREDITS + 1);
}

function fields(frame, ...extra) {
    const keys = ["v", "run", "generation", "seq", "type", ...extra];
    requireFrame(Reflect.ownKeys(frame).length === keys.length && keys.every(k => Object.hasOwn(frame, k)));
}

// Worker side. One immutable Wasm instance is owned until this run closes.
export class Sender {
    #ids;
    #wasm;
    #plan;
    #source;
    #length;
    #read = 0;
    #sent = 0;
    #seq = 0;
    #stage;
    #closed = false;

    constructor(request, wasm) {
        this.#ids = {v: 2, run: request.run, generation: request.generation};
        this.#wasm = wasm;
        this.#source = new Uint8Array(request.bytes);
        this.#length = request.length;
        this.#plan = plan(request.steps, request.length);
        requireFrame(this.#source.length === request.length && this.#plan);
        for (const fields of this.#plan.slots) requireFrame(wasm.step(...fields) === 0);
    }

    // Only the worker loop calls next. It destroys this object on any exception.
    next(ack) {
        requireFrame(!this.#closed);
        this.#closed = true;
        if (this.#seq) {
            header(ack, this.#ids, this.#seq);
            fields(ack, "stage");
            requireFrame(ack.type === "ack" && ack.stage === this.#stage);
        } else {
            requireFrame(ack === undefined);
        }
        const ids = {...this.#ids, seq: ++this.#seq};
        if (!this.#stage || this.#read < this.#length) {
            const end = Math.min(this.#source.length, this.#read + PAGE);
            for (; this.#read < end; this.#read++) {
                requireFrame(this.#wasm.push(this.#read, this.#source[this.#read]) === 0);
            }
            if (this.#read === this.#length) this.#source = undefined;
            return this.#wait({...ids, type:"read", position:this.#read});
        }
        if (this.#stage === "read") {
            const size = this.#wasm.finish(this.#read, ids.run, ids.generation, this.#plan.slots.length);
            requireFrame(Number.isSafeInteger(size) && size >= 0);
            if (size > OUTPUT_LIMIT) return {...ids, ...diagnostic(size)};
            requireFrame(!this.#plan.invalid && size === this.#plan.size);
            return this.#wait({...ids, type:"computed", length:size, kind:this.#plan.kind});
        }
        if (this.#sent < this.#plan.size) {
            const start = this.#sent;
            const size = Math.min(PAGE, this.#plan.size - start);
            const bytes = new Uint8Array(size);
            for (let i = 0; i < size; i++) {
                const b = this.#wasm.read(start + i);
                requireFrame(Number.isSafeInteger(b) && b >= 0 && b <= 255);
                bytes[i] = b;
            }
            this.#sent += size;
            return this.#wait({...ids, type:"page", start, bytes:bytes.buffer});
        }
        return {...ids, type:"complete"};
    }

    #wait(frame) {
        requireFrame(this.#seq <= MAX_CREDITS);
        this.#stage = frame.type;
        this.#closed = false;
        return frame;
    }
}

// Client side. Private page staging never reaches event callbacks.
export class Receiver {
    #ids;
    #job;
    #seq = 0;
    #read = 0;
    #written = 0;
    #output;
    #closed = false;

    constructor(job) {
        this.#ids = {v:2, run:job.run, generation:job.generation};
        this.#job = {length:job.length, plan:job.plan};
    }

    receive(m) {
        requireFrame(!this.#closed);
        this.#closed = true;
        header(m, this.#ids, ++this.#seq);
        const {length, plan:p} = this.#job;
        if (this.#seq === 1 || this.#read < length) {
            fields(m, "position");
            this.#read = Math.min(length, this.#read + PAGE);
            requireFrame(m.type === "read" && Object.is(m.position, this.#read));
            return this.#credit("read", this.#read, length);
        }
        if (!this.#output) {
            if (m.type === "error") {
                fields(m, "code", "step", "offset");
                const {seq, ...result} = m;
                requireFrame(completed(result, this.#job));
                return {result};
            }
            fields(m, "length", "kind");
            requireFrame(m.type === "computed" && !p.invalid && Object.is(m.length, p.size) &&
                p.size <= OUTPUT_LIMIT && m.kind === p.kind);
            this.#output = new Uint8Array(p.size);
            return this.#credit("computed", length, length);
        }
        if (this.#written < p.size) {
            fields(m, "start", "bytes");
            const count = Math.min(PAGE, p.size - this.#written);
            requireFrame(m.type === "page" && Object.is(m.start, this.#written) &&
                m.bytes instanceof ArrayBuffer && !m.bytes.detached && !m.bytes.resizable &&
                m.bytes.byteLength === count);
            this.#output.set(new Uint8Array(m.bytes), this.#written);
            this.#written += count;
            return this.#credit("page", this.#written, p.size);
        }
        fields(m);
        requireFrame(m.type === "complete");
        const result = {...this.#ids, type:"output", kind:p.kind, consumed:length,
            length:p.size, bytes:this.#output.buffer};
        requireFrame(completed(result, this.#job));
        this.#output = undefined;
        return {result};
    }

    #credit(stage, position, total) {
        requireFrame(this.#seq <= MAX_CREDITS);
        this.#closed = false;
        return {
            ack: {...this.#ids, type:"ack", seq:this.#seq, stage},
            progress: {...this.#ids, type:"progress", seq:this.#seq, stage, position, total},
        };
    }
}
