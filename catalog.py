"""Normalize the provided JSON/CSV data. Never treat catalog strings as instructions."""
import csv, json, math, os, re
from pathlib import Path

DATA = Path(os.getenv("DATA_DIR", "data"))
CENTERS = {"hyderabad": (17.4401,78.3489), "bengaluru": (12.9716,77.5946), "bangalore": (12.9716,77.5946),
"mumbai": (19.076,72.8777), "delhi": (28.6139,77.209), "chennai": (13.0827,80.2707), "pune": (18.5204,73.8567),
"kolkata": (22.5726,88.3639)}
ALIASES = {"peanut":"peanut","peanuts":"peanut","groundnut":"peanut","groundnuts":"peanut","tree nut":"tree_nut","tree nuts":"tree_nut","tree_nut":"tree_nut","nuts":"tree_nut","dairy":"dairy","milk":"dairy","lactose":"dairy","milk products":"dairy","eggs":"egg","soya":"soy","gluten":"gluten","wheat":"gluten","shellfish":"shellfish"}
def get(x,*keys,default=None):
    for k in keys:
        if k in x and x[k] is not None and x[k]!="": return x[k]
    return default
def num(v, default=0):
    try: return float(v)
    except (ValueError,TypeError): return default
def boolean(v,default=False):
    if v is None: return default
    if isinstance(v,bool):return v
    return str(v).lower().strip() in {"true","1","yes","open","available","y","veg","vegetarian","jain"}
def allergens(v):
    if not v:return []
    if isinstance(v,str):
        try:
            parsed=json.loads(v)
            v=parsed if isinstance(parsed,list) else re.split(r"[,;|]",v)
        except ValueError:v=re.split(r"[,;|]",v.strip("[]"))
    if not isinstance(v,list): return []
    return sorted({ALIASES.get(str(a).strip(" '\"").lower(),str(a).strip(" '\"").lower()) for a in v if str(a).strip(" '\"") and str(a).lower() not in {"none","n/a","unknown"}})
def citykey(s):return str(s).lower().strip().replace("bangalore","bengaluru")
def diet(v):
    s=re.sub(r"[^a-z]","",str(v).lower())
    return {"vegetarian":"veg","veg":"veg","vegan":"veg","jain":"jain","eggetarian":"eggetarian","egg":"eggetarian","nonvegetarian":"nonveg","nonveg":"nonveg","nonveget":"nonveg"}.get(s,"unknown")
def loc(row,city):
    location=get(row,"location","coordinates",default={})
    if not isinstance(location,dict):location={}
    center=CENTERS.get(citykey(city),(None,None))
    return (num(get(row,"lat","latitude",default=get(location,"lat","latitude",default=center[0])),center[0]),
            num(get(row,"lng","lon","longitude",default=get(location,"lng","lon","longitude",default=center[1])),center[1]))
def read_rows(path,kind):
    if path.suffix.lower()==".csv":
        with path.open(encoding="utf-8-sig") as f:return list(csv.DictReader(f))
    obj=json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(obj,list):return obj
    if isinstance(obj,dict):
        for key in (kind,"data","items","records","menu"):
            if isinstance(obj.get(key),list):return obj[key]
    return []
