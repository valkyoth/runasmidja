// Public wire fixtures only. JSON.parse is not the eventual HTTP ingress validator.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

const examples = JSON.parse(readFileSync("docs/api/examples-v1.json", "utf8"));
const decimal = x => {
    if (typeof x !== "string" || !/^(?:0|[1-9][0-9]{0,19})$/.test(x)) throw new Error("syntax");
    const n = BigInt(x);
    if (n > 0xffffffffffffffffn) throw new RangeError("offset");
    return n;
};
assert.deepEqual(examples.recipe, {schema: 1, operation: "hex.decode", revision: 1});
for (const item of examples.artifacts) {
    const copy = JSON.parse(JSON.stringify(item));
    assert.deepEqual(copy, item);
    assert.deepEqual(Object.keys(copy).sort(), ["artifact", "generation", "length", "offset", "schema"]);
    const offset = decimal(copy.offset);
    const length = decimal(copy.length);
    assert.equal(offset.toString(), item.offset);
    assert.equal(length.toString(), item.length);
    assert.ok(offset + length <= 0xffffffffffffffffn);
}
for (const value of [0, 9007199254740993n, 123.5, true, null, "", "-1", "00", "1.1", "1e9", "18446744073709551616"]) {
    assert.throws(() => decimal(value));
}
assert.ok(examples.artifacts.some(x => decimal(x.offset) === 9007199254740993n));
assert.ok(examples.artifacts.some(x => decimal(x.offset) === 0xffffffffffffffffn));
console.log("JavaScript preserved all v1 byte ranges without Number conversion");
