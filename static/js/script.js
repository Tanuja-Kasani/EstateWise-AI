import { action, busy, byId, decimal, element, formData, human, money, pathLabel, request, status, t } from "./ui.js";

const app = byId("app");
const page = app.dataset.page;
const categories = JSON.parse(app.dataset.categories);
const nav = byId("main-nav");
const menu = byId("navigation-toggle");
const moreMenu = nav.querySelector(".nav-more");
menu.addEventListener("click", () => {
    const open = menu.getAttribute("aria-expanded") === "true";
    menu.setAttribute("aria-expanded", String(!open));
    nav.classList.toggle("open", !open);
    if (open) moreMenu.open = false;
});
function dismissNavigation(event) {
    if (!moreMenu.contains(event.target)) moreMenu.open = false;
    if (menu.getAttribute("aria-expanded") === "true" && !nav.contains(event.target) && !menu.contains(event.target)) menu.click();
}
document.addEventListener("click", dismissNavigation);
document.addEventListener("focusin", dismissNavigation);
document.addEventListener("keydown", event => {
    if (event.key === "Escape" && moreMenu?.open && moreMenu.contains(document.activeElement)) {
        moreMenu.open = false;
        moreMenu.querySelector("summary").focus();
    } else if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true" && (nav.contains(document.activeElement) || menu === document.activeElement)) {
        menu.click();
        menu.focus();
    }
});

