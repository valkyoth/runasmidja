// The build prepends immutable code and names. No network loader or dynamic scripts.
import {catalogue} from "./operations.mjs";
import {accepts} from "./protocol.mjs";

let lastRun = 0;
let lastGeneration = 0;
let closed = false;

function fail() {
    if (closed) return;
    closed = true;
    self.postMessage({v: 1, type: "failed"});
    self.close();
}

function execute(module, m) {
    const api = new WebAssembly.Instance(module).exports;
    if (api.memory.buffer.byteLength !== 2097152) throw new Error("Memory");
    const push = api[names.seed_push];
    const finish = api[names.seed_finish];
    const read = api[names.seed_read];
    const bytes = new Uint8Array(m.bytes);
    for (let i = 0; i < bytes.length; i++) {
        if (push(i, bytes[i]) !== 0) throw new Error("Input");
    }
    const ids = {v: 1, run: m.run, generation: m.generation};
    if (m.type === "find") {
        const match = api[names.seed_find](bytes.length, m.run, m.generation);
        if (match === 0x30000) return self.postMessage({...ids, type: "invalid-query"});
        if (match < 0 || match > catalogue.length) throw new Error("Catalogue");
        const item = match === 0 ? null : catalogue[match - 1];
        return self.postMessage({...ids, type: "catalogue",
            operation: item?.id ?? null, revision: item?.revision ?? null});
    }
    const result = finish(bytes.length, m.run, m.generation);
    if (result >= 0x10000) {
        const offset = result & 0xffff;
        const reason = result >>> 16;
        if ((reason !== 1 && reason !== 2) || offset >= bytes.length ||
            (reason === 2 && (bytes.length % 2 !== 1 || offset !== bytes.length - 1))) {
            throw new Error("Position");
        }
        self.postMessage({...ids, type: "problem", length: bytes.length,
            reason: reason === 1 ? "invalid" : "missing", offset});
        return;
    }
    if (result < 0 || result * 2 !== m.length) throw new Error("Length");
    const output = new Uint8Array(result);
    for (let i = 0; i < result; i++) {
        const value = read(i);
        if (value < 0 || value > 255) throw new Error("Output");
        output[i] = value;
    }
    self.postMessage({...ids, type: "done", consumed: m.length, length: result,
        bytes: output.buffer}, [output.buffer]);
}

try {
    const binary = Uint8Array.from(atob(code), c => c.charCodeAt(0));
    if (binary.length > 65536) throw new Error("Module");
    const module = await WebAssembly.compile(binary);
    const expected = new Set(["memory", names.seed_push, names.seed_finish, names.seed_read, names.seed_find]);
    const exported = WebAssembly.Module.exports(module);
    if (WebAssembly.Module.imports(module).length || exported.length !== 5 ||
        !exported.every(({name, kind}) => expected.has(name) &&
            kind === (name === "memory" ? "memory" : "function"))) throw new Error("Interface");
    self.onmessageerror = fail;
    self.onmessage = ({data}) => {
        if (closed || !accepts(data, lastRun, lastGeneration)) return fail();
        lastRun = data.run;
        lastGeneration = data.generation;
        try {
            execute(module, data);
        } catch {
            fail();
        }
    };
    self.postMessage({v: 1, type: "ready"});
} catch {
    fail();
}
