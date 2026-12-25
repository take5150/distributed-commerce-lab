{% verbatim %}
const $ = s => document.querySelector(s),
  app = $('#app'),
  yen = n => '¥' + Number(n).toLocaleString('ja-JP');
let user = JSON.parse(localStorage.labUser || 'null'),
  timer,
  toastTimer,
  selection = {
    mode: 'orchestration',
    scenario: 'success'
  };

function esc(s) {
  return String(s ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", "&#39;");
}

function note(msg) {
  clearTimeout(toastTimer);
  $('#notice').textContent = msg;
  $('#notice').hidden = false;
  toastTimer = setTimeout(() => $('#notice').hidden = true, 4200);
}

function reset() {
  user = null;
  delete localStorage.labUser;
  delete sessionStorage.orderKey;
}

// 同じオリジンの Gateway に送る。たとえば order/orders は /api/order/orders になる。
async function api(path, method = 'GET', data, key, signal) {
  const headers = {};
  const multipart = data instanceof FormData;
  if (user) headers.Authorization = 'Bearer ' + user.token;
  if (key) headers['Idempotency-Key'] = key;
  if (data && !multipart) headers['Content-Type'] = 'application/json';
  const res = await fetch('/api/' + path, {
    method,
    headers,
    body: multipart ? data : data ? JSON.stringify(data) : undefined,
    signal
  });
  if (res.status === 401) {
    reset();
    location.hash = 'account';
    throw Error('ログインしてください');
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw Object.assign(Error(body?.detail || body?.[0] || JSON.stringify(body) || '通信エラー'), {
    status: res.status
  });
  return body;
}

async function optionalRead(path) {
  const signal = AbortSignal.timeout(1800);
  try {
    return await api(path, 'GET', undefined, undefined, signal);
  } catch (err) {
    if (signal.aborted || err instanceof TypeError || err.status >= 500) return null;
    throw err;
  }
}

function art(p) {
  if (p.image) return `<div class="art"><img alt="商品写真" src="/api/product/images/${encodeURIComponent(p.image)}"></div>`;
  const second = /Atlas|Loop|ノート$/.test(p.name);
  let shape, bg;
  if (p.category === 'PC') {
    bg = second ? '#e6e3ef' : '#e0ebf2';
    shape = `<g transform="translate(12 0)"><rect x="32" y="20" width="152" height="102" rx="7" fill="#253446"/><rect x="37" y="25" width="142" height="90" rx="3" fill="${second ? '#9985ca' : '#70b3ca'}"/><path d="M37 102Q82 32 118 71T179 43V115H37" fill="#fff" opacity=".34"/><path d="M37 84Q83 126 122 76T179 75V115H37" fill="#133a5b" opacity=".55"/><path d="M32 121H184L211 141H5Z" fill="#adbdc9"/><path d="M5 141H211L204 146H12Z" fill="#516477"/><path d="M49 124H167L178 133H38Z" fill="#526173"/><path d="M95 135H121L124 139H92Z" fill="#8195a7"/></g>`;
  } else if (p.category === '衣服') {
    bg = second ? '#f6e7da' : '#e1ebe9';
    shape = `<path d="M94 17 62 28 29 66 58 86 76 68 74 148Q120 154 166 148L164 68 182 86 211 66 178 28 146 17Z" fill="${second ? '#d9734d' : '#397a96'}"/><path d="M94 17Q120 51 146 17Q119 25 94 17" fill="#183243" opacity=".65"/><path d="M88 20Q120 61 152 20M78 66 72 36M162 66 169 36M76 140Q120 146 164 140M127 65H150V87L139 92 127 87Z" fill="none" stroke="white" opacity=".32" stroke-width="2"/>`;
  } else {
    bg = second ? '#e7eddc' : '#f5ecdc';
    shape = `<g transform="rotate(12 120 85)"><rect x="68" y="15" width="104" height="139" rx="6" fill="#21364a"/><rect x="71" y="20" width="97" height="131" rx="4" fill="#fcf8e9"/><rect x="66" y="11" width="104" height="134" rx="4" fill="${second ? '#35735c' : '#df804b'}"/><path d="M76 11V145M86 29H153M86 36H127" stroke="#fff" stroke-width="3" opacity=".7"/><g fill="none" stroke="#fff" stroke-width="2"><circle cx="114" cy="83" r="23"/><circle cx="130" cy="85" r="23"/><circle cx="122" cy="99" r="23"/></g></g>`;
  }
  return `<div class="art" style="--bg:${bg}"><small>${esc(p.category)}</small><svg viewBox="0 0 240 170" aria-hidden="true"><ellipse cx="120" cy="155" rx="82" ry="6" opacity=".06"/>${shape}</svg></div>`;
}
const heading = (label, title) => `<div class="eyebrow">${label}</div><h1>${title}</h1>`;
const options = (pairs, value) => pairs.map(([v, t]) => `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(t)}</option>`).join('');
const controls = () => `<label>Saga 方式<select name="mode">${options([['orchestration', 'Orchestration（注文側で制御）'], ['choreography', 'Choreography（イベント連鎖）']], selection.mode)}</select></label>
<label>模擬決済<select name="scenario">${options([['success', '成功'], ['failure', '失敗'], ['timeout', 'タイムアウト']], selection.scenario)}</select></label>`;
let filters = {};

async function catalog() {
  const hash = location.hash;
  const cats = await api('product/categories');
  const rows = await api('search/search?' + new URLSearchParams(filters));
  if (hash !== location.hash) return;
  app.innerHTML = `<div class="line"><div>${heading('CATALOG', '商品一覧')}</div><span class="muted">${rows.length} 件の商品</span></div>
 <form class="filters" id="search"><input type="search" name="q" aria-label="検索" placeholder="商品名・ブランド・説明で検索" value="${esc(filters.q)}"><select name="category" aria-label="カテゴリ">${options([['', 'すべてのカテゴリ'], ...cats.map(c => [c.name, c.name])], filters.category)}</select><input class="price" name="min" type="number" min="0" placeholder="最低価格" value="${esc(filters.min)}"><input class="price" name="max" type="number" min="0" placeholder="最高価格" value="${esc(filters.max)}"><select name="sort" aria-label="並び順">${options([['', 'おすすめ順'], ['asc', '価格の安い順'], ['desc', '価格の高い順']], filters.sort)}</select><button>検索する</button></form>
 <div class="grid">${rows.map(p => `<a class="card" href="#product/${p.id}">${art(p)}<div class="copy"><small>${esc(p.brand)}</small><h3>${esc(p.name)}</h3><div class="line"><strong>${yen(p.price)}</strong><span class="arrow">↗</span></div></div></a>`).join('')}</div>${rows.length ? '' : '<p>該当商品がありません。検索条件を変えてください。</p>'}`;
}
const attributeRow = `<div class="row">
 <label class="grow">属性名<input name="attributeName"></label>
 <label class="grow">値<input name="attributeValue" maxlength="200"></label>
 <button type="button" class="light" data-remove-attribute>削除</button>
</div>`;
const imageTypes = ['image/png', 'image/jpeg', 'image/webp'];
const imageInput = (required = false) => `<label>商品画像<input name="file" type="file" accept="${imageTypes.join(',')}" aria-describedby="product-image-formats" ${required ? 'required' : ''}></label>
 <p id="product-image-formats" class="muted">PNG・JPEG・WebP（4 MBまで）</p>`;

function imagePayload(file) {
  if (!imageTypes.includes(file.type) || !file.size || file.size > 4000000) {
    throw Error('4 MB以下のPNG・JPEG・WebP画像を選んでください。');
  }
  const data = new FormData();
  data.set('file', file);
  return data;
}

function newProduct() {
  if (!user?.admin) {
    app.innerHTML = '<h1>商品登録</h1><p class="box">商品登録には管理者権限が必要です。</p>';
    return;
  }
  app.innerHTML = `<div class="narrow"><h1>商品登録</h1>
 <form id="product-new" class="box stack">
 <label>商品名<input name="name" maxlength="150" required></label>
 <label>ブランド・出版社<input name="brand" maxlength="80"></label>
 <label>商品説明<textarea name="description" maxlength="1000" rows="3"></textarea></label>
 <label>カテゴリ<input name="category" maxlength="80" required></label>
 <label>価格（円）<input name="price" type="number" min="1" max="100000000" step="1" required></label>
 ${imageInput()}
 <h2>商品属性（任意）</h2>
 <div id="product-attributes">${attributeRow}</div>
 <button type="button" class="light" data-add-attribute>属性を追加</button>
 <p class="form-error" role="alert" hidden></p>
 <button type="submit">商品を登録する</button>
 </form></div>`;
}

function productAttributes(fields) {
  const names = fields.getAll('attributeName'),
    values = fields.getAll('attributeValue');
  const attributes = new Map();
  for (const [index, input] of names.entries()) {
    const name = input.trim(),
      value = values[index].trim();
    if (!name && !value) continue;
    if (!name || !value) throw Error('属性名と値を両方入力してください。');
    if (/[.$]/.test(name)) throw Error('属性名に「.」や「$」は使えません。');
    if (attributes.has(name)) throw Error('同じ属性名が複数あります。');
    attributes.set(name, value);
  }
  return Object.fromEntries(attributes);
}

async function product(id) {
  const [p, stock] = await Promise.all([api('product/products/' + id), optionalRead('inventory/stock?ids=' + id)]);
  const n = stock?.[0]?.available ?? 0;
  app.innerHTML = `<a href="#catalog">← 商品一覧へ</a><section class="detail">${art(p)}<div class="stack">${heading(esc(p.brand || 'PRODUCT'), esc(p.name))}<strong>${yen(p.price)}</strong>
 <p class="description">${esc(p.description)}</p><div>${Object.entries(p.attributes).map(([k, v]) => `<div class="line row"><span class="muted">${esc(k)}</span>${esc(v)}</div>`).join('')}</div><span>${stock === null ? '在庫を取得できません' : `在庫 ${n} 点`}</span>
 ${n && n <= stock[0].low_stock_threshold ? '<div><span class="badge bad">残りわずか</span></div>' : ''}
 <form class="row" id="add"><input type="hidden" name="added_price" value="${p.price}"><input type="hidden" name="id" value="${p.id}"><input class="qty" name="quantity" type="number" min="1" max="${n}" value="1" required><button ${n ? '' : 'disabled'}>カートに追加</button></form></div></section>`;
  if (!user?.admin) return;
  const details = $('.detail .stack');
  details.insertAdjacentHTML('beforeend', `<form id="product-image" class="box stack">
 <h2>${p.image ? '画像を差し替える' : '画像を追加する'}</h2>
 <input type="hidden" name="id" value="${esc(p.id)}">
 ${imageInput(true)}
 <p class="form-error" role="alert" hidden></p>
 <button type="submit">画像をアップロードする</button>
 </form>`);
  if (stock?.length === 0) {
    details.insertAdjacentHTML('beforeend', `<form id="initial-stock" class="box stack">
 <h2>初期在庫</h2>
 <input type="hidden" name="id" value="${esc(p.id)}">
 <label>数量<input name="quantity" type="number" min="1" max="10000000" step="1" value="1" required></label>
 <p class="form-error" role="alert" hidden></p>
 <label>残りわずかと表示する在庫数（点以下）<input name="low_stock_threshold" type="number" min="0" max="10000000" value="5" required></label>
 <button type="submit">初期在庫を登録する</button>
 </form>`);
  }
}

const delivery = {standard: '通常配送', express: '速達'};
const payment = {card: 'クレジットカード', wallet: '電子マネー'};
const addressFields = `
 <label>宛名（任意）<input name="recipient" autocomplete="off" maxlength="80" placeholder="架空の氏名"></label>
 <label>郵便番号（任意）<input name="postal_code" autocomplete="off" maxlength="8" pattern="[0-9]{3}-?[0-9]{4}" placeholder="123-4567"></label>
 <label>配送先住所<input name="address" autocomplete="off" required maxlength="300" placeholder="検証用の架空住所を入力"></label>`;
const destination = a => [a.recipient && a.recipient + ' 様', a.postal_code && '〒' + a.postal_code, a.address].filter(Boolean).join('　');

async function cart(checkout) {
  const {
    items,
    added_prices,
    ttl
  } = await api('cart/cart');
  const rows = Object.keys(items).length ? await api('product/products?ids=' + encodeURIComponent(Object.keys(items).join(','))) : [];
  const total = rows.reduce((sum, p) => sum + p.price * items[p.id], 0);
  const missing = Object.keys(items).filter(id => !rows.some(p => p.id === id));
  app.innerHTML = heading(checkout ? 'CHECKOUT' : 'CART', checkout ? '注文確認' : 'カート') + `<div class="box">${rows.map(p => `<div class="row"><div class="grow"><b>${esc(p.name)}</b><br>単価 ${yen(p.price)}
 ${added_prices[p.id] && added_prices[p.id] !== p.price ? `<span class="badge bad">追加時の価格 ${yen(added_prices[p.id])}</span>` : ''}</div>${checkout ? items[p.id] + ' 点' : `<input type="number" min="1" max="999" value="${items[p.id]}" class="qty" data-qty="${p.id}" aria-label="数量"><button class="light" data-remove="${p.id}">削除</button>`}<strong>${yen(items[p.id] * p.price)}</strong></div>`).join('') || (missing.length ? '' : 'カートは空です。<a href="#catalog">商品を選ぶ</a>')}
 ${missing.map(id => `<div class="row">販売終了商品 <button class="light" data-remove="${esc(id)}">削除</button></div>`).join('')}
 ${rows.length ? `<div class="line row"><span>商品小計</span><strong>${yen(total)}</strong></div><p class="muted">有効期限まで約 ${Math.ceil(ttl / 60)} 分</p>` : ''}</div>`;
  if (missing.length || rows.length > 50) {
    app.innerHTML += '<p>販売終了商品を削除し、50品目以内にしてください。</p>';
    return;
  }
  if (!rows.length) return;
  if (!checkout) {
    app.innerHTML += '<a class="btn" href="#checkout">注文確認へ →</a>';
    return;
  }
  const [addresses, {shipping_fees, payment_methods}] = await Promise.all([api('user/addresses'), api('order/options')]);
  app.innerHTML += `<form id="checkout" class="box stack">
 <h2>お届け先</h2>
 ${addresses.length ? `<label>登録済みの配送先<select id="saved">${options([...addresses.map((a, i) => [i, destination(a)]), ['', '新しい配送先']])}</select></label>` : ''}
 ${addressFields}
 <h2>配送とお支払い</h2>
 <label>配送方法<select name="shipping_method">${options(Object.entries(shipping_fees).map(([key, fee]) => [key, delivery[key] + '　' + (fee ? yen(fee) : '無料')]))}</select></label>
 <label>お支払い方法（模擬）<select name="payment_method">${options(payment_methods.map(key => [key, payment[key]]))}</select></label>
 <details><summary>実験設定</summary>${controls()}</details>
 <div class="line">送料<span id="fee"></span></div>
 <div class="line">お支払い合計<strong id="total" aria-live="polite"></strong></div>
 <p class="form-error" role="alert" hidden></p><button>注文を送信する</button></form>`;
  const form = $('#checkout');
  if (addresses.length) {
    const saved = $('#saved');
    saved.onchange = () => {
      const row = addresses[saved.value];
      for (const key of ['recipient', 'postal_code', 'address']) form.elements[key].value = row?.[key] || '';
    };
    saved.onchange();
  }
  const method = form.elements.shipping_method;
  method.onchange = () => {
    const fee = shipping_fees[method.value];
    $('#fee').textContent = yen(fee);
    $('#total').textContent = yen(total + fee);
    form.dataset.total = total + fee;
  };
  method.onchange();
  form.dataset.items = JSON.stringify(items);
}
const states = {
  CREATED: '受付済み',
  HELD: '在庫引当済み',
  PAYING: '決済中',
  PAID: '決済成功',
  VOIDING: '決済取消中',
  RELEASING: '在庫返却中',
  CONFIRMED: '注文確定',
  COMPLETED: '配送準備中',
  SHIPPING: '発送済み',
  CANCELLED: 'キャンセル',
  REGISTERED: '配送登録済み',
  SHIPPED: '発送済み',
  DELIVERED: '配達完了'
};
const badge = s => `<span class="badge ${s === 'CANCELLED' ? 'bad' : ''}">${states[s] || esc(s)}</span>`;

function shipmentAction(id, status) {
  if (status === 'REGISTERED') return `<button data-ship="${esc(id)}" data-status="SHIPPED">発送する</button>`;
  if (status === 'SHIPPED') return `<button data-ship="${esc(id)}" data-status="DELIVERED">配達完了を記録</button>`;
  return '';
}

async function manageShipping() {
  if (!user.admin) {
    app.innerHTML = '<div class="box">配送管理には管理者権限が必要です。</div>';
    return;
  }
  const rows = await api('shipping/shipments/manage');
  app.innerHTML = `<div class="line"><h1>配送管理</h1><button class="light" data-retry>一覧を更新</button></div>`;
  for (const [status, title, empty] of [['REGISTERED', '発送待ち', '発送待ちの注文はありません。'], ['SHIPPED', '配達待ち', '配達待ちの注文はありません。']]) {
    const entries = rows.filter(row => row.status === status);
    app.innerHTML += `<section class="box"><h2>${title}</h2>${entries.map(row => `<div class="row">
 <div class="grow shipment-id">${esc(delivery[row.shipping_method || 'standard'])}　注文ID ${esc(row.id)}<br>
 ${row.tracking_number ? '追跡番号 ' + esc(row.tracking_number) + '<br>' : ''}<small>${new Date(row.at).toLocaleString('ja-JP')}</small></div>
 ${shipmentAction(row.id, row.status)}</div>`).join('') || `<p>${empty}</p>`}</section>`;
  }
}

async function orders(id) {
  const rows = id ? [await api('order/orders/' + id)] : await api('order/orders');
  let html = heading('ORDERS', id ? '注文詳細・配送状況' : '注文履歴');
  const ships = rows.length ? await optionalRead('shipping/shipments?ids=' + rows.map(r => r.id).join(',')) : [];
  if (ships === null) html += '<p>配送状況を取得できません。</p>';
  for (const r of rows) {
    const ship = ships?.find(s => s.id === r.id);
    html += `<section class="box"><div class="line"><small>${new Date(r.created).toLocaleString('ja-JP')}　#${r.id.slice(0, 8)}</small>${badge(ship?.status || r.state)}</div><div class="row"><b class="grow">${r.items.map(i => esc(i.name) + ' × ' + i.quantity).join('、')}</b><strong>${yen(r.total)}</strong></div><div class="line"><small>${r.mode} / ${r.scenario} / ${r.state}</small>${!id ? `<a href="#orders/${r.id}">詳細・配送状況 →</a>` : ''}</div>`;
    if (id) {
      html += `<div class="receipt">
        ${r.items.map(i => `<div class="line"><span>${i.brand && !i.name.startsWith(i.brand) ? esc(i.brand) + ' / ' : ''}${esc(i.name)}　${yen(i.price)} × ${i.quantity}</span><b>${yen(i.price * i.quantity)}</b></div>`).join('')}
        <div class="line">商品小計<span>${yen(r.total - r.shipping_fee)}</span></div>
        <div class="line">${esc(delivery[r.shipping_method])}の送料<span>${yen(r.shipping_fee)}</span></div>
        <div class="line">${esc(payment[r.payment_method])}（模擬）<strong>${yen(r.total)}</strong></div>
      </div><p>配送先　${esc(destination(r))}</p>`;
      if (ship?.tracking_number) html += `<p>追跡番号　${esc(ship.tracking_number)}</p>`;
      if (['CREATED', 'HELD'].includes(r.state)) html += `<button class="danger" data-cancel="${id}">注文を取り消す</button>`;
      if (ship) {
        const detail = await optionalRead('shipping/shipments/' + id);
        if (detail) {
          html += '<h2>配送履歴</h2>' + detail.history.map(h => `<div class="row">${badge(h.status)} ${new Date(h.at).toLocaleString('ja-JP')}</div>`).join('');
          if (user.admin) html += shipmentAction(id, detail.status);
        } else html += '<p>配送履歴を取得できません。</p>';
      } else if (ships !== null && r.state !== 'CANCELLED') html += '<p>処理中です。自動で更新します。</p>';
    }
    html += '</section>';
  }
  app.innerHTML = html + (rows.length ? '' : '<div class="box">注文はまだありません。</div>');
  if (rows.some(r => !['CANCELLED', 'SHIPPING', 'COMPLETED'].includes(r.state))) timer = setTimeout(render, 1500);
}

async function account() {
  const addresses = user ? await api('user/addresses') : [];
  app.innerHTML = `<div class="narrow">${heading('ACCOUNT', user ? esc(user.username) : 'ログイン')}${user ? `<div class="box stack"><h2>配送先</h2>
 ${addresses.map(a => `<div class="row"><span class="grow">${esc(destination(a))}</span><button class="light" data-delete-address="${a.id}">削除</button></div>`).join('')}
 <form id="address" class="stack">${addressFields}<button>配送先を登録</button></form><button class="light" data-logout>ログアウト</button></div>` : `<form class="box stack" id="login"><label>ユーザー名<input name="username" autocomplete="username" required></label><label>パスワード<input type="password" name="password" autocomplete="current-password" minlength="8" required></label><button value="login">ログイン</button><button value="register" class="light">新規登録して始める</button></form>`}</div>`;
}

async function lab() {
  app.innerHTML = heading('EXPERIMENTS', '障害検証') + `<form class="box stack" id="experiment"><p>次の注文で使う条件を選びます。失敗・タイムアウト時は決済を取り消し、引当在庫を戻します。</p>${controls()}<button>条件を適用して商品を選ぶ</button></form>
 <div class="box"><h2>観測ツール</h2><div class="row"><a href="#flow">システム全体図 →</a><a href="http://localhost:3005/d/commerce" target="_blank">Grafana ↗</a><a href="http://localhost:16686" target="_blank">Jaeger ↗</a><a href="/graphql" target="_blank">GraphQL ↗</a></div></div>`;
  if (user.admin) {
    const rows = await api('product/products');
    app.innerHTML += `<form id="stock" class="box stack"><h2>在庫補充</h2><select name="id">${options(rows.map(r => [r.id, r.name]))}</select><input name="quantity" type="number" min="1" value="1"><button>補充する</button></form>`;
  }
}

async function render() {
  clearTimeout(timer);
  const [page, id] = location.hash.slice(1).split('/');
  $('#account').textContent = user ? user.username : 'ログイン';
  $('nav a[href="#product-new"]').hidden = !user?.admin;
  $('nav a[href="#shipping"]').hidden = !user?.admin;
  $('nav a[href="#databases"]').hidden = !user?.admin;
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('active', a.hash === '#' + (page || 'catalog')));
  app.hidden = page === 'flow';
  $('#flow').hidden = !app.hidden;
  if (app.hidden) {
    showFlow();
    return;
  }
  hideFlow();
  try {
    if (page === "databases") {
      await databases();
      return;
    }
    if (page === 'product-new') {
      newProduct();
      return;
    }
    if (!user && ['cart', 'checkout', 'orders', 'shipping', 'lab'].includes(page)) {
      account();
      return;
    }
    $('#count').textContent = user ? Object.values((await api('cart/cart')).items).reduce((a, b) => a + b, 0) : 0;
    if (page === 'product') await product(id);else if (page === 'account') await account();else if (page === 'cart' || page === 'checkout') await cart(page === 'checkout');else if (page === 'orders') await orders(id);else if (page === 'shipping') await manageShipping();else if (page === 'lab') await lab();else await catalog();
  } catch (e) {
    app.innerHTML = '<div class="box">' + esc(e.message) + '　<button data-retry>再試行</button></div>';
  }
}

// #app が中のフォームの submit をまとめて受け取り、フォーム ID で処理を選ぶ。
app.onsubmit = async e => {
  e.preventDefault();
  const f = e.target,
    fields = new FormData(f),
    d = Object.fromEntries(fields),
    button = e.submitter;
  const error = f.querySelector('.form-error');
  if (button?.disabled) return;
  if (button) button.disabled = true;
  if (error) error.hidden = true;
  try {
    switch (f.getAttribute('id')) {
      case 'search':
        filters = d;
        await render();
        break;
      case 'login':
        user = await api('user/' + (button?.value || 'login'), 'POST', d);
        localStorage.labUser = JSON.stringify(user);
        if (location.hash.split("/")[0] === "#databases") {
          await render();
          break;
        }
        location.hash = 'catalog';
        break;
      case 'address':
        await api('user/addresses', 'POST', d);
        await render();
        note('配送先を登録しました');
        break;
      case 'experiment':
        selection = d;
        location.hash = 'catalog';
        break;
      case 'stock':
        await api('inventory/stock', 'PATCH', d);
        note('在庫を補充しました');
        break;
      case 'product-new': {
        const name = d.name.trim(),
          category = d.category.trim();
        if (!name || !category) throw Error('商品名とカテゴリを入力してください。');
        const image = d.file.name ? imagePayload(d.file) : null;
        const p = await api('product/products', 'POST', {
          name,
          category,
          brand: d.brand,
          description: d.description,
          price: Number(d.price),
          attributes: productAttributes(fields)
        });
        try {
          if (image) await api('product/products/' + encodeURIComponent(p.id) + '/image', 'POST', image);
          note(image ? '商品と画像を登録しました' : '商品を登録しました');
        } catch (err) {
          note('商品は登録済みです。商品詳細から画像を再度アップロードしてください。');
        }
        if (f.isConnected && location.hash === '#product-new') location.hash = 'product/' + encodeURIComponent(p.id);
        break;
      }
      case 'product-image':
        await api('product/products/' + encodeURIComponent(d.id) + '/image', 'POST', imagePayload(d.file));
        note('画像をアップロードしました');
        if (f.isConnected) await render();
        break;
      case 'initial-stock':
        await api('inventory/stock', 'POST', {
          id: d.id,
          low_stock_threshold: Number(d.low_stock_threshold),
          quantity: Number(d.quantity)
        });
        note('初期在庫を登録しました');
        if (f.isConnected) await render();
        break;
      case 'add':
        if (!user) {
          location.hash = 'account';
          break;
        }
        await api('cart/cart', 'POST', {...d, added_price: Number(d.added_price)});
        location.hash = 'cart';
        break;
      case 'checkout': {
        const body = {
          ...d,
          expected_total: Number(f.dataset.total),
          items: JSON.parse(f.dataset.items)
        };

        // 同じ内容で再送するときは同じキーを使い、Order が既存の注文を返せるようにする。
        const fingerprint = JSON.stringify(body);
        let request = JSON.parse(sessionStorage.orderKey || 'null');
        if (request?.fingerprint !== fingerprint) request = {
          fingerprint,
          key: crypto.randomUUID ? crypto.randomUUID() : Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')
        };
        sessionStorage.orderKey = JSON.stringify(request);

        // 注文受付を待ってからカートを空にし、返された注文 ID で詳細画面を開く。
        const row = await api('order/orders', 'POST', body, request.key);
        await api('cart/cart', 'DELETE');
        delete sessionStorage.orderKey;
        location.hash = 'orders/' + row.id;
        break;
      }
    }
  } catch (err) {
    if (error) {
      error.textContent = err.message;
      error.hidden = false;
    } else note(err.message);
  } finally {
    if (button) button.disabled = false;
  }
};

app.onchange = async e => {
  if (!e.target.dataset.qty) return;
  try {
    await api('cart/cart', 'PUT', {
      id: e.target.dataset.qty,
      quantity: e.target.value
    });
    await render();
  } catch (err) {
    note(err.message);
  }
};

app.onclick = async e => {
  const b = e.target.closest('button');
  if (b?.hasAttribute('data-add-attribute')) {
    const rows = $('#product-attributes');
    rows.insertAdjacentHTML('beforeend', attributeRow);
    rows.lastElementChild.querySelector('input').focus();
    return;
  }
  if (b?.hasAttribute('data-remove-attribute')) {
    b.closest('.row').remove();
    return;
  }
  if (!b || b.closest('form')) return;
  const d = b.dataset;
  try {
    if ('logout' in d) {
      reset();
      location.hash = 'catalog';
      return;
    }
    if (d.deleteAddress) await api('user/addresses/' + d.deleteAddress, 'DELETE');
    if (d.remove) await api('cart/cart', 'DELETE', {
      id: d.remove
    });
    if (d.cancel) await api('order/orders/' + d.cancel, 'DELETE');
    if (d.ship) {
      b.disabled = true;
      await api('shipping/shipments/' + d.ship, 'PATCH', {
        status: d.status
      });
      note(d.status === 'SHIPPED' ? '発送を記録しました' : '配達完了を記録しました');
    }
    await render();
  } catch (err) {
    note(err.message);
  } finally {
    b.disabled = false;
  }
};

window.onhashchange = () => {
  window.scrollTo(0, 0);
  render();
};
render();
{% endverbatim %}
