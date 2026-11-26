"""Probe: is create_index blocked by a plan limit, or only by the name collision?
Creates a 1-doc index with a new name, then deletes it. Also reads larkspur-faq docs."""
import asyncio, json, os, time
from moss import DocumentInfo, MossClient
from scripts.common.client import note, save_result, PROJECT_ID, PROJECT_KEY

T = "probe_index_create"
c = MossClient(PROJECT_ID, PROJECT_KEY)


async def main():
    res = {}
    names = [i.name for i in await c.list_indexes()]
    res["indexes_before"] = names
    try:
        t0 = time.time()
        await c.create_index("probe-new-name", [DocumentInfo(id="d1", text="hello probe")], "moss-minilm")
        res["create_new_name"] = {"ok": True, "seconds": round(time.time() - t0, 2)}
        await c.delete_index("probe-new-name")
        res["deleted"] = True
    except Exception as e:
        res["create_new_name"] = {"ok": False, "error": repr(e)}
    try:
        await c.create_index("faq", [DocumentInfo(id="d1", text="dup")], "moss-minilm")
        res["create_existing_name"] = {"ok": True}
    except Exception as e:
        res["create_existing_name"] = {"ok": False, "error": repr(e)}
    docs = await c.get_docs("larkspur-faq")
    res["larkspur_docs"] = [{"id": d.id, "text": d.text} for d in docs]
    note(T, result=res)
    save_result(T, res)
    print(json.dumps({k: v for k, v in res.items() if k != "larkspur_docs"}, indent=2))
    for d in res["larkspur_docs"]:
        print(d["id"], "|", d["text"])

asyncio.run(main())
