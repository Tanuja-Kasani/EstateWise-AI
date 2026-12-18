const labels = JSON.parse(document.getElementById("app")?.dataset.labels ?? "{}");
export const t = (text, values = {}) => (labels[text] ?? text).replace(/\{(\w+)\}/g, (part, key) => values[key] ?? part);
export const telugu = document.documentElement.lang === "te";

// Fetch resolves for HTTP errors, so check the status before using the JSON.
export async function request(url, { method = "GET", data, signal } = {}) {
    const headers = { Accept: "application/json" };
    if (data !== undefined) headers["Content-Type"] = "application/json";
    if (method === "POST" || method === "DELETE") {
        headers["X-CSRF-Token"] = document.querySelector('meta[name="csrf-token"]').content;
    }

    let response;
    try {
        response = await fetch(url, { method, headers, signal, body: data === undefined ? undefined : JSON.stringify(data) });
    } catch (error) {
        if (error.name === "AbortError") throw error;
        throw new Error(t(navigator.onLine ? "Connection failed. Please check your internet and try again."
            : "You are offline. Reconnect to search or load results."));
    }
    if (response.status === 204) return null;
    const payload = await response.json().catch(() => null);
    if (!response.ok) throw new Error(telugu
        ? t("The service could not complete this request. Check your details and try again.")
        : payload?.error ?? `Request failed (HTTP ${response.status}). Please try again.`);
    if (payload === null || typeof payload !== "object") throw new Error(t("The service could not complete this request. Check your details and try again."));
    return payload;
}

export const byId = id => document.getElementById(id);
const currency = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
export const money = value => Number.isFinite(value) ? currency.format(value) : "Unavailable";
export const decimal = value => Number.isFinite(value) ? value.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "—";
export const human = value => value == null ? "—" : t(value.replaceAll("_", " "));
export const pathLabel = path => path.map(node => node.kind === "state" ? t(node.name) : node.name).join(" › ");

// textContent keeps all names and backend results in text, even if they contain HTML characters.
export function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = String(text);
    if (className) node.className = className;
    return node;
}

export function status(node, message, error = false) {
    node.textContent = message;
    node.dataset.error = String(error);
}

export function action(label, handler, secondary = true) {
    const button = element("button", label, secondary ? "button secondary" : "button");
    button.type = "button";
    button.addEventListener("click", () => handler(button));
    return button;
}

export async function busy(button, work) {
    button.disabled = true;
    try { return await work(); }
    finally { button.disabled = false; }
}

export function formData(form) {
    const result = {};
    for (const [key, value] of new FormData(form)) {
        if (value === "") continue;
        const control = form.elements.namedItem(key);
        result[key] = control.type === "number" ? Number(value) : value.trim();
    }
    return result;
}

export function table(headers, rows, highlight = null) {
    const result = element("table");
    const head = result.createTHead().insertRow();
    for (const label of headers) {
        const cell = element("th", label);
        cell.scope = "col";
        head.append(cell);
    }
    const body = result.createTBody();
    rows.forEach((values, row) => {
        const tr = body.insertRow();
        values.forEach((value, column) => {
            const cell = element(column === 0 ? "th" : "td", value ?? "—");
            if (column === 0) cell.scope = "row";
            if (highlight?.(row, column)) cell.className = "highlight";
            tr.append(cell);
        });
    });
    return result;
}
