import {decimal, element, human, money, pathLabel, t, table} from "./ui.js";

export const purposes = {home:"Own a home", agriculture:"Agriculture", business:"Business", investment:"Investment exploration"};
export const units = {"sq ft":"Square feet", "sq yd":"Square yards", acre:"Acres", cent:"Cents"};
export const features = {bhk:"Bedrooms", min_bathrooms:"Minimum bathrooms", max_building_age_years:"Maximum building age",
    property_subtype:"Commercial type", irrigation:"Irrigation", water_source:"Water source"};
const list = values => values.map(human).join(", ");
const pair = (label, value) => t(label) + " · " + value;
const singular = {"sq ft":"Square foot", "sq yd":"Square yard", acre:"Acre", cent:"Cent"};
const areaText = (amount, unit) => amount.toLocaleString("en-IN", {maximumFractionDigits:6}) + " " +
    t(Number(amount.toFixed(6)) === 1 ? singular[unit] : units[unit]);
export function area(item, unit) {
    const preferred = {"Agricultural Land":"acre", "Residential Plots":"sq yd"}[item.property_category] ?? "sq ft";
    const display = new Set([unit || preferred, preferred]);
    if (preferred === "acre") display.add("cent");
    const factors = {"sq ft":1,"sq yd":9,acre:43560,cent:435.6};
    return [...display].map(key => areaText(item.area_sqft / factors[key], key)).join(" · ")
        + (item.area_basis ? " · " + human(item.area_basis) : "");
}
export function sourceNote(source) {
    return t(source === "demo" ? "This is a demo. The properties and their prices are simulated."
        : "Sellers provide these details and asking prices. Ownership is not independently verified.");
}

function essentials(q) {
    const parts = [];
    if (q.min_area) parts.push(pair("Minimum area", areaText(q.min_area, q.area_unit)));
    for (const [key,label] of Object.entries(features)) {
        if (q[key] != null) parts.push(pair(label, human(String(q[key]))));
    }
    if (q.required_road_access?.length) parts.push(pair("Road access", list(q.required_road_access)));
    if (q.required_amenities?.length) parts.push(list(q.required_amenities));
    return parts.join(" · ");
}

export function description({criteria:q, path}) {
    const preferred = [...(q.preferred_amenities || []), ...(q.preferred_road_access || [])];
    return [t(purposes[q.purpose]), ...q.categories.map(c => t(c)), money(q.max_budget_inr),
        q.location_id ? pathLabel(path) : t("Both states"), q.suggest_other_locations && t("Other areas allowed"),
        essentials(q), preferred.length ? pair("Preferences", list(preferred)) : ""].filter(Boolean).join(" · ");
}

export function reasons(item, q) {
    const parts = [t(item.location_explanation ? "Fits your budget and property requirements in another area."
        : "Matches your property type, budget and location."), essentials(q)];
    if (item.matched.length) parts.push(pair("Preferences met", list(item.matched)));
    if (item.unmatched.length) parts.push(pair("Preferences not met", list(item.unmatched)));
    if (item.unknown.length) parts.push(pair("Not specified", list(item.unknown)));
    return parts.filter(Boolean);
}

const summaryRange = summary => summary.count ? [money(summary.min_price), money(summary.max_price)].join(" – ") : "—";
const propertyLink = (id, source) => {
    const link = element("a", id);
    link.href = (source === "demo" ? "/property/" : "/listing/") + encodeURIComponent(id);
    link.target = "_blank";
    link.rel = "noopener";
    return link;
};

// Use the same comparison on screen and paper. Counts cover every match, IDs are examples.
export function impact(data, source, applied) {
    const box = element("div", undefined, "scenario");
    const {original, scenario, difference:d} = data;
    if (!scenario) return box;
    const rows = [
        [t("Matching properties"),original.count,scenario.count],
        [t("Asking price range"),summaryRange(original),summaryRange(scenario)],
        [t("Locations"), original.location_count, scenario.location_count]
    ];
    if (original.preference_matches != null || scenario.preference_matches != null) {
        rows.push([t("All preferences met"), original.preference_matches, scenario.preference_matches]);
    }
    box.append(table([t("What changed"), t("Original"), t(applied ? "Applied" : "What if")], rows));
    for (const [label,count,ids] of [["New matches",d.added,d.added_ids],["No longer match",d.removed,d.removed_ids]]) {
        const line = element("p", pair(label, count));
        if (ids.length) {
            line.append(" · " + t("Examples") + " ");
            ids.forEach((id,i) => line.append(i ? ", " : "", propertyLink(id, source)));
        }
        box.append(line);
    }
    for (const [name,count,places] of [["New locations",d.locations_added,d.new_locations],["Locations removed",d.locations_removed,d.lost_locations]]) {
        if (count) box.append(element("p", pair(name,count) + " · " + places.slice(0,2).join(", "), "caption"));
    }
    return box;
}

export function writeReport(target, {original, trial, applied, data, selected}) {
    const q = (trial || original).criteria;
    const date = new Intl.DateTimeFormat(document.documentElement.lang === "te" ? "te-IN" : "en-IN",
        {dateStyle:"long"}).format(new Date());
    target.replaceChildren(element("p", date), element("p",sourceNote(q.source)),
        element("h3",t("Original requirements")), element("p",description(original)));
    if (trial) {
        target.append(element("h3",t(applied ? "Applied changes" : "What-if analysis")),
            element("p",description(trial)),impact(data,q.source,applied));
    }
    const summary = data.scenario || data.original;
    target.append(element("p",pair("Matching properties",summary.count) + " · " + pair("Asking price range",summaryRange(summary))));
    if (summary.locations.length) target.append(element("p",pair("Example locations",summary.locations.slice(0,2).join(", "))));
    if (!selected.size) {
        target.append(element("p",t("Choose up to three properties to compare them here.")));
        return;
    }
    target.append(element("h3",t("Property comparison")));
    const items = [...selected.values()];
    const attributes = [
        ["Property type", i => t(i.property_category)], ["Asking price", i => money(i.asking_price_inr)],
        ["Budget used", i => decimal(i.budget_used_pct) + "%"], ["Remaining budget", i => money(i.remaining_inr)],
        ["Area", i => area(i,q.area_unit)], ["Location", i => pathLabel(i.location)],
        ["Bedrooms",i=>i.bhk],["Bathrooms",i=>i.bathrooms],["Building age (years)",i=>i.building_age_years],
        ["Road access",i=>i.road_access && human(i.road_access)],["Irrigation",i=>i.irrigation && human(i.irrigation)],
        ["Water source",i=>i.water_source && human(i.water_source)],["Amenities",i=>i.amenities && list(i.amenities.split(/[,;]/))],
        ["Why this matched", i => [i.location_explanation && t(i.location_explanation),...reasons(i,q)].filter(Boolean).join(" ")]
    ];
    const comparison = table([t("Property reference"), ...items.map(i=>i.property_id)],
        attributes.map(([label,read])=>[t(label), ...items.map(read)]).filter(row=>row.slice(1).some(v=>v != null && v !== "")));
    items.forEach((item,index)=>comparison.tHead.rows[0].cells[index+1].replaceChildren(propertyLink(item.property_id,q.source)));
    const region = element("div",undefined,"table-scroll");
    region.tabIndex = 0;
    region.setAttribute("role","region");
    region.setAttribute("aria-label",t("Property comparison"));
    region.append(comparison);
    target.append(region);
}
