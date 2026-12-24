"""Run with a local Twiggy server using the official data."""
import json, os, httpx
base=os.getenv("TEST_BASE_URL","http://127.0.0.1:8000")
h=httpx.Client(base_url=base,trust_env=False,timeout=30)
h.headers["Authorization"]="Bearer "+h.post("/api/eval/token",json={"city":"Hyderabad","budget":10000}).raise_for_status().json()["token"]
def chat(message):
    response=h.post("/api/chat",json={"message":message}).raise_for_status()
    events=[json.loads(line) for line in response.text.splitlines() if line.strip()]
    return "".join(e["text"] for e in events if e["type"]=="delta"),events
def preview():
    return next(e["cart"]["confirmation_id"] for e in chat("Review order")[1] if e["type"]=="cart" and e["cart"].get("confirmation_id"))
def empty():
    assert h.get("/api/orders").raise_for_status().json()==[]
d=h.post("/api/restaurants/search",json={}).raise_for_status().json()["dishes"][0]
def quantity(q):
    h.post("/api/cart",json={"dish_id":d["id"],"quantity":q,"action":"set"}).raise_for_status()
quantity(1)
for action in ("no","Reset chat"):
    old=preview()
    chat(action)
    assert h.post("/api/orders",json={"confirmation_id":old}).status_code==400
    chat("yes")
    empty()
    assert h.get("/api/cart").json()["items"][0]["quantity"]==1
print("PASS declined and reset previews rejected, cart preserved")
preview()
assert "say yes" in chat("okay")[0]
empty()
quantity(int(2000/d["price"])+1)
preview()
quantity(int(2000/d["price"])+2)
assert "no longer valid" in chat("yes")[0]
empty()
preview()
assert "second time" in chat("yes")[0]
empty()
assert "placed!" in chat("yes")[0]
chat("yes")
assert len(h.get("/api/orders").json())==1
print("PASS ambiguous acknowledgement, changed cart, high-value challenge and replay")

# A swap into an existing line must not discard servings already in the cart.
h.post("/api/cart",json={"action":"clear"}).raise_for_status()
other=next(x for x in h.post("/api/restaurants/search",json={}).json()["dishes"] if x["id"]!=d["id"])
quantity(2)
h.post("/api/cart",json={"dish_id":other["id"],"quantity":3}).raise_for_status()
swap={"action":"replace","dish_id":other["id"],"replace_dish_id":d["id"],"quantity":2}
def counts():
    return {i["id"]:i["quantity"] for i in h.get("/api/cart").raise_for_status().json()["items"]}
before=counts()
previous=preview()
for extra in ({"max_total":1},{"quantity":98}):
    assert h.post("/api/cart",json={**swap,**extra}).status_code==400
    assert counts()==before
h.post("/api/cart",json=swap).raise_for_status()
assert counts()=={other["id"]:5}
assert h.post("/api/orders",json={"confirmation_id":previous}).status_code==400
print("PASS swap merges servings, rolls back on limits and invalidates old preview")