const gallery = byId("property-gallery");
if (gallery && typeof gallery.showModal === "function") {
    const image = gallery.querySelector("[data-gallery-image]");
    const count = gallery.querySelector("[data-gallery-count]");
    const previous = gallery.querySelector("[data-gallery-previous]");
    const next = gallery.querySelector("[data-gallery-next]");
    let photos = [];
    let index = 0;
    let opener;
    let touchStart;

    function showPhoto() {
        const thumbnail = photos[index].querySelector("img");
        image.src = photos[index].href;
        image.alt = thumbnail.alt;
        count.textContent = t("Photo {current} of {total}", {current:index + 1, total:photos.length});
        previous.hidden = next.hidden = photos.length < 2;
    }

    function move(step) {
        index = (index + step + photos.length) % photos.length;
        showPhoto();
    }

    app.addEventListener("click", event => {
        const trigger = event.target.closest("[data-gallery-photo]");
        if (!trigger || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        opener = trigger;
        photos = [...trigger.closest("[data-photo-gallery]").querySelectorAll("[data-gallery-photo]")];
        index = photos.indexOf(trigger);
        showPhoto();
        gallery.showModal();
    });
    previous.addEventListener("click", () => move(-1));
    next.addEventListener("click", () => move(1));
    gallery.addEventListener("keydown", event => {
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        event.preventDefault();
        move(event.key === "ArrowLeft" ? -1 : 1);
    });
    gallery.addEventListener("close", () => opener?.focus());
    image.addEventListener("touchstart", event => {
        touchStart = event.touches.length === 1 ? event.touches[0] : undefined;
    }, {passive:true});
    image.addEventListener("touchend", event => {
        if (!touchStart || photos.length < 2) return;
        const {clientX, clientY} = event.changedTouches[0];
        const x = clientX - touchStart.clientX;
        const y = clientY - touchStart.clientY;
        touchStart = undefined;
        if (Math.abs(x) > 45 && Math.abs(x) > Math.abs(y) * 1.5) move(x > 0 ? -1 : 1);
    }, {passive:true});
}

const network = byId("network-notice");
const updateNetwork = () => { network.hidden = navigator.onLine; };
window.addEventListener("offline", updateNetwork);
window.addEventListener("online", updateNetwork);
updateNetwork();

if (window.isSecureContext && "serviceWorker" in navigator) {
    navigator.serviceWorker.register("/service-worker.js").catch(() => {
        // The online app still works if the browser disables worker storage.
    });
}
window.addEventListener("beforeinstallprompt", event => {
    event.preventDefault();
    const button = byId("install-app");
    button.hidden = false;
    button.onclick = async () => {
        button.hidden = true;
        await event.prompt();
    };
});

function categoryFields(form) {
    const name = form.elements.property_category.value;
    const category = categories[name];
    if (!category) return;
    const enabled = { ...category, agriculture: name === "Agricultural Land", apartment: name === "Apartments",
        commercial: name === "Commercial Properties", land: Boolean(category.use) };
    for (const wrapper of form.querySelectorAll("[data-for]")) {
        wrapper.hidden = !enabled[wrapper.dataset.for];
        wrapper.querySelectorAll("input, select").forEach(field => { field.disabled = wrapper.hidden; });
    }
    const basis = form.elements.namedItem("area_basis");
    if (basis) basis.replaceChildren(...category.bases.map(item => new Option(human(item), item)));
    const landUse = form.elements.namedItem("land_use");
    if (landUse) landUse.replaceChildren(new Option(human(category.use), category.use ?? ""));
}

function initForm(form, picker, sync) {
    const key = `estatewise-form-${form.id}`;
    const saved = peek(key, {});
    const query = new URLSearchParams(location.search);
    const predefined = query.get("category");
    const restore = query.get("quick") !== "1" && (!predefined || saved.values?.property_category === predefined);
    if (restore) {
        for (const field of form.elements) {
            if (field.name && Object.hasOwn(saved.values ?? {}, field.name)) {
                const value = saved.values[field.name];
                if (field.type === "radio") field.checked = field.value === value;
                else if (field.type === "checkbox") field.checked = value === "on";
                else field.value = value;
            }
        }
    }
    const areaUnit = form.elements.namedItem("area_unit");
    let unitChosen = restore && saved.unitChosen === true;
    const hasArea = () => ["area", "min_area", "max_area"].some(name => form.elements.namedItem(name)?.value);
    function defaultUnit() {
        if (!areaUnit || unitChosen || hasArea()) return;
        const type = form.elements.property_category.value;
        areaUnit.value = {"Agricultural Land":"acre", "Residential Plots":"sq yd"}[type] ?? "sq ft";
    }
    categoryFields(form);
    defaultUnit();
    sync?.();
    const persist = () => remember(key, { values: Object.fromEntries(new FormData(form)), path: picker.path(), unitChosen });
    form.addEventListener("change", event => {
        if (event.target === areaUnit) unitChosen = true;
        if (event.target.name === "property_category") {
            categoryFields(form);
            defaultUnit();
        }
        sync?.();
        persist();
    });
    const restored = restore && saved.path?.length ? picker.setPath(saved.path) : Promise.resolve();
    return {persist, restored};
}

function initDiscovery() {
    const form = byId("discovery-form");
    const locationBox = form.querySelector("[data-locations]");
    const picker = locationPicker(locationBox);
    const resultSection = byId("search-results");
    const message = byId("discovery-status");
    const more = byId("load-more");
    const cards = byId("property-results");
    const sorting = byId("sort-results");
    const explore = byId("explore-areas");
    const retry = byId("search-retry");
    const formMessage = byId("search-form-message");
    const submit = form.querySelector('button[type="submit"]');
    let active;
    let nextOffset;
    let revision = 0;
    let operation;

    const budget = key => {
        const input = form.elements[key].value;
        if (input === "") return undefined;
        const value = Number(input) * Number(form.elements.budget_unit.value);
        const integer = Math.round(value);
        return Math.abs(value - integer) <= Number.EPSILON * Math.max(1, Math.abs(value)) ? integer : value;
    };
    let loadingLocation = true;
    function sync() {
        locationBox.hidden = form.elements.mode.value === "flexible";
        byId("flexible-state").hidden = !locationBox.hidden;
        const maximum = budget("max_budget");
        byId("budget-preview").textContent = Number.isFinite(maximum) ? money(maximum) : "";
        // Publish the summary only after the saved location is part of the criteria.
        if (!loadingLocation) byId("search-review").replaceChildren(facts(searchFacts(criteria())));
    }
    const {persist, restored} = initForm(form, picker, sync);
    function updateBusy() {
        const busy = loadingLocation || picker.restoring();
        submit.disabled = busy;
        if (busy) form.setAttribute("aria-busy", "true");
        else form.removeAttribute("aria-busy");
    }
    updateBusy();
    locationBox.addEventListener("locationrestoring", updateBusy);
    locationBox.addEventListener("locationrestoreend", updateBusy);
    restored.finally(() => {
        loadingLocation = false;
        updateBusy();
        sync();
    });
    locationBox.addEventListener("locationrestored", () => { sync(); persist(); });
    for (const button of form.querySelectorAll("[data-budget]")) {
        button.addEventListener("click", () => {
            const previousMinimum = budget("min_budget");
            form.elements.budget_unit.value = button.dataset.budget === "100" ? "10000000" : "100000";
            if (previousMinimum != null) form.elements.min_budget.value = String(previousMinimum / Number(form.elements.budget_unit.value));
            form.elements.max_budget.value = button.dataset.budget === "100" ? "1" : button.dataset.budget;
            sync();
            persist();
            if (!button.dataset.budget) form.elements.max_budget.focus();
        });
    }
    for (const name of ["min_budget", "max_budget"]) form.elements[name].addEventListener("input", sync);

    function criteria() {
        const { property_category, mode, state_id, min_area, max_area, area_unit, bhk, min_bathrooms,
            min_building_age_years, max_building_age_years, property_subtype, irrigation, water_source,
            required_amenities, preferred_amenities, required_road_access, preferred_road_access } = formData(form);
        const required = (required_amenities ?? "").split(/[,;]/).map(s => s.trim()).filter(Boolean);
        if (form.elements.parking.checked && !form.elements.parking.disabled) {
            required.push(property_category === "Commercial Properties" ? "parking" : "covered_parking");
        }
        if (form.elements.lift.checked && !form.elements.lift.disabled) required.push("lift");
        return {
            property_category, mode, min_area, max_area, area_unit, bhk, min_bathrooms,
            min_building_age_years, max_building_age_years, property_subtype, irrigation, water_source,
            required_amenities: required, preferred_amenities: preferred_amenities?.replaceAll(",", ";"),
            required_road_access: required_road_access ? [required_road_access] : [],
            preferred_road_access: preferred_road_access ? [preferred_road_access] : [],
            min_budget_inr: budget("min_budget") ?? 0, max_budget_inr: budget("max_budget"),
            allow_alternatives: form.elements.allow_alternatives.checked,
            suggest_other_locations: true,
            suggest_other_states: form.elements.suggest_other_states.checked,
            suggest_smaller_area: form.elements.suggest_smaller_area.checked,
            suggest_other_categories: form.elements.suggest_other_categories.checked,
            location_id: mode === "fixed" ? picker.selected() : undefined,
            state_id: mode === "flexible" ? state_id : undefined,
            sort: byId("discovery-sort").value
        };
    }
    function searchFacts(data, resultPath = picker.path()) {
        const units = {"sq ft":"Square feet","sq yd":"Square yards",acre:"Acres",cent:"Cents"};
        return [
            ["Property type", t(data.property_category)],
            [data.min_budget_inr ? "Your Budget" : "Maximum budget", Number.isFinite(data.max_budget_inr)
                ? (data.min_budget_inr ? `${money(data.min_budget_inr)} – ${money(data.max_budget_inr)}` : money(data.max_budget_inr))
                : t("Enter your budget")],
            ["Search scope", data.mode === "fixed" ? (pathLabel(resultPath) || t("Select Location"))
                : t(data.state_id === "state:28" ? "Andhra Pradesh" : data.state_id === "state:36" ? "Telangana" : "Both states")],
            ["Minimum area", data.min_area != null ? `${decimal(data.min_area)} ${t(units[data.area_unit])}` : null],
            ["Maximum area", data.max_area != null ? `${decimal(data.max_area)} ${t(units[data.area_unit])}` : null],
            ["Bedrooms", data.bhk], ["Irrigation", data.irrigation && human(data.irrigation)],
            ["Minimum bathrooms", data.min_bathrooms], ["Minimum building age", data.min_building_age_years],
            ["Maximum building age", data.max_building_age_years], ["Commercial type", data.property_subtype && human(data.property_subtype)],
            ["Water source", data.water_source && human(data.water_source)],
            ["Required amenities", data.required_amenities.map(human).join(", ")],
            ["Preferred amenities", data.preferred_amenities?.split(";").map(human).join(", ")],
            ["Required road access", data.required_road_access.map(human).join(", ")],
            ["Preferred road access", data.preferred_road_access.map(human).join(", ")]
        ];
    }
    function reveal(field) {
        for (let panel = field.closest("details"); panel; panel = panel.parentElement.closest("details")) panel.open = true;
        field.focus();
    }

    function validation(data) {
        for (const field of form.elements) {
            if (field.willValidate && !field.validity.valid) {
                reveal(field);
                return field.name === "max_budget" ? "Enter your budget" : "Check the highlighted search field.";
            }
        }
        if (data.max_budget_inr <= 0 || data.max_budget_inr < data.min_budget_inr) {
            return "Enter a valid budget. Your maximum must be at least your minimum.";
        }
        if (data.mode === "fixed" && !data.location_id) return "Choose a location to continue.";
        if (data.min_area > data.max_area) return "Maximum area must be at least the minimum.";
        if (data.min_building_age_years > data.max_building_age_years) return "Maximum building age must be at least the minimum.";
        if (data.required_amenities.length > 1 && data.required_amenities.some(value => value.toLowerCase() === "none")) {
            reveal(form.elements.required_amenities);
            return "Remove ‘none’ when choosing required amenities.";
        }
    }

    let activePath = [];
    async function find(data, offset = 0) {
        const version = ++revision;
        operation?.abort();
        operation = new AbortController();
        const requestController = operation;
        const timeout = setTimeout(() => requestController.abort(), 20000);
        let suggestions = byId("suggested-locations");
        if (!offset) {
            explore.hidden = true;
            sorting.hidden = true;
            cards.replaceChildren();
            suggestions.replaceChildren();
            byId("active-filters").replaceChildren(facts(searchFacts(data, activePath)));
        }
        status(message, t("Searching properties…"));
        more.hidden = true;
        retry.hidden = true;
        try {
            const result = await request(`/api/recommendations/${data.mode}`, {method:"POST", data:{...data, offset}, signal:requestController.signal});
            if (version !== revision) return;
            const rows = result.matches.length ? result.matches : result.relaxed_matches;
            sorting.hidden = !rows.length;
            explore.hidden = result.total_exact_matches > 0 || data.mode !== "fixed";
            cards.append(...rows.map(item => propertyCard(item, {areaUnit:data.area_unit})));
            status(message, result.total_exact_matches
                ? t("{count} matching properties · {shown} shown", {count:result.total_exact_matches, shown:cards.childElementCount})
                : t(rows.length ? "No exact matches. Here are the alternatives you asked to see."
                    : "No matches in the demo catalogue. Edit your search to try again."));
            if (result.location_alternatives?.length) {
                const group = element("div", undefined, "cards");
                const seen = new Set(rows.map(item => item.property_id));
                const alternatives = result.location_alternatives.filter(item => !seen.has(item.property_id));
                if (alternatives.length) {
                    group.append(...alternatives.map(item => propertyCard(item, {
                        areaUnit:item.property_category === data.property_category ? data.area_unit : undefined,
                        onExplore: () => searchLocation(data, item.location)
                    })));
                    suggestions.append(element("h3", t("Other options within your budget")), group);
                }
            }
            if (!offset && result.locations.length) {
                suggestions.append(element("h3", t("Suggested locations")));
                const group = element("div", undefined, "chips");
                for (const item of result.locations.slice(0, 4)) {
                    group.append(action(pathLabel(item.path), () => searchLocation(data, item.path)));
                }
                suggestions.append(group);
            }
            nextOffset = result.next_offset;
            more.hidden = nextOffset == null;
        } catch (error) {
            if (version !== revision) return;
            status(message, error.name === "AbortError" ? t("Search took too long. Try again.") : error.message, true);
            retry.hidden = false;
            retry.onclick = () => find(data, offset);
        } finally { clearTimeout(timeout); }
    }
    function searchLocation(data, path) {
        activePath = path;
        active = {...data, mode:"fixed", state_id:undefined, location_id:path.at(-1).location_id};
        find(active);
    }
    form.addEventListener("submit", event => {
        event.preventDefault();
        if (loadingLocation || picker.restoring()) return;
        active = criteria();
        const error = validation(active);
        status(formMessage, error ? t(error) : "", Boolean(error));
        if (error) return;
        activePath = picker.path();
        persist();
        form.hidden = true;
        resultSection.hidden = false;
        byId("results-heading").focus();
        find(active);
    });
    byId("edit-search").addEventListener("click", () => {
        ++revision;
        operation?.abort();
        form.hidden = false;
        resultSection.hidden = true;
        byId("search-essential-title").focus();
    });
    explore.addEventListener("click", () => {
        active = {...active, mode:"flexible", state_id:activePath[0]?.location_id, location_id:undefined};
        find(active);
    });
    byId("discovery-sort").addEventListener("change", event => {
        if (active) {
            active = {...active, sort:event.target.value};
            find(active);
        }
    });
    more.addEventListener("click", () => busy(more, () => find(active, nextOffset)));
    const query = new URLSearchParams(location.search);
    if (query.get("quick") === "1") {
        restored.then(() => {
            form.elements.max_budget.value = query.get("budget") ?? "";
            form.elements.budget_unit.value = "100000";
            form.elements.mode.value = "flexible";
            const region = query.get("region");
            form.elements.state_id.value = ["state:28","state:36"].includes(region) ? region : "";
            sync();
            form.requestSubmit();
        });
    }
}

function initPrediction() {
    const form = byId("prediction-form");
    const picker = locationPicker(form.querySelector("[data-locations]"));
    const {persist} = initForm(form, picker);
    const message = byId("prediction-status");
    const result = byId("prediction-result");
    const flow = wizard(form, { validate: index => index === 0 && picker.depth() < 3
        ? "Choose at least a mandal for an estimate." : null });
    form.addEventListener("submit", event => {
        event.preventDefault();
        const data = {...formData(form), location_id:picker.selected()};
        if (data.amenities) data.amenities = data.amenities.replaceAll(",", ";");
        persist();
        return busy(flow.finish, async () => {
            status(message, t("Checking the price…"));
            try {
                const response = await request("/api/predict", {method:"POST", data});
                if (!Number.isFinite(response.estimated_price_inr) || response.estimated_price_inr <= 0) {
                    throw new Error(t("Details are currently unavailable."));
                }
                result.replaceChildren(element("h2", t("Simulated price estimate")),
                    element("strong", money(response.estimated_price_inr), "price"),
                    facts([["Property type", t(data.property_category)], ["Location", pathLabel(picker.path())],
                        ["Area", `${decimal(data.area)} ${form.elements.area_unit.selectedOptions[0].text}`],
                        ["Bedrooms", data.bhk], ["Bathrooms", data.bathrooms], ["Building age (years)", data.building_age_years],
                        ["Plot area", data.plot_area], ["Road access", data.road_access && human(data.road_access)],
                        ["Irrigation", data.irrigation && human(data.irrigation)]]),
                    element("p", t("This estimate uses the details you entered and our demonstration model.")),
                    action(t("Estimate Another Property"), () => {
                        result.hidden = true;
                        form.hidden = false;
                        flow.display(0);
                    }, false));
                if (response.unseen_fields.length) result.append(element("p", t("Some details were unfamiliar to the model."), "notice"));
                form.hidden = true;
                result.hidden = false;
                status(message, "");
                result.scrollIntoView();
                result.querySelector("h2").tabIndex = -1;
                result.querySelector("h2").focus();
            } catch (error) { status(message, error.message, true); }
        });
    });
}

const hasLocationForm = page === "find" || page === "estimate";
const hasProperties = hasLocationForm || ["compare", "saved", "property_page"].includes(page);
const [{locationPicker}, {wizard}, {facts, initComparison, loadSaved, peek, propertyCard, propertyDetail, remember}] =
    await Promise.all([
        hasLocationForm ? import("./locations.js") : {},
        page === "estimate" ? import("./wizard.js") : {},
        hasProperties ? import("./properties.js") : {}
    ]);
if (page === "find") initDiscovery();
if (page === "estimate") initPrediction();
if (page === "compare") initComparison();
if (page === "saved") loadSaved();
if (page === "property_page") propertyDetail(app.dataset.propertyId);
if (page === "history" || page === "forecast") import("./market.js").then(module => module.initMarket(page));
