'use strict';
const $=s=>document.querySelector(s), el=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=txt;return e}, rupee=v=>'₹'+Number(v||0).toLocaleString('en-IN',{maximumFractionDigits:2});
let token=localStorage.getItem('twiggy-token')||'',profile=null,cart={items:[],total:0},busy=false,authMode='guest',health={};
async function api(path,{method='GET',body,auth=true}={}){
 const r=await fetch(path,{method,headers:{'Content-Type':'application/json',...(auth&&token?{Authorization:'Bearer '+token}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
 const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail||data));return data;
}
function toast(msg){const t=$('#toast');t.textContent=msg;t.hidden=false;clearTimeout(t._timer);t._timer=setTimeout(()=>t.hidden=true,4000)}
function setToken(v){token=v;localStorage.setItem('twiggy-token',v)}
function applyProfile(p){profile=p;$('#location').textContent=p.city;for(const k of ['name','address','city','budget','diet'])$('#'+k).value=p[k]||'';$('#allergens').value=p.allergens.join(', ');const prefs=$('#prefs');prefs.replaceChildren();for(const label of [p.diet==='nonveg'?'All diets':p.diet==='veg'?'Vegetarian':p.diet==='jain'?'Jain':'Eggetarian',rupee(p.budget)+' budget',...(p.allergens.length?['No '+p.allergens.join(', ')]:[])])prefs.append(el('span','pref-pill',label));}
function guestProfile(){return {name:'Guest',address:'',city:'Hyderabad',diet:'nonveg',allergens:[],budget:500}}
async function init(){
 try {health=await api('/api/health',{auth:false});$('#mode').textContent=health.llm_configured?'AI configured':'Demo assistant';if(token){try{applyProfile(await api('/api/profile'))}catch{setToken('')}}if(!token){const r=await api('/api/eval/token',{method:'POST',body:guestProfile(),auth:false});setToken(r.token);applyProfile(r.profile)}renderCart(await api('/api/cart'))}catch(e){toast('Unable to connect: '+e.message)}
}
function foodIcon(d){const n=d.name.toLowerCase();if(n.includes('biryani')||n.includes('rice'))return '🍛';if(n.includes('noodle')||n.includes('pasta'))return '🍜';if(n.includes('pizza'))return '🍕';if(n.includes('burger'))return '🍔';if(n.includes('salad'))return '🥗';if(n.includes('dosa'))return '🫓';return '🍲'}
function renderCart(c){cart=c;const items=$('#cartItems');items.replaceChildren();const count=c.items.reduce((a,b)=>a+b.quantity,0);$('#count').textContent=count;$('#mobileCount').textContent=count;$('#subtotal').textContent=rupee(c.subtotal??c.total);$('#total').textContent=rupee(c.total);$('#previewBtn').disabled=!count||busy||!!c.issues?.length;if(!count){const e=el('div','empty');e.append(el('span','','🛍️'),el('h3','','Your cart is empty'),el('p','','Ask Genie to find something delicious or add a dish to get started.'));items.append(e);return}
 if(c.issues?.length)items.append(el('div','issues',c.issues.join(' ')));
 c.items.forEach(i=>{const row=el('div','cart-item'),name=el('h3','',i.name), restaurant=el('small','',i.restaurant_name),line=el('div','item-row'),qty=el('div','quantity'),minus=el('button','','−'),plus=el('button','','+');minus.disabled=plus.disabled=busy;minus.onclick=()=>changeQty(i,i.quantity-1);plus.onclick=()=>changeQty(i,i.quantity+1);qty.append(minus,el('strong','',i.quantity),plus);line.append(qty,el('strong','',rupee(i.line_total)));row.append(name,restaurant,line);items.append(row)})}
async function changeQty(i,q){if(busy)return;busy=true;renderCart(cart);try{const c=await api('/api/cart',{method:'POST',body:{dish_id:i.id,action:'set',quantity:q}});renderCart(c);quickActions([]);toast('Cart updated. Review it again before ordering.')}catch(e){toast(e.message)}finally{busy=false;renderCart(cart)}}
function scroll(){const c=$('#conversation');c.scrollTop=c.scrollHeight}
function hideWelcome(){$('#welcome')?.remove()}
function userText(text){hideWelcome();const r=el('div','chat-row user');r.append(el('div','bubble',text));$('#conversation').append(r);scroll()}
function assistantRow(){const row=el('div','chat-row');row.append(el('div','avatar','✦'));const response=el('div','response'),trace=el('div','trace'),bubble=el('div','bubble','Thinking…'),extras=el('div');response.append(trace,bubble,extras);row.append(response);$('#conversation').append(row);scroll();return {trace,bubble,extras}}
function quickActions(actions){const q=$('#quickActions');q.replaceChildren();actions.forEach(([label,prompt])=>{const b=el('button','',label);b.type='button';b.onclick=()=>send(prompt);q.append(b)})}
function previewCard(c,target){
 const card=el('section','order-card');
 card.append(el('strong','','Review your order'));
 for(const item of c.items){
   const line=el('div','item-row');
   line.append(el('span','',item.quantity+' × '+item.name),el('strong','',rupee(item.line_total)));
   card.append(line,el('small','',item.restaurant_name));
 }
 const time=new Date(c.expires_at*1000).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
 card.append(el('p','','Delivery '+rupee(c.delivery_fee)+' · '+c.delivery_eta+' min · '+profile.city),
   el('strong','','Total '+rupee(c.total)),el('p','','Preview valid until '+time+' or until your cart changes.'));
 if(c.requires_extra_confirmation)card.append(el('strong','','Above ₹2,000 · Two confirmations required'));
 target.append(card);
}
function resultCards(items,container){if(!items.length)return;const g=el('div','food-grid');items.slice(0,6).forEach(d=>{const card=el('div','food-card');card.append(el('div','food-icon',foodIcon(d)),el('h3','',d.name),el('small','',d.restaurant_name),el('div','meta',(d.diet==='nonveg'?'Non-veg':d.diet==='jain'?'Jain':d.diet==='eggetarian'?'Egg':'Veg')+' · '+d.delivery_eta+' min · ★ '+d.restaurant_rating),el('strong','',rupee(d.price)));card.append(el('small','',d.spice_level+' spice · '+(d.allergens?.length?'Contains '+d.allergens.join(', '):'No allergens listed')));const b=el('button','','Add to cart');b.onclick=()=>send('add dish '+d.id,'Add '+d.name);card.append(b);g.append(card)});container.append(g)}
const ORDER_STEPS=[
 {status:'PLACED',label:'Order placed',detail:'Your order has been received.'},
 {status:'ACCEPTED',label:'Restaurant accepted',detail:'The restaurant has accepted your order.'},
 {status:'PREPARING',label:'Preparing',detail:'Your food is being prepared.'},
 {status:'OUT_FOR_DELIVERY',label:'Out for delivery',detail:'Your order is on its way.'},
 {status:'DELIVERED',label:'Delivered',detail:'Your order has been delivered.'}
];
function renderTracking(order,target){
 target.querySelector('.tracking-panel')?.remove();
 const panel=el('section','tracking-panel');
 panel.append(el('div','tracking-heading','Order progress'));
 if(order.status==='CANCELLED'){
  panel.append(el('p','tracking-cancelled','This order was cancelled.'));
 }else{
  const current=ORDER_STEPS.findIndex(step=>step.status===order.status);
  const list=el('ol','tracking-steps');
  ORDER_STEPS.forEach((step,index)=>{
   const state=index<current?'complete':index===current?'current':'';
   const item=el('li','tracking-step '+state);
   item.append(el('span','step-dot'));
   const copy=el('div','step-copy');
   copy.append(el('strong','',step.label));
   if(index===current)copy.append(el('small','',step.detail));
   item.append(copy);list.append(item);
  });
  panel.append(list);
 }
 panel.append(el('p','tracking-note','Demo only: order stages are simulated; no restaurant or courier is contacted.'));
 const refresh=el('button','track-refresh','Refresh status');
 refresh.onclick=()=>loadOrderTracking(order.order_id,target);
 panel.append(refresh);target.append(panel);
}
async function loadOrderTracking(orderId,target){
 const existing=target.querySelector('.tracking-panel');
 const loading=el('section','tracking-panel tracking-loading','Loading latest order status…');
 if(existing)existing.replaceWith(loading);else target.append(loading);
 try{
  const order=await api('/api/orders/'+encodeURIComponent(orderId));
  renderTracking(order,target);
 }catch(e){
  const panel=target.querySelector('.tracking-panel');
  if(panel){
   panel.replaceChildren(el('p','tracking-error',e.message));
   const retry=el('button','track-refresh','Try again');
   retry.onclick=()=>loadOrderTracking(orderId,target);panel.append(retry);
  }
 }
}
function orderCard(o,target){
 const card=el('div','order-card');
 const statusLabel=o.status.replaceAll('_',' ');
 card.append(el('strong','',o.order_id+' · '+statusLabel),el('p','',rupee(o.total)+' · '+o.items.reduce((a,b)=>a+b.quantity,0)+' item(s)'+(o.delivery_eta?' · est. '+o.delivery_eta+' min':'')));
 const track=el('button','','Track order');
 track.setAttribute('aria-expanded','false');
 track.onclick=()=>{
  const panel=card.querySelector('.tracking-panel');
  if(panel){panel.remove();track.textContent='Track order';track.setAttribute('aria-expanded','false');return}
  track.textContent='Hide tracking';track.setAttribute('aria-expanded','true');
  loadOrderTracking(o.order_id,card);
 };
 card.append(track);
 if(!['DELIVERED','CANCELLED','OUT_FOR_DELIVERY'].includes(o.status)){
  const cancel=el('button','','Cancel order');
  cancel.onclick=()=>{if($('#ordersDialog').open)$('#ordersDialog').close();send('Cancel order '+o.order_id)};
  card.append(cancel);
 }
 target.append(card);
}
async function send(message,display=message){
 if(busy||!message.trim()||!token)return;busy=true;$('#send').disabled=true;$('#message').value='';quickActions([]);userText(display);renderCart(cart);const a=assistantRow();let reply='',pending=false;
 try {const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({message})});if(!r.ok)throw Error('Chat request failed');const reader=r.body.getReader(),decoder=new TextDecoder();let buffer='';const tools=new Map();
 function handle(raw){if(!raw.trim())return;const ev=JSON.parse(raw);if(ev.type==='tool'){if(ev.status==='running'){const t=el('span','tool running',ev.name.replaceAll('_',' '));tools.set(ev.name,t);a.trace.append(t)}else{const t=tools.get(ev.name);if(t)t.className='tool '+ev.status}}else if(ev.type==='delta'){reply+=ev.text;a.bubble.textContent=reply}else if(ev.type==='results'){resultCards(ev.items,a.extras)}else if(ev.type==='cart'){renderCart(ev.cart);if(ev.cart.confirmation_id){pending=true;previewCard(ev.cart,a.extras)}}else if(ev.type==='confirmation_needed'){pending=true}else if(ev.type==='done'&&ev.provider?.includes('fallback')){a.trace.append(el('span','tool','Using catalog search'))}else if(ev.type==='order'){orderCard(ev.order,a.extras);pending=false}scroll()}
 while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});const lines=buffer.split('\n');buffer=lines.pop();lines.forEach(handle)}if(buffer.trim())handle(buffer);if(!reply)a.bubble.textContent='Done.';
 if(pending||reply.toLowerCase().includes('confirm a second time'))quickActions([['Yes, confirm','yes'],['No, not now','no']]);else quickActions([]);
 }catch(e){a.bubble.textContent='Something went wrong. '+e.message}finally{busy=false;$('#send').disabled=false;renderCart(cart);$('#message').focus();scroll()}
}
$('#chatForm').onsubmit=e=>{e.preventDefault();send($('#message').value)};$('#message').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send($('#message').value)}})
document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{if(b.dataset.prompt)send(b.dataset.prompt)})
$('#previewBtn').onclick=()=>{$('#cartPanel').classList.remove('open');send('Review order')};$('#mobileCart').onclick=()=>$('#cartPanel').classList.toggle('open');$('#closeCart').onclick=()=>$('#cartPanel').classList.remove('open');
async function resetChat(){if(busy||!token)return;
 busy=true;quickActions([]);renderCart(cart);
 try{
   const res=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({message:'Reset chat'})});
   if(!res.ok||!(await res.text()).includes('conversation reset'))throw Error('Could not reset chat. Please retry.');
 }catch(e){toast(e.message);return}finally{busy=false;renderCart(cart)}
 let old=$('#conversation');old.replaceChildren(el('div','chat-row'));const a=assistantRow();a.bubble.textContent='New conversation started. Your cart and profile are unchanged. What are you craving?';quickActions([])}$('#clearChat').onclick=resetChat;$('#newChat').onclick=resetChat;
