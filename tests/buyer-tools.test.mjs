import test from "node:test";
import assert from "node:assert/strict";
import {payment,interpret} from "../static/js/buyer-tools.mjs";

test("zero-rate loans have exactly zero interest", () => {
    const loan = payment(2020000,0,20);
    assert.equal(loan.interest,0);
    assert.equal(loan.total,2020000);
});
test("EMI uses monthly compounding", () => {
    assert.equal(payment(1000000,8.5,20).monthly.toFixed(2),"8678.23");
});
test("spoken Telugu property search", () => {
    const {area,params} = interpret("నాకు భీమవరంలో ౪౦ లక్షల లోపు రెండు బెడ్ రూమ్ ఇల్లు కావాలి");
    assert.equal(area,"Bhimavaram");
    assert.deepEqual(Object.fromEntries(params), {category:"Independent Houses", bedrooms:"2", budget:"40"});
});
test("crores convert to lakhs and apartment selection persists", () => {
    const {params,area} = interpret("Hyderabad 1.5 crore 3 BHK","Apartments");
    assert.equal(area,"hyderabad");
    assert.equal(params.get("budget"),"150");
    assert.equal(params.get("category"),"Apartments");
});
