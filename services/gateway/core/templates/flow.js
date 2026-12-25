{% verbatim %}
// 座標は flow.html の SVG と共通。上段は商品選択、中段は通信、下段は注文処理。
const flowServices = {
  User:      [100,'PostgreSQL','M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2q0-5 8-5t8 5v2'],
  Cart:      [300,'Redis','M2 3h3l3 12h11l3-9H6 M11 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0 M19 20a1 1 0 1 1-2 0 1 1 0 1 1 2 0'],
  Product:   [500,'MongoDB / S3','M12 2 2 7v10l10 5 10-5V7L12 2 M2 7l10 5 10-5 M12 12v10 M7 4.5l10 5'],
  Search:    [700,'OpenSearch','M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6'],
  Gateway:   [100,'DB なし','M3 3h18v7H3z M3 14h18v7H3z M6 6.5h2 M6 17.5h2'],
  Order:     [100,'PostgreSQL','M5 3h14v18H5z M9 8h6 M9 12h6 M9 16h4'],
  Inventory: [300,'PostgreSQL','M2 9l10-6 10 6v12H2z M7 21V11h10v10 M7 16h10'],
  Payment:   [500,'PostgreSQL','M2 5h20v14H2z M2 10h20 M6 15h4'],
  Shipping:  [700,'DynamoDB','M2 17V5h12v12H9 M14 9h4l4 5v3h-2 M9 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M20 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0']
}

function flowSummary(db) {
  const price = service => yen(db[service+'.price'])+' · v'+db[service+(service==='Search'?'._version':'.version')]
  return {
    User:db['User.auth_user.id'] ? '会員 #7' : '未登録',
    Cart:(db['Cart.cart:7.book-1'] || 0)+' 点',
    Product:price('Product'), Search:price('Search'), Gateway:'JWT 検査',
    Order:db['Order.Order.state'] || '未受付',
    Inventory:db['Inventory.Stock.available']+' 点 · '+(db['Inventory.Reservation.state'] || '未引当'),
    Payment:db['Payment.Payment.state'] || '未決済',
    Shipping:db['Shipping.META.status'] || '未登録'
  }
}

// 通信ごとに送受信の向きを持つ経路を描く。SNS から購読先がないときはそこで止める。
function flowPaths({from,to,protocol}) {
  const x = name => flowServices[name][0]
  const top = name => ['User','Cart','Product','Search'].includes(name)
  if (protocol === 'SNS') {
    const paths = [top(from) ? `M${x(from)} 108V121H300V158`
      : from === 'Inventory' ? 'M260 292V242' : `M${x(from)} 292V279H260V242`]
    if (to) paths.push('M388 200H424',top(to) ? `M600 158V121H${x(to)}V108`
      : `M600 242V258H${to === 'Inventory' ? 340 : x(to)}V292`)
    return paths
  }
  if (from === to) return []
  if (to === 'Gateway') return ['M100 292V242']
  if (from === 'Gateway') {
    if (to === 'User') return ['M100 158V108']
    if (to === 'Order') return ['M100 242V292']
    return [top(to) ? `M100 158V132H${x(to)}V108` : `M100 242V268H${x(to)}V292`]
  }
  if (to === 'Product') return ['M100 292V268H200V132H500V108']
  return [`M100 292V268H${x(to)}V292`]
}

function flowFields(rows, diff = false) {
  const value = v => v == null ? 'なし' : esc(v)
  return rows.map(({key,before,after}) => {
    const [service,...field] = key.split('.')
    return `<div><code>${service} · ${field.join('.')}</code>
      <span>${diff ? value(before)+' → ' : ''}<b>${value(after)}</b></span></div>`
  }).join('')
}

