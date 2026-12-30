(() => {
    const te = document.documentElement.lang === "te";
    const filters = document.querySelector("#filters");
    document.querySelector("[data-edit]")?.addEventListener("click", () => filters.open = true);
    const button = document.querySelector("[data-locate]");
    if (!button) return;
    const form = button.form;
    const status = form.querySelector("[data-geo]");
    const buying = form.id === "near";
    function fallback() {
        button.disabled = false;
        status.textContent = te ? "స్థానం దొరకలేదు. ప్రాంతం ఎంచుకోండి." :
            "Location unavailable. Choose an area manually.";
        if (filters) filters.open = true;
    }
    if (!navigator.geolocation) return fallback();
    button.hidden = false;
    button.onclick = () => {
        button.disabled = true;
        status.textContent = te ? "స్థానం వెతుకుతున్నాం…" : "Finding your location…";
        navigator.geolocation.getCurrentPosition(({coords}) => {
            button.disabled = false;
            if (buying) {
                form.elements.lat.value = coords.latitude.toFixed(4);
                form.elements.lon.value = coords.longitude.toFixed(4);
                form.requestSubmit();
            } else {
                form.elements.latitude.value = coords.latitude.toFixed(6);
                form.elements.longitude.value = coords.longitude.toFixed(6);
                status.textContent = te ? "ప్రచురించే ముందు స్థానం తనిఖీ చేయండి." : "Check the pin before publishing.";
            }
        }, fallback, {timeout: 10000, maximumAge: 60000, enableHighAccuracy: true});
    };
})();
