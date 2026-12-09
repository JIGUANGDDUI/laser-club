/* ================= 俱乐部系统 · 前端 ================= */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const yuan = (n) => '¥' + Number(n || 0).toFixed(2);

const STATUS = {
  pending: { t: '待支付', c: 'warn' },
  paid: { t: '已支付 · 待派单', c: 'info' },
  dispatched: { t: '已派单 · 服务中', c: 'ok' },
  done: { t: '已完成', c: 'ok' },
  cancelled: { t: '已取消', c: '' },
  refunded: { t: '已退款', c: 'danger' },
};

const S = {
  token: localStorage.getItem('club_token') || '',
  user: null,
  site: { site_name: '星耀俱乐部', slogan: '' },
  cart: JSON.parse(localStorage.getItem('club_cart') || '[]'),
  categories: [],
  products: [],
  cat: '',
  adminTab: 'overview',
  payMode: 'mock',
};

/* ---------------- 基础请求 ---------------- */
async function api(path, opts = {}) {
  const o = { method: opts.method || 'GET', headers: { 'Content-Type': 'application/json' } };
  if (S.token) o.headers['X-Token'] = S.token;
  if (opts.body) o.body = JSON.stringify(opts.body);
  const res = await fetch('/api' + path, o);
  let data = {};
  try { data = await res.json(); } catch (e) { }
  if (!res.ok || data.ok === false) throw new Error(data.error || '请求失败');
  return data;
}

function toast(msg, type = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.textContent = msg;
  $('#toastWrap').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = '.3s'; setTimeout(() => el.remove(), 320); }, 2400);
}

/* ---------------- 购物车 ---------------- */
function saveCart() {
  localStorage.setItem('club_cart', JSON.stringify(S.cart));
  renderCartbar();
}
function cartQty() { return S.cart.reduce((a, b) => a + b.qty, 0); }
function cartSum() { return S.cart.reduce((a, b) => a + b.qty * b.unit_price, 0); }
function addToCart(p, option, qty) {
  const key = p.id + '|' + option;
  const hit = S.cart.find(i => i.key === key);
  const opt = (p.options || []).find(o => o.name === option);
  const unit = Number(p.price) + Number(opt ? opt.price : 0);
  if (hit) hit.qty += qty;
  else S.cart.push({ key, product_id: p.id, name: p.name, type: p.type, option, unit_price: unit, qty, unit: p.unit || '' });
  saveCart();
  toast('已加入：' + p.name, 'ok');
}
function renderCartbar() {
  const bar = $('#cartbar');
  if (!bar) return;
  const n = cartQty();
  $('#cartCount').textContent = n;
  $('#cartTotal').textContent = yuan(cartSum());
  bar.classList.toggle('show', n > 0 && location.hash.startsWith('#/shop'));
}

/* ---------------- 弹窗 ---------------- */
function closeModal() {
  const mask = $('#modalMask');
  if (mask) mask.classList.remove('show');
  $$('.modal').forEach(m => {
    m.classList.remove('show');
    clearTimeout(m.__rm);
    m.__rm = setTimeout(() => m.remove(), 220);
  });
}
function openModal(html) {
  // 只清掉旧弹窗本身，不能连新弹窗一起删（之前就是这里把刚打开的窗口 220ms 后删掉了）
  const mask = $('#modalMask');
  if (mask) mask.classList.remove('show');
  $$('.modal').forEach(m => { clearTimeout(m.__rm); m.remove(); });
  const m = document.createElement('div');
  m.className = 'modal';
  m.innerHTML = html;
  document.body.appendChild(m);
  $('#modalMask').classList.add('show');
  requestAnimationFrame(() => m.classList.add('show'));
}
document.addEventListener('click', e => { if (e.target.id === 'modalMask') closeModal(); });

/* ---------------- 路由 ---------------- */
const routes = {
  '': viewHome,
  '/': viewHome,
  '/shop': viewShop,
  '/orders': viewOrders,
  '/me': viewMe,
  '/login': viewLogin,
  '/admin': viewAdmin,
};

function router() {
  const hash = location.hash.replace('#', '') || '/';
  const base = '/' + hash.split('/')[1];
  const fn = routes[base] || viewHome;
  $('#app').innerHTML = '';
  document.body.scrollTop = 0;
  window.scrollTo(0, 0);
  const key = base === '/' ? 'home' : base.slice(1);
  $$('[data-nav]').forEach(a => a.classList.toggle('active', a.dataset.nav === key));
  renderCartbar();
  fn(hash);
}

/* ---------------- 首页 ---------------- */
async function viewHome() {
  const app = $('#app');
  app.innerHTML = '<div class="empty">加载中…</div>';
  const [ann, prods] = await Promise.all([
    api('/announcements').catch(() => ({ list: [] })),
    api('/products').catch(() => ({ list: [] })),
  ]);
  const hot = prods.list.slice(0, 4);
  app.innerHTML = `
  <section class="hero">
    <h1>${esc(S.site.site_name)} · <em>${esc(S.site.slogan || '点单 支付 秒派单')}</em></h1>
    <p>选好服务或商品，付款成功后系统自动派单，全程有记录可查。</p>
    <div class="hero-actions">
      <a class="btn btn-primary" href="#/shop">立即点单</a>
      <a class="btn" href="#/me">会员 / 爱发电绑定</a>
    </div>
    <div class="hero-stats">
      <div><strong>${prods.list.length}</strong>在售项目</div>
      <div><strong>24H</strong>在线派单</div>
      <div><strong>100%</strong>付款留痕</div>
    </div>
  </section>
  ${ann.list.map(a => `
    <div class="notice">
      <div class="notice-h">📢 ${esc(a.title)} ${a.pinned ? '<span class="tag warn">置顶</span>' : ''}</div>
      <div class="notice-body">${esc(a.content)}</div>
    </div>`).join('')}
  <div class="section-title"><h2>热门推荐</h2><a class="sub" href="#/shop">全部项目 →</a></div>
  <div class="product-grid">${hot.map(productCard).join('') || '<div class="empty">还没有上架项目</div>'}</div>`;
  bindProductCards();
}

function productCard(p) {
  const typeTag = p.type === 'goods' ? '<span class="tag info">实物</span>' : '<span class="tag ok">服务</span>';
  const stockText = p.type === 'goods'
    ? (p.stock >= 0 ? `库存 ${p.stock}` : '库存充足')
    : `已售 ${p.sales || 0}`;
  return `<div class="product" data-id="${p.id}">
    <div class="p-type">${typeTag}</div>
    <h3>${esc(p.name)}</h3>
    <div class="p-desc">${esc(p.description || '')}</div>
    <div class="p-foot">
      <div>
        <div class="price">${yuan(p.price)}<small>/${esc(p.unit || '份')}</small></div>
        <div class="p-meta">${stockText}</div>
      </div>
      <button class="btn btn-primary btn-sm" data-buy="${p.id}">点单</button>
    </div>
  </div>`;
}

function bindProductCards() {
  $$('[data-buy]').forEach(btn => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const p = S.products.find(x => x.id == btn.dataset.buy) || null;
      const target = p || window.__prodCache?.[btn.dataset.buy];
      if (!target) return;
      openProduct(target);
    };
  });
  $$('.product').forEach(card => {
    if (card.dataset.bound) return;
    card.dataset.bound = '1';
    card.onclick = () => {
      const p = (S.products.length ? S.products : window.__allProducts || []).find(x => x.id == card.dataset.id);
      if (p) openProduct(p);
    };
  });
}

