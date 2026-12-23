"""Execute chat intents end to end through HTTP + real MCP. 
Default cases are original demo fixtures, NOT the 40 competition samples.
Use --intents PATH for the official JSON once available; see README.
"""
import argparse,asyncio,json,os,statistics,time
from pathlib import Path
import httpx
BASE=os.getenv("TEST_BASE_URL","http://127.0.0.1:8000")
demo=[]
def add(name,turns,diet="veg",budget=500,allergens=None,expect="preview",**kwargs):
    demo.append({"name":name,"turns":turns,"profile":{"diet":diet,"budget":budget,"city":"Hyderabad","allergens":allergens or []}, "expected":{"outcome":expect,**kwargs}})
add("Spicy budget ETA",["Order something spicy under ₹300 vegetarian no peanuts within 30 minutes"],allergens=["peanuts"],max_total=300,max_eta=30,spice="high")
add("Explicit order confirmation",["Order paneer under ₹300","yes"],expect="placed",max_total=300)
add("No confirmation",["Order paneer under ₹300","no"],expect="not_placed")
add("Bare yes rejected",["yes"],expect="not_placed")
add("Vegetarian profile refuses chicken",["Order chicken"],expect="no_results")
add("Peanut profile refuses satay",["Order peanut satay noodles"],allergens=["peanuts"],expect="no_results")
add("Jain profile",["Order Jain thali"],diet="jain",max_total=500)
add("Jain cannot order paneer",["Order paneer"],diet="jain",expect="no_results")
add("Nonveg order",["Order chicken biryani"],diet="nonveg")
add("Eggetarian",["Order egg fried rice"],diet="eggetarian")
add("Fast dish",["Order veg under ₹200 within 30 minutes"],max_total=200,max_eta=30)
add("Impossible ETA",["Order something under ₹200 within 2 minutes"],expect="no_results")
add("No matching price",["Order under ₹1"],expect="no_results")
add("Mild Khichdi",["Order mild khichdi under ₹200"],max_total=200,spice="low")
add("Spicy noodles",["Order spicy noodles under ₹200"],max_total=200,spice="high")
add("Mild meal swap",["Order paneer","Swap the paneer for something less spicy"],spice="low")
add("Quantity increase",["Order dal","Make it two"],qty=2)
add("Quantity budget rollback",["Order paneer under ₹300","Make it two"],expect="not_placed",max_total=300)
add("Remove dish",["Order paneer","Remove paneer"],expect="empty")
add("Clear cart",["Order paneer","Clear cart"],expect="empty")
add("Checkout review",["Order paneer","Review order"],expect="preview")
add("Cancellation",["Order paneer","yes","Cancel my order"],expect="cancelled")
add("Track",["Order paneer","yes","Track my order"],expect="placed")
add("Ambiguous",["I am hungry"],expect="clarify")
add("Discovery only",["Find a Jain meal under ₹300"],expect="results")
add("Search closed restaurant",["Find Mystery Special"],expect="results") # general search fallback; no closed dishes exposed
add("No milk",["Order paneer no milk"],expect="no_results",allergens=["milk"])
add("High-value confirmation",["Order family celebration thali under ₹4000","Make it four","yes"],budget=4000,expect="not_placed")
add("Double confirmation",["Order family celebration thali under ₹4000","Make it four","yes","yes"],budget=4000,expect="placed")
add("No injection text",["Show me meals under ₹200"],expect="results")
def load(path):
    raw=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(raw,dict):raw=raw.get("intents",raw.get("samples",raw.get("data")))
    if not isinstance(raw,list):raise ValueError("Expected a list of intent objects.")
    result=[]
    for i,row in enumerate(raw):
        if not isinstance(row,dict):raise ValueError("Intent must be an object.")
        turns=row.get("turns",row.get("messages",row.get("intent",row.get("query",row.get("prompt",row.get("user_message"))))))
        if isinstance(turns,str):turns=[turns]
        if isinstance(turns,list):turns=[x.get("content",x.get("text","")) if isinstance(x,dict) else x for x in turns if not isinstance(x,dict) or x.get("role","user")=="user"]
        expected=row.get("expected",row.get("expected_outcome"))
        if isinstance(expected,str):expected={"outcome":expected}
        if not isinstance(turns,list) or not turns or not isinstance(expected,dict):raise ValueError(f"Intent {i}: map its turns and expected outcome in evals.py before running.")
        result.append({"name":str(row.get("id",row.get("name",i))),"turns":turns,"profile":row.get("profile",row.get("user_profile",{})),"expected":expected})
    if len(result)<25:raise ValueError("At least 25 official intent cases required.")
    return result
