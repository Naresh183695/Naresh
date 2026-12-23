import os
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import JSONResponse,StreamingResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
import commerce as c
from catalog import SOURCE,RESTAURANTS,DISHES
from mcp_tools import mcp

mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    c.initialize()
    async with mcp.session_manager.run():
        yield
app=FastAPI(title="Twiggy Commerce & Genie",version="0.1.0",lifespan=lifespan)
@app.exception_handler(c.CommerceError)
async def handle_error(req,e):
    return JSONResponse({"detail":str(e)},status_code=400)
@app.middleware("http")
async def enforce_mcp_auth(request,call_next):
    if request.url.path.rstrip("/") == "/mcp":
        origin=request.headers.get("origin")
        if origin:
            from urllib.parse import urlparse
            allowed_hosts={request.headers.get("host",""),"127.0.0.1:8000","localhost:8000",*os.getenv("MCP_ALLOWED_ORIGIN_HOSTS","").split(",")}
            if urlparse(origin).netloc not in allowed_hosts:
                return JSONResponse({"detail":"Untrusted origin."},status_code=403)
        try:c.auth(request.headers.get("authorization"))
        except c.CommerceError as e:return JSONResponse({"detail":str(e)},status_code=401,headers={"WWW-Authenticate":"Bearer"})
    return await call_next(request)
def uid(req):
    try:return c.auth(req.headers.get("authorization"))
    except c.CommerceError as e:raise HTTPException(401,str(e))
class Profile(BaseModel):
    name:str="Guest";address:str="";city:str="Hyderabad";diet:Literal["veg","jain","eggetarian","nonveg"]="nonveg"
    allergens:list[str]=Field(default_factory=list);budget:float=500;lat:float|None=None;lng:float|None=None
class Signup(BaseModel):
    email:str;password:str;profile:Profile
class Login(BaseModel):
    email:str;password:str
class Search(BaseModel):
    query:str="";cuisine:str|None=None;city:str|None=None;diet_filter:str|None=None;veg:bool|None=None;max_price:float|None=None
    min_rating:float|None=None;max_eta_minutes:int|None=None;avoid_allergens:list[str]|None=None;spice_level:str|None=None;limit:int=20
class CartChange(BaseModel):
    dish_id:str="";quantity:int=1;action:Literal["add","set","remove","replace","clear"]="add"
    replace_dish_id:str|None=None;max_total:float|None=None;avoid_allergens:list[str]|None=None
    required_diet:str|None=None;max_eta_minutes:int|None=None
class Confirmation(BaseModel):
    confirmation_id:str;confirm_high_value:bool=False
class ChatRequest(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
@app.get("/api/health")
def health():
    return {"status":"ok","catalog_source":SOURCE,"restaurants":len(RESTAURANTS),"dishes":len(DISHES),"llm_configured":bool(os.getenv("LLM_API_KEY"))}
@app.post("/api/eval/token")
def eval_token(p:Profile):
    # Required competition endpoint always creates a fresh, isolated account.
    return c.new_user(p.model_dump())
@app.post("/api/auth/signup")
def signup(p:Signup):return c.signup(p.email,p.password,p.profile.model_dump())
@app.post("/api/auth/login")
def login(p:Login):return c.login(p.email,p.password)
@app.get("/api/profile")
def get_profile(req:Request):return c.profile(uid(req))
@app.patch("/api/profile")
def patch_profile(req:Request,p:Profile):return c.update_profile(uid(req),p.model_dump())
@app.post("/api/restaurants/search")
def search(req:Request,p:Search):return c.search(uid(req),**p.model_dump())
@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(req:Request,restaurant_id:str):return c.get_menu(uid(req),restaurant_id)
@app.get("/api/cart")
def cart(req:Request):return c.view_cart(uid(req))
@app.post("/api/cart")
def change_cart(req:Request,p:CartChange):return c.add_to_cart(uid(req),**p.model_dump())
@app.post("/api/orders/preview")
def preview(req:Request):return c.preview_order(uid(req))
@app.post("/api/orders")
def place(req:Request,p:Confirmation):return c.place_order(uid(req),**p.model_dump())
@app.get("/api/orders")
def orders(req:Request):return c.order_history(uid(req))
@app.get("/api/orders/{order_id}")
def track(req:Request,order_id:str):return c.track_order(uid(req),order_id)
@app.post("/api/orders/{order_id}/cancel")
def cancel(req:Request,order_id:str):return c.cancel_order(uid(req),order_id)
@app.post("/api/chat")
async def chat(req:Request,p:ChatRequest):
    user=uid(req)
    from agent import chat_stream
    # Internal traffic to the same server uses the real remote MCP protocol.
    url=os.getenv("MCP_INTERNAL_URL",f"http://127.0.0.1:{os.getenv('PORT','8000')}/mcp")
    return StreamingResponse(chat_stream(user,req.headers["authorization"][7:].strip(),p.message,url),
                             media_type="application/x-ndjson",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
BASE=Path(__file__).resolve().parent
@app.get("/",include_in_schema=False)
def home():return FileResponse(BASE/"static"/"index.html")
app.mount("/static",StaticFiles(directory=BASE/"static"),name="static")
app.mount("/",mcp_app)
