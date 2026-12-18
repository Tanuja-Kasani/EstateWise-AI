import { action, busy, byId, decimal, element, formData, human, money, pathLabel, request, status, t, table } from "./ui.js";

import { area } from "./decision-report.js";

export const images = {"Independent Houses":"house","Apartments":"apartment","Villas":"villa",
    "Residential Plots":"plot","Agricultural Land":"farm","Commercial Properties":"commercial"};
const attributes = [
    ["Property type", item => t(item.property_category)], ["Location", item => pathLabel(item.location)],
    ["Area", item => area(item)],
    ["Bedrooms", item => item.bhk], ["Bathrooms", item => item.bathrooms],
    ["Building age (years)", item => item.building_age_years],
    ["Amenities", item => item.amenities?.split(";").map(human).join(", ")],
    ["Road access", item => item.road_access && human(item.road_access)], ["Road width (metres)", item => item.road_width_m],
    ["Commercial type", item => item.property_subtype && human(item.property_subtype)],
    ["Land use", item => item.land_use && human(item.land_use)], ["Irrigation", item => item.irrigation && human(item.irrigation)],
    ["Water source", item => item.water_source && human(item.water_source)]
];

export function peek(key, fallback) {
    try { return JSON.parse(sessionStorage.getItem(key)) ?? fallback; }
    catch { return fallback; }
}
export function remember(key, value) {
    try { sessionStorage.setItem(key, JSON.stringify(value)); } catch { /* Storage can be disabled. */ }
}
function readShortlist() {
    const ids = peek("estatewise-redesign-shortlist", []);
    return new Set(Array.isArray(ids) ? ids.filter(id => typeof id === "string").slice(0, 10) : []);
}
let shortlist = readShortlist();
window.addEventListener("pageshow", event => {
    if (event.persisted) shortlist = readShortlist();
});

export function facts(pairs) {
    const list = element("dl", undefined, "facts");
    for (const [label, value] of pairs) {
        if (value != null && value !== "") list.append(element("dt", t(label)), element("dd", value));
    }
    return list;
}

export function setDemoPhoto(img, name, large = false, alternate = false) {
    const prefix = "/static/images/estate/" + (alternate ? "" : "card-") + images[name] + "-";
    const widths = alternate ? [640,1280,1920,2560] : [480,800,1280,1920];
    img.sizes = large ? "(max-width: 800px) 94vw, min(48vw, 680px)" : "(max-width: 680px) 94vw, (max-width: 980px) 46vw, 420px";
    img.srcset = widths.map(w=>prefix+w+".webp "+w+"w").join(", ");
    img.src = prefix+widths[1]+".webp";
    img.dataset.full = prefix+"1920.webp";
}

function illustration(item, eager) {
    const figure = element("figure", undefined, "property-photo");
    const img = element("img");
    img.loading = eager ? "eager" : "lazy";
    setDemoPhoto(img, item.property_category, eager, Number(item.property_id?.slice(-1)) % 2 === 1);
    img.alt = `${t(item.property_category)} · ${t("Illustration")}`;
    img.width = 480;
    img.height = 320;
    img.addEventListener("error", () => { img.hidden = true; });
    figure.append(img, element("figcaption", t("Representative image · Demo property")));
    return figure;
}

function detailLink(item, text, className) {
    const link = element("a", text, className);
    link.href = `/${item.data_type === "seller_listed" ? "listing" : "property"}/${encodeURIComponent(item.property_id)}`;
    if (item.score !== undefined) link.addEventListener("click", () => {
        remember("estatewise-match-" + item.property_id, { score: item.score, score_components: item.score_components,
            relaxed_requirements: item.relaxed_requirements });
    });
    return link;
}

function propertyActions(item, { saved = false, detail = false, onRemove, compareControl, toggle = false } = {}, feedback) {
    const row = element("div", undefined, "actions");
    const save = action(t(saved && !toggle ? "Remove property" : "Save property"), button => busy(button, async () => {
        try {
            if (saved) {
                await request(`/api/saved/${encodeURIComponent(item.property_id)}`, { method:"DELETE" });
                await onRemove?.();
            } else {
                await request("/api/saved", { method:"POST", data:{ property_id:item.property_id } });
                if (!toggle) {
                    button.textContent = t("Saved");
                    status(feedback, t("Property saved."));
                }
            }
            if (toggle) {
                saved = !saved;
                button.setAttribute("aria-pressed", String(saved));
                status(feedback, "");
            }
        } catch (error) { status(feedback, error.message, true); }
    }));
    const compare = compareControl ?? action(t("Add to comparison"), button => {
        if (shortlist.size >= 10 && !shortlist.has(item.property_id)) {
            status(feedback, t("You can compare up to 10 properties."), true);
            return;
        }
        if (toggle && shortlist.has(item.property_id)) shortlist.delete(item.property_id);
        else shortlist.add(item.property_id);
        remember("estatewise-redesign-shortlist", [...shortlist]);
        if (toggle) button.setAttribute("aria-pressed", String(shortlist.has(item.property_id)));
        status(feedback, toggle ? "" : t("Added to comparison."));
    });
    if (toggle) {
        save.setAttribute("aria-pressed", String(saved));
        compare.setAttribute("aria-pressed", String(shortlist.has(item.property_id)));
    }
    row.append(save, compare);
    if (!detail) {
        row.append(detailLink(item, t("View Details"), "button"));
    }
    return row;
}

