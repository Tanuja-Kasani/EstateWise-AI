import {payment, interpret} from "./buyer-tools.mjs";
const copy = (en, te) => document.documentElement.lang === "te" ? te : en;
const money = n => "₹" + Math.round(n).toLocaleString("en-IN");
const voice = document.querySelector(".voice-find");
if (voice) {
    voice.hidden = false;
    const mic = voice.querySelector("[data-mic]");
    const input = voice.elements.words;
    const note = voice.querySelector("[role=status]");
    const choices = voice.querySelector(".place-choices");
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let revision = 0;
    input.oninput = () => { revision++; note.textContent = ""; choices.replaceChildren(); };
    if (Recognition) {
        mic.hidden = false;
        mic.onclick = () => {
            const failed = () => {
                mic.disabled = false;
                note.textContent = copy("Voice unavailable. Type your search.","మాట వినిపించలేదు. టైప్ చేయండి.");
            };
            try {
                const speech = new Recognition();
                speech.lang = "te-IN";
                speech.onerror = failed;
                speech.onnomatch = failed;
                speech.onresult = event => {
                    input.value = event.results[0][0].transcript;
                    voice.requestSubmit();
                };
                speech.onend = () => {
                    if (mic.disabled && !input.value) failed();
                    mic.disabled = false;
                };
                speech.start();
                mic.disabled = true;
                note.textContent = copy("Listening in Telugu…","వింటున్నాం…");
            } catch { failed(); }
        };
    }
    voice.onsubmit = async e => {
        e.preventDefault();
        input.oninput();
        const request = revision;
        const {area, params} = interpret(input.value,voice.dataset.category);
        if (!area) {
            if (params.size) location.assign("/buy?" + params);
            else note.textContent = copy("Enter an area or property type.","ప్రాంతం లేదా ఆస్తి రకం ఇవ్వండి.");
            return;
        }
        note.textContent = copy("Finding places…","వెతుకుతున్నాం…");
        try {
            const response = await fetch("/api/locations/search?" + new URLSearchParams({q:area, limit:20}));
            if (!response.ok) throw Error();
            const {locations} = await response.json();
            if (request !== revision) return;
            note.textContent = locations.length ? copy("Choose an area","ప్రాంతం ఎంచుకోండి") :
                copy("No match. Try the mandal name in English.","మండలం పేరు ఇంగ్లీషులో ప్రయత్నించండి.");
            for (const place of locations) {
                const link = document.createElement("a");
                params.set("location_id",place.location_id);
                link.href = "/buy?" + params;
                link.textContent = place.path.map(p=>p.name).reverse().join(" · ");
                choices.append(link);
            }
        } catch {
            if (request === revision) note.textContent = copy("Search unavailable. Try again.","మళ్లీ ప్రయత్నించండి.");
        }
    };
}

const emi = document.querySelector("#emi");
if (emi) {
    emi.onsubmit = e => e.preventDefault();
    emi.oninput = () => {
        const out = emi.querySelector("output");
        if (!emi.checkValidity()) { out.value = copy("Check the amounts.","వివరాలు తనిఖీ చేయండి."); return; }
        const {monthly,interest,total} = payment(...["principal","rate","years"].map(k=>emi.elements[k].valueAsNumber));
        out.value = [money(monthly)+copy(" / month"," / నెల"),copy("Interest ","వడ్డీ ")+money(interest),
            copy("Total ","మొత్తం ")+money(total)].join("\n");
    };
    emi.oninput();
}
const estimate = document.querySelector("[data-estimate]");
if (estimate) estimate.onclick = async () => {
    const out = estimate.nextElementSibling;
    estimate.disabled = true;
    out.textContent = copy("Estimating…","లెక్కిస్తున్నాం…");
    try {
        const response = await fetch(estimate.dataset.estimate);
        if (!response.ok) throw Error();
        const data = await response.json();
        const gap = {higher:copy("above","ఎక్కువ"), lower:copy("below","తక్కువ")};
        const comparison = data.direction === "equal" ? copy("Same asking price","రెండు ధరలు సమానం") :
            copy("Seller asks "+data.gap+" "+gap[data.direction]+" the estimate.",
                 "అమ్మకం ధర "+data.gap+" "+gap[data.direction]+".");
        out.textContent = copy("AI estimate ","AI అంచనా ")+data.estimate+"\n"+comparison;
    } catch { out.textContent = copy("Estimate unavailable for this listing.","ఈ ఆస్తికి అంచనా అందుబాటులో లేదు."); }
    finally { estimate.disabled = false; }
};

const panel = document.querySelector(".pin-panel");
const listings = [...document.querySelectorAll("[data-pin]")];
if (panel && listings.length && window.L) {
    panel.hidden = false;
    let map;
    panel.ontoggle = () => {
        if (!panel.open) return;
        if (map) return map.invalidateSize();
        map = L.map("pin-map",{scrollWheelZoom:false});
        const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{
            maxZoom:19, referrerPolicy:"strict-origin",
            attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        });
        tiles.on("tileerror",()=> panel.querySelector("p").textContent =
            copy("Map tiles unavailable. Use the links below.","మ్యాప్ అందుబాటులో లేదు. కింది లింకులు వాడండి."));
        tiles.addTo(map);
        const points = listings.map(item => {
            const point = item.dataset.pin.split(",").map(Number);
            const link = document.createElement("a");
            link.href = item.dataset.href;
            link.textContent = item.dataset.label;
            panel.querySelector(".pin-links").append(link);
            L.circleMarker(point,{radius:10,color:"#fff",weight:3,fillColor:"#056754",fillOpacity:1})
                .addTo(map).bindPopup(link.cloneNode(true));
            return point;
        });
        map.fitBounds(points,{padding:[28,28],maxZoom:15});
    };
}