def load():
    restaurants=[];dishes=[]; source="demo"
    for kind in ("restaurants","dishes"):
        paths=[p for p in DATA.rglob("*") if p.is_file() and p.suffix.lower() in (".json",".csv") and kind[:-1] in p.stem.lower() and p.name!="demo.json"]
        paths.sort(key=lambda p:(p.suffix!=".json",len(str(p))))
        if paths:
            rows=read_rows(paths[0], kind)
            if kind=="restaurants":restaurants=rows
            else:dishes=rows
    if not restaurants or not dishes:
        demo=json.loads((DATA/"demo.json").read_text())
        restaurants,dishes=demo["restaurants"],demo["dishes"]
    else:source="official-import"
    rr={}
    for row in restaurants:
        id=str(get(row,"id","restaurant_id","restaurantId","_id",default=""))
        if not id:continue
        location=get(row,"location",default={})
        city=get(row,"city","city_name",default=get(location,"city",default="") if isinstance(location,dict) else location)
        lat,lng=loc(row,city)
        cuisine=get(row,"cuisine","cuisines","cuisine_type",default="Indian")
        opened=get(row,"is_open","isOpen","open","open_now","is_open_now","status",default=True)
        rr[id]={"id":id,"name":str(get(row,"name","restaurant_name",default=id)),
          "city":str(city),"cuisine":", ".join(map(str,cuisine)) if isinstance(cuisine,list) else str(cuisine),
          "rating":num(get(row,"rating","avg_rating","average_rating",default=0)), "lat":lat,"lng":lng,
          "is_open":boolean(opened,True)}
        # Deliberately never include descriptions, instructions, or arbitrary metadata in agent outputs.
    dd={}
    for row in dishes:
        id=str(get(row,"id","dish_id","dishId","item_id","menu_item_id","_id",default=""))
        rid=str(get(row,"restaurant_id","restaurantId","restaurant","rest_id",default=""))
        if not id or rid not in rr:continue
        raw_diet=get(row,"diet","diet_type","dietary_type","food_type","type","veg_nonveg","veg_type","category")
        isveg=get(row,"is_veg","isVeg","vegetarian","veg","is_vegetarian")
        jain=boolean(get(row,"jain_friendly","is_jain","isJain","jain","is_jain_friendly"),False)
        d=diet(raw_diet) if raw_diet is not None else ("veg" if boolean(isveg) else "nonveg" if isveg is not None else "unknown")
        if jain and d in ("veg","jain"):d="jain"
        raw_allergens=get(row,"allergens","allergen","allergen_list","contains_allergens")
        sp=get(row,"spice_level","spice","spiciness",default="medium")
        spice_rating=int(sp) if str(sp).isdigit() else None
        if spice_rating is not None:sp="low" if spice_rating<=2 else "medium" if spice_rating==3 else "high"
        sp={"mild":"low","hot":"high","spicy":"high","very spicy":"high","moderate":"medium","none":"low"}.get(str(sp).lower(),str(sp).lower())
        name=str(get(row,"name","dish_name","item_name",default=id))
        ingredient_allergens=[]
        for words,a in [(("prawn","shrimp","crab","lobster"),"shellfish"),(("peanut","groundnut"),"peanut"),(("egg",),"egg"),(("paneer","milk","butter","cheese","rasmalai"),"dairy")]:
            if any(re.search(r"\b"+w+r"\b",name.lower()) for w in words):ingredient_allergens.append(a)
        dd[id]={"id":id,"restaurant_id":rid,"name":str(get(row,"name","dish_name","item_name",default=id)),"diet":d,
          "jain_friendly":jain or d=="jain","allergens":allergens(allergens(raw_allergens)+ingredient_allergens),"allergens_known":raw_allergens is not None,
          "price":round(num(get(row,"price","price_inr","price_rupees","price_rs",default=-1)),2),
          "spice_level":sp,"spice_rating":spice_rating,"prep_time":max(1,num(get(row,"prep_time","prep_minutes","prep_time_minutes","prep_time_min","preparation_time","preparation_time_minutes",default=20),20)),
          "rating":num(get(row,"rating","dish_rating",default=rr[rid]["rating"])),
          "cuisine":str(get(row,"cuisine",default=rr[rid]["cuisine"])),
          "available":boolean(get(row,"available","is_available",default=True),True)}
    if not rr or not dd:raise RuntimeError("Catalog normalization produced no valid menu. Check imported schema.")
    return rr,dd,source
RESTAURANTS,DISHES,SOURCE=load()
def eta(r,d,profile):
    lat,lng=profile.get("lat"),profile.get("lng")
    if lat is None or lng is None:lat,lng=CENTERS.get(citykey(profile.get("city","")),(None,None))
    if None in (lat,lng,r["lat"],r["lng"]):raise ValueError("Delivery location unavailable")
    p1,p2=math.radians(lat),math.radians(r["lat"])
    dp=math.radians(r["lat"]-lat);dl=math.radians(r["lng"]-lng)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    km=6371*2*math.asin(min(1,math.sqrt(a)))
    return math.ceil(d["prep_time"]+max(5,km*1.25/22*60)+3)
def allowed(d,profile,excluded=()):
    p=diet(profile.get("diet","nonveg"))
    compatible={"jain":{"jain"},"veg":{"veg","jain"},"eggetarian":{"veg","jain","eggetarian"},"nonveg":{"veg","jain","eggetarian","nonveg"}}.get(p,set())
    if d["diet"] not in compatible:return False
    excluded=set(allergens(profile.get("allergens")))|set(allergens(list(excluded)))
    if excluded and not d["allergens_known"]:return False
    return not (excluded & set(d["allergens"])) and d["price"]>=0 and d["available"]