const scoreExplanation = "The score uses the share of your budget left (40 parts), preferred amenities matched (40) and preferred road access (20). We divide by the weights in use, skipping preferences you left blank. It does not verify ownership, quality or future returns.";

export function propertyCard(item, options = {}) {
    const card = element("article", undefined, "card");
    const summary = element("div", undefined, "card-body");
    const seller = item.data_type === "seller_listed";
    const title = item.title || (item.bhk ? `${item.bhk} ${t(Number(item.bhk) === 1 ? "Bedroom" : "Bedrooms")} · ${t(item.property_category)}` : t(item.property_category));
    summary.append(element("span", t(seller ? "Seller-listed property" : "Simulated property"), "tag"),
        element("strong", money(item.asking_price_inr), "price"),
        element("p", pathLabel(item.location)), element("p", options.areaLabel ?? area(item, options.areaUnit)));
    const highlights = [item.bathrooms != null ? `${item.bathrooms} ${t(Number(item.bathrooms) === 1 ? "Bathroom" : "Bathrooms")}` : null,
        item.road_access && human(item.road_access), item.irrigation && human(item.irrigation)].filter(Boolean);
    if (highlights.length) summary.append(element("p", highlights.join(" · "), "caption"));
    if (item.score_components) {
        const explanation = element("details");
        explanation.append(element("summary", `${t("How the score works")} · ${decimal(item.score)}/100`),
            element("p", t(scoreExplanation)));
        summary.append(element("p", t("Within your budget"), "tag"), explanation);
    }
    const relaxed = relaxedCopy(item.relaxed_requirements ?? []);
    if (relaxed) summary.append(element("p", relaxed, "notice"));
    if (item.location_explanation) summary.append(element("p", t(item.location_explanation), "notice"));
    if (options.explanation) summary.append(options.explanation);
    const feedback = element("p");
    feedback.setAttribute("role", "status");
    summary.append(propertyActions(item, options, feedback), feedback);
    if (options.onExplore) summary.append(action(t("Explore This Location"), options.onExplore));
    const link = detailLink(item, undefined, "listing-link");
    if (!seller) {
        const image = illustration(item, false);
        image.setAttribute("aria-hidden", "true");
        link.append(image);
    }
    else if (item.photo_url) {
        const img = element("img", undefined, "seller-photo");
        img.src = item.photo_url;
        img.alt = "";
        img.width = 480;
        img.height = 320;
        img.loading = "lazy";
        link.append(img);
    }
    link.append(element("h3", title, "listing-link-title"));
    card.append(link, summary);
    return card;
}

function relaxedCopy(items) {
    if (!items.length) return "";
    return items.map(field => t(field === "location_id"
        ? "Outside your chosen location, within its parent area." : "Below your minimum budget."))
        .concat(t("Your maximum budget still applies.")).join(" ");
}

