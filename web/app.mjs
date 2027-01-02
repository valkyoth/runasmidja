import {LIMIT, QUERY_LIMIT, encode, next, preview} from "./protocol.mjs";
import {describe, descriptor} from "./forms.mjs";
import {LocalEngineClient} from "./client.mjs";

const el = id => document.getElementById(id);
const input = el("input");
const run = el("run");
const example = "48656c6c6f";
const bytesLabel = n => n.toLocaleString("en-US") + (n === 1 ? " byte" : " bytes");
let generation = 1;
let exhausted = false;
const term = el("term");
const match = el("match");
const defaultHint = match.textContent;
let awaitingMatch = false;
const client = new LocalEngineClient({
    ready: controls,
    result(data) {
        controls();
        if (generation !== data.generation) return;
        if (data.type === "catalogue" || data.type === "invalid-query") {
            if (awaitingMatch && el("guide").open) showMatch(data);
            return;
        }
        show(data);
    },
    failed(reason) {
        if (el("guide").open) lookupStatus("Close Help and restart the decoder to search again.");
        if (reason === "exhausted") return exhaust();
        controls();
        const errors = {
            timeout: "Time limit reached. Restart the decoder and try a smaller input.",
            startup: "The local decoder could not load. Restart it to retry.",
            stopped: "The local decoder stopped. Restart it and run again.",
        };
        problem(errors[reason] ?? errors.stopped);
    },
});

function clearResult() {
    el("plain").textContent = "";
    el("hex").textContent = "";
    el("result").hidden = true;
    el("waiting").hidden = false;
    el("produced").textContent = "0 bytes";
    el("hint").textContent = "Run the decoder to see your result.";
    el("problem").textContent = "";
    input.removeAttribute("aria-invalid");
    el("announcement").textContent = "";
}

function problem(text) {
    clearResult();
    el("hint").textContent = "No output was produced.";
    el("problem").textContent = text;
}

function controls() {
    const decoding = client.running && !client.searching;
    run.disabled = !client.available || client.searching || exhausted;
    el("find").disabled = !client.available || client.running || exhausted;
    el("run-label").textContent = decoding ? "Cancel" : "Run";
    run.classList.toggle("running", decoding);
    el("output").setAttribute("aria-busy", String(decoding));
    el("retry").hidden = client.active || exhausted;
}

function stop() {
    client.close();
    controls();
}

function exhaust() {
    exhausted = true;
    stop();
    problem("Session limit reached. Reload the page to start again.");
}

function show(data) {
    clearResult();
    if (data.type === "problem") {
        const pos = (data.offset + 1).toLocaleString("en-US");
        problem(data.reason === "missing"
            ? "Digit " + pos + " needs a partner. Add a hex digit or remove this one."
            : "At position " + pos + ", use 0–9 or A–F. Leave out spaces and prefixes.");
        input.setAttribute("aria-invalid", "true");
        input.focus();
        // The entire valid prefix is ASCII, so byte and UTF-16 offsets agree.
        const width = input.value.codePointAt(data.offset) > 0xffff ? 2 : 1;
        input.setSelectionRange(data.offset, data.offset + width);
        return;
    }
    const {hex, text} = preview(new Uint8Array(data.bytes));
    el("waiting").hidden = true;
    el("result").hidden = false;
    el("plain").textContent = text === null ? "Binary data. No valid UTF-8 preview." :
        (data.length === 0 ? "Empty output" : text);
    el("plain").classList.toggle("note", text === null || !data.length);
    el("hex").textContent = hex || "—";
    el("produced").textContent = bytesLabel(data.length);
    el("announcement").textContent = "Decoded " + bytesLabel(data.length) + " locally.";
}

function start() {
    if (client.active || exhausted) return;
    clearResult();
    client.start();
    controls();
}

