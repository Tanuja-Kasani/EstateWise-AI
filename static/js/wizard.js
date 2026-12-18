import { status, t } from "./ui.js";

export function wizard(form, { validate, show, start = 0 }) {
    const steps = [...form.querySelectorAll("[data-step]")];
    const back = form.querySelector("[data-back]");
    const next = form.querySelector("[data-next]");
    const finish = form.querySelector("[data-finish]");
    const progress = form.querySelector("[data-progress]");
    const message = form.querySelector("[data-wizard-status]");
    let index = 0;

    function display(at, focus = true) {
        index = Math.max(0, Math.min(at, steps.length - 1));
        steps.forEach((step, i) => { step.hidden = i !== index; });
        back.hidden = index === 0;
        next.hidden = index === steps.length - 1;
        finish.hidden = !next.hidden;
        progress.textContent = t("Step {current} of {total}", { current: index + 1, total: steps.length });
        progress.dataset.step = String(index + 1);
        status(message, "");
        show?.(index);
        if (focus) steps[index].querySelector("h2").focus();
    }

    function valid() {
        for (const field of steps[index].querySelectorAll("input, select")) {
            if (field.disabled || field.validity.valid) continue;
            const label = field.labels?.[0]?.firstChild?.textContent.trim() || t("This field");
            const rule = field.validity;
            const text = rule.valueMissing ? "{field}: enter a value."
                : rule.rangeUnderflow ? "{field}: enter at least {limit}."
                : rule.rangeOverflow ? "{field}: enter no more than {limit}."
                : "{field}: check the value and try again.";
            const details = field.closest("details");
            if (details) details.open = true;
            field.focus();
            status(message, t(text, {field:label, limit:rule.rangeUnderflow ? field.min : field.max}), true);
            return false;
        }
        const error = validate?.(index);
        if (error) {
            status(message, t(error), true);
            return false;
        }
        return true;
    }

    // Hidden steps retain their values. Validate each step before moving forward.
    form.noValidate = true;
    back.addEventListener("click", () => display(index - 1));
    next.addEventListener("click", () => { if (valid()) display(index + 1); });
    form.addEventListener("submit", event => {
        const accepted = valid();
        const finalStep = index === steps.length - 1;
        if (accepted && finalStep) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (accepted) display(index + 1);
    });
    display(start, false);
    return { display, finish };
}
