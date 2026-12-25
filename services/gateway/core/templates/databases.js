{% verbatim %}
async function databases(){
 if(!user){account();return}
 if(!user.admin){app.innerHTML='<p class="box">DB状態の確認には管理者権限が必要です。</p>';return}
 app.innerHTML='<div class="db-workspace">接続先を読み込んでいます…</div>'
 const root=$('.db-workspace')
 root.onclick=event=>event.stopPropagation()
 const {stores,pageSize}=await api('db-catalog')
 if(!root.isConnected)return
 const groups=new Map()
 for(const [key,store] of Object.entries(stores)){
  if(!groups.has(store.service))groups.set(store.service,[])
  groups.get(store.service).push({...store,key})
 }
 const [,key,table]=location.hash.split('/')
 const source=Object.hasOwn(stores,key)?stores[key]:null
 if(source&&Object.hasOwn(source.tables,table)){
  dbExplorer(root,groups,{...source,key},table,pageSize)
  return
 }
 root.innerHTML=`<div class="line"><div>${heading('SERVICE / STORAGE','DB状態')}</div>
 <button data-refresh disabled>更新中…</button></div>
 <p class="db-summary" role="status">各サービスに問い合わせています…</p>
 <p class="muted">テーブル名を選ぶと保存データを確認できます。Gateway は専用のDBを持ちません。</p>
 <div class="db-overview">${Array.from(groups,([service,sources])=>`
  <section><h2>${service}</h2><div>${sources.map(store=>`
   <div class="db-source" data-store="${store.key}">
    <div><h3>${store.engine}</h3><small>${store.name}</small><br><span class="badge">確認中</span></div>
    <div class="db-links">${dbLinks(store)}</div><dl></dl>
   </div>`).join('')}</div></section>`).join('')}</div>
 <p class="muted">各サービスが取得した時点の集計です。状態別の内訳は1件以上のものを表示します。</p>`
 const refresh=root.querySelector('[data-refresh]'),summary=root.querySelector('.db-summary')
 refresh.onclick=databases
 const cards=root.querySelectorAll('[data-store]')
 let done=0,failed=0
 cards.forEach(async card=>{
  const badge=card.querySelector('.badge'),list=card.querySelector('dl')
  try{
   const metrics=await api('db-status/'+card.dataset.store)
   list.innerHTML=Object.entries(metrics).map(([label,value])=>
    `<div><dt>${esc(label)}</dt><dd>${Number(value).toLocaleString('ja-JP')}</dd></div>`).join('')
   badge.textContent='取得成功'
  }catch{
   failed++
   badge.classList.add('bad')
   badge.textContent='取得失敗'
   list.outerHTML='<p>サービスまたはストアの応答を確認できませんでした。</p>'
  }
  done++
  summary.textContent=`取得成功 ${done-failed} / ${cards.length}　取得失敗 ${failed}`
  if(done===cards.length){
   summary.textContent+='　最終確認 '+new Date().toLocaleTimeString('ja-JP')
   refresh.textContent='再取得'
   refresh.disabled=false
  }
 })
}

function dbLinks(store,selected){
 return Object.entries(store.tables).map(([table,label])=>
  `<a href="#databases/${store.key}/${table}" ${selected===table?'aria-current="page"':''}>
   <b>${label}</b><small>${table}</small></a>`).join('')
}

function dbExplorer(root,groups,source,table,size){
 root.innerHTML=`<div class="line"><a class="db-back" href="#databases">← DB状態一覧</a>
 <span class="badge">読み取り専用</span></div>
 <div class="db-layout">
 <aside aria-label="サービスとDB">${Array.from(groups,([service,sources])=>`
  <details ${service===source.service?'open':''}><summary>${service}</summary>
  ${sources.map(store=>`<div class="db-links"><strong>${store.engine}</strong>
   ${dbLinks(store,store.key===source.key?table:null)}</div>`).join('')}</details>`).join('')}</aside>
 <section class="db-panel"><div class="eyebrow">${source.service} / ${source.engine}</div>
 <h1>${source.tables[table]}</h1><small>${source.name} / ${table}</small>
 <div class="db-tools"><input type="search" aria-label="このページ内を検索" placeholder="このページ内を検索">
 <button data-reload>再取得</button></div>
 <p class="muted">日時が分かる行は新しい順に表示します。表の日時は日本時間です。行を選ぶと保存データの詳細を確認できます。</p>
 <div class="db-data"></div>
 <div class="db-tools"><button class="light" data-prev>前へ</button><span role="status"></span>
 <button class="light" data-next>次へ</button></div>
 <div class="db-detail"></div></section></div>`
 const find=selector=>root.querySelector(selector)
 const data=find('.db-data'),detail=find('.db-detail'),search=find('input')
 const prev=find('[data-prev]'),next=find('[data-next]'),reload=find('[data-reload]'),status=find('[role=status]')
 let page=1,result
 const dateLabels={created:'作成日時',updated:'更新日時',date_joined:'登録日時',
  last_login:'最終ログイン日時',sent:'送信日時',LastModified:'最終更新日時',at:'配送状態の記録日時'}
 const dateFormat=new Intl.DateTimeFormat('ja-JP',{
  timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit',
  hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'
 })
 const value=v=>v==null?'NULL':typeof v==='object'?JSON.stringify(v):String(v)
 const cell=(key,v)=>Object.hasOwn(dateLabels,key)&&typeof v==='string'&&!Number.isNaN(Date.parse(v))
  ?dateFormat.format(new Date(v)):value(v)
 function draw(){
  const {columns,rows}=result
  const query=search.value.trim().toLowerCase()
  const shown=rows.filter(row=>columns.some(k=>
   value(row[k]).toLowerCase().includes(query)||cell(k,row[k]).toLowerCase().includes(query)))
  status.textContent=`${page} ページ　${shown.length} / ${rows.length} 件`
  detail.replaceChildren()
  data.innerHTML=`<table><thead><tr><th scope="col">#</th>${columns.map(k=>
   `<th scope="col">${esc(dateLabels[k]??k)}</th>`).join('')}</tr></thead>
   <tbody>${shown.map((row,i)=>`<tr><td><button aria-label="${i+1}行目を表示">${(page-1)*size+i+1}</button></td>
   ${columns.map(k=>`<td>${esc(cell(k,row[k]))}</td>`).join('')}</tr>`).join('')}</tbody></table>
   ${shown.length?'':`<p>${rows.length?'一致する行がありません':'データがありません'}</p>`}`
  data.querySelectorAll('tbody tr').forEach((tr,i)=>tr.onclick=()=>{
   data.querySelector('.selected')?.classList.remove('selected')
   tr.classList.add('selected')
   detail.innerHTML='<h3>選択した行</h3><pre></pre>'
   detail.querySelector('pre').textContent=JSON.stringify(shown[i],null,2)
   detail.scrollIntoView({block:'nearest'})
  })
 }
 async function loadPage(){
  prev.disabled=next.disabled=reload.disabled=search.disabled=true
  detail.replaceChildren()
  data.textContent='読み込み中…'
  status.textContent=''
  try{
   result=await api(`db-rows/${source.key}/${table}?page=${page}`)
   draw()
   next.disabled=!result.more
   search.disabled=false
  }catch{
   data.textContent='データを取得できませんでした。再取得してください。'
  }finally{
   prev.disabled=page===1
   reload.disabled=false
  }
 }
 search.oninput=draw
 prev.onclick=()=>{page--;loadPage()}
 next.onclick=()=>{page++;loadPage()}
 reload.onclick=()=>{page=1;loadPage()}
 loadPage()
}
{% endverbatim %}
