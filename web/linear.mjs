// Closed v2 linear requests. Only primitive, reviewed public options cross.
import {catalogue} from "./operations.mjs";

export const WORK_LIMIT = 131072;
export const MAX_STEPS = 16;
export const OUTPUT_LIMIT = 65536;
const uint = (v, max) => Number.isSafeInteger(v) && !Object.is(v, -0) && v >= 0 && v <= max;
const plain = v => v !== null && typeof v === "object" && Object.getPrototypeOf(v) === Object.prototype;
const exact = (obj, keys) => plain(obj) && Reflect.ownKeys(obj).length === keys.length &&
    keys.every(k => Object.getOwnPropertyDescriptor(obj, k)?.enumerable &&
        Object.hasOwn(Object.getOwnPropertyDescriptor(obj, k), "value"));

function option(field, args) {
    if (exact(args, []) && (!field || field.kind === "choice")) return 0;
    if (!field || !exact(args, [field.name])) return null;
    const value = args[field.name];
    if (field.kind === "byte" && uint(value, 255)) return value + 1;
    if (field.kind === "choice" && field.values.includes(value)) return field.values.indexOf(value) + 1;
    return null;
}

// Snapshot the validated recipe before transferring input. This prediction
// constrains received messages. The Rust compiler always checks independently.
export function plan(steps, size) {
    if (!uint(size, 32768) || !Array.isArray(steps) || steps.length < 1 ||
        steps.length > MAX_STEPS || Reflect.ownKeys(steps).length !== steps.length + 1) return null;
    let kind = "Bytes";
    let invalid = null;
    let over = null;
    let work = 1 + steps.length;
    const slots = [];
    const recipe = [];
    const inputs = [];
    for (let i = 0; i < steps.length; i++) {
        const step = Object.getOwnPropertyDescriptor(steps, String(i))?.value;
        if (!exact(step, ["operation", "revision", "arguments"])) return null;
        const slot = catalogue.findIndex(row => row.id === step.operation && row.revision === step.revision);
        if (slot < 0) return null;
        const row = catalogue[slot];
        const arg = option(row.argument, step.arguments);
        if (arg === null) return null;
        recipe.push({operation: row.id, revision: row.revision, arguments: {...step.arguments}});
        slots.push([i, slot, row.revision, arg]);
        inputs.push(size);
        if (invalid) continue;
        if (kind !== row.input) invalid = {step: i, code: "incompatible_type"};
        else if (size > row.inputLimit || (row.id === "hex.decode" && size % 2 !== 0)) {
            invalid = {step: i, code: "out_of_range"};
        } else {
            if (row.id === "hex.decode") size /= 2;
            if (row.id === "hex.encode") size *= 2;
            if (size > row.outputLimit) invalid = {step: i, code: "out_of_range"};
            // The browser always runs with the default 4 KiB quantum.
            const source = inputs[i];
            const window = row.id === "hex.encode" ? 2048 : 4096;
            work += Math.max(1, Math.ceil(source / window)) + source + size;
            if (row.id === "text.decode") work += source + 1;
            if (work > WORK_LIMIT && !over) over = {step:i, code:"limit_exceeded"};
            kind = row.output;
        }
    }
    return {recipe, slots, size, kind, inputs, work, invalid:invalid ?? over};
}

export function acceptsLinear(m) {
    return exact(m, ["v", "type", "run", "generation", "length", "steps", "bytes"]) &&
        m.v === 2 && m.type === "linear" && !!plan(m.steps, m.length);
}

const errors = ["", "invalid_digit", "invalid_utf8", "incompatible_type", "out_of_range", "limit_exceeded"];

export function diagnostic(word) {
    const code = errors[word >>> 24];
    if (!code) throw new RangeError("Invalid status");
    const step = (word >>> 16) & 255;
    const offset = word & 65535;
    return {type: "error", code, step: step ? step - 1 : null, offset: offset ? offset - 1 : null};
}

function validText(bytes) {
    try {
        new TextDecoder("utf-8", {fatal:true, ignoreBOM:true}).decode(bytes);
        return true;
    } catch {
        return false;
    }
}

export function completed(m, job) {
    const p = job.plan;
    if (!p || m.v !== 2) return false;
    if (m.type === "output") {
        return !p.invalid && exact(m, ["v","type","run","generation","kind","length","consumed","bytes"]) &&
            uint(m.consumed, 32768) && m.consumed === job.length &&
            uint(m.length, OUTPUT_LIMIT) && m.length === p.size && m.kind === p.kind &&
            m.bytes instanceof ArrayBuffer && !m.bytes.resizable && !m.bytes.detached &&
            m.bytes.byteLength === p.size && (p.kind !== "Utf8" || validText(m.bytes));
    }
    if (m.type !== "error" || !exact(m, ["v","type","run","generation","code","step","offset"])) return false;
    if (m.step !== null && !uint(m.step, p.recipe.length - 1)) return false;
    if (p.invalid) return m.offset === null && m.code === p.invalid.code && m.step === p.invalid.step;
    if (m.code === "limit_exceeded") return m.offset === null;
    if (m.step === null || !uint(m.offset, p.inputs[m.step] - 1)) return false;
    const id = p.recipe[m.step].operation;
    return (m.code === "invalid_digit" && id === "hex.decode") ||
        (m.code === "invalid_utf8" && id === "text.decode");
}
