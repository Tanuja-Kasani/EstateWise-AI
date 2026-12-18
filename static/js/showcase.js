import { action, element, request, t } from "./ui.js";

const shelf = document.getElementById("featured-properties");
// Curate only IDs. Prices, areas and locations always come from the catalogue.
const featured = ["SYN-PROP-00004", "SYN-PROP-00009", "SYN-PROP-00005"];

async function loadShowcase() {
    if (shelf.getAttribute("aria-busy") === "true") return;
    const retrying = shelf.contains(document.activeElement);
    shelf.setAttribute("aria-busy", "true");
    const message = element("p", t("Loading property details…"));
    message.setAttribute("role", "status");
    if (!shelf.querySelector(".card")) shelf.replaceChildren(message);
    try {
        const [{ propertyCard }, saved, results] = await Promise.all([
            import("./properties.js"),
            request("/api/saved"),
            Promise.allSettled(featured.map(id => request(`/api/properties/${id}`)))
        ]);
        const savedIds = new Set(saved.properties.map(item => item.property_id));
        const cards = results.filter(entry => entry.status === "fulfilled").map(({ value }, index) => {
            const card = propertyCard(value, { saved: savedIds.has(value.property_id), toggle: true });
            const title = card.querySelector("h3");
            title.id = `featured-title-${index}`;
            card.setAttribute("aria-labelledby", title.id);
            for (const control of card.querySelectorAll(".actions > *")) {
                control.setAttribute("aria-describedby", title.id);
            }
            return card;
        });
        if (!cards.length) throw new Error("No featured records");
        shelf.replaceChildren(...cards);
        if (retrying) cards[0].querySelector("a")?.focus({preventScroll:true});
    } catch {
        message.textContent = t("Details are currently unavailable.");
        const retry = action(t("Try again"), loadShowcase);
        shelf.replaceChildren(message, retry);
        if (retrying) retry.focus({preventScroll:true});
    } finally {
        shelf.setAttribute("aria-busy", "false");
    }
}

if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
        if (!entries.some(entry => entry.isIntersecting)) return;
        observer.disconnect();
        loadShowcase();
    }, { rootMargin: "500px 0px" });
    observer.observe(shelf);
} else {
    loadShowcase();
}

// Visiting Saved or Compare in the same tab can change either control.
window.addEventListener("pageshow", event => {
    if (event.persisted && shelf.hasChildNodes()) loadShowcase();
});
