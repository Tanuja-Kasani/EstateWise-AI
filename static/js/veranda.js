const arrival = document.querySelector(".arrival");
const story = document.querySelector("#villa-story");
const walk = story.querySelector(".walk");
const scene = arrival.querySelector(".architecture");
const captions = walk.querySelectorAll(".tour-captions > span");
const pause = scene.querySelector("[data-architecture-pause]");

// Transfer the same canvas while both stages are outside the viewport.
function placeScene() {
    const bounds = story.getBoundingClientRect();
    const host = bounds.top < innerHeight * 1.3 ? walk : arrival;
    if (scene.parentNode !== host) host.append(scene);
    if (host !== walk || bounds.bottom < 0) return;
    if (scene.dataset.architectureState !== "ready" || pause.getAttribute("aria-pressed") === "true") return;
    const progress = -bounds.top / Math.max(1, bounds.height - walk.offsetHeight);
    const step = progress < .18 ? 0 : progress < .5 ? 1 : progress < .83 ? 2 : 3;
    captions.forEach((caption, i) => { if (caption.hidden !== (i !== step)) caption.hidden = i !== step; });
}
placeScene();
window.addEventListener("scroll", placeScene, {passive:true});
window.addEventListener("resize", placeScene);
// Read the pointer relative to a stable box, then update only its active target.
const precise = matchMedia("(hover:hover) and (pointer:fine) and (prefers-reduced-motion:no-preference)");
for (const target of document.querySelectorAll(".category-card, .hero-links a")) {
    const photo = target.querySelector(".property-photo");
    let frame;
    target.addEventListener("pointermove", event => {
        if (!precise.matches || event.pointerType !== "mouse" || frame) return;
        frame = requestAnimationFrame(() => {
            frame = 0;
            const box = target.getBoundingClientRect();
            const x = (event.clientX-box.left)/box.width - .5;
            const y = (event.clientY-box.top)/box.height - .5;
            if (photo) {
                photo.style.setProperty("--pan-x", (50+x*14)+"%");
                photo.style.setProperty("--pan-y", (50+y*14)+"%");
            } else {
                target.style.setProperty("--pull-x", (x*5)+"px");
                target.style.setProperty("--pull-y", (y*4)+"px");
            }
        });
    });
    target.addEventListener("pointerleave", () => {
        cancelAnimationFrame(frame);
        frame = 0;
        for (const key of photo ? ["--pan-x","--pan-y"] : ["--pull-x","--pull-y"]) {
            (photo || target).style.removeProperty(key);
        }
    });
}