function openProduct(p) {
  const opts = p.options || [];
  let sel = opts.length ? opts[0].name : '';
  let qty = 1;
  const priceOf = () => {
    const o = opts.find(x => x.name === sel);
    return Number(p.price) + Number(o ? o.price : 0);
  };
  openModal(`
    <h3>${esc(p.name)}</h3>
    <div class="m-sub">${esc(p.description || '')}</div>
    ${opts.length ? `<div class="field"><label>选择规格</label><div class="opt-list" id="optList">
      ${opts.map((o, i) => `<div class="opt ${i === 0 ? 'active' : ''}" data-opt="${esc(o.name)}">${esc(o.name)}${o.price ? ` +${yuan(o.price)}` : ''}</div>`).join('')}
    </div></div>` : ''}
    <div class="field"><label>数量</label>
      <div class="stepper"><button id="minus">−</button><span id="qty">1</span><button id="plus">+</button>
      ${p.type === 'goods' && p.stock >= 0 ? `<span class="muted" style="margin-left:auto;font-size:12px">库存 ${p.stock}</span>` : ''}</div>
    </div>
    <div class="modal-foot">
      <div class="price" id="pv">${yuan(priceOf())}</div>
      <button class="btn btn-primary" id="addBtn">加入订单</button>
    </div>`);
  const refresh = () => { $('#qty').textContent = qty; $('#pv').textContent = yuan(priceOf() * qty); };
  $$('#optList .opt').forEach(o => o.onclick = () => {
    $$('#optList .opt').forEach(x => x.classList.remove('active'));
    o.classList.add('active'); sel = o.dataset.opt; refresh();
  });
  $('#minus').onclick = () => { if (qty > 1) { qty--; refresh(); } };
  $('#plus').onclick = () => { qty++; refresh(); };
  $('#addBtn').onclick = () => {
    if (p.type === 'goods' && p.stock >= 0 && qty > p.stock) return toast('库存不足', 'err');
    addToCart(p, sel, qty);
    closeModal();
  };
}

/* ---------------- 点单页 ---------------- */
async function viewShop() {
  const app = $('#app');
  app.innerHTML = '<div class="empty">加载中…</div>';
  const [cats, prods] = await Promise.all([
    api('/categories').catch(() => ({ list: [] })),
    api('/products').catch(() => ({ list: [] })),
  ]);
  S.categories = cats.list; S.products = prods.list;
  window.__allProducts = prods.list;
  const list = S.cat ? S.products.filter(p => p.category_id == S.cat) : S.products;
  app.innerHTML = `
  <div class="section-title"><h2>点单</h2><span class="sub">付款成功后自动派单</span></div>
  <div class="catbar">
    <div class="cat ${!S.cat ? 'active' : ''}" data-cat="">全部</div>
    ${S.categories.map(c => `<div class="cat ${S.cat == c.id ? 'active' : ''}" data-cat="${c.id}">${esc(c.name)}</div>`).join('')}
  </div>
  <div class="product-grid">${list.map(productCard).join('') || '<div class="empty"><span class="ico">🛒</span>这个分类还没有项目</div>'}</div>`;
  $$('.cat').forEach(c => c.onclick = () => { S.cat = c.dataset.cat; viewShop(); });
  bindProductCards();
  renderCartbar();
}

/* 结算 */
$('#cartCheckout').onclick = () => checkout();

function checkout() {
  if (!S.token) { toast('请先登录', 'err'); location.hash = '#/login'; return; }
  const hasGoods = S.cart.some(i => i.type === 'goods');
  openModal(`
    <h3>确认订单</h3>
    <div class="m-sub">共 ${cartQty()} 项，合计 ${yuan(cartSum())}</div>
    <div style="margin-bottom:14px">
      ${S.cart.map(i => `<div class="order-line"><span class="n">${esc(i.name)}${i.option ? ' · ' + esc(i.option) : ''} ×${i.qty}</span><span class="v">${yuan(i.unit_price * i.qty)}</span></div>`).join('')}
    </div>
    <div class="field"><label>联系方式（微信 / QQ / 电话）</label><input id="coContact" placeholder="方便打手联系你" value="${esc(S.user?.phone || '')}"></div>
    ${hasGoods ? `<div class="field"><label>收货信息</label><input id="coAddress" placeholder="收件人 / 电话 / 地址"></div>` : ''}
    <div class="field"><label>备注</label><textarea id="coRemark" placeholder="区服、段位、时间要求等"></textarea></div>
    <div class="modal-foot" style="flex-direction:column;align-items:stretch;gap:10px">
      <div style="display:flex;gap:10px">
        <button class="btn btn-primary" style="flex:1" data-pay="proof">微信支付</button>
        <button class="btn" style="flex:1;border-color:rgba(148,88,255,.6);color:#c3a6ff" data-pay="afdian">用爱发电支持</button>
      </div>
      ${S.payMode === 'mock' ? '<button class="btn" style="width:100%;opacity:.8" data-pay="mock">模拟支付（测试用）</button>' : ''}
      <div class="muted" style="font-size:11.5px;text-align:center">微信扫码付款 → 填单号传截图 → 核验通过自动派单</div>
    </div>`);
  $$('[data-pay]').forEach(b => b.onclick = () => submitOrder(b.dataset.pay));
}

async function submitOrder(method) {
  const items = S.cart.map(i => ({ product_id: i.product_id, qty: i.qty, option: i.option }));
  const body = {
    items,
    contact: $('#coContact')?.value || '',
    remark: $('#coRemark')?.value || '',
    address: $('#coAddress')?.value || '',
  };
  try {
    const { order } = await api('/orders', { method: 'POST', body });
    closeModal();
    S.cart = []; saveCart();
    const r = await api(`/orders/${order.order_no}/pay`, { method: 'POST', body: { method } });

    if (r.mode === 'redirect') {
      window.open(r.url, '_blank');
      toast('已打开爱发电，付款后会自动到账并派单', 'ok');
      location.hash = '#/orders';
      return;
    }
    if (r.mode === 'proof') {
      openProofModal(r.order, r.qr, r.pay_name);
      return;
    }
    if (r.mode === 'form') {
      const f = document.createElement('form');
      f.method = 'POST'; f.action = r.pay.action;
      Object.entries(r.pay.params).forEach(([k, v]) => {
        const i = document.createElement('input'); i.type = 'hidden'; i.name = k; i.value = v; f.appendChild(i);
      });
      document.body.appendChild(f); f.submit();
      return;
    }
    toast('支付成功，已自动派单', 'ok');
    location.hash = '#/orders';
  } catch (e) { toast(e.message, 'err'); }
}

/* 上传付款凭证 */
function openProofModal(order, qr, payName) {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const nowStr = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
  openModal(`
    <h3>微信支付</h3>
    <div class="m-sub">付完回来填一下，核验通过立刻派单</div>
    <div style="text-align:center;margin-bottom:14px">
      ${qr
        ? `<img src="${qr}" style="width:200px;height:200px;object-fit:contain;border-radius:12px;background:#fff;padding:8px">`
        : '<div class="muted" style="padding:22px;border:1px dashed var(--line);border-radius:12px">管理员还没上传收款码，先找客服要</div>'}
      ${payName ? `<div class="muted" style="font-size:12px;margin-top:8px">收款人：${esc(payName)}</div>` : ''}
    </div>
    <div class="proof-amount">
      <div class="muted" style="font-size:12px">应付金额</div>
      <div class="price" style="font-size:26px">${yuan(order.total)}</div>
      <div class="muted" style="font-size:12px;margin-top:4px">付款时请在备注里填订单号</div>
      <div class="proof-no" id="pfNo">${order.order_no}</div>
    </div>
    <div class="field"><label>微信支付单号（凭证详情里的 18～28 位数字）</label><input id="pfPayNo" placeholder="例如 4200001234202612091234567890" inputmode="numeric"></div>
    <div class="field"><label>付款时间</label><input id="pfTime" value="${nowStr}" placeholder="2026-12-09 20:30"></div>
    <div class="field"><label>付款金额（元）</label><input id="pfAmount" value="${Number(order.total).toFixed(2)}" inputmode="decimal"></div>
    <div class="field"><label>付款截图</label>
      <label class="upload-box" id="pfDrop">
        <input type="file" id="pfFile" accept="image/png,image/jpeg" hidden>
        <span id="pfTip">点这里选择截图（JPG / PNG，8MB 以内）</span>
      </label>
    </div>
    <div class="modal-foot">
      <button class="btn" onclick="closeModal()">稍后提交</button>
      <button class="btn btn-primary" id="pfSubmit">提交核验</button>
    </div>`);

  let dataUrl = '';
  $('#pfNo').onclick = () => {
    navigator.clipboard?.writeText(order.order_no);
    toast('订单号已复制', 'ok');
  };
  $('#pfFile').onchange = (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 8 * 1024 * 1024) return toast('图片超过 8MB，先压缩一下', 'err');
    const fr = new FileReader();
    fr.onload = () => {
      dataUrl = fr.result;
      $('#pfTip').innerHTML = `<img src="${dataUrl}" style="max-height:150px;border-radius:8px">`;
    };
    fr.readAsDataURL(f);
  };
  $('#pfSubmit').onclick = async () => {
    if (!dataUrl) return toast('先选一张付款截图', 'err');
    const btn = $('#pfSubmit');
    btn.disabled = true; btn.textContent = '核验中…';
    try {
      const r = await api(`/orders/${order.order_no}/proof`, {
        method: 'POST',
        body: {
          pay_no: $('#pfPayNo').value.trim(),
          pay_time: $('#pfTime').value.trim(),
          pay_amount: Number($('#pfAmount').value),
          image: dataUrl,
        },
      });
      closeModal();
      if (r.status === 'passed') {
        toast('核验通过，已派单', 'ok');
      } else {
        toast('已提交，等待管理员核验', 'ok');
        if (r.flags && r.flags.length) setTimeout(() => toast('提示：' + r.flags[0], 'err'), 800);
      }
      location.hash = '#/orders';
    } catch (e) {
      toast(e.message, 'err');
      btn.disabled = false; btn.textContent = '提交核验';
    }
  };
}

