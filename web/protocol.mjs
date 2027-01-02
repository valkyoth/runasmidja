// Closed v1 envelopes. The only payload is an exact transferred byte buffer.
import {acceptsLinear, completed} from "./linear.mjs";
import {catalogue} from "./operations.mjs";
export const LIMIT = 32768;
export const QUERY_LIMIT = 128;
export const DEADLINE = 2000;
const MAX = 0xffffffff;

const integer = (n, min, max) => Number.isSafeInteger(n) && n >= min && n <= max && !Object.is(n, -0);
const identifier = n => integer(n, 1, MAX);
const fields = (m, keys) => m !== null && typeof m === "object" &&
    Object.getPrototypeOf(m) === Object.prototype && Reflect.ownKeys(m).length === keys.length &&
    keys.every(k => Object.hasOwn(m, k)) && m.v === 1;
const exact = (data, size) => data instanceof ArrayBuffer && !data.resizable &&
    !data.detached && data.byteLength === size;

export function next(n) {
    if (!integer(n, 0, MAX - 1)) throw new RangeError("Start a fresh session");
    return n + 1;
}

export function accepts(m, previousRun, previousGeneration) {
    if (m?.v === 2) {
        return identifier(m.run) && m.run > previousRun &&
            identifier(m.generation) && m.generation >= previousGeneration &&
            integer(m.length, 0, LIMIT) && exact(m.bytes, m.length) && acceptsLinear(m);
    }
    return fields(m, ["v", "type", "run", "generation", "length", "bytes"]) &&
        identifier(m.run) && m.run > previousRun &&
        identifier(m.generation) && m.generation >= previousGeneration &&
        ((m.type === "decode" && integer(m.length, 0, LIMIT)) ||
         (m.type === "find" && integer(m.length, 1, QUERY_LIMIT))) && exact(m.bytes, m.length);
}

export function ready(m) {
    return fields(m, ["v", "type"]) && m.type === "ready";
}

export function terminal(m, job) {
    if (!m || m.run !== job.run || m.generation !== job.generation ||
        !identifier(m.run) || !identifier(m.generation) || !integer(job.length, 0, LIMIT)) return false;
    if (job.type === "linear") return completed(m, job);
    if (job.type === "find") {
        if (!integer(job.length, 1, QUERY_LIMIT)) return false;
        if (m.type === "invalid-query") return fields(m, ["v", "type", "run", "generation"]);
        return m.type === "catalogue" &&
            fields(m, ["v", "type", "run", "generation", "operation", "revision"]) &&
            (catalogue.some(row => row.id === m.operation && row.revision === m.revision) ||
             (m.operation === null && m.revision === null));
    }
    if (job.type !== "decode") return false;
    if (m.type === "done") {
        return fields(m, ["v", "type", "run", "generation", "length", "consumed", "bytes"]) &&
            integer(m.consumed, 0, LIMIT) && m.consumed === job.length &&
            integer(m.length, 0, LIMIT / 2) && m.length * 2 === job.length && exact(m.bytes, m.length);
    }
    return fields(m, ["v", "type", "run", "generation", "length", "reason", "offset"]) &&
        m.type === "problem" && m.length === job.length && integer(m.offset, 0, job.length - 1) &&
        (m.reason === "invalid" ||
         (m.reason === "missing" && job.length % 2 === 1 && m.offset === job.length - 1));
}

// Never silently accept a truncated UTF-8 conversion.
export function encode(value) {
    if (value.length > LIMIT) return null;
    const source = new Uint8Array(Math.min(LIMIT, 3 * value.length));
    const {read, written} = new TextEncoder().encodeInto(value, source);
    if (read !== value.length) return null;
    return source.buffer.slice(0, written);
}

export function preview(bytes) {
    if (!(bytes instanceof Uint8Array) || bytes.length > LIMIT / 2) throw new RangeError("Output limit");
    const hex = Array.from(bytes, x => x.toString(16).padStart(2, "0")).join(" ");
    let text;
    try {
        text = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true}).decode(bytes);
    } catch {
        return {hex, text: null};
    }
    // Keep invisible control and direction changes visible in the preview.
    text = text.replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/gu,
        c => "\\u{" + c.codePointAt(0).toString(16) + "}");
    return {hex, text};
}
