{% verbatim %}
// stage はこの関数群を実行した後の保存状態。wire は図の経路番号（負なら逆向き）。
function flowCalls(step) {
  const {from,to,name,protocol,body,db,before} = step
  const calls = []
  function add(service, fn, detail, stage='before', wire=0) {
    calls.push({service,fn,detail,stage,wire})
  }
  if (protocol==='SNS') {
    const [flush,source] = from==='Product' ? ['runtime.flush','MongoDB の pending が true の商品']
      : from==='Shipping' ? ['store.flush','DynamoDB の OUT# 行']
      : ['shared.outbox.flush','未送信の Outbox 行（最大50件）']
    add(from+' · 常駐',flush+'() → shared.events.publish()',source+'を読み、形式を検証して commerce に発行。','partial',1)
    if (!to) {
      add('SNS','commerce','購読条件に一致するキューがないため、ここで終了。','done')
      return calls
    }
    const queue = to.toLowerCase()
    add('SNS → SQS','commerce → '+queue,'event 属性が '+name+' のメッセージをキューに格納。','partial',2)
    add(to+' → SQS','consume() → sqs.receive_message()','常駐スレッドが '+queue+' に問い合わせる。最大1秒待ち、最大10件取得。','partial',-3)
    add('SQS → '+to,'json.loads() → schema.validate()','本文を1件ずつ復元・検証。受信したメッセージは8秒間、ほかの受信者から見えなくなる。','partial',3)
    if (to==='Shipping') {
      add(to,'runtime.handle() → store.save()','注文IDで配送を登録。現在値、履歴、次の通知を一括保存。','done')
    } else if (to==='Search') {
      add(to,'index.project()','商品の版を指定して索引を更新。古い版の再送では上書きしない。','done')
    } else {
      add(to,'shared.outbox.run() 内の once() → Receipt.objects.get_or_create()','event_id を照合。既読なら業務処理を省略。初回は次の更新と一緒に確定。','partial')
      if (to==='Inventory') {
        const action = {OrderCreated:'reserve',PaymentSucceeded:'commit',PaymentFailed:'release'}[name]
        const next = {HELD:'StockHeld',REJECTED:'StockRejected',COMMITTED:'StockCommitted',RELEASED:'StockReleased'}[db['Inventory.Reservation.state']]
        if (body.data.mode==='choreography') {
          add(to,'consumer.handle() → stock.change("'+action+'") → emit()',
            '注文別に引当行をロック。処理結果を '+next+' として Outbox に保存。','done')
        } else add(to,'consumer.handle()','方式を確認して終了。引当は Order からの指示で行う。','done')
      } else if (to==='Payment') {
        const failed = db['Payment.Payment.state']==='VOID'
        add(to,'runtime.handle() → views.charge()'+(failed?' → views.void()':''),
          failed?'決済失敗と取消の通知を両方保存。':'決済結果と成功通知を保存。','done')
      } else {
        const changed = db['Order.Order.state']!==before['Order.Order.state']
        add(to,'saga.handle()'+(changed?' → transition()':''),
          changed?'注文行をロックし、状態を '+db['Order.Order.state']+' に更新。':'取消済みなので注文を変更せず終了。','done')
      }
    }
    add(to+' → SQS','sqs.delete_message()','正常終了後に ReceiptHandle で削除。全件の処理後、50ms 待って再び受信へ。','done',-3)
    return calls
  }

  const advance = 'saga.advance() → step()'
  if (from==='Gateway') {
    add(from,'views.proxy() → fetch()','公開ルートと認証条件を確認し、HTTP で '+to+' に転送。','before',1)
    const [fn,detail] = {
      'POST /register':['views.account() → create_user() → jwt.encode()','利用者を作成し、ログイン用トークンを発行。'],
      'GET /search?q=分散':['views.search() → index.search() → query()','検索条件を組み立て、OpenSearch を検索。'],
      'GET /products/book-1':['views.detail() → repository.get()','商品IDで原本を取得。'],
      'PATCH /products/book-1':['views.detail() → repository.save()','版を進めて pending を設定。発行は別スレッドが担当。'],
      'GET /stock?ids=book-1':['views.stock()','指定された商品IDで Stock を絞り込む。'],
      'POST /cart':['views.cart() → update() → unpack()','Lua で数量と有効期限を更新し、カートを読み戻す。'],
      'DELETE /cart':['views.cart() → db.delete()','購入者のカートキーを削除。'],
      'POST /orders':['views.orders() → Checkout.is_valid()','購入者と冪等キーで既存注文を確認し、新規注文の入力を検証。'],
      'DELETE /orders/{id}':['views.detail() → saga.cancel()','本人の注文をロックし、取消可能な段階か確認。'],
      'PATCH /shipments/{id}':['views.detail() → store.save()','配送状態の遷移を確認し、履歴と次の通知を保存。']
    }[name]
    add(to,fn,detail,'done')
  } else if (to==='Product') {
    add(from,'views.snapshot() → shared.http.call()','明細の数量を検証し、商品IDをまとめて照会。','before',1)
    add(to,'views.products() → repository.find()','該当する商品の単価と名前を返す。','done',-1)
  } else if (to==='Gateway') {
    add(from,'views.orders() → Order.objects.get_or_create()','送料込みの合計を照合し、購入者とキーで注文を作成。')
    add(from,'saga.begin() → transition() → shared.outbox.emit()','CREATED と OrderCreated を一緒に確定。','done')
    add(to,'views.proxy()','注文IDを含む応答をブラウザに返す。','done',1)
  } else if (from===to) {
    add('Order · 常駐',advance,'処理中の注文を検索し、ロックできた注文を1段階進める。')
    add(from,'saga.transition()','PAYING を保存。次の巡回で決済を呼び出す。','done')
  } else {
    const stock = protocol==='gRPC'
    const cancel = stock && before['Order.Order.state']==='CREATED' && body.request.action!=='reserve'
    add(cancel?from:'Order · 常駐',(cancel?'saga.cancel()':advance)+' → '+(stock?'inventory.stock()':'shared.http.call()'),
      stock?'Change で '+body.request.action+' を指示。':'同じ注文IDで模擬決済に問い合わせる。','before',1)
    add(to,stock?'runtime.Server.Change() → stock.change()':'views.process() → views.'+(name.startsWith('DELETE')?'void':'charge')+'()',
      stock?'注文IDで引当行をロックして在庫操作を実行。':'注文IDで結果を確認し、初回の変更時にイベントを保存。','partial')
    if (body.response) {
      const state = db['Order.Order.state']
      add(from,'saga.transition()'+(['CONFIRMED','CANCELLED'].includes(state)?' → emit()':''),
        body.response.state+' を受け、注文を '+state+' に更新。','done',-1)
    } else add(from,'saga.advance()','応答待ちがタイムアウト。状態を進めず次の巡回で再試行。','done')
  }
  return calls
}
{% endverbatim %}
