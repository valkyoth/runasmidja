// The only source of labels and choices is the bundled, reviewed catalogue.
import {catalogue} from "./operations.mjs";

export function descriptor(id, revision) {
    return catalogue.find(row => row.id === id && row.revision === revision);
}

function element(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
}

export function argumentControl(row) {
    const field = row.argument;
    if (!field) return null;
    const label = element("label", field.label);
    label.className = "argument";
    let input;
    if (field.kind === "choice") {
        input = document.createElement("select");
        for (const token of field.values) {
            const option = element("option", token);
            option.value = token;
            option.defaultSelected = token === field.default;
            input.append(option);
        }
    } else if (field.kind === "byte") {
        input = document.createElement("input");
        input.type = "text";
        input.inputMode = "numeric";
        input.maxLength = 4;
        input.required = true;
        input.placeholder = "0–255";
        input.spellcheck = false;
    } else {
        throw new TypeError("Unsupported public control");
    }
    input.autocomplete = "off";
    input.name = field.name;
    label.append(input);
    return label;
}

// Inert examples are reviewed literals. These controls never acquire payload
// access or execute the example. Editing a lookup discards any field choices.
export function describe(container, row) {
    const caption = row.argument?.kind === "byte" ? "Example with " + row.argument.example :
        (row.argument?.default ? "Default example" : "Example");
    const example = element("p", caption + "  ");
    example.append(element("code", row.sample), " → ", element("code", row.result));
    container.append(element("p", row.help), example);
    const field = argumentControl(row);
    if (field) container.append(field);
    const warning = row.lossy ? "Different inputs can give the same result." : "Lossless for a fixed setting.";
    container.append(element("p", warning + "  Preview only."));
}