export async function propertyDetail(id) {
    const message = byId("detail-status");
    status(message, t("Loading property details…"));
    try {
        const item = await request(`/api/properties/${encodeURIComponent(id)}`);
        const content = element("article", undefined, "detail-grid");
        const main = element("div", undefined, "panel");
        main.append(element("h2", t(item.property_category)),
            facts([["Property reference", id], ["Simulated asking price", money(item.asking_price_inr)],
                ["Model-estimated price", money(item.estimate?.estimated_price_inr)],
                ...attributes.slice(1).map(([label, value]) => [label, value(item)])]),
            element("p", t("Asking price is the amount set in this demo record. The estimate is calculated from its details. Neither is a verified market price."), "notice"));
        const match = peek("estatewise-match-" + id, null);
        if (match?.score_components) {
            const labels = {budget_headroom:"Budget headroom",amenity_fit:"Preferred amenities matched",road_fit:"Preferred road fit"};
            main.append(element("h3", `${t("Why this matched")} · ${decimal(match.score)}/100`),
                element("p", t(scoreExplanation)),
                facts(Object.entries(match.score_components).map(([key, value]) => [labels[key], `${Math.round(value * 100)}%`])));
            if (match.relaxed_requirements?.length) main.append(element("p", relaxedCopy(match.relaxed_requirements), "notice"));
        }
        const feedback = element("p");
        feedback.setAttribute("role", "status");
        main.append(propertyActions(item, { detail:true }, feedback), feedback);
        const locality = element("a", t("View general locality on Google Maps"), "button secondary");
        locality.href = "https://www.google.com/maps/search/?" + new URLSearchParams({
            api:"1", query:[...item.location].reverse().map(part => part.name).join(", ")
        });
        locality.target = "_blank";
        locality.rel = "noopener noreferrer";
        main.append(locality);
        main.append(action(t("Share Property"), async () => {
            try {
                await navigator.clipboard.writeText(new URL(location.pathname, location.origin).href);
                status(feedback, t("Link copied."));
            } catch { status(feedback, t("Copy the address from your browser to share this property.")); }
        }));
        const gallery = element("div");
        gallery.dataset.photoGallery = "";
        const figure = illustration(item, true);
        const trigger = element("a", undefined, "gallery-trigger");
        trigger.dataset.galleryPhoto = "";
        trigger.href = figure.querySelector("img").dataset.full;
        trigger.setAttribute("aria-label", t("Enlarge illustration"));
        trigger.append(figure);
        gallery.append(trigger);
        content.append(gallery, main);
        byId("property-detail").replaceChildren(content);
        status(message, "");
    } catch (error) { status(message, error.message, true); }
}

export async function loadSaved() {
    const message = byId("saved-status");
    status(message, t("Loading saved properties…"));
    try {
        const data = await request("/api/saved");
        byId("saved-results").replaceChildren(...data.properties.map(item => propertyCard(item, { saved:true, onRemove:loadSaved })));
        status(message, data.properties.length ? `${t("Saved Properties")} · ${data.properties.length}`
            : t("No saved properties yet. Find a property to start your list."));
    } catch (error) { status(message, error.message, true); }
}

export function initComparison() {
    const form = byId("comparison-form");
    const message = byId("comparison-status");
    const output = byId("comparison-results");
    let revision = 0;
    function refresh() {
        ++revision;
        output.replaceChildren();
        byId("shortlist").replaceChildren(...[...shortlist].map(id => action(`${t("Remove from comparison")} · ${id}`, () => {
            shortlist.delete(id);
            remember("estatewise-redesign-shortlist", [...shortlist]);
            refresh();
        })));
        status(message, shortlist.size < 2 ? t("Add at least two properties to compare.")
            : `${t("Compare Properties")} · ${shortlist.size}`);
    }
    refresh();
    form.addEventListener("submit", event => {
        event.preventDefault();
        if (shortlist.size < 2) return status(message, t("Add at least two properties to compare."), true);
        const current = ++revision;
        return busy(event.submitter ?? form.querySelector('button[type="submit"]'), async () => {
            status(message, t("Comparing properties…"));
            output.replaceChildren();
            try {
                const data = await request("/api/compare", {method:"POST", data:{...formData(form), property_ids:[...shortlist]}});
                if (current !== revision) return;
                const decision = flag => t(flag == null ? "No budget supplied" : flag ? "Within your budget" : "Outside budget");
                const mixed = data.data_type === "mixed_catalogue";
                const fields = [
                    [mixed ? "Asking price" : "Simulated asking price", item => money(item.asking_price_inr)],
                    ["Model-estimated price", item => item.estimate ? money(item.estimate.estimated_price_inr) : null],
                    ...(mixed ? [["Listing source", item => t(item.data_type === "seller_listed" ? "Seller-listed property" : "Simulated property")]] : []),
                    ["Budget fit", item => decision(item.within_asking_price_budget)], ...attributes
                ];
                const minimum = Math.min(...data.properties.map(item => item.asking_price_inr));
                output.append(table([t("Attribute"), ...data.properties.map(item => item.property_id)],
                    fields.map(([label, value]) => [t(label), ...data.properties.map(value)]),
                    (row, col) => row === 0 && col > 0 && data.properties[col - 1].asking_price_inr === minimum));
                if (!mixed) output.append(element("h3", t("Price per square foot")),
                    table(["Pair","Compatibility","Simulated asking price","Model-estimated price"].map(x => t(x)),
                        data.unit_price_comparisons.map(pair => [pair.property_ids.join(" / "), t(pair.reason),
                            pair.simulated_asking_inr_per_sqft?.map(money).join(" / "),
                            pair.simulated_estimate_inr_per_sqft?.map(money).join(" / ")])));
                status(message, t(mixed ? "Lowest asking price is highlighted." : "Lowest simulated asking price is highlighted."));
            } catch (error) { if (current === revision) status(message, error.message, true); }
        });
    });
}
