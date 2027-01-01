// Read only the two digest-pinned snapshots. Never import or execute a reference module.
import {parse} from "../.local/reference-driver/node_modules/acorn/dist/acorn.mjs";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {posix} from "node:path";

const sources = JSON.parse(readFileSync(0, "utf8"));
const operation = "src/core/operations/";
const key = k => k.name ?? k.value;
const sha = s => createHash("sha256").update(s).digest("hex");
const trees = new Map();

function syntax(path) {
    if (!trees.has(path)) {
        const source = sources[path];
        if (!Object.hasOwn(sources, path) || typeof source !== "string" ||
            source.length > 1048576) throw Error("Missing source");
        trees.set(path, parse(source, {sourceType: "module", ecmaVersion: 2026}));
    }
    return trees.get(path);
}

function unique(list, message) {
    if (list.length !== 1) throw Error(message);
    return list[0];
}

function propertyMap(node) {
    if (node.type !== "ObjectExpression") throw Error("Expected object");
    const result = Object.create(null);
    for (const p of node.properties) {
        if (p.type !== "Property" || p.computed || p.kind !== "init" ||
            Object.hasOwn(result, key(p.key))) throw Error("Ambiguous property");
        result[key(p.key)] = p.value;
    }
    return result;
}

function declaration(file, name, depth) {
    if (depth > 20) throw Error("Too many references");
    for (const node of syntax(file).body) {
        if (node.type === "ImportDeclaration") {
            const spec = node.specifiers.find(x => x.local.name === name);
            if (!spec) continue;
            const source = posix.join(posix.dirname(file), node.source.value);
            if (!source.startsWith("src/core/lib/") || !spec.imported) throw Error("Unsupported binding " + name);
            return declaration(source, spec.imported.name, depth + 1);
        }
        const outer = node.declaration ?? node;
        if (outer.type === "VariableDeclaration" && outer.kind === "const") {
            const item = outer.declarations.find(d => d.id.name === name);
            if (item) return {node: item.init, file};
        }
    }
    throw Error("Missing constant " + name + " in " + file);
}

const text = (node, file) => sources[file].slice(node.start, node.end);
function opaque(node, file, reason) {
    // Data table contents, hints and executable presets stay at their origin.
    return {reason, file, start: node.start, end: node.end, sha256: sha(text(node, file))};
}

function value(node, file, depth = 0) {
    if (depth > 20 || !node) throw Error("Invalid configuration");
    const read = child => value(child, file, depth + 1);
    const raw = text(node, file);
    if (node.type === "Literal") {
        if (node.regex || typeof node.value === "bigint" ||
            (typeof node.value === "number" && !Number.isFinite(node.value))) throw Error("Unsupported literal");
        if (typeof node.value === "string" && node.value.length > 100) return opaque(node, file, "long data");
        if (typeof node.value === "string" && node.value.includes("-----BEGIN ")) return opaque(node, file, "PEM label");
        return node.value;
    }
    if (node.type === "Identifier") {
        const resolved = declaration(file, node.name, depth);
        return value(resolved.node, resolved.file, depth + 1);
    }
    if (node.type === "ArrayExpression") {
        const items = [];
        for (const entry of node.elements) {
            if (entry.type === "SpreadElement") items.push(...read(entry.argument));
            else items.push(read(entry));
        }
        if (items.length > 4096) throw Error("Oversized choices");
        return items;
    }
    if (node.type === "ObjectExpression") {
        const properties = propertyMap(node);
        return Object.fromEntries(Object.entries(properties).map(([k, v]) => [k, read(v)]));
    }
    if (node.type === "MemberExpression" && !node.computed) {
        if (raw === "Number.MAX_SAFE_INTEGER") return Number.MAX_SAFE_INTEGER;
        if (raw === "Number.MIN_SAFE_INTEGER") return Number.MIN_SAFE_INTEGER;
        if (raw === "EMAIL_REGEX.source") return opaque(node, file, "preset expression");
        const resolved = declaration(file, node.object.name, depth);
        return value(propertyMap(resolved.node)[node.property.name], resolved.file, depth + 1);
    }
    if (node.type === "UnaryExpression" && node.operator === "-" && node.argument.type === "Literal") {
        return -read(node.argument);
    }
    if (raw === "1024 * 512") return 524288;
    if (node.type === "CallExpression") {
        if (/^Object\.keys\([A-Z_]+\)$/.test(raw)) {
            const resolved = declaration(file, node.arguments[0].name, depth);
            return Object.keys(propertyMap(resolved.node));
        }
        if (node.callee.property?.name === "concat") {
            const base = read(node.callee.object);
            const arg = unique(node.arguments, "Expected one concat");
            const dynamic = text(arg, file);
            if (["moment.tz.names()", "hljs.listLanguages()"].includes(dynamic)) {
                return [...base, opaque(arg, file, "external options")];
            }
            return base.concat(read(arg));
        }
        if (/^"[A-Z0-9]+"\.split\(""\)$/.test(raw)) return read(node.callee.object).split("");
        if (raw === 'Utils.escapeHtml("\\\\n\\\\n")') return "\\n\\n";
        if (node.callee.name === "rotorsFormat") return opaque(node, file, "preset table");
    }
    throw Error("Unhandled static metadata " + file + " " + node.type + " " + node.start);
}

