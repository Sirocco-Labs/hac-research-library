/* Library search, filters, sorting and pages.
   The server-rendered page already lists the 12 newest publications. This
   script loads search-index.json, then keeps the list, the filter counts and
   the address bar in step with what the person types and picks. */
(function () {
  'use strict';
  var app = document.getElementById('library');
  if (!app || typeof MiniSearch === 'undefined' || !window.fetch || !window.URLSearchParams) return;

  var root = document.documentElement.getAttribute('data-root') || '';
  var PER_PAGE = 12;
  var GROUPS = ['type', 'topic', 'aud', 'era', 'lang'];
  var STOP = ['a', 'an', 'and', 'the', 'of', 'in', 'on', 'for', 'to', 'with', 'by', 'at', 'is', 'de', 'la', 'el', 'los', 'las', 'y', 'para', 'en', 'del'];
  var SORTS = { relevance: 'best match', newest: 'newest first', oldest: 'oldest first', title: 'title, A to Z' };

  var form = document.getElementById('library-search');
  var input = document.getElementById('q');
  var panel = document.getElementById('filter-panel');
  var toggle = document.getElementById('filters-toggle');
  var toggleCount = document.getElementById('filters-count');
  var showResults = document.getElementById('show-results');
  var list = document.getElementById('results');
  var heading = document.getElementById('results-heading');
  var range = document.getElementById('results-range');
  var sortSelect = document.getElementById('sort');
  var chips = document.getElementById('active-filters');
  var note = document.getElementById('results-note');
  var empty = document.getElementById('empty');
  var pager = document.getElementById('pager');
  var status = document.getElementById('status');

  var data, mini, byId = {}, labels = {}, boxes = {};
  var state = { q: '', sort: '', page: 1, sel: {} };
  var typingTimer, announceTimer;

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function icon(name) {
    return '<svg class="icon" aria-hidden="true" focusable="false"><use href="#i-' + name + '"></use></svg>';
  }
  function values(doc, g) { return g === 'topic' ? doc.topics : g === 'aud' ? doc.aud : [doc[g]]; }
  function sortKey() { var s = state.sort || (state.q ? 'relevance' : 'newest'); return s === 'relevance' && !state.q ? 'newest' : s; }

  // ---- state and the address bar ----
  function readUrl() {
    var p = new URLSearchParams(location.search);
    state.q = (p.get('q') || '').trim();
    state.sort = SORTS[p.get('sort')] ? p.get('sort') : '';
    state.page = Math.max(1, parseInt(p.get('page'), 10) || 1);
    GROUPS.forEach(function (g) {
      state.sel[g] = p.getAll(g).filter(function (v, i, all) { return labels[g][v] && all.indexOf(v) === i; });
    });
  }
  function writeUrl(push) {
    var p = new URLSearchParams();
    if (state.q) p.set('q', state.q);
    GROUPS.forEach(function (g) { state.sel[g].forEach(function (v) { p.append(g, v); }); });
    if (state.sort) p.set('sort', state.sort);
    if (state.page > 1) p.set('page', String(state.page));
    var url = location.pathname + (p.toString() ? '?' + p.toString() : '');
    if (url !== location.pathname + location.search) history[push ? 'pushState' : 'replaceState'](null, '', url);
  }
  function syncControls() {
    input.value = state.q;
    GROUPS.forEach(function (g) {
      boxes[g].forEach(function (b) { b.input.checked = state.sel[g].indexOf(b.input.value) > -1; });
    });
    var hidden = panel.querySelector('.check.more input:checked');
    if (hidden) expand(hidden.closest('fieldset'), true);
    sortSelect.value = sortKey();
    sortSelect.querySelector('option[value="relevance"]').disabled = !state.q;
  }

  // ---- searching and filtering ----
  function passes(doc, skip) {
    for (var i = 0; i < GROUPS.length; i++) {
      var g = GROUPS[i], sel = state.sel[g];
      if (g === skip || !sel.length) continue;
      var vals = values(doc, g), hit = false;
      for (var j = 0; j < vals.length; j++) if (sel.indexOf(vals[j]) > -1) { hit = true; break; }
      if (!hit) return false;
    }
    return true;
  }
  function search() {
    if (!state.q) return { docs: data.docs.slice(), terms: [], loose: false };
    var opts = {
      prefix: true, combineWith: 'AND', boost: { title: 3, topicText: 2, typeText: 1.5 },
      fuzzy: function (term) { return term.length > 4 ? 0.2 : false; }
    };
    var hits = mini.search(state.q, opts), loose = false;
    if (!hits.length) { opts.combineWith = 'OR'; hits = mini.search(state.q, opts); loose = hits.length > 0; }
    var terms = {};
    var docs = hits.map(function (h) { h.terms.forEach(function (t) { terms[t] = true; }); return byId[h.id]; });
    return { docs: docs, terms: Object.keys(terms), loose: loose };
  }
  function sortDocs(docs) {
    var s = sortKey();
    if (s === 'relevance') return docs;
    return docs.slice().sort(function (a, b) {
      if (s === 'title') return a.sortTitle.localeCompare(b.sortTitle);
      var d = a.date < b.date ? -1 : a.date > b.date ? 1 : 0;
      return s === 'oldest' ? d : -d;
    });
  }
  function highlighter(terms) {
    if (!terms.length) return null;
    var parts = terms.map(function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); });
    parts.sort(function (a, b) { return b.length - a.length; });
    try { return new RegExp('(^|[^\\p{L}\\p{N}])(' + parts.join('|') + ')', 'giu'); } catch (e) { return null; }
  }
  function mark(text, re) {
    if (!re) return esc(text);
    var out = '', last = 0, m;
    re.lastIndex = 0;
    while ((m = re.exec(text))) {
      var start = m.index + m[1].length;
      out += esc(text.slice(last, start)) + '<mark>' + esc(m[2]) + '</mark>';
      last = start + m[2].length;
      if (re.lastIndex === m.index) re.lastIndex++;
    }
    return out + esc(text.slice(last));
  }

  // ---- rendering ----
  function item(d, re) {
    var lang = d.lang !== 'en' ? ' lang="' + d.lang + '"' : '';
    var topics = d.topics.map(function (t) { return labels.topic[t]; }).join(', ');
    return '<li><p class="type">' + icon(d.type) + esc(data.meta.types[d.type][0]) + '</p>' +
      '<h3' + lang + '><a href="' + root + d.url + '">' + mark(d.title, re) + '</a></h3>' +
      '<p class="summary"' + lang + '>' + mark(d.summary, re) + '</p>' +
      '<p class="meta"><span><span class="vh">Published </span>' + esc(d.dateText) + '</span>' +
      '<span><span class="vh">Topics: </span>' + esc(topics) + '</span>' +
      (d.lang === 'es' ? '<span lang="es">En español</span>' : '') +
      (d.file ? '<span class="chip">' + esc(d.file) + '</span>' : '') + '</p></li>';
  }
  function chip(g, v, text) {
    return '<li><button type="button" class="chip-button" data-g="' + g + '" data-v="' + esc(v) + '">' +
      '<span class="vh">Remove </span>' + esc(text) + icon('close') + '</button></li>';
  }
  function pageButton(n, text, current, label) {
    return '<li><button type="button" data-page="' + n + '"' + (current ? ' aria-current="page"' : '') +
      (label ? ' aria-label="' + label + '"' : '') + '>' + text + '</button></li>';
  }

  function render(announceAfter) {
    var r = search();
    var docs = sortDocs(r.docs.filter(function (d) { return passes(d, null); }));
    var total = docs.length, pages = Math.max(1, Math.ceil(total / PER_PAGE));
    if (state.page > pages) state.page = pages;
    var start = (state.page - 1) * PER_PAGE, slice = docs.slice(start, start + PER_PAGE);
    var re = highlighter(r.terms);

    // Counts show how many results each option would give, given everything else chosen.
    GROUPS.forEach(function (g) {
      var counts = {};
      r.docs.forEach(function (d) { if (passes(d, g)) values(d, g).forEach(function (v) { counts[v] = (counts[v] || 0) + 1; }); });
      boxes[g].forEach(function (b) {
        var n = counts[b.input.value] || 0;
        b.count.textContent = '(' + n + ')';
        b.row.classList.toggle('is-zero', n === 0);
      });
    });

    var noun = total === 1 ? 'publication' : 'publications';
    heading.textContent = total ? total + ' ' + noun + (state.q ? ' for “' + state.q + '”' : '') : 'No publications found';
    range.textContent = total ? (total > PER_PAGE ? 'Showing ' + (start + 1) + ' to ' + (start + slice.length) + '. ' : '') + 'Sorted by ' + SORTS[sortKey()] + '.' : '';
    note.hidden = !r.loose;
    note.textContent = r.loose ? 'Nothing matched every word, so these match some of them.' : '';
    list.innerHTML = slice.map(function (d) { return item(d, re); }).join('');
    list.hidden = !total;
    empty.hidden = !!total;

    var active = [];
    if (state.q) active.push(chip('q', '', 'Search: “' + state.q + '”'));
    GROUPS.forEach(function (g) { state.sel[g].forEach(function (v) { active.push(chip(g, v, labels[g][v])); }); });
    if (active.length > 1) active.push('<li><button type="button" class="link-button" data-clear>Clear all</button></li>');
    chips.innerHTML = active.length ? '<h3 class="vh">Active filters</h3><ul>' + active.join('') + '</ul>' : '';

    var nFilters = GROUPS.reduce(function (n, g) { return n + state.sel[g].length; }, 0);
    toggleCount.textContent = nFilters ? ' (' + nFilters + ' on)' : '';
    showResults.textContent = total ? 'Show ' + total + ' ' + noun : 'No publications match';

    if (pages > 1) {
      var html = '<ul>';
      if (state.page > 1) html += pageButton(state.page - 1, 'Previous', false, 'Previous page');
      for (var i = 1; i <= pages; i++) html += pageButton(i, String(i), i === state.page, 'Page ' + i);
      if (state.page < pages) html += pageButton(state.page + 1, 'Next', false, 'Next page');
      pager.innerHTML = html + '</ul>';
      pager.hidden = false;
    } else {
      pager.innerHTML = '';
      pager.hidden = true;
    }
    sortSelect.querySelector('option[value="relevance"]').disabled = !state.q;
    sortSelect.value = sortKey();

    if (announceAfter !== undefined) {
      var message = heading.textContent + (pages > 1 ? ', page ' + state.page + ' of ' + pages : '') + (r.loose ? '. ' + note.textContent : '');
      clearTimeout(announceTimer);
      announceTimer = setTimeout(function () {
        status.textContent = '';
        setTimeout(function () { status.textContent = message; }, 50);
      }, announceAfter);
    }
  }

  function update(opts) {
    opts = opts || {};
    state.page = opts.page || 1;
    render(opts.announce === undefined ? 300 : opts.announce);
    writeUrl(!!opts.push);
    if (opts.focus) heading.focus();
  }
  function expand(fieldset, open) {
    var button = fieldset.querySelector('.more-toggle');
    if (!button) return;
    fieldset.classList.toggle('is-expanded', open);
    button.setAttribute('aria-expanded', String(open));
    button.textContent = button.getAttribute(open ? 'data-label-less' : 'data-label-more');
  }

  // ---- events ----
  input.addEventListener('input', function () {
    clearTimeout(typingTimer);
    typingTimer = setTimeout(function () {
      state.q = input.value.trim();
      update({ announce: 900 });
    }, 200);
  });
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    clearTimeout(typingTimer);
    state.q = input.value.trim();
    update({ push: true, focus: true, announce: 100 });
  });
  panel.addEventListener('change', function (event) {
    var el = event.target;
    if (el.type !== 'checkbox') return;
    state.sel[el.name] = boxes[el.name].filter(function (b) { return b.input.checked; }).map(function (b) { return b.input.value; });
    update({ announce: 400 });
  });
  panel.addEventListener('submit', function (event) { event.preventDefault(); });
  panel.addEventListener('click', function (event) {
    var more = event.target.closest('.more-toggle');
    if (more) expand(more.closest('fieldset'), more.getAttribute('aria-expanded') !== 'true');
  });
  sortSelect.addEventListener('change', function () {
    state.sort = sortSelect.value === (state.q ? 'relevance' : 'newest') ? '' : sortSelect.value;
    update({ announce: 200 });
  });
  chips.addEventListener('click', function (event) {
    var button = event.target.closest('button');
    if (!button) return;
    if (button.hasAttribute('data-clear')) { clearAll(); return; }
    var g = button.getAttribute('data-g'), v = button.getAttribute('data-v');
    if (g === 'q') state.q = '';
    else state.sel[g] = state.sel[g].filter(function (x) { return x !== v; });
    syncControls();
    update({ focus: true, announce: 100 });
  });
  function clearAll() {
    state.q = '';
    GROUPS.forEach(function (g) { state.sel[g] = []; });
    syncControls();
    update({ focus: true, announce: 100 });
  }
  empty.querySelector('[data-clear]').addEventListener('click', clearAll);
  pager.addEventListener('click', function (event) {
    var button = event.target.closest('button[data-page]');
    if (!button) return;
    update({ page: parseInt(button.getAttribute('data-page'), 10), push: true, focus: true, announce: 100 });
  });
  toggle.addEventListener('click', function () {
    var open = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', String(open));
    panel.classList.toggle('is-open', open);
  });
  showResults.addEventListener('click', function () {
    toggle.setAttribute('aria-expanded', 'false');
    panel.classList.remove('is-open');
    heading.focus();
  });
  window.addEventListener('popstate', function () {
    readUrl();
    syncControls();
    render(100);
  });

  // ---- start ----
  panel.querySelectorAll('input[type="checkbox"]').forEach(function (box) {
    var row = box.closest('.check');
    (boxes[box.name] = boxes[box.name] || []).push({ input: box, row: row, count: row.querySelector('.count') });
  });
  fetch(root + 'search-index.json', { credentials: 'same-origin' })
    .then(function (response) { if (!response.ok) throw new Error(response.status); return response.json(); })
    .then(function (json) {
      data = json;
      labels = { topic: data.meta.topics, aud: data.meta.audiences, lang: data.meta.languages, era: data.meta.eras, type: {} };
      Object.keys(data.meta.types).forEach(function (k) { labels.type[k] = data.meta.types[k][1]; });
      data.docs.forEach(function (d) { byId[d.id] = d; });
      mini = new MiniSearch({
        fields: ['title', 'summary', 'topicText', 'typeText', 'place', 'year'],
        processTerm: function (term) { term = term.toLowerCase(); return STOP.indexOf(term) > -1 ? null : term; }
      });
      mini.addAll(data.docs);
      readUrl();
      syncControls();
      var changed = state.q || state.sort || state.page > 1 || GROUPS.some(function (g) { return state.sel[g].length; });
      render(changed ? 600 : undefined);
      app.classList.add('is-ready');
    })
    .catch(function () {
      note.hidden = false;
      note.textContent = 'Search couldn’t load. The newest publications are listed below, and every publication is on the All publications page.';
      app.classList.add('is-ready');
    });
})();