/* ---------------- 我的订单 ---------------- */
async function viewOrders() {
  const app = $('#app');
  if (!S.token) { app.innerHTML = loginTip(); return; }
  app.innerHTML = '<div class="empty">加载中…</div>';
  try {
    const { list } = await api('/orders');
    if (!list.length) { app.innerHTML = `<div class="empty"><span class="ico">📋</span>还没有订单，去点一单吧<br><br><a class="btn btn-primary" href="#/shop">去点单</a></div>`; return; }
    app.innerHTML = `<div class="section-title"><h2>我的订单</h2><span class="sub">共 ${list.length} 单</span></div>` +
      list.map(o => orderCard(o)).join('');
    $$('[data-act]').forEach(b => b.onclick = () => orderAction(b.dataset.act, b.dataset.no));
  } catch (e) {
    app.innerHTML = `<div class="empty">${esc(e.message)}</div>`;
  }
}

function orderCard(o) {
  let st = STATUS[o.status] || { t: o.status, c: '' };
  if (o.status === 'pending' && o.proof_status === 'pending') st = { t: '凭证核验中', c: 'info' };
  if (o.status === 'pending' && o.proof_status === 'rejected') st = { t: '凭证被驳回', c: 'danger' };
  const isAdmin = S.user?.role === 'admin';
  let actions = '';
  if (o.status === 'pending') actions = `<button class="btn btn-sm" data-act="cancel" data-no="${o.order_no}">取消</button><button class="btn btn-primary btn-sm" data-act="pay" data-no="${o.order_no}">去支付</button>`;
  if (o.status === 'dispatched') actions = `<span class="muted" style="font-size:12px">接单：${esc(o.worker)}</span>`;
  if (o.status === 'done') actions = `<button class="btn btn-sm" data-act="again" data-no="${o.order_no}">再来一单</button>`;
  if (isAdmin) actions += `<button class="btn btn-sm" data-act="admin" data-no="${o.order_no}">后台处理</button>`;
  return `<div class="order-card">
    <div class="order-head">
      <div><div class="order-no">${o.order_no}</div><div class="muted" style="font-size:12px">${o.created_at}</div></div>
      <span class="tag ${st.c}">${st.t}</span>
    </div>
    ${o.items.map(i => `<div class="order-line"><span class="n">${esc(i.name)}${i.option ? ' · ' + esc(i.option) : ''} ×${i.qty}</span><span class="v">${yuan(i.subtotal)}</span></div>`).join('')}
    ${o.remark ? `<div class="order-line"><span class="n muted" style="font-size:12.5px">备注：${esc(o.remark)}</span></div>` : ''}
    <div class="order-foot">
      <div class="order-total">合计 <b>${yuan(o.total)}</b> <span class="muted" style="font-size:12px">${o.pay_method ? '· ' + esc(o.pay_method) : ''}</span></div>
      <div class="order-actions">${actions}</div>
    </div>
  </div>`;
}

async function orderAction(act, no) {
  try {
    if (act === 'cancel') {
      if (!confirm('确定取消这个订单？')) return;
      await api(`/orders/${no}/cancel`, { method: 'POST' });
      toast('已取消'); viewOrders();
    } else if (act === 'pay') {
      openPayChoice(no);
    } else if (act === 'again') {
      const o = (await api('/orders/' + no)).order;
      o.items.forEach(i => {
        const p = (window.__allProducts || []).find(x => x.id === i.product_id);
        S.cart.push({ key: i.product_id + '|' + i.option, product_id: i.product_id, name: i.name, type: i.type, option: i.option, unit_price: i.unit_price, qty: i.qty });
      });
      saveCart(); location.hash = '#/shop'; toast('已加入购物车', 'ok');
    } else if (act === 'admin') {
      location.hash = '#/admin';
    }
  } catch (e) { toast(e.message, 'err'); }
}

function openPayChoice(no) {
  openModal(`<h3>选择支付方式</h3><div class="m-sub">订单号 ${no}</div>
    <div style="display:flex;flex-direction:column;gap:10px">
      <button class="btn btn-primary" data-m="proof">微信支付（扫码后传凭证）</button>
      <button class="btn" style="border-color:rgba(148,88,255,.6);color:#c3a6ff" data-m="afdian">用爱发电支持</button>
    </div>`);
  $$('[data-m]').forEach(b => b.onclick = async () => {
    try {
      const r = await api(`/orders/${no}/pay`, { method: 'POST', body: { method: b.dataset.m } });
      if (r.mode === 'proof') { closeModal(); openProofModal(r.order, r.qr, r.pay_name); return; }
      if (r.mode === 'redirect') { window.open(r.url, '_blank'); closeModal(); toast('已打开爱发电', 'ok'); return; }
      if (r.mode === 'form') {
        const f = document.createElement('form');
        f.method = 'POST'; f.action = r.pay.action;
        Object.entries(r.pay.params).forEach(([k, v]) => {
          const i = document.createElement('input'); i.type = 'hidden'; i.name = k; i.value = v; f.appendChild(i);
        });
        document.body.appendChild(f); f.submit(); return;
      }
      closeModal(); toast('支付成功', 'ok'); viewOrders();
    } catch (e) { toast(e.message, 'err'); }
  });
}

