import { locationPicker } from "./locations.js";
import { peek, remember } from "./properties.js";
import { request, status, t } from "./ui.js";

for (const region of document.querySelectorAll("[data-market-location]")) {
    const picker = locationPicker(region.querySelector("[data-locations]"));
    const path = JSON.parse(region.dataset.path);
    const field = region.querySelector('[name="location_id"]');
    if (path.length) picker.setPath(path);
    const storeSelection = () => { field.value = picker.selected() ?? ""; };
    region.addEventListener("change", storeSelection);
    region.addEventListener("locationrestored", storeSelection);
}

const search = document.querySelector("#seller-search");
if (search) {
    const {category, area_unit, area_min, area_max} = search.elements;
    let manual = Boolean(new URLSearchParams(location.search).get("area_unit"));
    area_unit.addEventListener("change", () => { manual = Boolean(area_unit.value); });
    category.addEventListener("change", () => {
        if (!manual && !area_min.value && !area_max.value) {
            area_unit.value = {"Agricultural Land":"acre", "Residential Plots":"sq yd"}[category.value] ?? "sq ft";
        }
    });
}

const form = document.querySelector("#seller-edit");
if (form) {
    const sections = [...form.querySelectorAll("[data-seller-step]")];
    const sets = JSON.parse(form.dataset.categorySets);
    const category = form.elements.category;
    const unit = form.elements.area_unit;
    const progress = form.querySelector("[data-seller-progress]");
    const next = form.querySelector("[data-seller-next]");
    const back = form.querySelector("[data-seller-back]");
    const preview = form.querySelector('[name="intent"][value="preview"]');
    let step = 0;
    let chosen = Boolean(unit.value);
    function relevance() {
        const type = category.value;
        const flags = {built:sets.built.includes(type), homes:sets.homes.includes(type),
            detached:sets.detached.includes(type), farm:type === "Agricultural Land",
            land:["Agricultural Land","Residential Plots"].includes(type)};
        for (const group of form.querySelectorAll("[data-relevant]")) {
            group.hidden = !flags[group.dataset.relevant];
            for (const input of group.querySelectorAll("select,input")) input.disabled = group.hidden;
        }
        if (!chosen && !form.elements.area.value) {
            unit.value = {"Agricultural Land":"acre","Residential Plots":"sq yd"}[type] ?? "sq ft";
        }
    }
    function show(focus = true) {
        for (const [index, section] of sections.entries()) section.hidden = index !== step;
        back.hidden = step === 0;
        next.hidden = step === sections.length - 1;
        preview.classList.toggle("secondary", !next.hidden);
        progress.textContent = t("Step {current} of {total}", {current:step + 1, total:sections.length});
        if (focus) sections[step].querySelector("h2").focus();
    }
    unit.addEventListener("change", () => { chosen = true; });
    category.addEventListener("change", relevance);
    back.addEventListener("click", () => { step--; show(); });
    next.addEventListener("click", () => { step++; show(); });
    form.addEventListener("invalid", event => {
        const index = sections.findIndex(section => section.contains(event.target));
        if (index >= 0) { step = index; show(false); }
    }, true);
    relevance();
    show(false);
}

for (const form of document.querySelectorAll("form[data-confirm]")) {
    form.addEventListener("submit", event => {
        if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
}

const feedback = document.querySelector("[data-market-feedback]");
for (const button of document.querySelectorAll("[data-public-save]")) {
    button.addEventListener("click", async () => {
        const message = button.closest("article").querySelector("[data-market-feedback]");
        button.disabled = true;
        try {
            await request("/api/saved", {method:"POST", data:{property_id:button.dataset.publicSave}});
            status(message, t("Property saved."));
        } catch (error) { status(message, error.message, true); button.disabled = false; }
    });
}
for (const button of document.querySelectorAll("[data-public-compare]")) button.addEventListener("click", event => {
    const feedback = button.closest("article").querySelector("[data-market-feedback]");
    const key = "estatewise-redesign-shortlist";
    const ids = new Set(peek(key, []));
    const id = event.currentTarget.dataset.publicCompare;
    if (ids.size >= 10 && !ids.has(id)) return status(feedback, t("You can compare up to 10 properties."), true);
    ids.add(id);
    remember(key, [...ids]);
    status(feedback, t("Added to comparison."));
});
document.querySelector("[data-share]")?.addEventListener("click", async () => {
    try {
        const url = new URL(location.pathname, location.origin).href;
        if (navigator.share) await navigator.share({url});
        else {
            await navigator.clipboard.writeText(url);
            status(feedback, t("Link copied."));
        }
    } catch (error) {
        if (error.name !== "AbortError") status(feedback, t("Copy the address from your browser to share this property."));
    }
});
