---
---
{% capture lang_prefixes %}{% for l in site.data.languages %}{% if l.url_prefix != '' %}|{{ l.url_prefix | remove: '/' }}{% endif %}{% endfor %}{% endcapture %}
{% assign lang_prefixes = lang_prefixes | remove_first: '|' %}
var LANG_OPTIONS = [{% for l in site.data.languages %}[{{ l.code | jsonify }},{{ l.url_prefix | jsonify }},{{ l.name | jsonify }}]{% unless forloop.last %},{% endunless %}{% endfor %}];
var body = document.querySelector('body');
var menuTrigger = document.querySelector('#toggle-main-menu-mobile');
var menuContainer = document.querySelector('#main-menu-mobile');

document.querySelectorAll('select.language-select[data-lang]').forEach(function (sel) {
  if (sel.options.length) return;
  var cur = sel.getAttribute('data-lang') || 'en';
  LANG_OPTIONS.forEach(function (item) {
    var opt = document.createElement('option');
    opt.value = item[1];
    opt.textContent = item[2];
    if (item[0] === cur) opt.selected = true;
    sel.appendChild(opt);
  });
});

if (menuContainer && !menuContainer.children.length) {
  var desktopUl = document.querySelector('#main-menu ul');
  if (desktopUl) menuContainer.appendChild(desktopUl.cloneNode(true));
  var desktopSw = document.querySelector('.header .language-switcher');
  if (desktopSw) menuContainer.appendChild(desktopSw.cloneNode(true));
}

if (menuTrigger && menuContainer) {
  menuTrigger.onclick = function () {
    menuContainer.classList.toggle('open');
    menuTrigger.classList.toggle('is-active');
    body.classList.toggle('lock-scroll');
  };
}

function switchLanguage(prefix) {
  var path = window.location.pathname.replace(/\/+$/, '');
  path = path.replace(/^\/({{ lang_prefixes }})(?=\/|$)/, '');
  if (path === '') path = '/';
  var isEnOrZh = (prefix === '' || prefix === '/zh');
  var wordMatch = path.match(/^\/word\/([^\/]+)$/);
  if (wordMatch && !isEnOrZh) {
    window.location.href = prefix + '/search/?q=' + encodeURIComponent(wordMatch[1]);
    return;
  }
  if ((/^\/(root|roots|lists)(\/|$)/.test(path)) && !isEnOrZh) {
    window.location.href = prefix + '/words/';
    return;
  }
  var wordsPageMatch = path.match(/^\/words\/([a-z])\/\d+$/);
  if (wordsPageMatch) {
    path = '/words/' + wordsPageMatch[1];
  }
  if (prefix) { path = prefix + path; }
  if (!path.endsWith('/')) path = path + '/';
  window.location.href = path;
}
