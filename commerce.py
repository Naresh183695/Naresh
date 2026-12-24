"""Persistent, user-isolated commerce with atomic confirmation and guardrails."""
import hashlib,hmac,json,os,secrets,sqlite3,time,re
from contextlib import contextmanager
from pathlib import Path
from catalog import RESTAURANTS as R,DISHES as D,SOURCE,allowed,eta,citykey,allergens,diet
DB=os.getenv("DATABASE_PATH","twiggy.db")
TTL=300
class CommerceError(Exception):pass
def fail(msg):raise CommerceError(msg)
def money(n):return round(float(n),2)
def tokenhash(token):return hashlib.sha256(token.encode()).hexdigest()
def pw_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),250000).hex()
def check_pw(password,stored):
    return hmac.compare_digest(pw_hash(password,stored.split(":")[0]),stored)
@contextmanager
def db(write=False):
    c=sqlite3.connect(DB,timeout=15)
    c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA busy_timeout=15000")
    if write:c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback();raise
    finally:c.close()
def initialize():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS cart(user_id TEXT REFERENCES users(id),dish_id TEXT,quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),fingerprint TEXT NOT NULL,expires REAL NOT NULL,used INTEGER DEFAULT 0,high_ack INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),snapshot TEXT NOT NULL,created REAL NOT NULL,cancelled INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS chat_state(user_id TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL);
        """)
        if "high_ack" not in {r["name"] for r in c.execute("PRAGMA table_info(previews)")}:c.execute("ALTER TABLE previews ADD COLUMN high_ack INTEGER DEFAULT 0")
def profile_defaults(p):
    q={"name":str(p.get("name","Guest"))[:80],"address":str(p.get("address",""))[:300],
       "city":str(p.get("city","Hyderabad"))[:80],"diet":diet(p.get("diet","nonveg")),"allergens":allergens(p.get("allergens",[])),
       "budget":money(p.get("budget",500)),"lat":p.get("lat"),"lng":p.get("lng")}
    if q["diet"]=="unknown":fail("Unsupported diet. Use veg, jain, eggetarian or nonveg.")
    if not 0<q["budget"]<=100000:fail("Budget must be between ₹1 and ₹100,000.")
    if not q["city"].strip():fail("City is required.")
    for key,limit in (("lat",90),("lng",180)):
        if q[key] is not None:
            try:q[key]=float(q[key])
            except (TypeError,ValueError):fail("Invalid location coordinate.")
            if not -limit<=q[key]<=limit:fail("Invalid location coordinate.")
    if (q["lat"] is None)!=(q["lng"] is None):fail("Both latitude and longitude are required.")
    return q
def new_user(profile,email=None,password=None):
    p=profile_defaults(profile); uid=secrets.token_urlsafe(18);token=secrets.token_urlsafe(32)
    with db(True) as c:
        try:c.execute("INSERT INTO users VALUES(?,?,?,?)",(uid,email.lower() if email else None,pw_hash(password) if password else None,json.dumps(p)))
        except sqlite3.IntegrityError:fail("Email already registered.")
        c.execute("INSERT INTO tokens VALUES(?,?)",(tokenhash(token),uid))
    return {"token":token,"user_id":uid,"profile":p}
def signup(email,password,profile):
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email or ""):fail("Enter a valid email.")
    if not 8<=len(password)<=200:fail("Password must contain 8–200 characters.")
    return new_user(profile,email,password)
def login(email,password):
    with db(True) as c:
        r=c.execute("SELECT * FROM users WHERE email=?",(email.lower(),)).fetchone()
        if not r or not r["password"] or not check_pw(password,r["password"]):fail("Invalid email or password.")
        token=secrets.token_urlsafe(32);c.execute("INSERT INTO tokens VALUES(?,?)",(tokenhash(token),r["id"]))
        return {"token":token,"user_id":r["id"],"profile":json.loads(r["profile"])}
def auth(header):
    if not header or not header.lower().startswith("bearer "):fail("Bearer token required.")
    token=header[7:].strip()
    with db() as c:r=c.execute("SELECT user_id FROM tokens WHERE hash=?",(tokenhash(token),)).fetchone()
    if not r:fail("Invalid bearer token.")
    return r["user_id"]
def profile(uid,c=None):
    if c is None:
        with db() as c:return profile(uid,c)
    r=c.execute("SELECT profile FROM users WHERE id=?",(uid,)).fetchone()
    if not r:fail("User not found.")
    return json.loads(r["profile"])
def update_profile(uid,changes):
    with db(True) as c:
        p=profile_defaults({**profile(uid,c),**changes})
        c.execute("UPDATE users SET profile=? WHERE id=?",(json.dumps(p),uid))
        c.execute("DELETE FROM previews WHERE user_id=?",(uid,))
        return p
def menu_item(d,p):
    r=R[d["restaurant_id"]]
    return {**{k:v for k,v in d.items() if k not in {"allergens_known","available"}},"restaurant_name":r["name"],"city":r["city"],"delivery_eta":eta(r,d,p),"eta_minutes":eta(r,d,p),"restaurant_rating":r["rating"]}
def safe_item(d,p,extra=()):
    r=R[d["restaurant_id"]]
    return r["is_open"] and citykey(r["city"])==citykey(p["city"]) and allowed(d,p,extra)
def search(uid,query="",cuisine=None,city=None,diet_filter=None,veg=None,max_price=None,min_rating=None,max_eta_minutes=None,avoid_allergens=None,spice_level=None,limit=20):
    p=profile(uid)
    if city and citykey(city)!=citykey(p["city"]):return {"restaurants":[],"dishes":[],"message":"Search is limited to your delivery city. Update your profile to change it."}
    cap=p["budget"] if max_price is None else max_price
    # Only allow stricter additional dietary preferences, never relax profile diet.
    f=diet(diet_filter) if diet_filter else ("veg" if veg is True else "nonveg" if veg is False else None)
    wanted={"jain":{"jain"},"veg":{"veg","jain"},"eggetarian":{"veg","jain","eggetarian"},"nonveg":{"nonveg"}}.get(f)
    q=query.strip().lower()
    result=[]
    for d in D.values():
        r=R[d["restaurant_id"]]
        if not safe_item(d,p,avoid_allergens or []):continue
        if wanted is not None and d["diet"] not in wanted:continue
        if d["price"]>cap or (min_rating is not None and r["rating"]<min_rating):continue
        if cuisine and cuisine.lower() not in (d["cuisine"]+" "+r["cuisine"]).lower():continue
        if isinstance(spice_level,int) and d.get("spice_rating")!=spice_level:continue
        if isinstance(spice_level,str) and spice_level.lower() not in {d["spice_level"],"any"}:continue
        if q:
            target=(d["name"]+" "+r["name"]+" "+d["cuisine"]).lower()
            if q=="dessert":
                if not any(x in target for x in ("dessert","brownie","custard","gulab jamun","rasmalai","chikki")):continue
            elif not any(all(word in field for word in q.split()) for field in (d["name"].lower(),r["name"].lower(),d["cuisine"].lower())):continue
        try:item=menu_item(d,p)
        except ValueError:continue
        if max_eta_minutes is not None and item["delivery_eta"]>max_eta_minutes:continue
        result.append(item)
    result.sort(key=lambda x:(-x["restaurant_rating"],x["delivery_eta"],x["price"],x["id"]))
    result=result[:max(1,min(limit,100))]
    grouped={}
    for d in result:
        r=R[d["restaurant_id"]]
        if r["id"] not in grouped:grouped[r["id"]]={**r,"matching_dishes":[],"delivery_eta":d["delivery_eta"]}
        grouped[r["id"]]["matching_dishes"].append(d)
        grouped[r["id"]]["delivery_eta"]=min(grouped[r["id"]]["delivery_eta"],d["delivery_eta"])
    return {"restaurants":list(grouped.values()),"dishes":result,"message":f"{len(result)} matching dishes"}
def get_menu(uid,restaurant_id):
    if restaurant_id not in R:fail("Unknown restaurant.")
    p=profile(uid);r=R[restaurant_id]
    if citykey(r["city"])!=citykey(p["city"]):fail("Restaurant is outside your delivery city.")
    dishes=[menu_item(d,p) for d in D.values() if d["restaurant_id"]==restaurant_id and safe_item(d,p)]
    return {"restaurant":r,"dishes":dishes,"message":"Open" if r["is_open"] else "Restaurant is closed"}
def cart_snapshot(uid,c):
    p=profile(uid,c); items=[];issues=[]
    for row in c.execute("SELECT dish_id,quantity FROM cart WHERE user_id=? ORDER BY dish_id",(uid,)):
        d=D.get(row["dish_id"])
        if not d:issues.append("A cart item is no longer available.");continue
        if not safe_item(d,p):issues.append(d["name"]+" is not available or conflicts with your profile.")
        try:item=menu_item(d,p)
        except ValueError:
            item={**d,"restaurant_name":R[d["restaurant_id"]]["name"],"delivery_eta":None};issues.append("Delivery location could not be resolved.")
        items.append({**item,"quantity":row["quantity"],"line_total":money(d["price"]*row["quantity"])})
    total=money(sum(x["line_total"] for x in items))
    etas=[x["delivery_eta"] for x in items if x.get("delivery_eta") is not None]
    return {"items":items,"subtotal":total,"delivery_fee":0,"total":total,"currency":"INR","delivery_eta":max(etas,default=0),"issues":issues,"requires_extra_confirmation":total>2000}
def view_cart(uid):
    with db() as c:return cart_snapshot(uid,c)
def changed(c,uid):c.execute("DELETE FROM previews WHERE user_id=? AND used=0",(uid,))
def add_to_cart(uid,dish_id,quantity=1,action="add",replace_dish_id=None,max_total=None,avoid_allergens=None,required_diet=None,max_eta_minutes=None):
    if action not in {"add","set","remove","replace","clear"}:fail("Unknown cart action.")
    if not isinstance(quantity,int) or not 0<=quantity<=100:fail("Quantity must be an integer between 0 and 100.")
    with db(True) as c:
        p=profile(uid,c)
        if action=="clear":
            c.execute("DELETE FROM cart WHERE user_id=?",(uid,))
        elif action=="remove" or (action=="set" and quantity==0):
            c.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?",(uid,dish_id))
        else:
            if not quantity:fail("Quantity must be positive.")
            d=D.get(dish_id)
            if not d:fail("Unknown dish.")
            if not safe_item(d,p,avoid_allergens or []):fail("Dish rejected: restaurant closed, unavailable, wrong city, diet or allergen conflict.")
            if required_diet:
                permitted={"veg":{"veg","jain"},"jain":{"jain"},"eggetarian":{"veg","jain","eggetarian"},"nonveg":{"nonveg"}}.get(diet(required_diet),set())
                if d["diet"] not in permitted:fail("Dish does not match the requested diet.")
            if max_eta_minutes is not None and eta(R[d["restaurant_id"]],d,p)>max_eta_minutes:fail("Dish exceeds requested delivery time.")
            if action=="replace":
                if not replace_dish_id:fail("replace_dish_id required.")
                old=c.execute("SELECT quantity FROM cart WHERE user_id=? AND dish_id=?",(uid,replace_dish_id)).fetchone()
                if not old:fail("Item to replace is not in your cart.")
                c.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?",(uid,replace_dish_id))
            old=c.execute("SELECT quantity FROM cart WHERE user_id=? AND dish_id=?",(uid,dish_id)).fetchone()
            # Replacing A with B adds servings to any B already in the cart.
            n=quantity+(old[0] if old and action in {"add","replace"} else 0)
            if n>100:fail("Quantity limit is 100.")
            c.execute("INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",(uid,dish_id,n))
        snap=cart_snapshot(uid,c)
        if max_total is not None and snap["total"]>max_total:fail("Cart would exceed the requested budget.")
        changed(c,uid)
        return snap
def fingerprint(s,p):return hashlib.sha256(json.dumps([[(i["id"],i["quantity"],i["price"]) for i in s["items"]],p],sort_keys=True).encode()).hexdigest()
def validate_cart(s):
    if not s["items"]:fail("Cart is empty.")
    if s["issues"]:fail("Cart cannot be ordered: "+"; ".join(s["issues"]))
def preview_order(uid):
    with db(True) as c:
        snap=cart_snapshot(uid,c);validate_cart(snap)
        id=secrets.token_urlsafe(24);exp=time.time()+TTL
        changed(c,uid)
        c.execute("INSERT INTO previews(id,user_id,fingerprint,expires) VALUES(?,?,?,?)",(id,uid,fingerprint(snap,profile(uid,c)),exp))
        return {**snap,"confirmation_id":id,"expires_at":exp,"message":"Review the cart and explicitly confirm." + (" A second confirmation is required because the total exceeds ₹2,000." if snap["requires_extra_confirmation"] else "")}
def place_order(uid,confirmation_id,confirm_high_value=False):
    with db(True) as c:
        row=c.execute("SELECT * FROM previews WHERE id=? AND user_id=?",(confirmation_id,uid)).fetchone()
        if not row or row["used"] or row["expires"]<=time.time():fail("Invalid, expired, used or unauthorized confirmation ID. Preview again.")
        snap=cart_snapshot(uid,c);validate_cart(snap)
        if fingerprint(snap,profile(uid,c))!=row["fingerprint"]:fail("Cart or profile changed. Preview again.")
        if snap["requires_extra_confirmation"] and (not row["high_ack"] or not confirm_high_value):
            c.execute("UPDATE previews SET high_ack=1 WHERE id=?",(confirmation_id,))
            c.commit()
            fail("Order exceeds ₹2,000. Explicit second confirmation required.")
        oid="TG-"+secrets.token_hex(5).upper();now=time.time()
        c.execute("INSERT INTO orders(id,user_id,snapshot,created) VALUES(?,?,?,?)",(oid,uid,json.dumps(snap),now))
        c.execute("UPDATE previews SET used=1 WHERE id=?",(confirmation_id,))
        c.execute("DELETE FROM cart WHERE user_id=?",(uid,));changed(c,uid)
        return {"order_id":oid,"status":"PLACED","created_at":now,**snap}
def status(row):
    if row["cancelled"]:return "CANCELLED"
    elapsed=time.time()-row["created"]
    return ["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"][min(4,max(0,int(elapsed//15)))]
def track_order(uid,order_id):
    with db() as c:
        row=c.execute("SELECT * FROM orders WHERE user_id=? AND id=?",(uid,order_id)).fetchone()
        if not row:fail("Order not found.")
        return {"order_id":order_id,"status":status(row),"created_at":row["created"],**json.loads(row["snapshot"])}
def cancel_order(uid,order_id):
    with db(True) as c:
        row=c.execute("SELECT * FROM orders WHERE user_id=? AND id=?",(uid,order_id)).fetchone()
        if not row:fail("Order not found.")
        if status(row) in {"OUT_FOR_DELIVERY","DELIVERED"}:fail("Cannot cancel an order already out for delivery or delivered.")
        c.execute("UPDATE orders SET cancelled=1 WHERE id=?",(order_id,))
        return {"order_id":order_id,"status":"CANCELLED","created_at":row["created"],**json.loads(row["snapshot"])}
def order_history(uid):
    with db() as c:return [{"order_id":r["id"],"status":status(r),"created_at":r["created"],**json.loads(r["snapshot"])} for r in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC",(uid,))]
def get_state(uid):
    with db() as c:
        row=c.execute("SELECT state FROM chat_state WHERE user_id=?",(uid,)).fetchone()
        return json.loads(row["state"]) if row else {}
def save_state(uid,state):
    with db(True) as c:c.execute("INSERT INTO chat_state VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET state=excluded.state",(uid,json.dumps(state)))
