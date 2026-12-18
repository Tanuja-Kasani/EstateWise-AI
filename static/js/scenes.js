// Keep the six ordinary linked articles as the default and reduced-motion view.
const track = document.querySelector(".scene-track");
const view = track.querySelector(".journey");
const articles = [...view.querySelectorAll("article")];
const index = view.querySelector(".scene-index");
const buttons = [...index.querySelectorAll("button")];
const motion = matchMedia("(min-width: 850px) and (min-height: 640px) and (prefers-reduced-motion: no-preference)");
let current = -1;
let frame;
let nearby = false;
function sharpen(article) {
    const img = article?.querySelector("img");
    if (img && !img.srcset) img.srcset = img.dataset.sceneSrcset;
}
const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
        if (entry.target === track) nearby = entry.isIntersecting;
        else if (entry.isIntersecting) sharpen(entry.target);
    }
    if (motion.matches && nearby) {
        sharpen(articles[current]);
        sharpen(articles[current+1]);
    }
}, {rootMargin:"320px"});

function render() {
    frame = 0;
    const bounds = track.getBoundingClientRect();
    const fraction = (innerHeight * .1 - bounds.top) / (bounds.height - view.offsetHeight);
    const next = Math.round(Math.max(0, Math.min(1, fraction)) * (articles.length - 1));
    if (next === current) return;
    if (nearby) {
        sharpen(articles[next]);
        sharpen(articles[next + Math.sign(next - current)]);
    }
    if (articles[current]?.contains(document.activeElement)) buttons[next].focus({preventScroll:true});
    current = next;
    articles.forEach((article, i) => {
        article.inert = i !== next;
        article.classList.toggle("current", i === next);
        buttons[i].setAttribute("aria-pressed", String(i === next));
    });
}
function schedule() {
    if (!frame) frame = requestAnimationFrame(render);
}
buttons.forEach((button, i) => button.addEventListener("click", () => {
    const rect = track.getBoundingClientRect();
    scrollTo({top:scrollY + rect.top - innerHeight * .1 +
        (rect.height - view.offsetHeight) * i / (articles.length - 1), behavior:"instant"});
    schedule();
}));
function configure() {
    const live = motion.matches;
    observer.disconnect();
    if (live) observer.observe(track);
    else articles.forEach(article=>observer.observe(article));
    track.classList.toggle("live", live);
    index.hidden = !live;
    if (live) {
        render();
        window.addEventListener("scroll", schedule, {passive:true});
        window.addEventListener("resize", schedule);
    } else {
        window.removeEventListener("scroll", schedule);
        window.removeEventListener("resize", schedule);
        cancelAnimationFrame(frame);
        frame = 0;
        current = -1;
        for (const article of articles) {
            article.inert = false;
            article.classList.remove("current");
        }
    }
}
motion.addEventListener("change", configure);
configure();
