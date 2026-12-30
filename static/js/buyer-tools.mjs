export function payment(principal, annual, years) {
    const r = annual / 1200, n = years * 12;
    const monthly = r ? principal * r / -Math.expm1(-n * Math.log1p(r)) : principal / n;
    const total = r ? monthly * n : principal;
    return {monthly, interest: total - principal, total};
}

const places = {
    భీమవరం:"Bhimavaram", తాడేపల్లిగూడెం:"Tadepalligudem",
    విజయవాడ:"Vijayawada", హైదరాబాద్:"Hyderabad", హైదరాబాదు:"Hyderabad",
    విశాఖపట్నం:"Visakhapatnam", వైజాగ్:"Visakhapatnam", కాకినాడ:"Kakinada",
    రాజమండ్రి:"Rajahmundry", గుంటూరు:"Guntur", తిరుపతి:"Tirupati",
    ఏలూరు:"Eluru", నెల్లూరు:"Nellore", వరంగల్:"Warangal", కర్నూలు:"Kurnool",
    ఒంగోలు:"Ongole", కడప:"Kadapa", తెలంగాణ:"Telangana", ఆంధ్రప్రదేశ్:"Andhra Pradesh"
};
const categories = [
    [/apartments?|flats?|అపా[ర్]*ట్మెంట్[లు]*|అపార్టుమెంట్[లు]*|ఫ్లాట్[లు]*/gu,"Apartments"],
    [/villas?|విల్లా[లు]*/gu,"Villas"],
    [/plots?|ప్లాట్[లు]*|స్థలం/gu,"Residential Plots"],
    [/farms?|agricultural land|పొలం|వ్యవసాయ భూమి/gu,"Agricultural Land"],
    [/commercial|shops?|షాప్|వాణిజ్య/gu,"Commercial Properties"],
    [/independent houses?|houses?|homes?|ఇల్లు|ఇంటి|ఇళ్ళు/gu,"Independent Houses"]
];
export function interpret(input, category = "") {
    const params = new URLSearchParams();
    let words = input.toLowerCase().replace(/[౦-౯]/g, d => d.charCodeAt(0)-0x0c66)
        .replace(/[‌,?]/g,"").replace(/ఒకటి|ఒక /g,"1 ").replace(/రెండు/g,"2").replace(/మూడు/g,"3")
        .replace(/నాలుగు/g,"4").replace(/నలభై|నలబై/g,"40").replace(/యాభై/g,"50");
    words = words.replace(/(\d+(?:\.\d+)?)\s*(crores?|cr\b|lakhs?|lacs?|కోట్లు|కోట్ల|కోటి|లక్షలు|లక్షల|లక్ష)/u,
        (_,n,unit) => { params.set("budget", String(Number(n)*(/^(cr|కో)/u.test(unit)?100:1))); return " "; });
    words = words.replace(/(\d+)\s*(?:b\s*h\s*k|bed\s*rooms?|బెడ్\s*రూమ్[లు]*|బి\s*హెచ్\s*కే|పడక గదుల)/u,
        (_,n) => { params.set("bedrooms", n); return " "; });
    for (const [pattern, name] of categories) {
        const rest = words.replace(pattern, " ");
        if (rest !== words) { category = name; words = rest; break; }
    }
    if (category) params.set("category",category);
    const query = words.replace(/నాకు|లోపు|కావాలి|చూపించండి|దగ్గర|వరకు|రూపాయల[కు]*|లో(?=\s|$)|\b(?:in|under|below|upto|near|for)\b/gu," ")
        .trim().replace(/\s+/g," ");
    return {params, area:Object.hasOwn(places,query) ? places[query] : query};
}