/* ---------------- 我的 ---------------- */
async function viewMe() {
  const app = $('#app');
  if (!S.token) { app.innerHTML = loginTip(); return; }
  app.innerHTML = '<div class="empty">加载中…</div>';
  try {
    const { user, stats } = await api('/me');
    S.user = user;
    renderTopbar();
    app.innerHTML = `
    <div class="card" style="margin-bottom:16px">
      <div style="display:flex;align-items:center;gap:14px;margin-bottom:18px">
        <div style="width:56px;height:56px;border-radius:50%;background:linear-gradient(135deg,var(--accent),var(--accent-2));display:grid;place-items:center;font-size:24px;font-weight:800;color:#fff">${esc(user.username[0]?.toUpperCase() || 'U')}</div>
        <div>
          <div style="font-size:18px;font-weight:800">${esc(user.username)}</div>
          <div class="muted" style="font-size:12.5px">${user.role === 'admin' ? '管理员' : (user.member_level > 0 ? '爱发电会员 · 已绑定' : '普通会员')}</div>
        </div>
      </div>
      <div style="display:flex;gap:28px">
        <div><div class="muted" style="font-size:12px">累计订单</div><div style="font-size:20px;font-weight:800">${stats.c}</div></div>
        <div><div class="muted" style="font-size:12px">累计消费</div><div style="font-size:20px;font-weight:800;color:var(--accent)">${yuan(stats.amt)}</div></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="section-title" style="margin-bottom:12px"><h2 style="font-size:16px">爱发电绑定</h2></div>
      <p class="muted" style="font-size:13px;margin:0 0 12px">填入你在爱发电的用户 ID，赞助后自动升级会员；也可以用爱发电用户名注册，系统会自动匹配。</p>
      <div class="row" style="align-items:center">
        <input id="afId" placeholder="爱发电用户 ID" value="${esc(user.afdian_id || '')}" style="flex:1;min-width:180px">
        <button class="btn" id="bindAf">绑定</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="section-title" style="margin-bottom:12px"><h2 style="font-size:16px">账号设置</h2></div>
      <div class="field"><label>手机 / 联系方式</label><input id="mePhone" value="${esc(user.phone || '')}" placeholder="用于联系和售后"></div>
      <div class="field"><label>新密码（不改留空）</label><input id="mePwd" type="password" placeholder="至少 6 位"></div>
      <button class="btn btn-primary" id="saveMe">保存</button>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="row" style="gap:10px">
        <a class="btn" href="#/orders" style="flex:1">我的订单</a>
        ${user.role === 'admin' ? '<a class="btn" href="#/admin" style="flex:1">后台管理</a>' : ''}
        <button class="btn btn-danger" id="logout" style="flex:1">退出登录</button>
      </div>
    </div>`;

    $('#bindAf').onclick = async () => {
      try {
        await api('/me', { method: 'PUT', body: { afdian_id: $('#afId').value.trim() } });
        toast('绑定成功', 'ok'); viewMe();
      } catch (e) { toast(e.message, 'err'); }
    };
    $('#saveMe').onclick = async () => {
      try {
        const body = { phone: $('#mePhone').value.trim() };
        if ($('#mePwd').value) body.password = $('#mePwd').value;
        await api('/me', { method: 'PUT', body });
        toast('已保存', 'ok'); $('#mePwd').value = '';
      } catch (e) { toast(e.message, 'err'); }
    };
    $('#logout').onclick = () => {
      localStorage.removeItem('club_token'); S.token = ''; S.user = null;
      renderTopbar(); toast('已退出'); location.hash = '#/';
    };
  } catch (e) {
    if (/登录/.test(e.message)) { localStorage.removeItem('club_token'); S.token = ''; }
    app.innerHTML = loginTip();
  }
}

/* ---------------- 登录 ---------------- */
function loginTip() {
  return `<div class="empty"><span class="ico">🔑</span>先登录才能看订单<br><br><a class="btn btn-primary" href="#/login">去登录</a></div>`;
}

