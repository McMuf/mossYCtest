"""T-02 Structured output.
(1) A satisfiable 3-field schema on the Mount Everest Wikipedia page.
(2) An unsatisfiable schema: a required field the page cannot provide (ceo_name) and an enum
    whose values are all wrong for the page (continent must be Europe or Africa; Everest is in Asia).
Docs: status is still `completed`, with verification.passed false.
Run: python -m scripts.tasks.t02_structured_output
"""
import json
from concurrent.futures import ThreadPoolExecutor

from scripts.common import tasks
from scripts.common.client import note, save_result

T = "t02_structured_output"
URL = "https://en.wikipedia.org/wiki/Mount_Everest"
GOOD = {"type": "object",
        "properties": {"name": {"type": "string"}, "elevation_m": {"type": "number"},
                       "first_ascent_year": {"type": "integer"}},
        "required": ["name", "elevation_m", "first_ascent_year"]}
BAD = {"type": "object",
       "properties": {"name": {"type": "string"},
                      "continent": {"type": "string", "enum": ["Europe", "Africa"]},
                      "ceo_name": {"type": "string"}},
       "required": ["name", "continent", "ceo_name"]}
CASES = {
    "satisfiable": ("From this Wikipedia article, report the mountain's name, its elevation in metres, and the "
                    "year of the first confirmed ascent.", GOOD),
    "unsatisfiable": ("From this Wikipedia article, report the mountain's name, the continent it is on, and the "
                      "name of its CEO.", BAD),
}


def run(case):
    goal, schema = CASES[case]
    code, js, r = tasks.create(T, tasks.body(goal, start_url=URL, model="moss-fast", output_schema=schema,
                                             limits={"max_cost_usd": 0.15}))
    task, timeline = tasks.poll(T, js["id"], interval=2)
    tasks.record(T, task, case)
    s = tasks.summary(task)
    out = {"case": case, "schema": schema, "status": s["status"], "verification": s["verification"],
           "output": s["output"], "output_text": s["output_text"], "error": s["error"], "cost": s["cost"],
           "id": s["id"]}
    note(T, result=out)
    return out


def main():
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(run, CASES))
    save_result(T, {"results": res})
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
