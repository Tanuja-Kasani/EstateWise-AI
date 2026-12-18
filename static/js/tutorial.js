(() => {
    // A failed photo should leave a readable action and no empty stage.
    for (const image of document.querySelectorAll(".lead-photo > img, .category-card img, .journey img")) {
        const unavailable = () => {
            image.hidden = true;
            image.closest(".journey article")?.classList.add("without-photo");
        };
        image.addEventListener("error", unavailable, {once:true});
        if (image.complete && !image.naturalWidth) unavailable();
    }
    const demo = document.querySelector("#villa-demo");
    demo?.addEventListener("toggle", async () => {
        if (!demo.open) return;
        const button = demo.querySelector("[data-architecture-load]");
        button.disabled = true;
        try {
            await import(demo.dataset.module);
            button.disabled = false;
        } catch {
            button.textContent = document.documentElement.lang === "te" ? "మళ్లీ తెరిచి ప్రయత్నించండి" : "Reopen to retry";
        }
    });

    const replay = document.querySelector("#tutorial-replay");
    if (!replay || !window.HTMLDialogElement) return;
    const key = "estatewise.tutorial.v1";
    const t = (en, te) => document.documentElement.lang === "te" ? te : en;
    const steps = [
        [".languages", t("Welcome to EstateWise", "ఎస్టేట్‌వైజ్‌కు స్వాగతం"),
            t("Choose a language. You can browse without an account.", "భాషను ఎంచుకోండి. ఖాతా లేకుండానే ఆస్తులు చూడవచ్చు.")],
        ["#quick-search", t("Find a property", "ఆస్తిని వెతకండి"),
            t("Choose a location and enter the most you want to spend. Search to see seller listings.", "ప్రాంతాన్ని ఎంచుకుని గరిష్ఠ బడ్జెట్ ఇవ్వండి. అమ్మకందారుల ఆస్తుల కోసం వెతకండి.")],
        ["#property-types", t("Choose a category", "ఆస్తి రకాన్ని ఎంచుకోండి"),
            t("Select a photo to browse that property type. Refine the location and price on the results page.", "ఫోటోను ఎంచుకుని ఆ రకం ఆస్తులు చూడండి. ఫలితాల్లో ప్రాంతం, ధరను మార్చవచ్చు.")],
        ["#featured", t("Review your options", "ఎంపికలను పరిశీలించండి"),
            t("Check asking prices and locations. If there is no exact match, review what differs before choosing an alternative.", "ధర, ప్రాంతం చూడండి. సరైన ఆస్తి లేకపోతే ఇతర ఎంపికల్లో తేడాలను పరిశీలించండి.")],
        [".benefits", t("Save and compare", "దాచండి, పోల్చండి"),
            t("Open details for photos. Save and compare demo properties for practice. Demos cannot be bought. Contact is available only when a seller has agreed to share it.", "ఫోటోల కోసం వివరాలు చూడండి. నమూనా ఆస్తులను దాచి పోల్చవచ్చు. వాటిని కొనలేరు. అమ్మకందారు అనుమతిస్తేనే సంప్రదింపు వివరాలు కనిపిస్తాయి.")],
        ["#lead-decision", t("Decision Assistant", "నిర్ణయ సహాయకుడు"),
            t("Mark must-haves and preferences. Try a different budget before applying any change.", "తప్పనిసరి అవసరాలు, ఇష్టాలు ఎంచుకోండి. మార్పు వర్తింపజేసే ముందు వేరే బడ్జెట్‌తో చూడండి.")],
        ["#seller", t("Sell a property", "ఆస్తిని అమ్మండి"),
            t("Register or sign in, add details and photos, then preview and submit for review.", "ఖాతా తెరవండి లేదా ప్రవేశించండి. వివరాలు, ఫోటోలు జోడించి సరిచూసి సమీక్షకు పంపండి.")]
    ];
    const dialog = document.createElement("dialog");
    dialog.id = "market-guide";
    dialog.setAttribute("aria-labelledby", "guide-title");
    dialog.setAttribute("aria-describedby", "guide-copy");
    document.body.append(dialog);
    function add(tag, label = "") {
        const node = document.createElement(tag);
        node.textContent = label;
        dialog.append(node);
        return node;
    }
    const progress = add("small");
    const title = add("h2");
    title.id = "guide-title";
    title.tabIndex = -1;
    const copy = add("p");
    copy.id = "guide-copy";
    const languages = add("div");
    for (const link of document.querySelectorAll(".languages a")) {
        const choice = link.cloneNode(true);
        choice.addEventListener("click", () => {
            try { sessionStorage.setItem(key, "language"); } catch {}
        });
        languages.append(choice);
    }
    const skip = add("button", t("Skip tutorial", "దాటవేయండి"));
    const previous = add("button", t("Previous", "వెనక్కి"));
    const next = add("button");
    let index, target, origin;
    function show(i) {
        index = i;
        const [selector, heading, description] = steps[i];
        target?.classList.remove("guide-target");
        target = document.querySelector(selector);
        progress.textContent = (i + 1) + " / " + steps.length;
        title.textContent = heading;
        copy.textContent = description;
        languages.hidden = i !== 0;
        previous.hidden = i === 0;
        next.textContent = i === steps.length - 1 ? t("Finish", "ముగించండి") : t("Next", "తర్వాత");
        if (!dialog.open) dialog.showModal();
        if (target?.getClientRects().length) {
            target.classList.add("guide-target");
            if (i) target.scrollIntoView({block:"center", behavior:"instant"});
            dialog.classList.toggle("guide-top", target.getBoundingClientRect().top > innerHeight / 2);
        }
        title.focus({preventScroll:true});
    }
    function start(i) {
        origin = scrollY;
        show(i);
    }
    previous.onclick = () => show(index - 1);
    next.onclick = () => index === steps.length - 1 ? dialog.close() : show(index + 1);
    skip.onclick = () => dialog.close();
    dialog.onclose = () => {
        target?.classList.remove("guide-target");
        try { localStorage.setItem(key, "done"); } catch {}
        replay.focus({preventScroll:true});
        window.scrollTo({top:origin, behavior:"instant"});
    };
    replay.onclick = () => start(0);
    try {
        if (sessionStorage.getItem(key) === "language") {
            sessionStorage.removeItem(key);
            start(1);
        } else if (!localStorage.getItem(key) && !location.hash) start(0);
    } catch { /* Replay remains available with storage disabled. */ }
})();