let hideFlow = () => {}
function showFlow() {
  const root = $('#flow')
  if (root.dataset.ready) return
  root.dataset.ready = 'true'
  const kind = $('#flow-case'), mode = $('#flow-mode'), speed = $('#flow-speed')
  const prev = $('#flow-prev'), next = $('#flow-next'), play = $('#flow-play')
  const timeline = $('.flow-timeline'), route = $('#flow-route'), packet = $('#flow-packet')
  const store = $('#flow-store')
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  let steps, index, frame, lastTime, paths, elapsed, phase, currentDB
  const services = Object.keys(flowServices)
  // イベント一覧とキューは、全イベントを発行する Choreography の例から集める。
  const events = new Map()
  for (const [scenario] of flowCases) {
    for (const {from,to,protocol,name} of flowScenario(scenario,'choreography')) {
      if (protocol==='SNS' && !events.has(name)) events.set(name,{from,to,scenario})
    }
  }
  const queues = [...new Set([...events.values()].filter(e=>e.to).map(e=>e.to.toLowerCase()))]
  kind.innerHTML = options(flowCases,'success')
  $('#flow-sqs div').innerHTML = queues.map(q=>`<code>${q}</code>`).join('')
  $('#flow-events').innerHTML = [...events].map(([name,{from,to}])=>
    `<button data-event="${name}"><code>${name}</code>
      <span>${from} → ${to ? 'SQS / '+to.toLowerCase()+' → '+to : '購読なし'}</span></button>`
  ).join('')
  $('#flow-events').onclick = e => {
    const name = e.target.closest('button')?.dataset.event
    if (!name) return
    const find = s => s.protocol==='SNS' && s.name===name
    if (!steps.some(find)) {
      kind.value = events.get(name).scenario
      if (!flowScenario(kind.value,mode.value).some(find)) mode.value = 'choreography'
      load(false)
    }
    jump(steps.findIndex(find))
    play.focus({preventScroll:true})
    root.scrollIntoView()
  }
  services.forEach((name,i) => {
    const [,db,icon] = flowServices[name]
    const node = document.createElement('button')
    node.className = 'flow-service'
    node.dataset.service = name
    node.style.gridArea = i < 4 ? '1 / '+(i+1) : i === 4 ? '3 / 1' : '5 / '+(i-4)
    node.innerHTML = `<b><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icon}"/></svg>${name}</b>
      <small>${db}</small><span></span>`
    node.onclick = () => {
      pause()
      $('#flow-store-name').textContent = name+' · '+db
      const rows = Object.entries(currentDB).filter(([k,v])=>k.startsWith(name+'.') && v!=null)
      $('#flow-store div').innerHTML = flowFields(rows.map(([key,after])=>({key,after}))) ||
        (name==='Gateway' ? 'リクエストを転送します。専用DBはありません。' : 'この例で保存されたデータはありません。')
      store.showModal()
    }
    $('.flow-network').append(node)
  })

  function snapshot(stage) {
    const step = steps[index]
    phase = stage
    // 発行元の送信記録と購読側の保存、または同期呼出先の保存と応答後の保存を区別する。
    const first = step.protocol==='SNS' ? step.from : step.to
    const changes = stage==='done' ? step.changes : stage==='before' ? []
      : step.changes.filter(c=>c.key.startsWith(first+'.'))
    currentDB = stage==='done' ? step.db : {...step.before,...Object.fromEntries(changes.map(c=>[c.key,c.after]))}
    const summary = flowSummary(currentDB)
    root.querySelectorAll('.flow-service').forEach(node => {
      const name = node.dataset.service
      node.classList.toggle('active', name === step.from || name === step.to)
      node.classList.toggle('written', changes.some(c=>c.key.startsWith(name+'.')))
      node.querySelector('span').textContent = summary[name]
    })
    $('#flow-diff').innerHTML = flowFields(changes,true) ||
      (stage==='done' ? 'この処理での書き込みはありません。' : '処理中…')
    if (stage==='partial') {
      const status = step.protocol==='SNS' ? '購読先へ配送中…' : '↩ '+step.body.response.state+' を応答中…'
      $('#flow-diff').insertAdjacentHTML('beforeend',`<p>${status}</p>`)
    }
    packet.setAttribute('visibility','hidden')
  }

  function draw() {
    const step = steps[index]
    const event = step.protocol === 'SNS'
    const queue = event && step.to ? step.to.toLowerCase() : ''
    const via = event ? ' → SNS' + (queue ? ' → SQS / '+queue : '') : ''
    const dest = step.from === step.to ? '' : ' → '+(step.to || '購読なし')
    $('#flow-counter').textContent = String(index+1).padStart(2,'0')+' / '+steps.length
    $('#flow-title').textContent = step.title
    $('.flow-scene').classList.toggle('event',event)
    $('#flow-sns').classList.toggle('active',event)
    $('#flow-sqs').classList.toggle('active',!!queue)
    root.querySelectorAll('#flow-sqs code').forEach(q=>q.classList.toggle('active',q.textContent===queue))
    route.innerHTML = flowPaths(step).map(d=>`<path d="${d}" marker-end="url(#flow-arrow)"/>`).join('')
    paths = [...route.children]
    $('#flow-message').innerHTML = `<div>${step.from}${via}${dest}</div>
      <code><b>${step.protocol}</b> ${step.name}</code><p>${step.note}</p>`
    $('#flow-json pre').textContent = JSON.stringify(step.body,null,2)
    prev.disabled = !index
    next.disabled = index === steps.length-1
    play.textContent = frame ? 'Ⅱ 一時停止' : next.disabled ? '↻ 最初から' : '▶ 連続再生'
    timeline.querySelector('[aria-current]')?.removeAttribute('aria-current')
    const current = timeline.children[index]
    current.setAttribute('aria-current','step')
    timeline.scrollLeft = current.offsetLeft - (timeline.clientWidth-current.offsetWidth)/2
    snapshot(frame ? 'before' : 'done')
    progress()
  }

  function progress() {
    $('.flow-progress div').style.width = 100*(index+(elapsed || (phase==='done' ? 1 : 0)))/steps.length+'%'
  }
  function tick(now) {
    elapsed = Math.min(1,elapsed+Math.max(0,now-lastTime)*Number(speed.value)/6000)
    lastTime = now
    progress()
    const reply = steps[index].body.response
    const position = elapsed/0.48 * (reply ? 2 : paths.length)
    if (phase!=='done' && elapsed>=0.48) snapshot('done')
    if (phase==='before' && position>=1) snapshot('partial')
    if (phase!=='done' && paths.length && !reduced.matches) {
      const path = paths[reply ? 0 : Math.floor(position)]
      const distance = reply && position>=1 ? 2-position : position%1
      const point = path.getPointAtLength(path.getTotalLength()*distance)
      packet.setAttribute('cx',point.x)
      packet.setAttribute('cy',point.y)
      packet.setAttribute('visibility','visible')
    }
    if (elapsed===1) {
      if (next.disabled) {pause(); return}
      index++
      elapsed = 0
      draw()
    }
    frame = requestAnimationFrame(tick)
  }
  function pause() {
    cancelAnimationFrame(frame)
    frame = null
    play.textContent = elapsed && elapsed<1 ? '▶ 再開' : next.disabled ? '↻ 最初から' : '▶ 連続再生'
  }
  function jump(n) {
    pause()
    index = n
    elapsed = 0
    draw()
  }
  function load(compare) {
    const previous = steps?.[index]
    mode.disabled = ['shopping','search'].includes(kind.value)
    $('#flow-guide').textContent = mode.disabled ? '' : mode.value === 'orchestration'
      ? 'Order が在庫と決済を直接制御します。' : '各サービスがイベントを受けて処理を進めます。'
    steps = flowScenario(kind.value,mode.value)
    timeline.innerHTML = steps.map((s,i)=>`<button><b>${i+1}　${s.title}</b><code>${s.name}</code></button>`).join('')
    let match = compare ? steps.findIndex(s=>s.title===previous.title) : 0
    if (match<0) match = steps.findIndex(s=>s.name===previous.name)
    jump(match<0 ? 0 : match)
  }
  kind.onchange = () => load(false)
  mode.onchange = () => load(true)
  prev.onclick = () => jump(index-1)
  next.onclick = () => jump(index+1)
  timeline.onclick = e => {
    const button = e.target.closest('button')
    if (button) jump([...timeline.children].indexOf(button))
  }
  play.onclick = () => {
    if (frame) {pause(); return}
    $('.flow-player').scrollIntoView({block:'start'})
    lastTime = performance.now()
    frame = requestAnimationFrame(tick)
    if (!elapsed || elapsed===1) {
      if (next.disabled) index = 0
      elapsed = 0
      draw()
    } else play.textContent = 'Ⅱ 一時停止'
  }
  hideFlow = () => {pause(); store.close()}
  load(false)
}
{% endverbatim %}
