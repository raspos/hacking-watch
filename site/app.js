/* Hacking워치 화면. 데이터: data/dashboard.json, data/news.json (pipeline/build.py 가 생성) */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var D = null, NEWS = [], INC = {}, state = { sort: 'disclosed_on', dir: -1, tlFilter: 'all', tlShow: 12, newsType: '', newsShow: 15 };
  var VER = { '공식 확인': 'v1', '복수 출처 확인': 'v2', '단일 출처 보도': 'v3', '확인 중': 'v4' };
  var VER_SHORT = { '공식 확인': '공식', '복수 출처 확인': '복수 출처', '단일 출처 보도': '단일 출처', '확인 중': '확인 중' };
  var OPEN = { '조사 중': 1, '피해 확인': 1 };

  // ── theme ──
  var root = document.documentElement;
  try { var t = localStorage.getItem('hw-theme'); if (t) root.dataset.theme = t; } catch (e) {}
  $('#theme').addEventListener('click', function () {
    var next = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next; try { localStorage.setItem('hw-theme', next); } catch (e) {}
  });

  // ── format ──
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function num(n) { return Number(n).toLocaleString('ko-KR'); }
  function cur(inc, k) { var v = inc.damage[k]; return v ? v.current : null; }
  function approx(inc, k) { var v = inc.damage[k]; if (!v || !v.history || !v.history.length) return false; return !!v.history[v.history.length - 1].approx; }
  function won(n) {
    if (n < 0) return '-' + won(-n);
    if (n >= 1e8) { var e = n / 1e8; return (e >= 100 ? Math.round(e).toLocaleString('ko-KR') : (Math.round(e * 10) / 10)) + '억원'; }
    if (n >= 1e4) return Math.round(n / 1e4).toLocaleString('ko-KR') + '만원';
    return num(n) + '원';
  }
  function big(n) { // 명·건 큰 수 줄여 쓰기(타일용)
    if (n >= 1e4) { var m = n / 1e4; return { v: (m >= 100 ? Math.round(m).toLocaleString('ko-KR') : Math.round(m * 10) / 10), u: '만' }; }
    return { v: num(n), u: '' };
  }
  var BASIS = { occurred: '발생', detected: '인지', reported: '신고' };
  function basisMark(i) { return i.date_basis && i.date_basis !== 'disclosed' ? '<span class="na" title="공개일 미상, ' + BASIS[i.date_basis] + '일 기준"> ' + BASIS[i.date_basis] + '</span>' : ''; }
  function val(inc, k, unit) {
    var v = cur(inc, k);
    if (v == null) return (inc.no_leak && k !== 'money_krw') ? '<span class="na">유출 없음</span>' : '<span class="na">–</span>';
    var s = k === 'money_krw' ? won(v) : num(v) + (unit || '');
    return (approx(inc, k) ? '약 ' : '') + s;
  }
  function bp(i) { return i.breach_point && i.breach_point !== '공개 안 됨' ? i.breach_point : ''; }
  function d(s) { return s ? s.slice(0, 10) : ''; }
  function dShort(s) { if (!s) return ''; var p = s.slice(0, 10).split('-'); return p[0].slice(2) + '.' + p[1] + '.' + (p[2] || ''); }
  function daysBetween(a, b) { return Math.round((new Date(b) - new Date(a)) / 864e5); }

  // ── tooltip ──
  var tip = $('#tip');
  function showTip(ev, html) { tip.innerHTML = html; tip.hidden = false; moveTip(ev); }
  function moveTip(ev) { var x = ev.clientX + 12, y = ev.clientY + 12; if (x + 270 > innerWidth) x = ev.clientX - 270; tip.style.left = x + 'px'; tip.style.top = y + 'px'; }
  function hideTip() { tip.hidden = true; }
  document.addEventListener('mousemove', function (e) { var h = e.target.closest && e.target.closest('[data-tip]'); if (h) showTip(e, h.getAttribute('data-tip')); else if (!tip.hidden) hideTip(); });
  document.addEventListener('focusin', function (e) { var h = e.target.closest && e.target.closest('[data-tip]'); if (h) { var r = h.getBoundingClientRect(); showTip({ clientX: r.right, clientY: r.top }, h.getAttribute('data-tip')); } });
  document.addEventListener('focusout', hideTip);

  // ── KPI ──
  function renderKPI() {
    var k = D.kpi, p = big(k.people_year);
    var tiles = [
      ['올해 확인된 해킹·침해사고', k.incidents_year, '건', 'Hacking워치 집계 · ' + k.year + '년 공개분', true],
      ['피해 기업 수', k.companies_year, '곳', k.year + '년'],
      ['확인된 개인정보 유출 인원', p.v, p.u + '명', '공식·복수 출처 ' + k.people_known_n + '건 합계'],
      ['확인된 금전적 피해액', k.money_known_n ? won(k.money_year) : '–', '', k.money_known_n ? '공식·복수 출처 ' + k.money_known_n + '건 합계' : '공개된 피해액 없음'],
      ['최근 30일 신규 사고', k.recent30, '건', ''],
      ['조사 진행 중인 사고', k.open, '건', '조사 중·피해 확인 단계'],
      ['마지막 사고 공개 이후', k.days_since_last == null ? '–' : k.days_since_last, '일', k.last_disclosed ? dShort(k.last_disclosed) + ' 공개' : '', k.days_since_last != null && k.days_since_last <= 3],
      ['당국 집계 유출 정보', k.official && k.official.records ? big(k.official.records).v : '–', k.official && k.official.records ? big(k.official.records).u + '건' : '', k.official ? '금융위 · ' + dShort(k.official.period_start) + '~' + dShort(k.official.period_end) : '']
    ];
    $('#kpis').innerHTML = tiles.map(function (t) {
      return '<div class="kpi' + (t[4] ? ' alert' : '') + '"><div class="l">' + esc(t[0]) + '</div><div class="v">' + esc(t[1]) + (t[2] ? '<small>' + esc(t[2]) + '</small>' : '') + '</div><div class="s">' + esc(t[3]) + '</div></div>';
    }).join('');
    var o = k.official;
    if (o) {
      var named = D.incidents.filter(function (i) { return i.disclosed_on && i.disclosed_on >= o.period_start && i.disclosed_on <= o.period_end; });
      var namedCo = {}; named.forEach(function (i) { namedCo[i.company] = 1; });
      var nc = Object.keys(namedCo).length;
      $('#official').innerHTML = '<span class="tag">공식 집계</span><span>' + esc(o.agency) + ' ' + dShort(o.published) + ' · ' + dShort(o.period_start) + '~' + dShort(o.period_end) + '</span>' +
        '<span><b>' + o.companies + '</b>개사 <b>' + o.incidents + '</b>건 · 유출 약 <b>' + num(o.records) + '</b>건 · 자금 탈취 약 <b>' + won(o.money_krw) + '</b></span>' +
        '<span class="tag">자체 집계</span><span>같은 기간 회사명이 공개된 사고 <b>' + nc + '</b>곳 · 회사명 미공개 <b>' + Math.max(0, o.companies - nc) + '</b>곳 이상</span>' +
        ' <a href="' + esc(o.source.url) + '" target="_blank" rel="noopener">출처</a>';
    }
    $('#stamp').innerHTML = '<span class="dot"></span>업데이트 ' + esc(D.generated.replace('T', ' ').slice(0, 16)) + ' KST · 사고 ' + D.incidents.length + '건 · 기업 ' + Object.keys(INC_CO).length + '곳';
  }
  var INC_CO = {}, TODAY = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);

  // ── timeline ──
  function events() {
    var ev = [];
    D.incidents.forEach(function (i) {
      if (i.disclosed_on) ev.push({ date: i.disclosed_on, kind: 'new', label: i.date_basis && i.date_basis !== 'disclosed' ? '신규 사고(' + BASIS[i.date_basis] + '일 기준)' : '신규 사고', inc: i, text: i.title });
      ['people', 'records', 'money_krw'].forEach(function (k) {
        var h = (i.damage[k] || {}).history || [];
        for (var n = 1; n < h.length; n++) {
          var unit = k === 'people' ? '명' : k === 'records' ? '건' : '';
          var fmt = function (x) { return k === 'money_krw' ? won(x) : num(x) + unit; };
          ev.push({ date: h[n].date, kind: 'chg', label: h[n].kind === '추가 피해' ? '추가 피해' : '피해 규모 변경', inc: i, text: fmt(h[n - 1].value) + ' → ' + fmt(h[n].value) + (h[n].note ? ' · ' + h[n].note : '') });
        }
      });
      (i.authority || []).forEach(function (a) { if (a.date && a.date.length >= 10 && a.date <= TODAY) ev.push({ date: a.date, kind: 'auth', label: '당국 조치', inc: i, text: a.agency + ' — ' + a.action }); });
    });
    ev.sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : (a.kind === 'new' ? -1 : 1); });
    return ev;
  }
  function renderTL() {
    var ev = events().filter(function (e) { return state.tlFilter === 'all' || (state.tlFilter === 'new' ? e.kind === 'new' : e.kind !== 'new'); });
    $('#tl').innerHTML = ev.slice(0, state.tlShow).map(function (e) {
      var i = e.inc;
      var meta = e.kind === 'new' ? '<div class="meta">' + (cur(i, 'people') != null || i.no_leak ? '<span>유출 <b>' + val(i, 'people', '명') + '</b></span>' : '') + (cur(i, 'records') != null ? '<span>건수 <b>' + val(i, 'records', '건') + '</b></span>' : '') + (cur(i, 'money_krw') != null ? '<span>금전 피해 <b>' + val(i, 'money_krw') + '</b></span>' : '') + (bp(i) ? '<span>' + esc(bp(i)) + '</span>' : '') + '<span>' + esc(i.status) + '</span></div>' : '';
      return '<li class="' + e.kind + '"><span class="when">' + dShort(e.date) + '</span><span class="lab ' + e.kind + '">' + e.label + '</span>' +
        '<button class="card" type="button" data-inc="' + i.id + '"><span class="co">' + esc(i.company) + '</span><span class="sec">' + esc(i.sector) + '</span><div class="what">' + esc(e.text) + '</div>' + meta + '</button></li>';
    }).join('');
    $('#tlMore').hidden = ev.length <= state.tlShow;
  }
  $('#tlChips').innerHTML = [['all', '전체'], ['new', '신규 사고'], ['upd', '후속 업데이트']].map(function (c, n) { return '<button class="chip" type="button" data-tl="' + c[0] + '" aria-pressed="' + (n === 0) + '">' + c[1] + '</button>'; }).join('');
  $('#tlChips').addEventListener('click', function (e) { var b = e.target.closest('[data-tl]'); if (!b) return; state.tlFilter = b.dataset.tl; state.tlShow = 12; [].forEach.call(this.children, function (c) { c.setAttribute('aria-pressed', c === b); }); renderTL(); });
  $('#tlMore').addEventListener('click', function () { state.tlShow += 20; renderTL(); });

  // ── table ──
  function opts(sel, label, values) { sel.innerHTML = '<option value="">' + label + '</option>' + values.map(function (v) { return '<option>' + esc(v) + '</option>'; }).join(''); }
  function initFilters() {
    var uniq = function (f) { var o = {}; D.incidents.forEach(function (i) { var v = f(i); if (v) o[v] = 1; }); return Object.keys(o).sort(); };
    opts($('#fSector'), '업권 전체', uniq(function (i) { return i.sector; }));
    opts($('#fYear'), '연도 전체', uniq(function (i) { return d(i.disclosed_on).slice(0, 4); }).reverse());
    opts($('#fMonth'), '월 전체', ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12'].map(function (m) { return m + '월'; }));
    opts($('#fAttack'), '뚫린 곳 전체', D.breach.points);
    opts($('#fStatus'), '상태 전체', uniq(function (i) { return i.status; }));
    opts($('#fVerify'), '확인 수준 전체', ['공식 확인', '복수 출처 확인', '단일 출처 보도', '확인 중']);
    ['fQ', 'fSector', 'fYear', 'fMonth', 'fAttack', 'fScale', 'fStatus', 'fVerify'].forEach(function (id) { $('#' + id).addEventListener('input', renderTable); });
    $('#fReset').addEventListener('click', function () { ['fQ', 'fSector', 'fYear', 'fMonth', 'fAttack', 'fScale', 'fStatus', 'fVerify'].forEach(function (id) { $('#' + id).value = ''; }); renderTable(); });
    $('#tbl thead').addEventListener('click', function (e) {
      var th = e.target.closest('th'); if (!th) return;
      var k = th.dataset.k; state.dir = state.sort === k ? -state.dir : (/people|records|money|disclosed/.test(k) ? -1 : 1); state.sort = k;
      [].forEach.call(this.querySelectorAll('th'), function (x) { x.removeAttribute('aria-sort'); });
      th.setAttribute('aria-sort', state.dir > 0 ? 'ascending' : 'descending'); renderTable();
    });
  }
  function sortVal(i, k) {
    if (k === 'people') return cur(i, 'people'); if (k === 'records') return cur(i, 'records'); if (k === 'money') return cur(i, 'money_krw');
    return i[k] || '';
  }
  function renderTable() {
    var q = $('#fQ').value.trim(), sec = $('#fSector').value, yr = $('#fYear').value, mo = $('#fMonth').value.replace('월', ''), at = $('#fAttack').value,
      sc = $('#fScale').value, stv = $('#fStatus').value, vv = $('#fVerify').value;
    var rows = D.incidents.filter(function (i) {
      if (q && (i.company + ' ' + (i.group || '') + ' ' + i.title).indexOf(q) < 0) return false;
      if (sec && i.sector !== sec) return false;
      if (yr && d(i.disclosed_on).slice(0, 4) !== yr) return false;
      if (mo && Number(d(i.disclosed_on).slice(5, 7)) !== Number(mo)) return false;
      if (at && (i.breach_point || '공개 안 됨') !== at) return false;
      if (sc !== '') { var p = cur(i, 'people'); if (sc === '0') { if (p != null) return false; } else if (p == null || p < Number(sc)) return false; }
      if (stv && i.status !== stv) return false;
      if (vv && i.verification !== vv) return false;
      return true;
    });
    rows.sort(function (a, b) {
      var x = sortVal(a, state.sort), y = sortVal(b, state.sort);
      if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
      return (x < y ? -1 : x > y ? 1 : 0) * state.dir;
    });
    $('#tbCount').textContent = rows.length + '건';
    $('#tbl tbody').innerHTML = rows.map(function (i) {
      return '<tr data-inc="' + i.id + '" tabindex="0"><td class="num">' + dShort(i.disclosed_on) + basisMark(i) + '</td><td><span class="co">' + esc(i.company) + '</span></td><td>' + esc(i.sector) + '</td>' +
        '<td class="num">' + val(i, 'people', '') + '</td><td class="num">' + val(i, 'records', '') + '</td><td class="num">' + (cur(i, 'money_krw') != null ? val(i, 'money_krw') : '<span class="na">–</span>') + '</td>' +
        '<td>' + (bp(i) ? esc(bp(i)) : '<span class="na">–</span>') + '</td><td><span class="st' + (OPEN[i.status] ? ' open' : '') + '">' + esc(i.status) + '</span></td>' +
        '<td><span class="badge ' + VER[i.verification] + '">' + VER_SHORT[i.verification] + '</span></td></tr>';
    }).join('') || '<tr><td colspan="9" class="na" style="padding:18px">조건에 맞는 사고가 없습니다.</td></tr>';
  }

  // ── charts ──
  function vbars(data, opt) {
    opt = opt || {};
    var W = 560, H = 210, L = 40, B = 24, T = 8, n = data.length; if (!n) return '<p class="empty">자료 없음</p>';
    var max = Math.max.apply(null, data.map(function (x) { return x.value; })) || 1;
    var nice = niceMax(max), bw = (W - L) / n, gap = Math.min(2, bw * .2);
    var s = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(opt.label || '') + '">';
    for (var g = 0; g <= 2; g++) { var y = T + (H - T - B) * (1 - g / 2); s += '<line class="grid" x1="' + L + '" x2="' + W + '" y1="' + y + '" y2="' + y + '"/><text x="' + (L - 6) + '" y="' + (y + 4) + '" text-anchor="end">' + short(nice * g / 2) + '</text>'; }
    var step = Math.ceil(n / 12);
    data.forEach(function (x, k) {
      var h = (H - T - B) * x.value / nice, X = L + k * bw + gap / 2, w = bw - gap, Y = H - B - h, r = Math.min(4, w / 2, h);
      var tipTxt = esc(x.label) + '<br><b>' + (opt.fmt ? opt.fmt(x.value) : num(x.value)) + '</b>';
      s += '<g data-tip="' + tipTxt.replace(/"/g, '&quot;') + '" tabindex="0"><rect class="hit" x="' + (L + k * bw) + '" y="' + T + '" width="' + bw + '" height="' + (H - T - B) + '"/>';
      if (h > 0) s += '<path class="bar' + (x.dim ? ' dim' : '') + '" d="M' + X + ',' + (H - B) + 'V' + (Y + r) + 'Q' + X + ',' + Y + ' ' + (X + r) + ',' + Y + 'H' + (X + w - r) + 'Q' + (X + w) + ',' + Y + ' ' + (X + w) + ',' + (Y + r) + 'V' + (H - B) + 'Z"/>';
      s += '</g>';
      if (k % step === 0) s += '<text x="' + (L + k * bw + bw / 2) + '" y="' + (H - 7) + '" text-anchor="middle">' + esc(x.tick || x.label) + '</text>';
    });
    return s + '</svg>';
  }
  function niceMax(m) { var p = Math.pow(10, Math.floor(Math.log10(m))), f = m / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 3 ? 3 : f <= 5 ? 5 : 10) * p; }
  function short(v) { if (v >= 1e8) return Math.round(v / 1e8) + '억'; if (v >= 1e4) return (Math.round(v / 1e3) / 10) + '만'; return Math.round(v * 10) / 10; }
  function hbars(rows, fmt, clickable) {
    if (!rows.length) return '<p class="empty">비교할 수 있는 공개 수치가 없습니다.</p>';
    var max = Math.max.apply(null, rows.map(function (r) { return r.value; })) || 1;
    return '<div class="hbars">' + rows.map(function (r) {
      var name = clickable && r.id ? '<button class="n" type="button" data-inc="' + r.id + '">' + esc(r.label) + '</button>' : '<span class="n">' + esc(r.label) + '</span>';
      return '<div class="hb">' + name + '<div class="t"><div class="f" style="width:' + (100 * r.value / max).toFixed(1) + '%"></div></div><span class="v">' + fmt(r.value, r) + '</span></div>';
    }).join('') + '</div>';
  }
  function box(title, unit, inner) { return '<div class="box"><h3>' + esc(title) + '</h3>' + (unit ? '<p class="unit">' + esc(unit) + '</p>' : '') + inner + '</div>'; }
  function heat(rowsLabel, rowKeys, colKeys, get) {
    var max = 0; rowKeys.forEach(function (r) { colKeys.forEach(function (c) { max = Math.max(max, get(r, c)); }); });
    var h = '<div style="overflow-x:auto"><table class="heat"><thead><tr><th>' + esc(rowsLabel) + '</th>' + colKeys.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>';
    rowKeys.forEach(function (r) {
      h += '<tr><th>' + esc(r) + '</th>' + colKeys.map(function (c) {
        var v = get(r, c), a = v ? (.18 + .82 * v / max) : 0;
        return '<td style="background:' + (v ? 'color-mix(in srgb, var(--bar) ' + Math.round(a * 100) + '%, transparent)' : 'var(--surface2)') + ';color:' + (a > .55 ? '#fff' : 'var(--ink2)') + '" data-tip="' + esc(r + ' · ' + c) + '<br><b>' + v + '건</b>">' + (v || '') + '</td>';
      }).join('') + '</tr>';
    });
    return h + '</tbody></table></div>';
  }
  function breachBox() {
    var known = D.breach.total.filter(function (t) { return t.n && t.point !== '공개 안 됨'; }).sort(function (a, b) { return b.n - a.n; });
    var hidden = (D.breach.total.filter(function (t) { return t.point === '공개 안 됨'; })[0] || {}).n || 0;
    return box('어디가 뚫렸나', '회사·당국이 밝힌 침해 지점 · 건' + (hidden ? ' · 그 외 ' + hidden + '건은 공개되지 않음' : ''),
      hbars(known.map(function (t) { return { label: t.point, value: t.n }; }), function (v) { return v + '건'; }));
  }
  var TABS = {
    trend: function () {
      var m = D.monthly, lab = function (x) { return x.month.replace('-', '.'); }, tick = function (x) { return x.month.slice(5) === '01' ? x.month.slice(2, 4) + '.01' : x.month.slice(5); };
      return '<div class="grid2">' +
        box('월별 해킹 사고', '공개 월 기준(공개일이 없는 2025년 국감 자료 사고는 발생 월) · 건', vbars(m.map(function (x) { return { label: lab(x), tick: tick(x), value: x.incidents }; }), { label: '월별 사고 건수', fmt: function (v) { return v + '건'; } })) +
        box('월별 개인정보 유출 인원', '공개 월 기준 · 회사·당국 발표나 복수 보도로 확인된 인원만 · 명', vbars(m.map(function (x) { return { label: lab(x), tick: tick(x), value: x.people }; }), { label: '월별 유출 인원', fmt: function (v) { return num(v) + '명'; } })) +
        box('업권별 사고 건수', '건', hbars(D.sectors.slice().sort(function (a, b) { return b.n - a.n; }).map(function (s) { return { label: s.sector, value: s.n }; }), function (v) { return v + '건'; })) +
        breachBox() +
        '</div>';
    },
    rank: function () {
      var r = D.rankings, lab = function (x) { return { label: x.company + (x.weak ? ' (보도 1곳·확인 중)' : ''), value: x.value, id: x.id }; };
      return '<div class="grid2">' +
        box('개인정보 유출 인원 순위', '명 · 사고별', hbars(r.people.map(lab), function (v) { return num(v) + '명'; }, true)) +
        box('유출 정보 건수 순위', '건 · 인원과 별도 집계', hbars(r.records.map(lab), function (v) { return num(v) + '건'; }, true)) +
        box('금전적 피해 규모 순위', '원 · 공개된 피해액만', hbars(r.money.map(lab), function (v) { return won(v); }, true)) +
        box('서비스 중단 시간 순위', '시간', hbars(r.downtime.map(lab), function (v) { return '약 ' + num(v) + '시간'; }, true)) +
        box('기업별 누적 사고 건수', '2025년 이후 · 건', hbars(r.company_count.map(function (x) { return { label: x.company, value: x.value }; }), function (v) { return v + '건'; })) +
        '</div>';
    },
    path: function () {
      var cols = D.breach.points.filter(function (t) { return t !== '공개 안 됨' && D.breach.total.some(function (x) { return x.point === t && x.n; }); });
      var sectors = Object.keys(D.breach.by_sector);
      return '<div class="grid2">' + breachBox() +
        box('업권별 뚫린 곳', '건', heat('업권', sectors, cols, function (r, c) { return D.breach.by_sector[r][c] || 0; })) + '</div>';
    },
    lights: function () {
      var L = D.lights || [];
      if (!L.length) return '<p class="empty">자료가 없습니다.</p>';
      var tot = { red: 0, yellow: 0, blue: 0 };
      L.forEach(function (g) { g.firms.forEach(function (f) { tot[f.light]++; }); });
      var legend = '<div class="lg"><span class="lt blue">파란불 ' + tot.blue + '곳 · 공개된 해킹 사고 없음</span><span class="lt yellow">노란불 ' + tot.yellow + '곳 · 침해·장애만 있었거나 위탁업체 사고 영향</span><span class="lt red">빨간불 ' + tot.red + '곳 · 정보 유출·피해 확인</span></div>';
      return '<p class="unit">2025년 이후 주요 금융회사 ' + (tot.red + tot.yellow + tot.blue) + '곳을 사고 DB와 대조했습니다. 파란불은 공개된 사고가 없다는 뜻이며, 공격을 받지 않았다는 보증은 아닙니다.</p>' + legend +
        L.map(function (g) {
          var b = g.firms.filter(function (f) { return f.light === 'blue'; }).length;
          return '<div class="lgrp"><div class="lhead"><b>' + esc(g.sector) + '</b><span>' + g.firms.length + '곳 중 파란불 ' + b + '곳</span></div><div class="lfirms">' +
            g.firms.map(function (f) {
              var link = f.incidents.length ? ' data-inc="' + f.incidents[0].id + '" role="button" tabindex="0"' : '';
              var tip = f.incidents.length ? f.incidents.map(function (x) { return dShort(x.date) + ' ' + x.title; }).join('\n') : f.note;
              return '<span class="lf ' + f.light + '"' + link + ' title="' + esc(tip) + '"><i></i>' + esc(f.name) + (f.incidents.length > 1 ? ' <em>' + f.incidents.length + '건</em>' : '') + '</span>';
            }).join('') + '</div></div>';
        }).join('');
    },
    supply: function () {
      var L = D.supply_chain || [];
      if (!L.length) return '<p class="empty">연결된 사고가 없습니다.</p>';
      var cls = { '같은 사고': 'v1', '같은 업체, 별개 사고': 'v2', '연관 조사 중': 'v3' };
      return '<p class="unit">한 위탁·협력 업체가 뚫리면 여러 금융회사 고객이 함께 피해를 봅니다. 공지나 당국 발표로 같은 침해가 확인된 관계와 아직 조사 중인 관계를 구분했습니다.</p><div class="chg-list">' + L.map(function (v) {
        var inc = v.linked.map(function (x) {
          var fig = x.people != null ? num(x.people) + '명' : x.records != null ? num(x.records) + '건' : '규모 미공개';
          return '<button class="chip" type="button" data-inc="' + x.id + '">' + esc(x.company) + ' · ' + fig + '</button>';
        }).join(' ');
        var oth = v.others.length ? '<div class="steps"><span class="why">함께 영향받은 곳(규모 미공개)</span> ' + v.others.map(function (o) { return '<span class="s1">' + esc(o) + '</span>'; }).join(' ') + '</div>' : '';
        return '<div class="chg"><div class="top2"><b>' + esc(v.vendor) + '</b><span class="badge ' + (cls[v.status] || 'v4') + '">' + esc(v.status) + '</span></div>' +
          '<div class="steps"><span class="why">' + esc(v.role) + '</span></div>' + (inc ? '<div class="chips" style="margin-top:8px">' + inc + '</div>' : '') + oth +
          '<div class="steps"><span class="why">' + esc(v.note) + '</span></div></div>';
      }).join('') + '</div>';
    },
    change: function () {
      if (!D.changes.length) return '<p class="empty">변경된 사고가 없습니다.</p>';
      return '<div class="chg-list">' + D.changes.map(function (c) {
        var fmt = function (v) { return c.unit === '원' ? won(v) : num(v) + c.unit; };
        var steps = c.history.map(function (h, n) { return (n ? '<span class="arr">→</span>' : '') + '<span class="s1" data-tip="' + esc(h.date + ' · ' + h.kind + (h.note ? '<br>' + h.note : '')) + '" tabindex="0">' + (h.approx ? '약 ' : '') + fmt(h.value) + '</span>'; }).join('');
        var last = c.history[c.history.length - 1];
        return '<div class="chg"><div class="top2"><button class="linkish" type="button" data-inc="' + c.id + '"><b>' + esc(c.company) + '</b></button><span class="ratio">' + (c.ratio ? '×' + c.ratio : '') + '</span></div>' +
          '<div class="steps">' + steps + '</div><div class="steps"><span class="why">최초 ' + dShort(c.first_date) + ' · 변경 ' + dShort(last.date) + ' · ' + esc(last.kind) + ' · ' + (c.diff >= 0 ? '증가 +' + fmt(c.diff) : '감소 ' + fmt(-c.diff)) + '</span></div></div>';
      }).join('') + '</div>';
    }
  };
  function renderTab(name) {
    [].forEach.call(document.querySelectorAll('#tabs button'), function (b) { b.setAttribute('aria-selected', b.dataset.tab === name); });
    $('#panel').innerHTML = TABS[name]();
  }
  $('#tabs').addEventListener('click', function (e) { var b = e.target.closest('[data-tab]'); if (b) renderTab(b.dataset.tab); });

  // ── news ──
  function renderNews() {
    var types = {}; NEWS.forEach(function (n) { types[n.type] = (types[n.type] || 0) + 1; });
    var order = ['신규 해킹 사고', '피해 규모 확인', '추가 피해 발생', '금융당국 조사', '과징금 및 제재', '고객 보상', '보안 정책', '보안 투자', '해외 주요 해킹'];
    $('#newsChips').innerHTML = '<button class="chip" type="button" data-nt="" aria-pressed="' + (!state.newsType) + '">전체</button>' +
      order.filter(function (t) { return types[t]; }).map(function (t) { return '<button class="chip" type="button" data-nt="' + esc(t) + '" aria-pressed="' + (state.newsType === t) + '">' + esc(t) + '</button>'; }).join('');
    var rows = NEWS.filter(function (n) { return !state.newsType || n.type === state.newsType; });
    $('#newsList').innerHTML = rows.slice(0, state.newsShow).map(function (n) {
      var inc = n.incident_id && INC[n.incident_id] ? '<button class="inc" type="button" data-inc="' + n.incident_id + '">' + esc(INC[n.incident_id].company) + ' 사고</button>' : (n.companies.length ? '<span>' + esc(n.companies.slice(0, 3).join('·')) + '</span>' : '');
      var more = n.more.length ? '<details><summary>같은 소식 ' + n.more.length + '건 더' + (n.dup_outlets.length ? ' · 전재 ' + esc(n.dup_outlets.join('·')) : '') + '</summary>' + n.more.map(function (m) { return '<a href="' + esc(m.url) + '" target="_blank" rel="noopener">' + esc(m.outlet) + ' · ' + esc(m.title) + '</a>'; }).join('') + '</details>' : '';
      return '<li><a class="t" href="' + esc(n.url) + '" target="_blank" rel="noopener">' + esc(n.title) + '</a><div class="m"><span class="typ">' + esc(n.type) + '</span><span>' + esc(n.outlet) + '</span><span>' + esc(n.published.replace('T', ' ').slice(0, 16)) + '</span>' + inc + '</div>' + more + '</li>';
    }).join('') || '<li class="na">해당 유형의 뉴스가 없습니다.</li>';
    $('#newsMore').hidden = rows.length <= state.newsShow;
  }
  $('#newsChips').addEventListener('click', function (e) { var b = e.target.closest('[data-nt]'); if (!b) return; state.newsType = b.dataset.nt; state.newsShow = 15; renderNews(); });
  $('#newsMore').addEventListener('click', function () { state.newsShow += 25; renderNews(); });

  // ── detail drawer ──
  function detail(id) {
    var i = INC[id]; if (!i) return;
    var dts = i.dates, row = function (k, v) { return v ? '<dt>' + k + '</dt><dd>' + v + '</dd>' : ''; };
    var dateRow = function (k, v) { return v ? '<dt>' + k + '</dt><dd>' + esc(v) + '</dd>' : ''; };
    var hist = function (key, unit) {
      var v = i.damage[key]; if (!v || !v.history || !v.history.length) return '';
      return '<div class="d-sec"><h3>' + { people: '유출 인원 변경 이력', records: '유출 건수 변경 이력', money_krw: '금전 피해 변경 이력', downtime_hours: '서비스 중단' }[key] + '</h3><ul class="hist">' +
        v.history.map(function (h) { return '<li><span class="hv">' + (h.approx ? '약 ' : '') + (key === 'money_krw' ? won(h.value) : num(h.value) + unit) + '</span> · ' + esc(h.date) + ' · ' + esc(h.kind) + (h.note ? '<br><span class="na">' + esc(h.note) + '</span>' : '') + '</li>'; }).join('') + '</ul></div>';
    };
    var rel = NEWS.filter(function (n) { return n.incident_id === id; }).slice(0, 12);
    var gap = function (a, b) { return a != null ? a + '일' : null; };
    $('#dBody').innerHTML = '<p class="d-id">' + esc(i.id) + ' · ' + esc(i.sector) + (i.group ? ' · ' + esc(i.group) : '') + '</p><h2 class="d-co" id="dTitle">' + esc(i.company) + '</h2><p class="d-title">' + esc(i.title) + '</p>' +
      '<p class="d-sum">' + esc(i.summary) + '</p>' +
      '<dl class="dl2">' + (cur(i, 'people') != null || i.no_leak ? row('유출 인원', val(i, 'people', '명')) : '') + (cur(i, 'records') != null ? row('유출 건수', val(i, 'records', '건')) : '') + (cur(i, 'money_krw') != null ? row('금전 피해', val(i, 'money_krw')) : '') +
      (cur(i, 'downtime_hours') != null ? row('서비스 중단', '약 ' + num(cur(i, 'downtime_hours')) + '시간') : '') +
      row('뚫린 곳', bp(i) ? esc(bp(i)) : '') + row('침해 경로', i.attack_path && ['외부 서비스', '내부 시스템', '위탁업체'].indexOf(i.attack_path) < 0 ? esc(i.attack_path) : '') + row('공격 유형', i.attack_type && i.attack_type !== '미확인' ? esc(i.attack_type) : '') + row('공격 주체', i.attacker ? esc(i.attacker) : '') +
      row('상태', esc(i.status)) + row('확인 수준', '<span class="badge ' + VER[i.verification] + '">' + esc(i.verification) + '</span> · ' + esc(i.last_checked) + ' 확인') + '</dl>' +
      '<div class="d-sec"><h3>날짜</h3><dl class="dl2">' + dateRow('사고 발생', dts.occurred) + dateRow('최초 침입 추정', dts.intrusion_est) + dateRow('사고 인지', dts.detected) + dateRow('당국 신고', dts.reported) + dateRow('대외 공개', dts.disclosed) +
      row('발견까지', gap(i.delay_detect)) + row('공개까지', gap(i.delay_disclose)) + '</dl></div>' +
      (i.data_types && i.data_types.length ? '<div class="d-sec"><h3>유출 정보 유형</h3><div class="tags">' + i.data_types.map(function (t) { return '<span>' + esc(t) + '</span>'; }).join('') + '</div></div>' : '') +
      hist('people', '명') + hist('records', '건') + hist('money_krw', '') + hist('downtime_hours', '시간') +
      (i.response && i.response.length ? '<div class="d-sec"><h3>대응</h3><div class="tags">' + i.response.map(function (t) { return '<span>' + esc(t) + '</span>'; }).join('') + '</div></div>' : '') +
      (i.authority && i.authority.length ? '<div class="d-sec"><h3>당국 조치</h3><ul class="hist">' + i.authority.map(function (a) { return '<li>' + esc(a.date) + ' · ' + esc(a.agency) + ' — ' + esc(a.action) + '</li>'; }).join('') + '</ul></div>' : '') +
      (i.notes ? '<div class="d-sec"><h3>참고</h3><p class="na" style="font-size:13px">' + esc(i.notes) + '</p></div>' : '') +
      '<div class="d-sec src"><h3>출처</h3>' + i.sources.map(function (s) { return '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.outlet) + ' · ' + esc(s.title) + ' (' + esc(s.date) + ')</a>'; }).join('') + '</div>' +
      (rel.length ? '<div class="d-sec src"><h3>관련 뉴스</h3>' + rel.map(function (n) { return '<a href="' + esc(n.url) + '" target="_blank" rel="noopener">' + esc(n.published.slice(0, 10)) + ' · ' + esc(n.outlet) + ' · ' + esc(n.title) + '</a>'; }).join('') + '</div>' : '');
    $('#drawer').hidden = false; document.body.style.overflow = 'hidden'; $('.x').focus();
  }
  function closeDrawer() { $('#drawer').hidden = true; document.body.style.overflow = ''; if (/^#\/incident\//.test(location.hash)) history.replaceState(null, '', location.pathname + location.search); }
  document.addEventListener('click', function (e) {
    var t = e.target.closest('[data-inc]'); if (t) { e.preventDefault(); location.hash = '#/incident/' + t.dataset.inc; return; }
    if (e.target.closest('[data-close]')) closeDrawer();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !$('#drawer').hidden) closeDrawer();
    if (e.key === 'Enter' && e.target.matches && e.target.matches('tr[data-inc]')) location.hash = '#/incident/' + e.target.dataset.inc;
  });
  function route() { var m = location.hash.match(/^#\/incident\/([\w-]+)/); if (m) detail(m[1]); else if (!$('#drawer').hidden) closeDrawer(); }
  window.addEventListener('hashchange', route);

  $('#share').addEventListener('click', function () {
    var data = { title: 'Hacking워치', text: '대한민국 금융권 해킹·정보유출 사고 현황판', url: location.href };
    if (navigator.share) navigator.share(data).catch(function () {}); else if (navigator.clipboard) navigator.clipboard.writeText(location.href).then(function () { $('#share').textContent = '주소 복사됨'; });
  });

  // ── 조회수(databrew 공통 카운터: databrew_pv_hacking) ──
  (function () {
    var key = 'databrew_pv_hacking', live = location.hostname === 'hacking.databrew.co.kr', flag = 'pv_' + key, hit = live;
    try { if (sessionStorage.getItem(flag)) hit = false; } catch (e) {}
    fetch('https://countapi.mileshilliard.com/api/v1/' + (hit ? 'hit/' : 'get/') + key, { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (j) {
      if (typeof j.value !== 'number') return; try { if (hit) sessionStorage.setItem(flag, '1'); } catch (e) {}
      document.querySelectorAll('[data-pv]').forEach(function (el) { el.textContent = j.value.toLocaleString('ko-KR'); });
    }).catch(function () {});
  })();

  // ── load ──
  Promise.all([fetch('data/dashboard.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }), fetch('data/news.json', { cache: 'no-cache' }).then(function (r) { return r.json(); })])
    .then(function (res) {
      D = res[0]; NEWS = res[1].items || [];
      D.incidents.forEach(function (i) { INC[i.id] = i; INC_CO[i.company] = 1; });
      renderKPI(); renderTL(); initFilters(); renderTable(); renderTab('trend'); renderNews(); route();
    })
    .catch(function (e) { $('#kpis').innerHTML = '<div class="kpi">데이터를 불러오지 못했습니다.</div>'; console.error(e); });
})();
