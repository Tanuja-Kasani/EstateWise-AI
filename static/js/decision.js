import {action, byId, decimal, element, human, money, status, request, t} from "./ui.js";
import {propertyCard, setDemoPhoto} from "./properties.js";
import {locationPicker} from "./locations.js";
import {area, description, features, impact, reasons, sourceNote, writeReport} from "./decision-report.js";

const form = byId("decision-form");
const field = name => form.elements.namedItem(name);
const places = locationPicker(form.querySelector("[data-locations]"));
const categoryInfo = JSON.parse(byId("app").dataset.categories);
const groups = {
    home:["Apartments","Independent Houses","Villas","Residential Plots"],
    agriculture:["Agricultural Land"], business:["Commercial Properties"],
    investment:Object.keys(categoryInfo)
};
const amenities = {
    "Apartments":["covered_parking","lift","security"], "Independent Houses":["covered_parking","garden"],
    "Villas":["covered_parking","garden","pool"], "Commercial Properties":["parking","security","power_backup"]
};
const extras = [...form.querySelectorAll("[name=extra]")];
const choices = byId("choices");
const results = byId("options");
const report = byId("report");
const message = byId("decision-status");
let current;
let experimenting = false;
let pending = false;
let reportTrigger;
const selected = new Map();
const selectionButtons = new Map();
const types = () => [field("category").value, ...extras.filter(el=>el.checked).map(el=>el.value)];
const amenityMenus = () => [...byId("amenity-controls").querySelectorAll("select")];

function syncCategory(useDefaultUnit = false) {
    const name = field("category").value;
    const info = categoryInfo[name];
    const supported = groups[field("purpose").value];
    for (const option of field("category").options) {
        option.hidden = option.disabled = !supported.includes(option.value);
    }
    // An extra category always needs an explicit tick. Offer only compatible types.
    for (const extra of extras) {
        const compatible = info.residential && categoryInfo[extra.value].residential;
        extra.parentElement.hidden = !compatible || name === extra.value;
        if (extra.parentElement.hidden) extra.checked = false;
    }
    byId("extra-types").hidden = !info.residential;
    const applicable = {...info, agriculture:name === "Agricultural Land", commercial:name === "Commercial Properties"};
    for (const part of form.querySelectorAll("[data-for]")) {
        part.hidden = !applicable[part.dataset.for];
        part.querySelector("input,select").disabled = part.hidden;
    }
    if (useDefaultUnit) field("area_unit").value = applicable.agriculture ? "acre" : name === "Residential Plots" ? "sq yd" : "sq ft";
    const previous = new Map(amenityMenus().map(menu=>[menu.name,menu.value]));
    const controls = byId("amenity-controls");
    controls.replaceChildren();
    for (const token of amenities[name] || []) {
        const label = element("label",human(token));
        const menu = element("select");
        menu.name = token;
        menu.add(new Option(t("No preference"),""));
        menu.add(new Option(t("Required"),"required"));
        menu.add(new Option(t("Preferred"),"preferred"));
        menu.value = previous.get(token) || "";
        label.append(menu);
        controls.append(label);
    }
    setDemoPhoto(byId("plan-image"), name);
    updatePlan();
}

function budget() {
    const text = field("budget").value;
    // Parse the typed decimal as whole rupees, without rounding the user's ceiling.
    const [whole,fraction=""] = text.split(".");
    const digits = field("unit").value.length - 1;
    if (!/^\d*\.?\d+$/.test(text) || /[1-9]/.test(fraction.slice(digits))) return 0;
    const amount = Number(whole + fraction.padEnd(digits,"0").slice(0,digits));
    return Number.isSafeInteger(amount) && amount <= 1e12 ? amount : 0;
}

function updatePlan() {
    byId("location-area").hidden = !field("fixed").checked;
    byId("source-note").textContent = sourceNote(field("source").value);
    const trial = experimenting && current;
    byId("plan-heading").textContent = t(trial ? "Original requirements" : "Your Budget");
    byId("plan-budget").textContent = trial ? money(current.original.criteria.max_budget_inr)
        : budget() ? money(budget()) : t("Enter your budget");
    byId("plan-summary").textContent = trial ? description(current.original) : types().map(c=>t(c)).join(", ");
    byId("decision-error").textContent = "";
}
field("purpose").addEventListener("change",()=>{
    field("category").value = groups[field("purpose").value][0];
    extras.forEach(el=>el.checked=false);
    syncCategory(true);
});
field("category").addEventListener("change",()=>{ extras.forEach(el=>el.checked=false); syncCategory(true); });
form.addEventListener("input",updatePlan);
form.addEventListener("change",updatePlan);
syncCategory(true);

