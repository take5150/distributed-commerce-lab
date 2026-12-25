{% verbatim %}
const $=s=>document.querySelector(s), app=$('#app'),yen=n=>'¥'+Number(n).toLocaleString('ja-JP')
let user=JSON.parse(localStorage.labUser||'null'),timer,toastTimer,selection={mode:'orchestration',scenario:'success'}
function esc(s){return String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")}
function note(msg){clearTimeout(toastTimer);$('#notice').textContent=msg;$('#notice').hidden=false;toastTimer=setTimeout(()=>$('#notice').hidden=true,4200)}
function reset(){user=null;delete localStorage.labUser;delete sessionStorage.orderKey}
async function api(path,method='GET',data,key){
 const headers={}
 if(user)headers.Authorization='Bearer '+user.token
 if(key)headers['Idempotency-Key']=key
 if(data)headers['Content-Type']='application/json'
 const res=await fetch('/api/'+path,{method,headers,body:data?JSON.stringify(data):undefined})
 if(res.status===401){reset();location.hash='account';throw Error('ログインしてください')}
 const body=await res.json().catch(()=>null)
 if(!res.ok) throw Error(body?.detail||body?.[0]||JSON.stringify(body)||'通信エラー')
 return body
}
function art(p){
 if(p.image)return `<div class="art"><img alt="商品写真" src="/api/product/images/${encodeURIComponent(p.image)}"></div>`
 const second=/Atlas|Loop|ノート$/.test(p.name)
 let shape,bg
 if(p.category==='PC'){
 bg=second?'#e6e3ef':'#e0ebf2'
 shape=`<g transform="translate(12 0)"><rect x="32" y="20" width="152" height="102" rx="7" fill="#253446"/><rect x="37" y="25" width="142" height="90" rx="3" fill="${second?'#9985ca':'#70b3ca'}"/><path d="M37 102Q82 32 118 71T179 43V115H37" fill="#fff" opacity=".34"/><path d="M37 84Q83 126 122 76T179 75V115H37" fill="#133a5b" opacity=".55"/><path d="M32 121H184L211 141H5Z" fill="#adbdc9"/><path d="M5 141H211L204 146H12Z" fill="#516477"/><path d="M49 124H167L178 133H38Z" fill="#526173"/><path d="M95 135H121L124 139H92Z" fill="#8195a7"/></g>`
 }else if(p.category==='衣服'){
 bg=second?'#f6e7da':'#e1ebe9'
 shape=`<path d="M94 17 62 28 29 66 58 86 76 68 74 148Q120 154 166 148L164 68 182 86 211 66 178 28 146 17Z" fill="${second?'#d9734d':'#397a96'}"/><path d="M94 17Q120 51 146 17Q119 25 94 17" fill="#183243" opacity=".65"/><path d="M88 20Q120 61 152 20M78 66 72 36M162 66 169 36M76 140Q120 146 164 140M127 65H150V87L139 92 127 87Z" fill="none" stroke="white" opacity=".32" stroke-width="2"/>`
 }else{
 bg=second?'#e7eddc':'#f5ecdc'
 shape=`<g transform="rotate(12 120 85)"><rect x="68" y="15" width="104" height="139" rx="6" fill="#21364a"/><rect x="71" y="20" width="97" height="131" rx="4" fill="#fcf8e9"/><rect x="66" y="11" width="104" height="134" rx="4" fill="${second?'#35735c':'#df804b'}"/><path d="M76 11V145M86 29H153M86 36H127" stroke="#fff" stroke-width="3" opacity=".7"/><g fill="none" stroke="#fff" stroke-width="2"><circle cx="114" cy="83" r="23"/><circle cx="130" cy="85" r="23"/><circle cx="122" cy="99" r="23"/></g></g>`
 }
 return `<div class="art" style="--bg:${bg}"><small>${esc(p.category)}</small><svg viewBox="0 0 240 170" aria-hidden="true"><ellipse cx="120" cy="155" rx="82" ry="6" opacity=".06"/>${shape}</svg></div>`
}
const heading=(label,title)=>`<div class="eyebrow">${label}</div><h1>${title}</h1>`
const options=(pairs,value)=>pairs.map(([v,t])=>`<option value="${esc(v)}" ${v===value?'selected':''}>${esc(t)}</option>`).join('')
const controls=()=>`<label>Saga 方式<select name="mode">${options([['orchestration','Orchestration（注文側で制御）'],['choreography','Choreography（イベント連鎖）']],selection.mode)}</select></label>
<label>模擬決済<select name="scenario">${options([['success','成功'],['failure','失敗'],['timeout','タイムアウト']],selection.scenario)}</select></label>`
let filters={}
async function catalog(){
 const cats=await api('product/categories')
 const rows=await api('search/search?'+new URLSearchParams(filters))
 app.innerHTML=`<div class="line"><div>${heading('CATALOG','商品一覧')}</div><span class="muted">${rows.length} 件の商品</span></div>
 <form class="filters" id="search"><input type="search" name="q" aria-label="検索" placeholder="商品名で検索" value="${esc(filters.q)}"><select name="category" aria-label="カテゴリ">${options([['','すべてのカテゴリ'],...cats.map(c=>[c.name,c.name])],filters.category)}</select><input class="price" name="min" type="number" min="0" placeholder="最低価格" value="${esc(filters.min)}"><input class="price" name="max" type="number" min="0" placeholder="最高価格" value="${esc(filters.max)}"><button>検索する</button></form>
 <div class="grid">${rows.map(p=>`<a class="card" href="#product/${p.id}">${art(p)}<div class="copy"><h3>${esc(p.name)}</h3><div class="line"><strong>${yen(p.price)}</strong><span class="arrow">↗</span></div></div></a>`).join('')}</div>${rows.length?'':'<p>該当商品がありません。検索条件を変えてください。</p>'}`
}
async function product(id){
 const [p,stock]=await Promise.all([api('product/products/'+id),api('inventory/stock?ids='+id)])
 const n=stock[0]?.available||0
 app.innerHTML=`<a href="#catalog">← 商品一覧へ</a><section class="detail">${art(p)}<div class="stack">${heading('PRODUCT',esc(p.name))}<strong>${yen(p.price)}</strong><div>${Object.entries(p.attributes).map(([k,v])=>`<div class="line row"><span class="muted">${esc(k)}</span>${esc(v)}</div>`).join('')}</div><span>在庫 ${n} 点</span><form class="row" id="add"><input type="hidden" name="id" value="${p.id}"><input class="qty" name="quantity" type="number" min="1" max="${n}" value="1" required><button ${n?'':'disabled'}>カートに追加</button></form></div></section>`
}
async function cart(checkout){
 const {items,ttl}=await api('cart/cart')
 const rows=Object.keys(items).length?await api('product/products?ids='+encodeURIComponent(Object.keys(items).join(','))):[]
 const total=rows.reduce((sum,p)=>sum+p.price*items[p.id],0)
 const addresses=checkout?await api('user/addresses'):[]
 app.innerHTML=heading(checkout?'CHECKOUT':'CART',checkout?'注文確認':'カート')+`<div class="box">${rows.map(p=>`<div class="row"><b class="grow">${esc(p.name)}</b>${checkout?items[p.id]+' 点':`<input type="number" min="1" max="999" value="${items[p.id]}" class="qty" data-qty="${p.id}" aria-label="数量"><button class="light" data-remove="${p.id}">削除</button>`}<strong>${yen(items[p.id]*p.price)}</strong></div>`).join('')||'カートは空です。<a href="#catalog">商品を選ぶ</a>'}
 ${rows.length?`<div class="line row"><span>合計</span><strong>${yen(total)}</strong></div><p class="muted">有効期限まで約 ${Math.ceil(ttl/60)} 分</p>`:''}</div>`
 if(!rows.length)return
 if(!checkout){app.innerHTML+='<a class="btn" href="#checkout">注文確認へ →</a>';return}
 app.innerHTML+=`<form id="checkout" class="box stack"><label>配送先<input name="address" list="saved" required maxlength="300" placeholder="検証用の架空住所を入力" value="${esc(addresses[0]?.address)}"></label><datalist id="saved">${addresses.map(a=>`<option value="${esc(a.address)}">`).join('')}</datalist>${controls()}<button>注文を送信する</button></form>`
 $('#checkout').dataset.items=JSON.stringify(Object.fromEntries(rows.map(p=>[p.id,items[p.id]])))
}
const states={CREATED:'受付済み',HELD:'在庫引当済み',PAYING:'決済中',PAID:'決済成功',VOIDING:'決済取消中',RELEASING:'在庫返却中',CONFIRMED:'注文確定',COMPLETED:'配送準備中',SHIPPING:'発送済み',CANCELLED:'キャンセル',REGISTERED:'配送登録済み',SHIPPED:'発送済み',DELIVERED:'配達完了'}
const badge=s=>`<span class="badge ${s==='CANCELLED'?'bad':''}">${states[s]||esc(s)}</span>`
async function orders(id){
 const rows=id?[await api('order/orders/'+id)]:await api('order/orders')
 let html=heading('ORDERS',id?'注文詳細・配送状況':'注文履歴')
 const ships=rows.length?await api('shipping/shipments?ids='+rows.map(r=>r.id).join(',')):[]
 for(const r of rows){
 const ship=ships.find(s=>s.id===r.id)
 html+=`<section class="box"><div class="line"><small>${new Date(r.created).toLocaleString('ja-JP')}　#${r.id.slice(0,8)}</small>${badge(ship?.status||r.state)}</div><div class="row"><b class="grow">${r.items.map(i=>esc(i.name)+' × '+i.quantity).join('、')}</b><strong>${yen(r.total)}</strong></div><div class="line"><small>${r.mode} / ${r.scenario} / ${r.state}</small>${!id?`<a href="#orders/${r.id}">詳細・配送状況 →</a>`:''}</div>`
 if(id){
 html+=`<p>配送先　${esc(r.address)}</p>`
 if(['CREATED','HELD'].includes(r.state))html+=`<button class="danger" data-cancel="${id}">注文を取り消す</button>`
 if(ship){
 const detail=await api('shipping/shipments/'+id)
 html+='<h2>配送履歴</h2>'+detail.history.map(h=>`<div class="row">${badge(h.status)} ${new Date(h.at).toLocaleString('ja-JP')}</div>`).join('')
 if(user.admin&&detail.status!=='DELIVERED')html+=`<button data-ship="${id}" data-status="${detail.status==='REGISTERED'?'SHIPPED':'DELIVERED'}">次の配送状態に進める</button>`
 }else if(r.state!=='CANCELLED')html+='<p>処理中です。自動で更新します。</p>'
 }
 html+='</section>'
 }
 app.innerHTML=html+(rows.length?'':'<div class="box">注文はまだありません。</div>')
 if(rows.some(r=>!['CANCELLED','SHIPPING','COMPLETED'].includes(r.state)))timer=setTimeout(render,1500)
}
function account(){
 app.innerHTML=`<div class="narrow">${heading('ACCOUNT',user?esc(user.username):'ログイン')}${user?`<div class="box stack"><form id="address" class="stack"><label>新しい配送先<input name="address" required maxlength="300"></label><button>配送先を登録</button></form><button class="light" data-logout>ログアウト</button></div>`:`<form class="box stack" id="login"><label>ユーザー名<input name="username" autocomplete="username" required></label><label>パスワード<input type="password" name="password" autocomplete="current-password" minlength="8" required></label><button value="login">ログイン</button><button value="register" class="light">新規登録して始める</button></form>`}</div>`
}
async function lab(){
 app.innerHTML=heading('EXPERIMENTS','障害検証')+`<form class="box stack" id="experiment"><p>次の注文で使う条件を選びます。失敗・タイムアウト時は決済を取り消し、引当在庫を戻します。</p>${controls()}<button>条件を適用して商品を選ぶ</button></form>
 <div class="box"><h2>観測ツール</h2><div class="row"><a href="http://localhost:3005/d/commerce" target="_blank">Grafana ↗</a><a href="http://localhost:16686" target="_blank">Jaeger ↗</a><a href="/graphql" target="_blank">GraphQL ↗</a></div></div>`
 if(user.admin){
 const rows=await api('product/products')
 app.innerHTML+=`<form id="stock" class="box stack"><h2>在庫補充</h2><select name="id">${options(rows.map(r=>[r.id,r.name]))}</select><input name="quantity" type="number" min="1" value="1"><button>補充する</button></form>`
 }
}

async function render(){
 clearTimeout(timer)
 const [page,id]=location.hash.slice(1).split('/')
 $('#account').textContent=user?user.username:'ログイン'
 document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+(page||'catalog')))
 try{
 if(!user&&['cart','checkout','orders','lab'].includes(page)){account();return}
 $('#count').textContent=user?Object.values((await api('cart/cart')).items).reduce((a,b)=>a+b,0):0
 if(page==='product')await product(id)
 else if(page==='account')account()
 else if(page==='cart'||page==='checkout')await cart(page==='checkout')
 else if(page==='orders')await orders(id)
 else if(page==='lab')await lab()
 else await catalog()
 }catch(e){app.innerHTML='<div class="box">'+esc(e.message)+'　<button data-retry>再試行</button></div>'}
}
app.onsubmit=async e=>{
 e.preventDefault()
 const f=e.target,d=Object.fromEntries(new FormData(f)),button=e.submitter
 if(button)button.disabled=true
 try{
 switch(f.getAttribute('id')){
 case 'search':filters=d;await render();break
 case 'login':
 user=await api('user/'+(button?.value||'login'),'POST',d)
 localStorage.labUser=JSON.stringify(user)
 location.hash='catalog';break
 case 'address':await api('user/addresses','POST',d);f.reset();note('配送先を登録しました');break
 case 'experiment':selection=d;location.hash='catalog';break
 case 'stock':await api('inventory/stock','PATCH',d);note('在庫を補充しました');break
 case 'add':
 if(!user){location.hash='account';break}
 await api('cart/cart','POST',d);location.hash='cart';break
 case 'checkout':{
 const body={...d,items:JSON.parse(f.dataset.items)}
 const fingerprint=JSON.stringify(body)
 let request=JSON.parse(sessionStorage.orderKey||'null')
 if(request?.fingerprint!==fingerprint)request={fingerprint,key:crypto.randomUUID?crypto.randomUUID():Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')}
 sessionStorage.orderKey=JSON.stringify(request)
 const row=await api('order/orders','POST',body,request.key)
 await api('cart/cart','DELETE')
 delete sessionStorage.orderKey
 location.hash='orders/'+row.id;break
 }
 }
 }catch(err){note(err.message)}finally{if(button)button.disabled=false}
}
app.onchange=async e=>{
 if(!e.target.dataset.qty)return
 try{await api('cart/cart','PUT',{id:e.target.dataset.qty,quantity:e.target.value});await render()}catch(err){note(err.message)}
}
app.onclick=async e=>{
 const b=e.target.closest('button')
 if(!b||b.closest('form'))return
 const d=b.dataset
 try{
 if('logout' in d){reset();location.hash='catalog';return}
 if(d.remove)await api('cart/cart','DELETE',{id:d.remove})
 if(d.cancel)await api('order/orders/'+d.cancel,'DELETE')
 if(d.ship)await api('shipping/shipments/'+d.ship,'PATCH',{status:d.status})
 await render()
 }catch(err){note(err.message)}
}
window.onhashchange=()=>{window.scrollTo(0,0);render()}
render()
{% endverbatim %}