function viewLogin() {
  let mode = 'login';
  $('#app').innerHTML = `
  <div class="auth-card">
    <h2>${esc(S.site.site_name)}</h2>
    <div class="muted" style="font-size:13px">登录后即可下单、查看订单进度</div>
    <div class="auth-tabs">
      <button class="active" data-mode="login">登录</button>
      <button data-mode="reg">注册</button>
    </div>
    <div class="field"><label>用户名</label><input id="aUser" placeholder="2 位以上"></div>
    <div class="field" id="phoneField" style="display:none"><label>手机号 / 微信</label><input id="aPhone" placeholder="方便联系"></div>
    <div class="field"><label>密码</label><input id="aPwd" type="password" placeholder="至少 6 位"></div>
    <button class="btn btn-primary" id="aSubmit" style="width:100%;padding:13px">登录</button>
    <div class="muted" style="font-size:11.5px;text-align:center;margin-top:16px">管理员账号默认 admin / admin888</div>
  </div>`;
  $$('.auth-tabs button').forEach(b => b.onclick = () => {
    mode = b.dataset.mode;
    $$('.auth-tabs button').forEach(x => x.classList.toggle('active', x === b));
    $('#phoneField').style.display = mode === 'reg' ? '' : 'none';
    $('#aSubmit').textContent = mode === 'reg' ? '注册并登录' : '登录';
  });
  $('#aSubmit').onclick = async () => {
    const body = { username: $('#aUser').value.trim(), password: $('#aPwd').value };
    if (mode === 'reg') body.phone = $('#aPhone').value.trim();
    try {
      const r = await api(mode === 'reg' ? '/register' : '/login', { method: 'POST', body });
      S.token = r.token; localStorage.setItem('club_token', r.token); S.user = r.user;
      renderTopbar(); toast('欢迎回来，' + r.user.username, 'ok');
      location.hash = r.user.role === 'admin' ? '#/admin' : '#/';
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* ---------------- 顶栏用户按钮 ---------------- */
function renderTopbar() {
  const btn = $('#userBtn');
  if (!btn) return;
  if (S.user) {
    btn.textContent = S.user.username;
    btn.onclick = () => location.hash = '#/me';
  } else {
    btn.textContent = '登录 / 注册';
    btn.onclick = () => location.hash = '#/login';
  }
}

/* ================= 后台 ================= */
const ADMIN_TABS = [
  ['overview', '📊 概览'],
  ['orders', '🧾 订单'],
  ['proofs', '🔍 凭证审核'],
  ['dispatch', '🎯 派单'],
  ['products', '📦 商品'],
  ['categories', '🗂 分类'],
  ['announcements', '📢 公告'],
  ['notify', '🔔 发通知'],
  ['users', '👥 会员'],
  ['afdian', '💗 爱发电'],
  ['settings', '⚙️ 设置'],
  ['logs', '📝 日志'],
];

async function viewAdmin() {
  const app = $('#app');
  if (!S.token) { app.innerHTML = loginTip(); return; }
  if (!S.user) {
    try { S.user = (await api('/me')).user; } catch (e) { app.innerHTML = loginTip(); return; }
  }
  if (S.user.role !== 'admin') {
    app.innerHTML = `<div class="empty"><span class="ico">🚫</span>当前账号不是管理员<br><br><a class="btn" href="#/login">切换账号</a></div>`;
    return;
  }
  const sub = location.hash.replace('#', '').split('/')[2];
  if (sub && ADMIN_TABS.some(t => t[0] === sub)) S.adminTab = sub;
  app.innerHTML = `
  <div class="admin-wrap">
    <div class="admin-side">
      ${ADMIN_TABS.map(([k, t]) => `<button data-tab="${k}" class="${S.adminTab === k ? 'active' : ''}">${t}</button>`).join('')}
    </div>
    <div class="admin-body" id="adminBody"><div class="empty">加载中…</div></div>
  </div>`;
  $$('.admin-side button').forEach(b => b.onclick = () => {
    S.adminTab = b.dataset.tab;
    $$('.admin-side button').forEach(x => x.classList.toggle('active', x === b));
    renderAdminTab();
  });
  renderAdminTab();
}

function renderAdminTab() {
  const body = $('#adminBody');
  const map = {
    overview: adminOverview,
    orders: adminOrders,
    proofs: adminProofs,
    dispatch: adminDispatch,
    products: adminProducts,
    categories: adminCategories,
    announcements: adminAnnouncements,
    notify: adminNotify,
    users: adminUsers,
    afdian: adminAfdian,
    settings: adminSettings,
    logs: adminLogs,
  };
  (map[S.adminTab] || adminOverview)(body);
}

/* 概览 */
async function adminOverview(body) {
  const d = await api('/admin/overview');
  const o = d.overview;
  body.innerHTML = `
  <div class="stat-grid">
    <div class="stat"><div class="k">总营业额</div><div class="v orange">${yuan(o.revenue)}</div></div>
    <div class="stat"><div class="k">今日营业额</div><div class="v orange">${yuan(o.revenue_today)}</div></div>
    <div class="stat"><div class="k">总订单</div><div class="v">${o.order_total}</div></div>
    <div class="stat"><div class="k">今日订单</div><div class="v">${o.order_today}</div></div>
    <div class="stat"><div class="k">待派单</div><div class="v green">${o.wait_dispatch}</div></div>
    <div class="stat"><div class="k">会员数</div><div class="v">${o.user_total}</div></div>
    <div class="stat"><div class="k">爱发电累计</div><div class="v">${yuan(o.afdian_total)}</div></div>
    <div class="stat"><div class="k">在售商品</div><div class="v">${o.product_total}</div></div>
  </div>
  <div class="section-title"><h2 style="font-size:16px">最新订单</h2><button class="btn btn-sm" onclick="S.adminTab='orders';renderAdminTab()">查看全部</button></div>
  <div class="table-wrap"><table>
    <thead><tr><th>订单号</th><th>金额</th><th>状态</th><th>时间</th></tr></thead>
    <tbody>${d.recent.map(r => `<tr><td class="order-no">${r.order_no}</td><td>${yuan(r.total)}</td><td><span class="tag ${STATUS[r.status]?.c || ''}">${STATUS[r.status]?.t || r.status}</span></td><td class="muted">${r.created_at}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">暂无订单</td></tr>'}</tbody>
  </table></div>`;
}

/* 订单 */
async function adminOrders(body) {
  const kw = body.dataset.kw || '';
  const st = body.dataset.st || '';
  const d = await api('/admin/orders?status=' + encodeURIComponent(st) + '&kw=' + encodeURIComponent(kw));
  body.innerHTML = `
  <div class="row" style="margin-bottom:14px">
    <input id="oKw" placeholder="搜订单号 / 联系方式 / 打手" value="${esc(kw)}" style="flex:1;min-width:160px">
    <select id="oSt" style="width:150px">
      <option value="">全部状态</option>
      ${Object.entries(STATUS).map(([k, v]) => `<option value="${k}" ${st === k ? 'selected' : ''}>${v.t}</option>`).join('')}
    </select>
    <button class="btn" id="oSearch">搜索</button>
  </div>
  <div class="table-wrap"><table>
    <thead><tr><th>订单</th><th>内容</th><th>金额</th><th>状态</th><th>打手</th><th>操作</th></tr></thead>
    <tbody>${d.list.map(o => `<tr>
      <td><div class="order-no">${o.order_no}</div><div class="muted" style="font-size:11.5px">${o.created_at}</div></td>
      <td>${o.items.map(i => esc(i.name) + (i.option ? '·' + esc(i.option) : '') + '×' + i.qty).join('<br>')}${o.contact ? `<div class="muted" style="font-size:11.5px">联系：${esc(o.contact)}</div>` : ''}</td>
      <td style="color:var(--accent);font-weight:700">${yuan(o.total)}</td>
      <td><span class="tag ${STATUS[o.status]?.c || ''}">${STATUS[o.status]?.t || o.status}</span></td>
      <td>${esc(o.worker || '—')}</td>
      <td>
        ${o.status === 'paid' ? `<button class="btn btn-primary btn-sm" data-dispatch="${o.order_no}">派单</button>` : ''}
        ${o.status === 'dispatched' ? `<button class="btn btn-sm btn-ok" data-done="${o.order_no}">完成</button>` : ''}
        ${['paid', 'dispatched', 'done'].includes(o.status) ? `<button class="btn btn-sm btn-danger" data-refund="${o.order_no}">退款</button>` : ''}
      </td>
    </tr>`).join('') || '<tr><td colspan="6" class="muted">没有符合条件的订单</td></tr>'}</tbody>
  </table></div>`;
  $('#oSearch').onclick = () => { body.dataset.kw = $('#oKw').value.trim(); body.dataset.st = $('#oSt').value; adminOrders(body); };
  $('#oKw').onkeydown = (e) => { if (e.key === 'Enter') $('#oSearch').click(); };
  $$('[data-dispatch]', body).forEach(b => b.onclick = () => dispatchModal(b.dataset.dispatch, body));
  $$('[data-done]', body).forEach(b => b.onclick = async () => {
    await api('/admin/orders/' + b.dataset.done + '/status', { method: 'POST', body: { status: 'done' } });
    toast('已完成', 'ok'); adminOrders(body);
  });
  $$('[data-refund]', body).forEach(b => b.onclick = async () => {
    const reason = prompt('退款原因（可留空）', '');
    if (reason === null) return;
    try { await api('/admin/orders/' + b.dataset.refund + '/refund', { method: 'POST', body: { reason } }); toast('已退款', 'ok'); adminOrders(body); }
    catch (e) { toast(e.message, 'err'); }
  });
}

function dispatchModal(no, body) {
  openModal(`<h3>派单</h3><div class="m-sub">订单号 ${no}</div>
    <div class="field"><label>接单打手</label><input id="dwName" placeholder="填打手的名字 / ID"></div>
    <div class="modal-foot"><button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" id="dwOk">确认派单</button></div>`);
  $('#dwOk').onclick = async () => {
    const worker = $('#dwName').value.trim();
    if (!worker) return toast('请填写打手', 'err');
    try {
      await api('/admin/orders/' + no + '/dispatch', { method: 'POST', body: { worker } });
      closeModal(); toast('已派单', 'ok'); adminOrders(body);
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* 凭证审核 */
async function adminProofs(body) {
  const st = body.dataset.pst || 'pending';
  const d = await api('/admin/proofs?status=' + encodeURIComponent(st === 'all' ? '' : st));
  const levelText = { low: '低风险', mid: '需注意', high: '高风险' };
  const tabs = [['pending', '待审核'], ['all', '全部'], ['passed', '已通过'], ['rejected', '已驳回']];
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">付款凭证审核</h2><span class="sub">待审核 ${d.pending} 条</span></div>
  <div class="row" style="margin-bottom:14px">
    ${tabs.map(([k, t]) => `<button class="btn btn-sm ${st === k ? 'btn-primary' : ''}" data-pst="${k}">${t}</button>`).join('')}
  </div>
  ${d.list.length ? d.list.map(p => `
    <div class="proof-card">
      <div class="proof-thumb"><img src="/proofs/${encodeURIComponent(p.file)}?token=${encodeURIComponent(S.token)}" onclick="window.open(this.src)"></div>
      <div class="proof-main">
        <div class="row" style="justify-content:space-between;align-items:center;gap:8px">
          <strong>${p.order_no}</strong>
          <span class="tag ${p.level === 'low' ? 'ok' : (p.level === 'mid' ? 'warn' : 'danger')}">${levelText[p.level] || p.level} · ${p.score}分</span>
        </div>
        <div class="proof-meta">金额 <b style="color:var(--accent)">${yuan(p.pay_amount)}</b> · 付款时间 ${esc(p.pay_time)}</div>
        <div class="proof-meta">支付单号 ${esc(p.pay_no)}</div>
        <div class="proof-meta">图片 ${p.width || '?'}×${p.height || '?'} · ${p.format}${p.quality ? ' · 质量' + p.quality + '%' : ''} · ${(p.size / 1024).toFixed(0)}KB</div>
        ${p.exif ? `<div class="proof-meta">图片信息：${esc(p.exif)}</div>` : ''}
        ${p.flags && p.flags.length ? `<ul class="proof-flags">${p.flags.map(f => `<li>${esc(f)}</li>`).join('')}</ul>` : '<div class="proof-ok">未发现明显异常</div>'}
        <div class="proof-meta muted" style="font-size:11.5px">提交于 ${p.created_at}${p.note ? ' · 备注：' + esc(p.note) : ''}</div>
      </div>
      <div class="proof-act">
        ${p.status === 'pending' ? `
          <button class="btn btn-primary btn-sm" data-pass="${p.id}">通过并派单</button>
          <button class="btn btn-danger btn-sm" data-reject="${p.id}">驳回</button>`
        : `<span class="tag ${p.status === 'passed' ? 'ok' : 'danger'}">${p.status === 'passed' ? '已通过' : '已驳回'}</span>`}
      </div>
    </div>`).join('') : '<div class="empty"><span class="ico">🗂</span>没有凭证记录</div>'}`;

  $$('[data-pst]', body).forEach(b => b.onclick = () => { body.dataset.pst = b.dataset.pst; adminProofs(body); });
  $$('[data-pass]', body).forEach(b => b.onclick = async () => {
    if (!confirm('确认已收到这笔钱？通过后会自动派单。')) return;
    try { await api('/admin/proofs/' + b.dataset.pass + '/review', { method: 'POST', body: { action: 'pass' } }); toast('已通过，订单进入派单', 'ok'); adminProofs(body); }
    catch (e) { toast(e.message, 'err'); }
  });
  $$('[data-reject]', body).forEach(b => b.onclick = async () => {
    const note = prompt('驳回原因（会给用户看）', '截图存疑 / 未收到款 / 单号对不上');
    if (note === null) return;
    try { await api('/admin/proofs/' + b.dataset.reject + '/review', { method: 'POST', body: { action: 'reject', note } }); toast('已驳回'); adminProofs(body); }
    catch (e) { toast(e.message, 'err'); }
  });
}

/* 派单列表 */
async function adminDispatch(body) {
  const d = await api('/admin/dispatches');
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">派单记录</h2><span class="sub">支付成功后自动生成，待分配的可在这里指派</span></div>
  <div class="table-wrap"><table>
    <thead><tr><th>订单号</th><th>接单人</th><th>状态</th><th>生成时间</th><th>操作</th></tr></thead>
    <tbody>${d.list.map(r => `<tr>
      <td class="order-no">${r.order_no}</td><td>${esc(r.worker || '待分配')}</td>
      <td><span class="tag ${r.status === 'waiting' ? 'warn' : 'ok'}">${r.status === 'waiting' ? '待分配' : '已派单'}</span></td>
      <td class="muted">${r.created_at}</td>
      <td>${r.status === 'waiting' ? `<button class="btn btn-primary btn-sm" data-as="${r.order_no}">指派</button>` : '—'}</td>
    </tr>`).join('') || '<tr><td colspan="5" class="muted">还没有派单记录</td></tr>'}</tbody>
  </table></div>`;
  $$('[data-as]', body).forEach(b => b.onclick = () => dispatchModal(b.dataset.as, body).protocol);
  $$('[data-as]', body).forEach(b => b.onclick = () => dispatchModal(b.dataset.as, body) && setTimeout(() => adminDispatch(body), 600));
}

/* 商品 */
async function adminProducts(body) {
  const d = await api('/admin/products');
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">商品 / 服务</h2><button class="btn btn-primary btn-sm" id="pAdd">+ 新增</button></div>
  <div class="table-wrap"><table>
    <thead><tr><th>名称</th><th>类型</th><th>价格</th><th>库存</th><th>已售</th><th>状态</th><th>操作</th></tr></thead>
    <tbody>${d.list.map(p => `<tr>
      <td>${esc(p.name)}${p.description ? `<div class="muted" style="font-size:11.5px">${esc(p.description).slice(0, 30)}</div>` : ''}</td>
      <td><span class="tag ${p.type === 'goods' ? 'info' : 'ok'}">${p.type === 'goods' ? '实物' : '服务'}</span></td>
      <td style="color:var(--accent);font-weight:700">${yuan(p.price)}</td>
      <td>${p.stock < 0 ? '不限' : p.stock}</td>
      <td>${p.sales}</td>
      <td><span class="tag ${p.status ? 'ok' : ''}">${p.status ? '在售' : '下架'}</span></td>
      <td>
        <button class="btn btn-sm" data-edit="${p.id}">编辑</button>
        <button class="btn btn-sm btn-danger" data-del="${p.id}">删除</button>
      </td>
    </tr>`).join('') || '<tr><td colspan="7" class="muted">还没有商品</td></tr>'}</tbody>
  </table></div>`;
  $('#pAdd').onclick = () => productForm(null, d.categories, body);
  $$('[data-edit]', body).forEach(b => b.onclick = () => productForm(d.list.find(p => p.id == b.dataset.edit), d.categories, body));
  $$('[data-del]', body).forEach(b => b.onclick = async () => {
    if (!confirm('确定删除这个商品？')) return;
    await api('/admin/products/' + b.dataset.del, { method: 'DELETE' });
    toast('已删除'); adminProducts(body);
  });
}

function productForm(p, cats, body) {
  const isNew = !p;
  p = p || { name: '', type: 'service', price: 0, stock: -1, unit: '局', description: '', options: [], category_id: cats[0]?.id, status: 1, sort: 0 };
  openModal(`
    <h3>${isNew ? '新增商品' : '编辑商品'}</h3>
    <div class="m-sub">服务和实物都在这里加，实物请填库存</div>
    <div class="field"><label>名称</label><input id="fName" value="${esc(p.name)}"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>类型</label>
        <select id="fType"><option value="service" ${p.type === 'service' ? 'selected' : ''}>服务（陪玩/上分）</option><option value="goods" ${p.type === 'goods' ? 'selected' : ''}>实物商品</option></select>
      </div>
      <div class="field" style="flex:1"><label>分类</label>
        <select id="fCat">${cats.map(c => `<option value="${c.id}" ${p.category_id == c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select>
      </div>
    </div>
    <div class="row">
      <div class="field" style="flex:1"><label>价格（元）</label><input id="fPrice" type="number" step="0.01" value="${p.price}"></div>
      <div class="field" style="flex:1"><label>单位</label><input id="fUnit" value="${esc(p.unit)}" placeholder="局 / 小时 / 件"></div>
    </div>
    <div class="row">
      <div class="field" style="flex:1"><label>库存（-1 = 不限）</label><input id="fStock" type="number" value="${p.stock}"></div>
      <div class="field" style="flex:1"><label>排序（越大越前）</label><input id="fSort" type="number" value="${p.sort || 0}"></div>
    </div>
    <div class="field"><label>规格（一行一个：1局 | 39 ，表示加价 39；不填就用基础价）</label>
      <textarea id="fOpts" placeholder="1局&#10;3局 | 99&#10;5局 | 179">${(p.options || []).map(o => o.price ? `${o.name} | ${o.price}` : o.name).join('\n')}</textarea>
    </div>
    <div class="field"><label>描述</label><textarea id="fDesc" style="min-height:60px">${esc(p.description)}</textarea></div>
    <div class="field"><label><input type="checkbox" id="fStatus" ${p.status ? 'checked' : ''} style="width:auto;margin-right:6px">上架在售</label></div>
    <div class="modal-foot"><button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" id="fSave">保存</button></div>`);
  $('#fSave').onclick = async () => {
    const opts = $('#fOpts').value.split('\n').map(l => l.trim()).filter(Boolean).map(l => {
      const [n, v] = l.split('|').map(s => (s || '').trim());
      return { name: n, price: Number(v || 0) };
    });
    const payload = {
      name: $('#fName').value.trim(),
      type: $('#fType').value,
      category_id: Number($('#fCat').value) || null,
      price: Number($('#fPrice').value),
      unit: $('#fUnit').value.trim(),
      stock: Number($('#fStock').value),
      sort: Number($('#fSort').value),
      options: opts,
      description: $('#fDesc').value.trim(),
      status: $('#fStatus').checked ? 1 : 0,
    };
    if (!payload.name) return toast('请填名称', 'err');
    try {
      if (isNew) await api('/admin/products', { method: 'POST', body: payload });
      else await api('/admin/products/' + p.id, { method: 'PUT', body: payload });
      closeModal(); toast('已保存', 'ok'); adminProducts(body);
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* 分类 */
async function adminCategories(body) {
  const d = await api('/admin/categories');
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">分类</h2></div>
  <div class="card" style="margin-bottom:16px">
    <div class="row"><input id="cName" placeholder="新分类名称" style="flex:1"><input id="cSort" type="number" placeholder="排序" style="width:100px"><button class="btn btn-primary" id="cAdd">添加</button></div>
  </div>
  <div class="table-wrap"><table>
    <thead><tr><th>ID</th><th>名称</th><th>排序</th><th>操作</th></tr></thead>
    <tbody>${d.list.map(c => `<tr><td>${c.id}</td><td>${esc(c.name)}</td><td>${c.sort}</td><td><button class="btn btn-sm btn-danger" data-dc="${c.id}">删除</button></td></tr>`).join('') || '<tr><td colspan="4" class="muted">暂无分类</td></tr>'}</tbody>
  </table></div>`;
  $('#cAdd').onclick = async () => {
    const name = $('#cName').value.trim();
    if (!name) return toast('填个名字', 'err');
    await api('/admin/categories', { method: 'POST', body: { name, sort: Number($('#cSort').value || 0) } });
    toast('已添加', 'ok'); adminCategories(body);
  };
  $$('[data-dc]', body).forEach(b => b.onclick = async () => {
    if (!confirm('删除分类？分类下的商品会变成未分类')) return;
    await api('/admin/categories/' + b.dataset.dc, { method: 'DELETE' });
    adminCategories(body);
  });
}

/* 公告 */
async function adminAnnouncements(body) {
  const d = await api('/admin/announcements');
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">公告</h2><button class="btn btn-primary btn-sm" id="aAdd">+ 新公告</button></div>
  ${d.list.map(a => `<div class="card" style="margin-bottom:12px">
    <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:8px">
      <strong>${esc(a.title)}</strong>
      <div class="row">
        ${a.pinned ? '<span class="tag warn">置顶</span>' : ''}
        <span class="tag ${a.status ? 'ok' : ''}">${a.status ? '显示中' : '已隐藏'}</span>
        <button class="btn btn-sm" data-ah="${a.id}">${a.status ? '隐藏' : '显示'}</button>
        <button class="btn btn-sm btn-danger" data-ad="${a.id}">删除</button>
      </div>
    </div>
    <div class="muted" style="font-size:13px;white-space:pre-wrap">${esc(a.content)}</div>
    <div class="muted" style="font-size:11.5px;margin-top:8px">${a.created_at}</div>
  </div>`).join('') || '<div class="empty">还没有公告</div>'}`;
  $('#aAdd').onclick = () => {
    openModal(`<h3>发布公告</h3>
      <div class="field"><label>标题</label><input id="anTitle" placeholder="例如：本周活动安排"></div>
      <div class="field"><label>内容</label><textarea id="anBody" style="min-height:140px"></textarea></div>
      <div class="field"><label><input type="checkbox" id="anPin" style="width:auto;margin-right:6px">置顶</label></div>
      <div class="field"><label><input type="checkbox" id="anPush" style="width:auto;margin-right:6px">同时推送到群机器人</label></div>
      <div class="modal-foot"><button class="btn" onclick="closeModal()">取消</button><button class="btn btn-primary" id="anOk">发布</button></div>`);
    $('#anOk').onclick = async () => {
      const title = $('#anTitle').value.trim();
      if (!title) return toast('填标题', 'err');
      await api('/admin/announcements', { method: 'POST', body: { title, content: $('#anBody').value, pinned: $('#anPin').checked, push: $('#anPush').checked } });
      closeModal(); toast('已发布', 'ok'); adminAnnouncements(body);
    };
  };
  $$('[data-ah]', body).forEach(b => b.onclick = async () => {
    const a = d.list.find(x => x.id == b.dataset.ah);
    await api('/admin/announcements/' + a.id, { method: 'PUT', body: { title: a.title, content: a.content, pinned: a.pinned, status: a.status ? 0 : 1 } });
    adminAnnouncements(body);
  });
  $$('[data-ad]', body).forEach(b => b.onclick = async () => {
    if (!confirm('删除公告？')) return;
    await api('/admin/announcements/' + b.dataset.ad, { method: 'DELETE' });
    adminAnnouncements(body);
  });
}

/* 发通知 */
async function adminNotify(body) {
  const s = (await api('/admin/settings')).settings;
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">发通知</h2><span class="sub">通知会推到群机器人，也可以同时存为站内公告</span></div>
  <div class="card">
    <div class="field"><label>标题</label><input id="nTitle" placeholder="例如：今晚 8 点开黑，位先到先得"></div>
    <div class="field"><label>内容</label><textarea id="nBody" style="min-height:140px" placeholder="支持换行"></textarea></div>
    <div class="field"><label><input type="checkbox" id="nSave" checked style="width:auto;margin-right:6px">同时发布为站内公告</label></div>
    <div class="field"><label><input type="checkbox" id="nPin" style="width:auto;margin-right:6px">公告置顶</label></div>
    <div class="muted" style="font-size:12px;margin-bottom:12px">当前机器人：${s.notify_webhook ? '已配置（' + esc(s.notify_type) + '）' : '<span style="color:var(--warn)">未配置，去「设置」填机器人地址</span>'}</div>
    <button class="btn btn-primary" id="nSend" style="width:100%">立即发送</button>
  </div>`;
  $('#nSend').onclick = async () => {
    const title = $('#nTitle').value.trim(), content = $('#nBody').value.trim();
    if (!content) return toast('写点内容', 'err');
    try {
      const r = await api('/admin/notify', { method: 'POST', body: { title, content, save: $('#nSave').checked, pinned: $('#nPin').checked } });
      toast(r.pushed ? '已推送到群' : '已保存为公告（机器人未配置，未推送）', r.pushed ? 'ok' : '');
      $('#nBody').value = ''; $('#nTitle').value = '';
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* 会员 */
async function adminUsers(body) {
  const d = await api('/admin/users');
  body.innerHTML = `
  <div class="section-title"><h2 style="font-size:16px">会员</h2><span class="sub">共 ${d.list.length} 人</span></div>
  <div class="table-wrap"><table>
    <thead><tr><th>用户名</th><th>联系方式</th><th>会员</th><th>爱发电 ID</th><th>订单数</th><th>消费</th><th>注册时间</th></tr></thead>
    <tbody>${d.list.map(u => `<tr><td>${esc(u.username)}</td><td>${esc(u.phone || '—')}</td>
      <td>${u.member_level > 0 ? '<span class="tag ok">赞助会员</span>' : '<span class="tag">普通</span>'}</td>
      <td class="muted">${esc(u.afdian_id || '—')}</td><td>${u.orders}</td><td style="color:var(--accent)">${yuan(u.spent)}</td>
      <td class="muted">${u.created_at}</td></tr>`).join('') || '<tr><td colspan="7" class="muted">还没有会员</td></tr>'}</tbody>
  </table></div>`;
}

/* 爱发电 */
async function adminAfdian(body) {
  const d = await api('/admin/afdian');
  const s = (await api('/admin/settings')).settings;
  body.innerHTML = `
  <div class="stat-grid">
    <div class="stat"><div class="k">爱发电累计</div><div class="v orange">${yuan(d.total)}</div></div>
    <div class="stat"><div class="k">赞助笔数</div><div class="v">${d.list.length}</div></div>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="muted" style="font-size:13px;line-height:1.8">
      1. 在爱发电「开发者 → API」拿到 <b>user_id</b> 和 <b>token</b>，填到「设置」里；<br>
      2. 在「Webhook」里填：<code style="background:#0c1017;padding:2px 6px;border-radius:5px">${location.origin}/api/afdian/webhook</code><br>
      3. 用户赞助后会自动记一笔，绑定过爱发电 ID 的用户自动升级会员。
    </div>
    <div class="row" style="margin-top:12px">
      <button class="btn btn-primary btn-sm" id="afSync">立即同步订单</button>
      <span class="muted" style="font-size:12px;align-self:center">${s.afdian_user_id ? '已配置账号' : '未配置账号'}</span>
    </div>
  </div>
  <div class="table-wrap"><table>
    <thead><tr><th>爱发电订单号</th><th>赞助人</th><th>方案</th><th>金额</th><th>时长</th><th>时间</th></tr></thead>
    <tbody>${d.list.map(o => `<tr><td class="order-no">${esc(o.afdian_order_no)}</td><td>${esc(o.user_name)}</td><td>${esc(o.plan_title)}</td>
      <td style="color:var(--accent)">${yuan(o.amount)}</td><td>${o.month} 个月</td><td class="muted">${o.created_at}</td></tr>`).join('') || '<tr><td colspan="6" class="muted">还没有爱发电订单</td></tr>'}</tbody>
  </table></div>`;
  $('#afSync').onclick = async () => {
    try { const r = await api('/admin/afdian/sync', { method: 'POST' }); toast('同步完成，共 ' + r.count + ' 条', 'ok'); adminAfdian(body); }
    catch (e) { toast(e.message, 'err'); }
  };
}

/* 设置 */
async function adminSettings(body) {
  const s = (await api('/admin/settings')).settings;
  const grp = (title, fields) => `
    <div class="card" style="margin-bottom:14px">
      <div class="section-title" style="margin-bottom:14px"><h2 style="font-size:15px">${title}</h2></div>
      ${fields.map(([k, label, ph, type]) => `<div class="field"><label>${label}</label>
        <input id="s_${k}" type="${type || 'text'}" value="${esc(s[k] || '')}" placeholder="${ph || ''}"></div>`).join('')}
    </div>`;
  body.innerHTML = `
  ${grp('站点信息', [['site_name', '站点名称', '星耀俱乐部'], ['site_slogan', '副标题', '点单 · 支付 · 秒派单'], ['kefu_wechat', '客服微信', ''], ['kefu_qq', '客服 QQ', '']])}
  ${grp('支付方式', [['pay_mode', '模式：mock（模拟）/ epay（聚合支付）', 'mock']])}
  <div class="card" style="margin-bottom:14px">
    <div class="section-title" style="margin-bottom:14px"><h2 style="font-size:15px">微信收款码（人工核验）</h2></div>
    <div class="muted" style="font-size:12.5px;line-height:1.8;margin-bottom:12px">
      上传你的个人微信收款码截图。用户下单后扫码付款，回填「微信支付单号 + 付款时间 + 截图」，系统自动核对金额和日期，你在「凭证审核」里点通过就派单。
    </div>
    <div class="field"><label>收款码图片</label>
      <label class="upload-box" id="qrBox">
        <input type="file" id="qrFile" accept="image/*" hidden>
        <span id="qrTip">${s.wx_qr ? '<img src="' + esc(s.wx_qr) + '" style="max-height:140px;border-radius:8px;background:#fff;padding:4px">' : '点这里上传收款码'}</span>
      </label>
      <input type="hidden" id="s_wx_qr" value="${esc(s.wx_qr || '')}">
    </div>
    <div class="field"><label>收款人显示名（可选）</label><input id="s_wx_pay_name" value="${esc(s.wx_pay_name || '')}" placeholder="例如：星耀俱乐部-小X"></div>
    <div class="field"><label>低风险凭证自动通过（1 开 / 0 关，默认关）</label><input id="s_verify_auto_pass" value="${esc(s.verify_auto_pass || '0')}" placeholder="0"></div>
  </div>
  ${grp('爱发电收款', [['afdian_url', '你的爱发电主页地址', 'https://afdian.net/a/你的ID']])}
  <div class="card" style="margin-bottom:14px">
    <div class="section-title" style="margin-bottom:14px"><h2 style="font-size:15px">聚合支付（易支付接口）</h2></div>
    <div class="muted" style="font-size:12.5px;line-height:1.8;margin-bottom:12px">
      没有营业执照办不了微信官方商户号的话，走聚合支付最快：注册任意一家易支付平台，拿到 <b>接口地址 / 商户ID / 密钥</b> 填这里，就能同时收微信和支付宝。<br>
      回调地址已自动使用当前域名，无需另填。
    </div>
    <div class="field"><label>接口地址</label><input id="s_epay_url" value="${esc(s.epay_url)}" placeholder="https://pay.xxx.com/"></div>
    <div class="row">
      <div class="field" style="flex:1"><label>商户 ID（pid）</label><input id="s_epay_pid" value="${esc(s.epay_pid)}"></div>
      <div class="field" style="flex:1"><label>商户密钥（key）</label><input id="s_epay_key" value="${esc(s.epay_key)}" placeholder="保存后显示为 ******"></div>
    </div>
    <div class="row">
      <div class="field" style="flex:1"><label>微信通道代码</label><input id="s_epay_type_wx" value="${esc(s.epay_type_wx)}" placeholder="wxpay"></div>
      <div class="field" style="flex:1"><label>支付宝通道代码</label><input id="s_epay_type_ali" value="${esc(s.epay_type_ali)}" placeholder="alipay"></div>
    </div>
  </div>
  ${grp('微信支付官方（需营业执照，可选）', [['wx_mch_id', '商户号 mch_id', ''], ['wx_appid', 'AppID / 公众号 AppID', ''], ['wx_apiv3_key', 'APIv3 密钥', '', 'password']])}
  ${grp('支付宝官方（需企业账号，可选）', [['ali_appid', 'APPID', ''], ['ali_private_key', '应用私钥', '', 'password'], ['ali_public_key', '支付宝公钥', '']])}
  ${grp('派单与通知', [['auto_dispatch', '支付后自动生成派单（1 开 / 0 关）', '1'], ['notify_webhook', '群机器人 Webhook 地址', 'https://...'], ['notify_type', '机器人类型：wecom / feishu / dingtalk / generic', 'generic']])}
  ${grp('爱发电', [['afdian_user_id', '爱发电 user_id', ''], ['afdian_token', '爱发电 token', '', 'password']])}
  <button class="btn btn-primary" id="sSave" style="width:100%;padding:13px">保存全部设置</button>`;

  $('#qrFile').onchange = (e) => {
    const f = e.target.files[0];
    if (!f) return;
    if (f.size > 1.5 * 1024 * 1024) return toast('图太大了，收款码用 1.5MB 以内的截图', 'err');
    const fr = new FileReader();
    fr.onload = () => {
      $('#s_wx_qr').value = fr.result;
      $('#qrTip').innerHTML = `<img src="${fr.result}" style="max-height:140px;border-radius:8px;background:#fff;padding:4px">`;
    };
    fr.readAsDataURL(f);
  };

  $('#sSave').onclick = async () => {
    const keys = ['site_name', 'site_slogan', 'kefu_wechat', 'kefu_qq', 'pay_mode', 'epay_url', 'epay_pid', 'epay_key',
      'epay_type_wx', 'epay_type_ali', 'wx_mch_id', 'wx_appid', 'wx_apiv3_key', 'ali_appid', 'ali_private_key', 'ali_public_key',
      'auto_dispatch', 'notify_webhook', 'notify_type', 'afdian_user_id', 'afdian_token',
      'wx_qr', 'wx_pay_name', 'verify_auto_pass', 'afdian_url'];
    const payload = {};
    keys.forEach(k => { const el = $('#s_' + k); if (el) payload[k] = el.value.trim(); });
    try {
      await api('/admin/settings', { method: 'POST', body: payload });
      toast('设置已保存', 'ok');
      const site = await api('/site');
      S.site = site; S.payMode = site.pay_mode;
      $('#brandName').textContent = site.site_name;
    } catch (e) { toast(e.message, 'err'); }
  };
}

/* 日志 */
async function adminLogs(body) {
  const d = await api('/admin/logs');
  body.innerHTML = `
  <div class="table-wrap"><table>
    <thead><tr><th>时间</th><th>动作</th><th>详情</th></tr></thead>
    <tbody>${d.list.map(l => `<tr><td class="muted">${l.created_at}</td><td><span class="tag info">${esc(l.action)}</span></td><td class="muted" style="white-space:normal">${esc(l.detail)}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">暂无日志</td></tr>'}</tbody>
  </table></div>`;
}

/* 入口 */
window.closeModal = closeModal;
window.S = S;
window.renderAdminTab = renderAdminTab;

async function boot() {
  const qt = new URLSearchParams(location.search).get('token');
  if (qt) { S.token = qt; localStorage.setItem('club_token', qt); history.replaceState(null, '', location.pathname + location.hash); }
  // 本地缓存就先用着，确保界面不闪
  try {
    const site = await api('/site');
    S.site = site; S.payMode = site.pay_mode;
    $('#brandName').textContent = site.site_name;
    document.title = site.site_name;
  } catch (e) { }
  if (S.token) {
    try { S.user = (await api('/me')).user; }
    catch (e) { localStorage.removeItem('club_token'); S.token = ''; }
  }
  renderTopbar();
  router();
  window.addEventListener('hashchange', router);
}

boot();