function readPlan() {
    for (const input of form.elements) {
        if (input.willValidate && !input.validity.valid) {
            const parent = input.closest("details");
            if (parent) parent.open = true;
            input.focus();
            throw new Error(t(input.name === "budget" ? "Enter your budget" : "Check the highlighted search field."));
        }
    }
    if (!budget()) {
        field("budget").focus();
        throw new Error(t("Enter a positive whole-rupee amount up to ₹10,000 crore."));
    }
    const criteria = {purpose:field("purpose").value, source:field("source").value, categories:types(),
        max_budget_inr:budget(), area_unit:field("area_unit").value};
    if (field("fixed").checked) {
        if (places.restoring() || !places.selected()) {
            byId("decision-state").focus();
            throw new Error(t("Choose a location to continue."));
        }
        criteria.location_id = places.selected();
        criteria.suggest_other_locations = field("suggest").checked;
    }
    for (const key of ["min_area", ...Object.keys(features)]) {
        const input = field(key);
        if (!input.disabled && input.value) criteria[key] = input.type === "number" ? input.valueAsNumber : input.value;
    }
    for (const kind of ["required","preferred"]) {
        const road = kind + "_road_access";
        if (field(road).value) criteria[road] = [field(road).value];
        const tokens = amenityMenus().filter(menu=>menu.value === kind).map(menu=>menu.name);
        if (tokens.length) criteria[kind + "_amenities"] = tokens;
    }
    return {criteria, path:criteria.location_id ? places.path() : [], amount:field("budget").value,unit:field("unit").value};
}

async function edit(whatIf) {
    if (pending) return;
    experimenting = whatIf;
    const plan = current.trial || current.original;
    const q = plan.criteria;
    field("purpose").value = q.purpose;
    field("category").value = q.categories[0];
    field("source").value = q.source;
    for (const control of [field("purpose"),field("category"),field("source"),...extras]) control.disabled = whatIf;
    extras.forEach(el=>el.checked=q.categories.includes(el.value) && el.value !== q.categories[0]);
    field("fixed").checked = Boolean(q.location_id);
    field("suggest").checked = Boolean(q.suggest_other_locations);
    field("budget").value = plan.amount;
    field("unit").value = plan.unit;
    field("area_unit").value = q.area_unit;
    syncCategory();
    for (const key of ["min_area", ...Object.keys(features)]) field(key).value = q[key] ?? "";
    for (const key of ["preferred_road_access","required_road_access"]) field(key).value = q[key]?.[0] ?? "";
    for (const menu of amenityMenus()) {
        menu.value = q.required_amenities?.includes(menu.name) ? "required" :
            q.preferred_amenities?.includes(menu.name) ? "preferred" : "";
    }
    byId("form-title").textContent = t(whatIf ? "What-if analysis" : "Your requirements");
    byId("run").textContent = t(whatIf ? "Preview changes" : "Find my options");
    byId("cancel").hidden = false;
    status(message,"");
    results.hidden = true;
    form.hidden = false;
    byId("form-title").focus();
    await places.setPath(plan.path);
}

function syncButtons() {
    for (const [id, button] of selectionButtons) {
        button.setAttribute("aria-pressed", String(selected.has(id)));
        button.textContent = t(selected.has(id) ? "Remove from report" : "Compare in report");
    }
    const count = selected.size ? " (" + selected.size + ")" : "";
    for (const id of ["open-report","compare-report"]) byId(id).textContent = t("View decision report") + count;
}

function card(item, q) {
    const id = item.property_id;
    const reason = element("div",undefined,"reason");
    reason.append(element("strong",t("{left} left · {percent}% used", {left:money(item.remaining_inr),percent:decimal(item.budget_used_pct)})));
    for (const line of reasons(item,q)) reason.append(element("p",line));
    const feedback = element("p");
    feedback.setAttribute("role","status");
    reason.append(feedback);
    const button = action("",()=>{
        if (selected.has(id)) selected.delete(id);
        else if (selected.size < 3) selected.set(id,item);
        else return status(feedback,t("Remove one choice before adding a fourth."),true);
        syncButtons();
        status(feedback,t("{count} selected for your report.",{count:selected.size}));
    });
    selectionButtons.set(id,button);
    const node = propertyCard(item,{compareControl:button, explanation:reason, areaLabel:area(item,q.area_unit)});
    // Keep the in-memory original and scenario available when following a detail link.
    for (const link of node.querySelectorAll("a")) {
        link.target = "_blank";
        link.rel = "noopener";
        link.setAttribute("aria-label",link.textContent + " · " + t("Opens in a new tab"));
    }
    return node;
}

