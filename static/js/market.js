import { byId, decimal, element, request, status, t, table } from "./ui.js";

const seriesNames = {
    india_nominal: "India · Recorded prices",
    india_real: "India · Adjusted for inflation",
    india_18_cities: "India · 18-city index",
    india_10_cities: "India · 10-city archive"
};

export async function initMarket(page) {
    const selector = byId("history-series");
    const canvas = byId("market-chart");
    const message = byId("market-status");
    const isForecast = page === "forecast";
    const filters = isForecast ? [...document.querySelectorAll('[name="forecast_years"]')]
        : [byId("history-measure"), byId("history-period")];
    let chart;
    let operation;
    let history, projections;

    function draw(labels, datasets, axis) {
        chart?.destroy();
        canvas.parentElement.hidden = !window.Chart;
        if (!window.Chart) return;
        chart = new window.Chart(canvas, {
            type: "line", data: { labels, datasets },
            options: { responsive: true, maintainAspectRatio: false, animation: false, spanGaps: false,
                interaction: { mode: "index", intersect: false },
                color: "#D1BBAA",
                scales: { x: { ticks: { maxTicksLimit: 8, color: "#D1BBAA" }, grid: { color: "#554138" } },
                    y: { ticks: { color: "#D1BBAA" }, grid: { color: "#554138" },
                        title: { display: true, text: axis, color: "#FFF2E5" } } } }
        });
    }

    function render() {
        if (!history || (isForecast && !projections)) return;
        const measure = isForecast ? "index" : byId("history-measure").value;
        const limit = isForecast ? 0 : Number(byId("history-period").value);
        const past = history.observations.slice(-limit || 0);
        const index = t("Index level");
        const datasets = [{
            label: isForecast ? t("Observed index") : byId("history-measure").selectedOptions[0].text,
            data: past.map(row => row[measure]), borderColor: "#FFF2E5", backgroundColor: "#FFF2E5", pointRadius: 1
        }];
        const years = Number(filters.find(input => input.checked)?.value);
        const horizon = isForecast ? projections.horizons.find(item => item.years === years) : null;
        const future = horizon?.available ? horizon.forecast : [];
        const last = future.at(-1);
        byId("market-range").textContent = "";
        byId("backtest").replaceChildren();
        if (last) {
            datasets.push({
                label: t("Experimental forecast"), borderColor: "#D99A70", borderDash: [7, 5],
                data: [...Array(past.length - 1).fill(null), past.at(-1).index, ...future.map(row => row.index)]
            });
            if (last.lower != null && last.upper != null) {
                datasets.push({ type: "bar", label: t("Endpoint uncertainty range"), barThickness: 9,
                    data: [...Array(past.length + future.length - 1).fill(null), [last.lower, last.upper]],
                    backgroundColor: "#D99A7088" });
                byId("market-range").textContent = `${t("Approximate range")} (${Math.round(horizon.interval.nominal_level * 100)}%): ${decimal(last.lower)}–${decimal(last.upper)} ${t("index points")}`;
            } else byId("market-range").textContent = t("Not enough data to show a range.");
            byId("backtest").append(table(["Backtest method", "Test MAE", "Test RMSE", "Test endpoints"].map(x => t(x)),
                Object.entries(horizon.test_backtest).map(([name, row]) => [
                    t({drift:"Drift",naive:"Naive",seasonal_naive:"Seasonal naive"}[name] ?? name),
                    decimal(row.mae_index_points), decimal(row.rmse_index_points), row.origins
                ])));
        }
        draw([...past, ...future].map(row => row.quarter), datasets,
            measure === "index" ? index : byId("history-measure").selectedOptions[0].text);
        const period = `${past[0].quarter}–${past.at(-1).quarter}`;
        status(message, horizon && !last ? t("Not enough observations to show this forecast.")
            : last ? `${last.quarter} · ${t("Projected index")} ${decimal(last.index)}`
                : `${t("Quarterly observations")} · ${period} · ${past.length}`);
        byId("market-coverage").replaceChildren(element("strong", t("Reference geography") + " "), document.createTextNode(selector.selectedOptions[0].text));
        byId("market-method").textContent = [history.coverage, history.unit, history.methodology,
            history.notes, history.documented_break, horizon?.reason].filter(Boolean).join(" ");
        byId("market-method").lang = "en";
        byId("market-source").href = history.source_url;
        byId("market-table").replaceChildren(isForecast && last
            ? table(["Quarter", "Projected index", "Lower", "Upper"].map(x => t(x)), future.map(row => [row.quarter, decimal(row.index), decimal(row.lower), decimal(row.upper)]))
            : table(["Quarter", "Index level", "Quarterly change (%)", "Annual growth (%)"].map(x => t(x)),
                past.map(row => [row.quarter, decimal(row.index), decimal(row.quarterly_change_pct), decimal(row.annual_growth_pct)])));
    }

    async function load() {
        operation?.abort();
        const controller = new AbortController();
        operation = controller;
        history = projections = null;
        chart?.destroy();
        byId("market-table").replaceChildren();
        byId("backtest").replaceChildren();
        for (const id of ["market-coverage", "market-range", "market-method"]) byId(id).replaceChildren();
        status(message, t("Loading housing data…"));
        try {
            const query = new URLSearchParams({ series_id: selector.value });
            const options = { signal: controller.signal };
            const [past, future] = await Promise.all([
                request(`/api/history?${query}`, options),
                isForecast ? request(`/api/forecasts?${query}`, options) : null
            ]);
            if (controller.signal.aborted) return;
            history = past;
            projections = future;
            render();
        } catch (error) {
            if (!controller.signal.aborted) status(message, error.message, true);
        }
    }

    try {
        const response = await request("/api/series");
        selector.replaceChildren(...response.series.map(item =>
            new Option(t(seriesNames[item.series_id] ?? item.label), item.series_id)));
        const requested = new URLSearchParams(location.search).get("series");
        if (response.series.some(item => item.series_id === requested)) selector.value = requested;
        selector.disabled = false;
        selector.addEventListener("change", load);
        filters.forEach(control => control.addEventListener("change", render));
        await load();
    } catch (error) { status(message, error.message, true); }
}
