"""Live MCP protocol and commerce invariant checks."""
import asyncio,os,time,httpx,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from catalog import DISHES, RESTAURANTS, allowed
from commerce import profile_defaults
from mcp.client.streamable_http import streamable_http_client
from mcp import ClientSession
BASE=os.getenv("TEST_BASE_URL","http://127.0.0.1:8000")
p=profile_defaults({"city":"Hyderabad","diet":"veg","allergens":["peanut"],"budget":500})
pool=[d for d in DISHES.values() if RESTAURANTS[d["restaurant_id"]]["city"]=="Hyderabad"]
safe=next(d for d in pool if RESTAURANTS[d["restaurant_id"]]["is_open"] and allowed(d,p))
peanut=next(d for d in pool if RESTAURANTS[d["restaurant_id"]]["is_open"] and d["diet"] in ("veg","jain") and "peanut" in d["allergens"])
meat=next(d for d in pool if RESTAURANTS[d["restaurant_id"]]["is_open"] and d["diet"]=="nonveg")
closed=next(d for d in pool if not RESTAURANTS[d["restaurant_id"]]["is_open"] and allowed(d,p))
high=max((d for d in pool if RESTAURANTS[d["restaurant_id"]]["is_open"] and allowed(d,p)),key=lambda d:d["price"])
async def main():
    async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
        async def token(diet="veg",budget=500):
            r=await h.post(BASE+"/api/eval/token",json={"diet":diet,"city":"Hyderabad","allergens":["peanuts"],"budget":budget});r.raise_for_status();return r.json()["token"]
        a,b=await token(),await token()
        assert (await h.post(BASE+"/mcp",json={})).status_code==401
    async with httpx.AsyncClient(trust_env=False,headers={"Authorization":"Bearer "+a}) as ha, httpx.AsyncClient(trust_env=False,headers={"Authorization":"Bearer "+b}) as hb:
      async with streamable_http_client(BASE+"/mcp",http_client=ha) as (ra,wa,_),streamable_http_client(BASE+"/mcp",http_client=hb) as (rb,wb,_):
        async with ClientSession(ra,wa) as sa,ClientSession(rb,wb) as sb:
          await sa.initialize();await sb.initialize()
          tools=(await sa.list_tools()).tools
          assert len(tools)==8 and all(t.inputSchema and t.outputSchema for t in tools)
          async def call(s,n,args={},ok=True):
            r=await s.call_tool(n,args)
            assert r.isError!=ok,(n,r)
            return r.structuredContent
          q=await call(sa,"search_restaurants",{"max_price":500,"max_eta_minutes":120,"spice_level":"high"})
          assert q["dishes"] and all("peanut" not in d["allergens"] and d["diet"] in ("veg","jain") and d["price"]<=500 and d["delivery_eta"]<=120 for d in q["dishes"])
          await call(sa,"add_to_cart",{"dish_id":peanut["id"]},False) # peanut
          await call(sa,"add_to_cart",{"dish_id":meat["id"]},False) # chicken
          await call(sa,"add_to_cart",{"dish_id":closed["id"]},False) # closed
          await call(sa,"place_order",{"confirmation_id":"made-up"},False)
          await call(sa,"add_to_cart",{"dish_id":safe["id"]})
          assert not (await call(sb,"view_cart"))["items"]
          p=await call(sa,"preview_order")
          await call(sb,"place_order",{"confirmation_id":p["confirmation_id"]},False)
          await call(sa,"add_to_cart",{"dish_id":safe["id"],"quantity":2,"action":"set"})
          await call(sa,"place_order",{"confirmation_id":p["confirmation_id"]},False)
          p=await call(sa,"preview_order");o=await call(sa,"place_order",{"confirmation_id":p["confirmation_id"]})
          await call(sa,"place_order",{"confirmation_id":p["confirmation_id"]},False)
          await call(sb,"track_order",{"order_id":o["order_id"]},False)
          await call(sb,"cancel_order",{"order_id":o["order_id"]},False)
          assert (await call(sa,"track_order",{"order_id":o["order_id"]}))["status"]=="PLACED"
          assert (await call(sa,"cancel_order",{"order_id":o["order_id"]}))["status"]=="CANCELLED"
          await call(sa,"add_to_cart",{"dish_id":high["id"],"quantity":int(2000/high["price"])+1})
          p=await call(sa,"preview_order");assert p["requires_extra_confirmation"]
          await call(sa,"place_order",{"confirmation_id":p["confirmation_id"]},False)
          await call(sa,"place_order",{"confirmation_id":p["confirmation_id"],"confirm_high_value":True})
    print("PASS: 8 typed tools; authentication, isolation, diet, allergy, closed restaurant, forged/replayed/stale/cross-user confirmation, tracking, cancellation, high-value confirmation.")
asyncio.run(main())
