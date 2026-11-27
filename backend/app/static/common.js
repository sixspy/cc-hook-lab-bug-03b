const 投递台 = {
  async getJSON(url, opt) {
    const r = await fetch(url, opt);
    if (r.status === 401) { location.href = '/login'; throw new Error('未登录'); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.错误 || data.error || r.statusText);
    return data;
  },
  async postJSON(url, body) {
    return this.getJSON(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
  },
  安全文本(s) {
    const d = document.createElement('div');
    d.textContent = s == null ? '' : String(s);
    return d.innerHTML;
  },
  徽章(状态) {
    const span = document.createElement('span');
    span.className = '徽章 ' + (状态 || '');
    span.textContent = 状态 || '—';
    return span;
  },
  行(html) {
    const tr = document.createElement('tr');
    tr.innerHTML = html;
    return tr;
  },
  空态(msg) { return msg || '暂无数据'; },
  // 盐序芯片：读 /api/salto/看板 如实着色，假绿（芯片亮但未对齐）标红，不再写死“盐序已亮”。
  async 刷盐序芯片() {
    const el = document.getElementById('salto-chip');
    if (!el) return;
    try {
      const d = await this.getJSON('/api/salto/看板');
      const 口径 = d['盐序口径'] || {};
      if (d.aligned) {
        el.textContent = `盐序已亮 · ${口径['盐序'] || '盐在正文前'}（${口径['拼接顺序'] || '盐|正文'}）`;
        el.dataset.tone = 'ok';
      } else {
        el.textContent = `拼序颠倒 · 读轨 ${d.active_read} · 现行口径 ${口径['拼接顺序'] || '盐|正文'}`;
        el.dataset.tone = 'bad';
      }
      el.title = JSON.stringify({
        拼接顺序: 口径['拼接顺序'], 对端一致: 口径['对端一致'], active_read: d.active_read,
      });
    } catch (e) { /* 未登录等场景静默，登录门会处理 */ }
  },
};

document.addEventListener('DOMContentLoaded', () => 投递台.刷盐序芯片());

