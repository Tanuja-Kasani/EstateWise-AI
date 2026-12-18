import { action, element, pathLabel, request, status, t } from "./ui.js";

export function locationPicker(fieldset) {
    const selects = [...fieldset.querySelectorAll("select[data-level]")];
    const message = fieldset.querySelector("[data-location-status]");
    const query = fieldset.querySelector("[data-location-query]");
    const results = fieldset.querySelector("[data-location-results]");
    const cache = new Map();
    let revision = 0;
    let restoringPath = null;
    let searchRevision = 0;

    function reset(start) {
        for (const select of selects.slice(start)) {
            select.replaceChildren(new Option(t("Choose an option"), ""));
            select.disabled = true;
        }
    }

    async function children(parent) {
        if (!cache.has(parent)) {
            const queryString = parent ? `?${new URLSearchParams({ parent_id: parent })}` : "";
            cache.set(parent, (await request("/api/locations" + queryString)).locations);
        }
        return cache.get(parent);
    }

    async function fill(index, parent, version) {
        const options = await children(parent);
        if (version !== revision) return false;
        const select = selects[index];
        for (const option of options) select.add(new Option(option.kind === "state" ? t(option.name) : option.name, option.location_id));
        select.disabled = options.length === 0;
        if (!options.length) select.options[0].text = t("No child locations found.");
        return true;
    }

    async function cascade(index) {
        const version = ++revision;
        reset(index);
        const parent = index ? selects[index - 1].value : "";
        if (index && !parent) {
            status(message, "");
            return;
        }
        status(message, t("Loading locations…"));
        try {
            if (await fill(index, parent, version)) status(message, selects[index].disabled ? t("No child locations found.") : "");
        } catch (error) {
            if (version === revision) status(message, error.message, true);
        }
    }

    async function setPath(path) {
        const version = ++revision;
        reset(0);
        if (!path.length) return cascade(0);
        restoringPath = version;
        fieldset.dispatchEvent(new Event("locationrestoring", {bubbles:true}));
        status(message, t("Loading location path…"));
        try {
            for (let index = 0; index < path.length && index < selects.length; index++) {
                if (!await fill(index, path[index - 1]?.location_id ?? "", version)) return;
                selects[index].value = path[index].location_id;
            }
            if (path.length < selects.length) await fill(path.length, path.at(-1).location_id, version);
            if (version === revision) {
                status(message, "");
                fieldset.dispatchEvent(new Event("locationrestored", {bubbles:true}));
            }
        } catch (error) {
            if (version === revision) status(message, error.message, true);
        } finally {
            if (restoringPath === version) {
                restoringPath = null;
                fieldset.dispatchEvent(new Event("locationrestoreend", {bubbles:true}));
            }
        }
    }

    for (let index = 0; index < selects.length - 1; index++) {
        selects[index].addEventListener("change", () => cascade(index + 1));
    }
    fieldset.querySelector("[data-location-search]").addEventListener("click", async () => {
        const version = ++searchRevision;
        results.replaceChildren();
        results.hidden = true;
        if (!query.value.trim()) {
            status(message, t("Enter a location name."), true);
            return;
        }
        status(message, t("Searching locations…"));
        try {
            const data = await request(`/api/locations/search?${new URLSearchParams({ q: query.value.trim() })}`);
            if (version !== searchRevision) return;
            for (const match of data.locations) {
                const item = element("li");
                item.append(action(pathLabel(match.path), () => {
                    results.hidden = true;
                    return setPath(match.path);
                }));
                results.append(item);
            }
            results.hidden = !data.locations.length;
            status(message, t(data.locations.length ? "Choose a matching location path." : "No locations match that name."));
        } catch (error) {
            if (version === searchRevision) status(message, error.message, true);
        }
    });
    query.addEventListener("keydown", event => {
        if (event.key === "Enter") {
            event.preventDefault();
            fieldset.querySelector("[data-location-search]").click();
        }
    });
    cascade(0);
    return {
        restoring: () => restoringPath !== null,
        selected: () => selects.map(select => select.value).filter(Boolean).at(-1),
        depth: () => selects.filter(select => select.value).length,
        setPath,
        path: () => selects.filter(select => select.value).map(select => ({
            location_id: select.value, name: select.selectedOptions[0].text, kind: select.dataset.level
        }))
    };
}
