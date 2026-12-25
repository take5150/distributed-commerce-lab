{% verbatim %}
// 画面専用の架空の取引。各ステップの差分から、巻き戻し可能なスナップショットを作る。
const flowCases = [
  ['success', '注文成功・配送'], ['failure', '決済失敗'], ['timeout', '決済タイムアウト'],
  ['shortage', '在庫不足'], ['cancel', '引当前の注文取消'],
  ['shopping', '会員登録・カート追加'], ['search', '商品更新・検索反映']
]

function flowScenario(kind, mode) {
  const id = '00000000-0000-4000-8000-000000000042'
  const product = {id:'book-1', name:'分散システム入門', category:'書籍', price:3200,
    attributes:{author:'Lab Books'}, version:1}
  const items = {[product.id]:1}
  const scenario = ['failure','timeout'].includes(kind) ? kind : 'success'
  const order = {id, owner:'7', items, total:product.price, mode, scenario}
  const choreo = mode === 'choreography'
  const shortage = kind === 'shortage'
  const steps = []
  let db = {
    'Product.price':3200, 'Product.version':1, 'Product.pending':false,
    'Search.price':3200, 'Search._version':1,
    'Inventory.Stock.available':shortage ? 0 : 10, 'Inventory.Stock.version':1
  }
  if (kind !== 'shopping') db['User.auth_user.id'] = '7'
  if (!['shopping','search'].includes(kind)) db['Cart.cart:7.book-1'] = 1

  function add(from, to, protocol, name, title, note, body, writes = {}) {
    const changes = Object.entries(writes).map(([key, after]) => ({key, before:db[key], after}))
    const before = db
    db = {...db, ...writes}
    steps.push({from, to, protocol, name, title, note, body, changes, before, db})
  }
  const http = (from, to, ...args) => add(from, to, 'HTTP', ...args)
  const outbox = (service, event) => ({[`${service}.Outbox.${event}`]:'未送信'})
  const orderState = state => ({
    'Order.Order.state':state,
    ...(['CREATED','CANCELLED','CONFIRMED'].includes(state)
      ? outbox('Order', 'Order' + state[0] + state.slice(1).toLowerCase()) : {})
  })

  // infrastructure/localstack/ready.sh の購読先。購読なしでも SNS への発行は行う。
  function event(from, to, name, title, note, writes = {}, data = order) {
    const event_id = 'evt-' + (steps.length + 1)
    const sent = from === 'Product' ? {'Product.pending':false}
      : from === 'Shipping' ? {['Shipping.OUT#' + data.version]:null}
      : {[`${from}.Outbox.${name}`]:'送信済み'}
    if (['Order','Inventory','Payment'].includes(to)) sent[`${to}.Receipt.${event_id}`] = '受信済み'
    add(from, to, 'SNS', name, title, note, {version:1, event:name, event_id, data, trace:{}},
      {...sent, ...writes})
  }

  if (kind === 'search') {
    http('Gateway','Product','PATCH /products/book-1','価格を変更',
      '管理者が価格を更新。MongoDB の原本だけが先に変わり、検索結果にはまだ旧価格が残ります。',
      {price:3500}, {'Product.price':3500,'Product.version':2,'Product.pending':true})
    event('Product','Search','ProductUpdated','検索用の文書を更新',
      '発行後に同じ版の pending を解除。Search は external version で書き込み、古い版の再送では上書きしません。',
      {'Search.price':3500,'Search._version':2}, {...product,price:3500,version:2})
    http('Gateway','Search','GET /search?q=分散','新価格を検索',
      '索引の更新が検索に反映されると、商品一覧にも新しい価格が表示されます。', {id:product.id,price:3500})
    return steps
  }

  if (kind === 'shopping') {
    http('Gateway','User','POST /register','会員登録',
      'User がパスワードをハッシュ化して保存し、ブラウザに JWT を返します。以降は Gateway が署名を検査します。',
      {username:'reader',password:'（省略）'}, {'User.auth_user.id':'7','User.auth_user.username':'reader'})
    http('Gateway','Search','GET /search?q=分散','商品を検索',
      '商品一覧では OpenSearch の検索用文書を読みます。', {id:product.id,price:3200})
    http('Gateway','Product','GET /products/book-1','商品詳細を取得',
      '詳細ページは Product が管理する MongoDB の原本を参照します。画像があれば Product 経由で S3 から取得します。', product)
    http('Gateway','Inventory','GET /stock?ids=book-1','在庫を照会',
      '商品詳細で残数を確認します。この時点ではまだ引き当てません。', {id:product.id,available:10})
    http('Gateway','Cart','POST /cart','カートに追加',
      'Redis の利用者別ハッシュに数量を入れ、追加時の価格があれば比較用に保存し、キーの有効期限を更新します。価格は注文時に確定します。',
      {id:product.id,quantity:1}, {'Cart.cart:7.book-1':1})
    return steps
  }

  http('Gateway','Order','POST /orders','注文を送信',
    'ブラウザから書籍を1点注文。Gateway が JWT を検査し、明細と冪等キーを転送します。Order は同じ利用者・キーの注文がないか調べます。',
    {'Idempotency-Key':'demo-42',body:{items,address:'架空の住所',mode,scenario}})
  http('Order','Product','GET /products?ids=book-1','単価を照会',
    'Order が Product API に商品名と単価を問い合わせます。カートや検索結果の価格は使いません。', [product])
  http('Order','Gateway','200 OK · CREATED','注文を保存',
    '注文時の単価・数量・配送先を固定。注文と未送信イベントを同じトランザクションで保存し、注文IDを返します。',
    {id,state:'CREATED',total:3200}, {...orderState('CREATED'),'Order.Order.total':3200})
  http('Gateway','Cart','DELETE /cart','カートを空にする',
    '注文受付の応答を受けたブラウザが削除を依頼します。後で注文が取り消されてもカートは空のままです。', {items:{}},
    {'Cart.cart:7.book-1':null})

  function stock(action, state, title, note, writes, next) {
    add('Order','Inventory','gRPC','Change · ' + action,title,note,
      {request:{action,id,items},response:{state}}, {...writes,...orderState(next)})
  }
  const cancelled = () => event('Order',null,'OrderCancelled','取消を通知',
    'この通知を購読するキューはありません。注文は CANCELLED で終了し、配送は登録されません。')
  const rejected = {'Inventory.Reservation.state':'REJECTED'}
  const held = {'Inventory.Stock.available':9,'Inventory.Stock.version':2,'Inventory.Reservation.state':'HELD'}
  const released = {'Inventory.Stock.available':10,'Inventory.Stock.version':3,'Inventory.Reservation.state':'RELEASED'}
  const committed = {'Inventory.Reservation.state':'COMMITTED'}

  if (kind === 'cancel') {
    http('Gateway','Order','DELETE /orders/{id}','注文を取り消す',
      'ここでは引当より先に本人の取消要求が届く例です。Order が注文行をロックします。', {id})
    stock(choreo ? 'abort' : 'release','RELEASED','引当を防ぐ',
      '未引当のため残数はそのままです。先に RELEASED を記録し、遅れて来る引当を防ぎます。',
      {'Inventory.Reservation.state':'RELEASED'},'CANCELLED')
    event('Order','Inventory','OrderCreated','遅れた注文通知を受信',
      choreo ? '既に RELEASED のため減算せず、StockReleased を発行します。' : 'この方式では受信記録だけを保存します。',
      choreo ? outbox('Inventory','StockReleased') : {})
    if (choreo) event('Inventory','Order','StockReleased','取消済みの注文を確認',
      'Order は既に CANCELLED なので状態を変更しません。')
    cancelled()
    return steps
  }

  const reserveNote = shortage ? '残数が0点のため引当を拒否します。決済には進みません。'
    : '在庫行をロックして1点を引き当て、販売可能数を10点から9点に減らします。'
  if (choreo) {
    event('Order','Inventory','OrderCreated', shortage ? '在庫不足で拒否' : '在庫を引き当てる',
      reserveNote + ' Order はまだ CREATED です。',
      {...(shortage ? rejected : held), ...outbox('Inventory',shortage ? 'StockRejected' : 'StockHeld')})
    if (shortage) event('Inventory','Order','StockRejected','注文を取り消す',
      '引当失敗を受けて Order が注文を取り消します。',orderState('CANCELLED'))
  } else {
    event('Order','Inventory','OrderCreated','注文受付を通知',
      'Inventory は受信IDだけを保存します。この方式では Order が受付から約2秒後に直接引当を指示します。')
    stock('reserve',shortage ? 'REJECTED' : 'HELD',shortage ? '在庫不足で拒否' : '在庫を引き当てる',
      reserveNote + ' Order は応答に従って状態を更新します。',shortage ? rejected : held,shortage ? 'CANCELLED' : 'HELD')
  }
  if (shortage) {
    cancelled()
    return steps
  }

  const paid = scenario === 'success'
  const timeout = scenario === 'timeout'
  const result = paid ? 'PAID' : timeout ? 'TIMEOUT' : 'FAILED'
  const paymentEvent = paid ? 'PaymentSucceeded' : 'PaymentFailed'
  const payment = {'Payment.Payment.amount':3200,'Payment.Payment.state':result,...outbox('Payment',paymentEvent)}
  const voided = {'Payment.Payment.state':'VOID',...outbox('Payment','PaymentCancelled')}
  const payTitle = paid ? '決済成功' : timeout ? '決済タイムアウト' : '決済失敗'
  if (choreo) {
    event('Inventory','Payment','StockHeld',payTitle,
      paid ? '引当通知を受けた Payment が決済結果と成功イベントを保存します。'
        : (timeout ? '2秒待機後に ' : '') + result + ' を判定し、同じ受信トランザクション内で VOID に変更。失敗と取消の両方を記録します。',
      paid ? payment : {...payment,...voided})
    event('Payment','Inventory',paymentEvent,paid ? '引当を確定' : '在庫を返却',
      paid ? '引当を確定します。既に減算しているため残数は9点のままです。'
        : '失敗通知を受けた Inventory が引当分を1度だけ戻します。',
      {...(paid ? committed : released),...outbox('Inventory',paid ? 'StockCommitted' : 'StockReleased')})
    event('Inventory','Order',paid ? 'StockCommitted' : 'StockReleased',paid ? '注文を確定' : '注文を取り消す',
      '在庫側の処理結果が届き、ここで初めて注文が CREATED から変わります。',orderState(paid ? 'CONFIRMED' : 'CANCELLED'))
  } else {
    add('Order','Order','内部処理','HELD → PAYING','決済を開始',
      'Order が次の処理段階を保存します。再起動してもこの状態から処理を再開できます。',{id,state:'PAYING'},orderState('PAYING'))
    http('Order','Payment','POST /internal/pay',payTitle,
      timeout ? 'Payment は TIMEOUT を保存して初回応答を4秒遅延。Order は1.5秒で待機を打ち切り、PAYING のまま再試行します。'
        : 'Payment が結果を保存します。Order は HTTP 応答の ' + result + ' を見て次の処理を決めます。',
      {request:order,response:timeout ? null : {state:result}}, {...payment,...(timeout ? {} : orderState(paid ? 'PAID' : 'VOIDING'))})
    if (timeout) http('Order','Payment','POST /internal/pay · retry','同じ注文IDで再照会',
      '保存済みの TIMEOUT がすぐに返ります。決済レコードやイベントを二重に作らず、取消へ進みます。',
      {request:order,response:{state:result}},orderState('VOIDING'))
    event('Payment','Inventory',paymentEvent,'決済結果を通知',
      'この方式では Inventory は受信IDのみ記録し、Order からの指示を待ちます。')
    if (paid) stock('commit','COMMITTED','引当と注文を確定',
      '既に引当済みなので在庫を再度減らしません。応答を受けた Order が注文を確定します。',committed,'CONFIRMED')
    else {
      http('Order','Payment','DELETE /internal/pay','決済を取り消す',
        'Order が決済の取消を指示し、VOID の応答後に在庫返却へ進みます。',
        {request:order,response:{state:'VOID'}},{...voided,...orderState('RELEASING')})
      stock('release','RELEASED','在庫を返却',
        '引当分を1度だけ戻します。Order は返却の応答を受けて注文を取り消します。',released,'CANCELLED')
    }
  }
  if (!paid) {
    event('Payment',null,'PaymentCancelled','決済取消を通知',
      '購読先はありません。在庫返却のきっかけは ' + (choreo ? 'PaymentFailed です。' : 'Order の release 指示です。'),{}, {id})
    cancelled()
    return steps
  }

  function shipment(status, version) {
    return {'Shipping.META.status':status,'Shipping.META.version':version,
      ['Shipping.H#' + String(version).padStart(4,'0')]:status, ['Shipping.OUT#' + version]:'未送信'}
  }
  const delivery = (status, version) => ({id,status,version,at:`2026-01-0${version}T10:00:00+00:00`})
  event('Order','Shipping','OrderConfirmed','配送を登録',
    'Shipping が DynamoDB の現在値・履歴・未送信イベントを一括保存します。同じ注文IDの再配送で二重登録しません。',
    shipment('REGISTERED',1))
  event('Shipping','Order','ShippingRegistered','配送準備完了',
    '登録通知で注文は COMPLETED になります。配送の状態は REGISTERED で、まだ発送前です。',
    orderState('COMPLETED'), delivery('REGISTERED',1))
  for (const [status,version,label] of [['SHIPPED',2,'発送'],['DELIVERED',3,'配達完了']]) {
    http('Gateway','Shipping','PATCH /shipments/{id}',label + 'を記録',
      'ここからは管理者による手動操作です。版を確認して現在値を更新し、履歴と未送信イベントを追加します。',
      {status},shipment(status,version))
    if (status === 'SHIPPED') event('Shipping','Order','ShippingStarted','発送を通知',
      '発送通知で Order が SHIPPING に進みます。遅れて登録通知が届いても状態は戻りません。',
      orderState('SHIPPING'), delivery(status,version))
    else event('Shipping',null,'ShippingDelivered','配達完了を通知',
      '購読先はないので Order は SHIPPING のままです。注文詳細は Shipping にも問い合わせて配達完了を表示します。',
      {},delivery(status,version))
  }
  return steps
}
{% endverbatim %}
