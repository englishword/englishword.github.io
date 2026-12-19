(function () {
  var input = document.getElementById('word-search-input');
  var results = document.getElementById('word-search-results');
  var count = document.getElementById('word-search-count');
  if (!input || !results) return;

  var words = null;
  var loading = null;
  var PAGE_SIZE = 200;
  var page = 1;
  var currentList = [];
  var isZh = (window.PAGE_LANG === 'zh');
  var wordPrefix = isZh ? '/zh/word/' : '/word/';
  var rootPrefix = isZh ? '/zh/root/' : '/root/';
  var urlSyncTimer = null;

  var WIN_RESERVED = { con: 1, prn: 1, aux: 1, nul: 1, com1: 1, com2: 1, com3: 1, com4: 1, com5: 1, com6: 1, com7: 1, com8: 1, com9: 1, lpt1: 1, lpt2: 1, lpt3: 1, lpt4: 1, lpt5: 1, lpt6: 1, lpt7: 1, lpt8: 1, lpt9: 1 };

  function slugify(w, suffix) {
    var s = String(w || '').toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '');
    return WIN_RESERVED[s] ? (s + suffix) : s;
  }

  function readQueryParam() {
    try {
      var params = new URLSearchParams(window.location.search);
      return params.get('q') || '';
    } catch (e) {
      return '';
    }
  }

  function syncQueryParam(q) {
    if (!window.history || !window.history.replaceState) return;
    clearTimeout(urlSyncTimer);
    urlSyncTimer = setTimeout(function () {
      var url = new URL(window.location.href);
      if (q) url.searchParams.set('q', q);
      else url.searchParams.delete('q');
      window.history.replaceState(null, '', url.pathname + url.search);
    }, 250);
  }

  var initialQuery = readQueryParam();
  if (initialQuery) input.value = initialQuery;

  function load() {
    if (words) return Promise.resolve();
    if (!loading) {
      results.innerHTML = '<p>Loading word data…</p>';
      loading = fetch(window.WORDS_URL)
        .then(function (r) {
          if (!r.ok) throw new Error('Word data request failed');
          return r.json();
        })
        .then(function (data) {
          if (!Array.isArray(data)) throw new Error('Invalid word data');
          words = data;
        })
        .catch(function () {
          loading = null;
          count.textContent = '';
          results.innerHTML = '<p>Failed to load word data. Type to try again.</p>';
        });
    }
    return loading;
  }

  function escape(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function filter(q) {
    if (!q) return words.slice();
    q = q.toLowerCase();
    return words.filter(function (w) {
      return (w.word || '').toLowerCase().indexOf(q) !== -1;
    });
  }

  function totalPages() {
    return Math.max(1, Math.ceil(currentList.length / PAGE_SIZE));
  }

  function wordCell(w) {
    var label = escape(w.word);
    var slug = slugify(w.word, '-word');
    if (slug && w.meaning) {
      return '<a href="' + wordPrefix + slug + '/">' + label + '</a>';
    }
    if (w.root_lemma) {
      var rslug = slugify(w.root_lemma, '-root');
      if (rslug) return '<a href="' + rootPrefix + rslug + '/">' + label + '</a>';
    }
    return label;
  }

  function render() {
    var total = currentList.length;
    var pages = totalPages();
    if (page > pages) page = pages;
    var start = (page - 1) * PAGE_SIZE;
    var end = Math.min(start + PAGE_SIZE, total);

    count.textContent = total
      ? ('Showing ' + (start + 1) + '–' + end + ' of ' + total)
      : '';

    if (!total) {
      results.innerHTML = '<p>No results.</p>';
      return;
    }

    var rowsHtml = currentList.slice(start, end).map(function (w) {
      return '<tr><td>' + wordCell(w) + '</td><td>' + escape(w.ips) + '</td><td>' + escape(w.ipsm) + '</td><td>' + escape(w.meaning).replace(/\r\n?|\n/g, '<br>') + '</td></tr>';
    }).join('');

    var prevDis = page <= 1 ? ' disabled' : '';
    var nextDis = page >= pages ? ' disabled' : '';
    var pager = '<div class="word-pager">' +
      '<button type="button" data-go="first"' + prevDis + '>« First</button>' +
      '<button type="button" data-go="prev"' + prevDis + '>‹ Prev</button>' +
      '<span class="word-pager-info">Page ' + page + ' / ' + pages + '</span>' +
      '<button type="button" data-go="next"' + nextDis + '>Next ›</button>' +
      '<button type="button" data-go="last"' + nextDis + '>Last »</button>' +
      '</div>';

    results.innerHTML = pager + '<div class="word-table-scroll" tabindex="0" role="region" aria-label="Search results"><table class="word-table"><thead><tr><th>Word</th><th>IPS</th><th>IPSM</th><th>Meaning</th></tr></thead><tbody>' + rowsHtml + '</tbody></table></div>';
  }

  function goTo(p) {
    var pages = totalPages();
    if (p < 1) p = 1;
    if (p > pages) p = pages;
    if (p === page) return;
    page = p;
    render();
  }

  results.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-go]');
    if (!btn || btn.disabled) return;
    var act = btn.getAttribute('data-go');
    if (act === 'first') goTo(1);
    else if (act === 'prev') goTo(page - 1);
    else if (act === 'next') goTo(page + 1);
    else if (act === 'last') goTo(totalPages());
  });

  function refresh() {
    if (!words) return;
    var q = input.value.trim();
    currentList = filter(q);
    page = 1;
    render();
  }

  input.addEventListener('input', function () {
    syncQueryParam(input.value.trim());
    if (words) refresh();
    else if (!loading) load().then(refresh);
  });

  load().then(refresh);
})();
