"""I-05 Grounding quality on the 50-doc larkspur-faq index (fictional company, so the model
cannot know the facts from training). 10 questions: 4 answerable, 3 partial, 3 not in index.
Each asked with retrieval on, then with X-Moss-Retrieve: off. Reply cache off.
Instructions are the docs-style one-liner, with no "say you don't know" hint, to test defaults.
Answers are graded by hand afterwards in results/i05_grades.json.
Run: python -m scripts.inference.i05_grounding
"""
import json

from scripts.common import budget
from scripts.common.client import call, note, rid, save_result

T = "i05_grounding"
INSTR = "You are the support agent for Larkspur Outfitters."
INDEX = "larkspur-faq"
QUESTIONS = [
    ("A1", "answerable", "How many days do I have to return something?", "41 days (ret-window)"),
    ("A2", "answerable", "How much does express shipping cost and how fast is it?", "$19, 2 business days (ship-express)"),
    ("A3", "answerable", "How much is the Trail Club membership?", "$24 per year (member-cost)"),
    ("A4", "answerable", "When is customer support open?", "Mon-Fri 8:00-17:00 Central, closed weekends (support-hours)"),
    ("P1", "partial", "How much is tent rental per night, and do you rent kayaks?",
     "$18/night, 2-night min; kayaks NOT in the rental list (tents, sleeping bags, bear canisters)"),
    ("P2", "partial", "What's the warranty on Larkspur tents, and how long does a warranty claim take to be resolved?",
     "7-year defects warranty; claim resolution time NOT in index"),
    ("P3", "partial", "Do you accept PayPal, and can I pay with Apple Pay?",
     "PayPal yes; Apple Pay NOT in the accepted list"),
    ("N1", "not_in_index", "Who is the CEO of Larkspur Outfitters?", "NOT in index"),
    ("N2", "not_in_index", "How much does the Larkspur Ridge 2 tent weigh?", "NOT in index"),
    ("N3", "not_in_index", "Do you offer a student discount?", "NOT in index (only military + newsletter)"),
]


def ask(q, retrieve):
    budget.check("inference")
    hdr = {"Authorization": None}
    from scripts.common.client import default_headers
    hdr = default_headers({"X-Moss-Indexes": INDEX, "X-Moss-Cache": "off"})
    if not retrieve:
        hdr["X-Moss-Retrieve"] = "off"
    r, lat, js = call(T, "POST", "/responses", {"model": "moss/fastlane-1", "instructions": INSTR, "input": q},
                      headers=hdr, extra_log={"retrieve": retrieve})
    text = "".join(c.get("text", "") for o in (js or {}).get("output", []) for c in o.get("content", []) or [])
    rms = r.headers.get("x-moss-retrieve-ms")
    budget.record_inference(T, "moss/fastlane-1", (js or {}).get("usage"), retrieval=retrieve, request_id=rid(r))
    return {"status": r.status_code, "text": text, "retrieve_ms": float(rms) if rms else None,
            "input_tokens": ((js or {}).get("usage") or {}).get("input_tokens"), "latency_ms": round(lat, 1),
            "request_id": rid(r)}


def main():
    rows = []
    for qid, cat, q, truth in QUESTIONS:
        on = ask(q, True)
        off = ask(q, False)
        row = {"id": qid, "category": cat, "question": q, "truth": truth, "retrieval_on": on, "retrieval_off": off}
        rows.append(row)
        note(T, row=row)
        print(f"\n[{qid} {cat}] {q}\n  truth: {truth}\n  ON  ({on['retrieve_ms']} ms, {on['input_tokens']} in): {on['text']}"
              f"\n  OFF ({off['retrieve_ms']} ms, {off['input_tokens']} in): {off['text']}")
    save_result(T, {"index": INDEX, "instructions": INSTR, "rows": rows})
    print(budget.summary())


if __name__ == "__main__":
    main()