function inputList(node, file) {
    if (!node) return [];
    if (node.type === "ArrayExpression") {
        return node.elements.map(item => {
            const props = propertyMap(item);
            const sensitive = /\b(?:key|passphrase|password|salt|secret|iv|nonce|token|credential)\b/i;
            return Object.fromEntries(Object.entries(props).map(([k, p]) => {
                if (k === "hint") return [k, opaque(p, file, "hint")];
                if (k === "value" && sensitive.test(props.name.value) &&
                    typeof p.value === "string" && p.value.length) {
                    return [k, opaque(p, file, "credential-like example")];
                }
                return [k, value(p, file)];
            }));
        });
    }
    const parts = node.callee?.property?.name === "concat";
    const map = parts ? node.callee.object : node;
    const source = text(map, file).replace(/\s+/g, "");
    const fixed = 'Object.keys(FILE_SIGNATURES).map(cat=>{return{name:cat,type:"boolean",value:';
    if (![fixed + "true};})", fixed + 'cat==="Miscellaneous"?false:true};})'].includes(source))
        throw Error("Unknown generated argument list");
    const keys = value(map.callee.object, file);
    const generated = keys.map(name => ({name, type: "boolean",
        value: source === fixed + "true};})" || name !== "Miscellaneous"}));
    return parts ? generated.concat(inputList(unique(node.arguments, "Extra args"), file)) : generated;
}

function metadata(file) {
    const body = syntax(file).body;
    const def = unique(body.filter(x => x.type === "ExportDefaultDeclaration"), file).declaration;
    const op = unique(body.filter(x => x.type === "ClassDeclaration" && x.id?.name === def.name &&
        x.superClass?.name === "Operation"), file);
    const ctor = unique(op.body.body.filter(x => x.kind === "constructor"), file).value.body;
    const props = Object.create(null);
    for (const item of ctor.body) {
        const expr = item.expression;
        if (expr?.type !== "AssignmentExpression" || expr.left.object?.type !== "ThisExpression") continue;
        const name = expr.left.property.name;
        if (expr.operator !== "=" || expr.left.computed || Object.hasOwn(props, name)) throw Error(file);
        props[name] = expr.right;
    }
    const info = {};
    for (const name of ["name", "module", "inputType", "outputType", "presentType", "manualBake", "flowControl"]) {
        if (props[name]) info[name] = value(props[name], file);
    }
    info.config = inputList(props.args, file);
    return info;
}

function visit(node, fn) {
    if (!node?.type) return;
    fn(node);
    for (const arg of Object.values(node)) {
        if (Array.isArray(arg)) for (const el of arg) visit(el, fn);
        else if (arg?.type) visit(arg, fn);
    }
}

const ops = Object.create(null);
const tests = Object.create(null);
for (const path of Object.keys(sources).sort()) {
    if (path.startsWith(operation) && path.endsWith(".mjs")) {
        ops[path] = metadata(path);
    } else if (path.startsWith("tests/operations/tests/") && path.endsWith(".mjs")) {
        const records = [];
        visit(syntax(path), n => {
            if (n.type !== "Property") return;
            if (key(n.key) === "recipeConfig") {
                const steps = [];
                const config = n.value.type === "Identifier" ? declaration(path, n.value.name, 0).node : n.value;
                if (config.type !== "ArrayExpression") throw Error("Dynamic recipe");
                visit(config, x => {
                    if (x.type === "Property" && key(x.key) === "op") {
                        if (typeof x.value?.value !== "string") throw Error("Dynamic operation name");
                        steps.push(x.value.value);
                    }
                });
                if (steps.length !== config.elements.length) throw Error("Missing step");
                records.push({position: n.value.start, steps});
            }
        });
        tests[path] = records;
    }
}
const excluded = "src/node/config/excludedOperations.mjs";
const nodeList = unique(syntax(excluded).body.filter(x => x.type === "ExportDefaultDeclaration"), excluded);
process.stdout.write(JSON.stringify({ops, tests, excluded: value(nodeList.declaration, excluded)}));
