// Use the same per-session counter as the dashboard.
(function () {
    var key = 'databrew_pv_hacking', live = location.hostname === 'hacking.databrew.co.kr', flag = 'pv_' + key, hit = live;
    try { if (sessionStorage.getItem(flag)) hit = false; } catch (e) {}
    fetch('https://countapi.mileshilliard.com/api/v1/' + (hit ? 'hit/' : 'get/') + key, { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (j) {
      if (typeof j.value !== 'number') return; try { if (hit) sessionStorage.setItem(flag, '1'); } catch (e) {}
      document.querySelectorAll('[data-pv]').forEach(function (el) { el.textContent = j.value.toLocaleString('ko-KR'); });
    }).catch(function () {});
  })();