function edited() {
    const cancelled = client.running && !client.searching;
    if (cancelled) stop();
    clearResult();
    try {
        generation = next(generation);
    } catch {
        return exhaust();
    }
    const size = encode(input.value)?.byteLength;
    el("length").textContent = size === undefined ? "Over limit" : bytesLabel(size);
    if (cancelled) problem("Cancelled. Restart the decoder when you are ready.");
    if (size === undefined) problem("Use at most 32,768 bytes of input.");
}

function submit() {
    if (!client.available || client.searching || exhausted) return;
    if (client.running) {
        stop();
        return problem("Cancelled. Restart the decoder when you are ready.");
    }
    clearResult();
    const bytes = encode(input.value);
    if (bytes === null) return problem("Use at most 32,768 bytes of input.");
    if (client.decodeHex(bytes, generation)) {
        el("hint").textContent = "Decoding locally…";
        controls();
    }
}

function replace(value) {
    input.value = value;
    edited();
    input.focus();
}

function lookupStatus(text, state = "") {
    awaitingMatch = false;
    el("details").replaceChildren();
    match.className = state;
    match.textContent = text;
    if (state === "invalid") term.setAttribute("aria-invalid", "true");
    else term.removeAttribute("aria-invalid");
}

function badQuery() {
    lookupStatus("Enter a nonblank term of up to 128 UTF-8 bytes without controls.", "invalid");
}

function showMatch(data) {
    if (data.type === "invalid-query") return badQuery();
    if (data.operation === null) return lookupStatus("No installed operation matches.");
    const row = descriptor(data.operation, data.revision);
    if (!row) return badQuery();
    lookupStatus(row.title + " · " + row.id + " · revision " + row.revision, "hit");
    describe(el("details"), row);
}

function find() {
    if (el("find").disabled || !el("guide").open) return;
    if (term.value.length > QUERY_LIMIT || !term.value.isWellFormed()) return badQuery();
    const bytes = encode(term.value);
    if (!bytes?.byteLength || bytes.byteLength > QUERY_LIMIT) return badQuery();
    lookupStatus("Searching locally…");
    awaitingMatch = client.findOperation(bytes, generation);
    controls();
}

function clearLookup() {
    term.value = "";
    lookupStatus(defaultHint);
}

el("find").addEventListener("click", find);
term.addEventListener("input", () => lookupStatus(defaultHint));
term.addEventListener("drop", event => event.preventDefault());
term.addEventListener("paste", event => {
    const raw = event.clipboardData?.getData("text/plain");
    const space = QUERY_LIMIT - term.value.length + term.selectionEnd - term.selectionStart;
    if (raw === undefined || raw.length > space || /[\r\n]/.test(raw)) {
        event.preventDefault();
        badQuery();
    }
});
term.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.repeat && !event.isComposing) {
        event.preventDefault();
        find();
    }
});
el("guide").addEventListener("close", clearLookup);

input.value = example;
input.addEventListener("input", edited);
input.addEventListener("drop", event => event.preventDefault());
input.addEventListener("paste", event => {
    const paste = event.clipboardData?.getData("text/plain");
    const space = LIMIT - input.value.length + input.selectionEnd - input.selectionStart;
    if (paste === undefined || paste.length > space) {
        event.preventDefault();
        if (client.running) stop();
        problem("Paste cancelled. Use at most 32,768 bytes of input.");
    }
});
run.addEventListener("click", submit);
el("retry").addEventListener("click", start);
el("reset").addEventListener("click", () => replace(""));
el("example").addEventListener("click", () => replace(example));
el("help").addEventListener("click", () => {
    el("guide").showModal();
    if (!client.active) lookupStatus("Close Help and restart the decoder to search again.");
});
el("close").addEventListener("click", () => el("guide").close());
document.addEventListener("keydown", event => {
    if (event.isComposing || event.repeat || el("guide").open) return;
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        if (!client.running) submit();
    } else if (client.running && event.key === "Escape") submit();
});
window.addEventListener("pagehide", () => {
    stop();
    clearLookup();
    input.value = "";
    clearResult();
});
window.addEventListener("pageshow", event => {
    if (event.persisted) { edited(); start(); }
});
edited();
start();