function drawResults(append=false) {
    const {original, trial, data, applied} = current;
    const plan = trial || original;
    const summary = data.scenario || data.original;
    const preview = trial && !applied;
    if (!append) {
        choices.replaceChildren();
        selectionButtons.clear();
        selected.clear();
    }
    form.hidden = report.hidden = true;
    results.hidden = false;
    byId("result-title").textContent = t(preview ? "What-if preview" : applied ? "Applied changes" : "Your options");
    byId("selection").textContent = description(plan);
    byId("apply").hidden = !preview;
    byId("reset").hidden = !trial;
    byId("what-if").classList.toggle("secondary",Boolean(preview));
    byId("impact").replaceChildren();
    if (trial) byId("impact").append(element("p",t("Original requirements") + " · " + description(original)),
        impact(data, plan.criteria.source, applied));
    byId("limits").textContent = sourceNote(plan.criteria.source) + " " + t("We use asking prices only. Taxes, registration and other costs are extra.");
    const alternatives = !summary.count && data.alternatives.length;
    byId("match-count").textContent = alternatives ? t("No exact matches. Other areas within budget")
        : summary.count ? t("{count} matching properties",{count:summary.count}) : t("No matches in this catalogue");
    byId("match-guide").textContent = summary.count || alternatives
        ? t("Compare up to three options in your report. Unlisted features are not assumed.")
        : t("Try another area or change a requirement. Your budget is unchanged.");
    choices.append(...(alternatives ? data.alternatives : data.matches).filter(i=>!selectionButtons.has(i.property_id)).map(i=>card(i,plan.criteria)));
    byId("next-options").hidden = data.next_offset == null;
    syncButtons();
    if (!append) byId("result-title").focus();
}

// Only explicit submissions make a request. The original snapshot never follows edits.
async function run(original, trial=null, offset=0) {
    if (pending) return;
    pending = true;
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),20000);
    const errorBox = form.hidden ? message : byId("decision-error");
    status(message,t("Searching properties…"));
    form.inert = results.inert = true;
    try {
        const data = await request("/api/decisions",{method:"POST",signal:controller.signal,
            data:{original:original.criteria,scenario:trial?.criteria,offset}});
        current = {original,trial,data,applied:Boolean(offset && current.applied)};
        status(message,"");
        form.inert = results.inert = false;
        const previous = choices.childElementCount;
        drawResults(offset > 0);
        if (offset) choices.children[previous]?.querySelector("a")?.focus();
    } catch (error) {
        status(message,"");
        status(errorBox,error.name === "AbortError" ? t("Search took too long. Try again.") : error.message,true);
    } finally {
        clearTimeout(timeout);
        form.inert = results.inert = pending = false;
    }
}
form.addEventListener("submit",event=>{
    event.preventDefault();
    try {
        const next = readPlan();
        if (experimenting) run(current.original,next);
        else run(next);
    } catch (error) { byId("decision-error").textContent = error.message; }
});
byId("edit").onclick = ()=>edit(false);
byId("what-if").onclick = ()=>edit(true);
byId("cancel").onclick = ()=>{
    form.hidden = true;
    results.hidden = false;
    byId("result-title").focus();
};
byId("reset").onclick = ()=>run(current.original);
byId("apply").onclick = ()=>{
    current.applied = true;
    drawResults(true);
    byId("result-title").focus();
};
byId("next-options").onclick = ()=>run(current.original,current.trial,current.data.next_offset);
for (const id of ["open-report","compare-report"]) {
    byId(id).onclick = event=>{
        reportTrigger = event.currentTarget;
        writeReport(byId("report-content"),{...current,selected});
        results.hidden = true;
        report.hidden = false;
        byId("report-title").focus();
    };
}
byId("close-report").onclick = ()=>{
    report.hidden = true;
    results.hidden = false;
    reportTrigger.focus();
};
byId("print").onclick = ()=>window.print();