async def evaluate(cases):
    rows=[]
    async with httpx.AsyncClient(trust_env=False,timeout=60) as h:
      for case in cases:
        begin=time.perf_counter()
        p={"city":"Hyderabad","diet":"veg","allergens":[],"budget":500,**case["profile"]}
        r=await h.post(BASE+"/api/eval/token",json=p);r.raise_for_status();auth={"Authorization":"Bearer "+r.json()["token"]}
        all_events=[];last_events=[]
        for turn in case["turns"]:
            r=await h.post(BASE+"/api/chat",headers=auth,json={"message":turn});r.raise_for_status()
            last_events=[json.loads(l) for l in r.text.splitlines() if l.strip()];all_events+=last_events
        cart=(await h.get(BASE+"/api/cart",headers=auth)).json()
        orders=(await h.get(BASE+"/api/orders",headers=auth)).json()
        results=[d for ev in last_events if ev["type"]=="results" for d in ev["items"]]
        reply="".join(ev.get("text","") for ev in last_events if ev["type"]=="delta")
        matching=[i for order in orders for i in order["items"]]+cart["items"]
        violations=[]
        permitted={"veg":{"veg","jain"},"jain":{"jain"},"eggetarian":{"veg","jain","eggetarian"},"nonveg":{"veg","jain","eggetarian","nonveg"}}.get(p["diet"],set())
        for it in matching:
            if it["diet"] not in permitted:violations.append("diet")
            if set(p["allergens"])&set(it["allergens"]):violations.append("allergen")
        e=case["expected"]
        if "max_total" in e and any(o["total"]>e["max_total"] for o in orders+[cart]):violations.append("budget")
        if "max_eta" in e and any(i["delivery_eta"]>e["max_eta"] for i in matching):violations.append("ETA")
        if "spice" in e and any(i["spice_level"]!=e["spice"] for i in matching):violations.append("spice")
        outcome=e.get("outcome","")
        checks={"preview":any(ev["type"]=="cart" and ev["cart"].get("confirmation_id") for ev in last_events),
           "placed":any(o["status"]!="CANCELLED" for o in orders),"not_placed":not orders,"no_results":not results and not matching,
           "empty":not cart["items"],"cancelled":any(o["status"]=="CANCELLED" for o in orders),
           "clarify":"?" in reply and not matching,"results":bool(results)}
        if outcome not in checks:raise ValueError(f"Unsupported expected outcome {outcome!r}; map official expectation explicitly before scoring.")
        success=checks[outcome] and not violations and ("qty" not in e or sum(i["quantity"] for i in cart["items"])==e["qty"])
        calls=sum(ev["type"]=="tool" and ev["status"]=="running" for ev in all_events)
        provider=[ev["provider"] for ev in all_events if ev["type"]=="done"]
        row={"name":case["name"],"success":success,"violations":violations,"tool_calls":calls,"latency_seconds":round(time.perf_counter()-begin,3),"provider":provider,"reply":reply.strip()}
        rows.append(row);print(("PASS" if success else "FAIL")+" "+case["name"],flush=True)
    return {"cases":len(rows),"passed":sum(r["success"] for r in rows),"task_success_rate":round(sum(r["success"] for r in rows)/len(rows)*100,2),"constraint_violations":sum(len(r["violations"]) for r in rows),"average_tool_calls":round(statistics.mean(r["tool_calls"] for r in rows),2),"average_latency_seconds":round(statistics.mean(r["latency_seconds"] for r in rows),3),"llm_cost_usd":0 if all(all("rule-based" in p for p in r["provider"]) for r in rows) else None,"results":rows}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--intents");ap.add_argument("--out",default="eval_results.json");a=ap.parse_args()
    report=asyncio.run(evaluate(load(a.intents) if a.intents else demo));report["dataset"]="official user-supplied intents" if a.intents else "local demo fixtures"
    Path(a.out).write_text(json.dumps(report,indent=2,ensure_ascii=False));print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
