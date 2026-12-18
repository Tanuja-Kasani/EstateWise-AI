// Flask owns account state. Keep credentials out of URLs, storage and the confirmation payload.
const form = document.querySelector("form[data-account]");
if (form) {
    const password = form.elements.password;
    const confirm = form.querySelector("#confirm-password");
    const visibility = form.querySelector("[data-show-password]");
    const error = form.querySelector("[data-account-error]");
    const submit = form.querySelector('[type="submit"]');
    const original = submit.textContent;
    const labels = form.dataset;
    const notice = form.querySelector("[data-after-registration]");
    if (notice && location.hash === "#sign-in") notice.hidden = false;

    visibility.closest("label").hidden = false;
    visibility.addEventListener("change", () => {
        password.type = visibility.checked ? "text" : "password";
        if (confirm) confirm.type = password.type;
    });
    if (confirm) {
        confirm.required = true;
        form.querySelector("[data-confirm-label]").hidden = false;
    }

    function validate() {
        password.setCustomValidity(password.value && [...password.value].length < 12
            ? document.querySelector("#password-hint").textContent : "");
        confirm?.setCustomValidity(confirm.value && confirm.value !== password.value ? labels.mismatch : "");
    }
    form.addEventListener("input", () => {
        error.textContent = "";
        validate();
    });
    form.addEventListener("invalid", event => {
        error.textContent = event.target.validationMessage;
    }, true);

    function resetButton() {
        submit.disabled = false;
        submit.textContent = original;
        form.removeAttribute("aria-busy");
    }
    window.addEventListener("pageshow", resetButton);
    form.addEventListener("submit", async event => {
        event.preventDefault();
        if (submit.disabled) return;
        validate();
        if (!form.reportValidity()) return;
        error.textContent = "";
        if (notice) notice.hidden = true;
        submit.disabled = true;
        submit.textContent = labels.busy;
        form.setAttribute("aria-busy", "true");
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 20000);
        try {
            const response = await fetch(location.pathname, {
                method: "POST",
                mode: "same-origin",
                body: new URLSearchParams(new FormData(form)),
                signal: controller.signal
            });
            // Registration intentionally redirects identically for new and existing email addresses.
            if (response.ok && response.redirected && new URL(response.url).pathname === labels.next) {
                form.reset();
                password.type = "password";
                if (confirm) confirm.type = "password";
                location.assign(labels.next + (labels.account === "register" ? "#sign-in" : ""));
                return;
            }
            error.textContent = ({400: labels.invalid, 403: labels.expired, 429: labels.limited})[response.status]
                || labels.unavailable;
        } catch {
            error.textContent = labels.unavailable;
        } finally {
            clearTimeout(timeout);
        }
        resetButton();
        error.focus();
    });
}
