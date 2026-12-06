/* Small enhancements used on every page: copy a citation, and the demo
   accessible-format request form. Nothing here sends data anywhere. */
(function () {
  'use strict';

  // Copy citation
  document.querySelectorAll('[data-copy]').forEach(function (button) {
    var source = document.getElementById(button.getAttribute('data-copy'));
    var status = button.parentNode.querySelector('.copy-status');
    var timer;
    button.addEventListener('click', function () {
      var text = source.textContent.replace(/\s+/g, ' ').trim();
      function say(message) {
        clearTimeout(timer);
        status.textContent = message;
        timer = setTimeout(function () { status.textContent = ''; }, 5000);
      }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(
          function () { say('Citation copied.'); },
          function () { say('Copying didn’t work. Select the citation and copy it.'); });
      } else {
        say('Copying didn’t work. Select the citation and copy it.');
      }
    });
  });

  // Demo request form
  var form = document.getElementById('request-form');
  if (!form) return;
  var summary = document.getElementById('error-summary');
  var list = document.getElementById('error-list');
  var done = document.getElementById('request-done');
  var EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

  function setError(field, message) {
    var wrap = field.closest('.field');
    var error = wrap.querySelector('.error');
    var control = wrap.tagName === 'FIELDSET' ? wrap : field;
    var ids = (control.getAttribute('aria-describedby') || '').split(' ').filter(function (id) { return id && id !== error.id; });
    if (message) {
      error.textContent = message;
      error.hidden = false;
      wrap.classList.add('has-error');
      ids.unshift(error.id);
      wrap.querySelectorAll('input, textarea').forEach(function (el) { el.setAttribute('aria-invalid', 'true'); });
    } else {
      error.textContent = '';
      error.hidden = true;
      wrap.classList.remove('has-error');
      wrap.querySelectorAll('input, textarea').forEach(function (el) { el.removeAttribute('aria-invalid'); });
    }
    if (ids.length) control.setAttribute('aria-describedby', ids.join(' '));
    else control.removeAttribute('aria-describedby');
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    var f = form.elements;
    var format = form.querySelector('input[name="format"]:checked');
    var errors = [];
    var name = f.name.value.trim();
    var email = f.email.value.trim();
    var notes = f.notes.value.trim();
    [f.name, f.email, f.notes, form.querySelector('input[name="format"]')].forEach(function (el) { setError(el, ''); });

    if (!name) errors.push([f.name, 'Enter your name']);
    if (!email) errors.push([f.email, 'Enter your email address']);
    else if (!EMAIL.test(email)) errors.push([f.email, 'Enter an email address in the right format, like name@example.org']);
    if (!format) errors.push([form.querySelector('input[name="format"]'), 'Choose the format you need']);
    else if (format.value === 'other' && !notes) errors.push([f.notes, 'Tell us which format you need']);

    if (errors.length) {
      list.innerHTML = '';
      errors.forEach(function (e) {
        setError(e[0], e[1]);
        var li = document.createElement('li');
        var a = document.createElement('a');
        a.href = '#' + e[0].id;
        a.textContent = e[1];
        li.appendChild(a);
        list.appendChild(li);
      });
      summary.hidden = false;
      summary.focus();
      return;
    }
    summary.hidden = true;
    form.hidden = true;
    done.querySelector('[data-format]').textContent = format.nextElementSibling.textContent.toLowerCase();
    done.hidden = false;
    done.focus();
  });

  // Links in the error summary move focus to the field, not just the page.
  summary.addEventListener('click', function (event) {
    var link = event.target.closest('a');
    if (!link) return;
    event.preventDefault();
    var target = document.getElementById(link.getAttribute('href').slice(1));
    if (!target) return;
    var label = target.closest('.field').querySelector('label, legend');
    target.focus({ preventScroll: true });
    (label || target).scrollIntoView({ block: 'center' });
  });

  document.getElementById('request-again').addEventListener('click', function () {
    form.reset();
    done.hidden = true;
    form.hidden = false;
    form.elements.name.focus();
  });
})();