function showProfile(){if(busy)return;if(profile)applyProfile(profile);$('#profileError').textContent='';$('#profileDialog').showModal()}
$('#profileBtn').onclick=showProfile;$('#editPrefs').onclick=showProfile;$('#closeProfile').onclick=()=>$('#profileDialog').close();
function authTab(mode){authMode=mode;document.querySelectorAll('[data-auth]').forEach(b=>b.classList.toggle('active',b.dataset.auth===mode));$('#credentials').hidden=mode==='guest';$('#preferences').hidden=mode==='login';$('#email').required=mode!=='guest';$('#password').required=mode!=='guest';$('#saveProfile').textContent=mode==='login'?'Log in':mode==='signup'?'Create account':'Save preferences'}
document.querySelectorAll('[data-auth]').forEach(b=>b.onclick=()=>authTab(b.dataset.auth));
$('#profileForm').onsubmit=async e=>{e.preventDefault();try{const p={name:$('#name').value||'Guest',address:$('#address').value,city:$('#city').value,budget:Number($('#budget').value),diet:$('#diet').value,allergens:$('#allergens').value.split(',').map(s=>s.trim()).filter(Boolean)};if(authMode==='guest'){applyProfile(await api('/api/profile',{method:'PATCH',body:p}))}else{const credentials={email:$('#email').value,password:$('#password').value};const r=await api('/api/auth/'+authMode,{method:'POST',body:authMode==='signup'?{...credentials,profile:p}:credentials,auth:false});setToken(r.token);applyProfile(r.profile);$('#conversation').replaceChildren();$('#password').value=''}quickActions([]);renderCart(await api('/api/cart'));$('#profileDialog').close();toast('Profile saved')}catch(err){$('#profileError').textContent=err.message}}
$('#logout').onclick=async()=>{setToken('');localStorage.removeItem('twiggy-token');$('#profileDialog').close();await init();resetChat();toast('Switched to a new guest account')};
$('#ordersBtn').onclick=async()=>{try{const orders=await api('/api/orders');const list=$('#ordersList');list.replaceChildren();if(!orders.length)list.append(el('p','','No orders yet.'));orders.forEach(o=>orderCard(o,list));$('#ordersDialog').showModal()}catch(e){toast(e.message)}};$('#closeOrders').onclick=()=>$('#ordersDialog').close();
init();
