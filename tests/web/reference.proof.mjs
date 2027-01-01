// Optional parser exercise. The synthetic sources are inert data.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";

function parse(args) {
    const source = {
        "src/core/operations/Example.mjs": [
            "throw Error('must never run');",
            "class Example extends Operation {",
            "constructor() { this.name='Example'; this.inputType='string'; this.outputType='byteArray';",
            "this.module='Test'; this.args=" + args + "; }}",
            "export default Example;",
        ].join("\n"),
        "src/node/config/excludedOperations.mjs": "export default [];",
        "tests/operations/tests/Sample.mjs": "const r = [{op:'Example'}]; add({recipeConfig: r});",
    };
    return spawnSync(process.execPath, ["scripts/reference_ast.mjs"], {
        encoding: "utf8", input: JSON.stringify(source), timeout: 5000,
    });
}

const ok = parse("[{name:'Key',type:'text',value:'synthetic-value'}]");
assert.equal(ok.status, 0);
assert.ok(!ok.stdout.includes("synthetic-value"));
const parsed = JSON.parse(ok.stdout);
assert.deepEqual(Object.values(parsed.tests)[0][0].steps, ["Example"]);
assert.equal(Object.values(parsed.ops)[0].config[0].value.reason, "credential-like example");
for (const input of ["[...unknown]", "runMe()", "[{name:'a',name:'b'}]", "[{value:dynamic()}]",
    "[{get value() { return 'unsafe'; }}]", "[{type:'text',value:missingSymbol}]"]) {
    const result = parse(input);
    assert.ok(result.status > 0);
    assert.equal(result.stdout, "");
}
console.log("Static extraction, recipe references, redaction and unknown expressions passed");
