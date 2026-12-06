# Rural Housing Research Library (concept)

A working concept of a research library for the Housing Assistance Council's website, built by [Sirocco Labs](https://siroccolabs.com) for HAC's 2026 website redesign RFP.

**Try it:** https://sirocco-labs.github.io/hac-research-library/

> This is a concept. It is not an official Housing Assistance Council website, and HAC has not reviewed it. Publication titles, dates and files belong to HAC. The short summaries were written by Sirocco Labs. See [CONTENT-NOTICE.md](CONTENT-NOTICE.md).

## What it shows

HAC has published research, guides and fact sheets for decades. On today's ruralhome.org they are spread across department pages, 107 categories and 558 tags, and PDF links rarely say how big a file is. This concept tests a simpler model with 131 of HAC's real publications:

- **One place to search.** Results update as you type, matching words are highlighted, and screen readers hear how many results there are.
- **Filters that make sense to visitors:** type, 20 plain-language topics, who it's written for, year and language (including Español).
- **A page for every publication** with a plain-language summary, the file type and size before you download, a warning for large files, related publications, a citation you can copy, and a form to request an accessible format (a demo that sends nothing).
- **Browse without searching:** topic pages and a single list of all publications by year, which also work with JavaScript turned off.

The site's [Try it page](https://sirocco-labs.github.io/hac-research-library/try-it/) walks through six short tasks.

## Accessibility

The target is WCAG 2.2 Level AA, the standard in HAC's RFP. Every change to this repository runs these checks before anything is published:

| Check | What it does |
| --- | --- |
| axe-core | Scans 16 kinds of page for WCAG 2.0, 2.1 and 2.2 Level A and AA problems, at desktop and phone sizes |
| Reflow | Confirms no page needs sideways scrolling at 320 pixels wide |
| Keyboard | Uses the skip link, search box, filters, page buttons and request form with the keyboard only |
| Announcements | Confirms screen readers are told how many results a search returns |
| Form errors | Confirms errors are listed, tied to their fields, and that focus moves to them |
| Privacy | Confirms no page loads anything from another website and the Content Security Policy logs no errors |
| Links | Confirms every link and file inside the site exists |

Automated tools catch only some problems. Screen reader testing (NVDA, JAWS, VoiceOver, TalkBack) and sessions with people who use assistive technology are part of the full project plan. The site's [accessibility page](https://sirocco-labs.github.io/hac-research-library/accessibility/) lists what was built in and what hasn't been tested yet.

## Privacy and security

- No cookies, analytics or tracking.
- Fonts, scripts and the search index are served from this site. Visitors' browsers don't contact any other company.
- A Content Security Policy allows scripts and styles from this site only, and the pages contain no inline scripts.
- It is a static site with no database and no logins.
- Pages are marked `noindex` so search engines don't confuse this concept with HAC's real site.

## How it's built

```
src/data/publications.json   one data file: every publication's title, date, links, file size, topics and summary
          |
          v
build.py                     makes a page for each publication and topic, plus the library and a search index
          |
          v
tests/test_site.py           links, axe-core, reflow, keyboard, form errors and privacy checks
          |
          v
GitHub Pages                 published only if every test passes
```

| Folder or file | What it is |
| --- | --- |
| `src/data/publications.json` | The 131 publications. This is the only content file. |
| `src/templates/` | Page layouts (HTML with Jinja2) |
| `src/static/css/site.css` | All styles, using colors from HAC's current palette |
| `src/static/js/library.js` | Search, filters, sorting and pages in the library |
| `src/static/js/site.js` | Copy citation and the demo request form |
| `build.py` | Builds the finished site into `_site/` |
| `tests/test_site.py` | The automated checks described above |
| `.github/workflows/deploy.yml` | Builds, tests and publishes on every change |

## How this maps to WordPress

In the full project, the same model runs in WordPress so HAC staff can publish without a developer:

| In this concept | In WordPress |
| --- | --- |
| One entry per publication | A "Publication" post type with fields for summary, date, language and PDF |
| Type, topic and audience | Three taxonomies with fixed lists, so terms stay consistent |
| PDF size and large-file warning | Read automatically from the media library |
| Search and filters | SearchWP, which also searches the text inside PDFs |
| Request an accessible format | A form that emails HAC staff |
| Automated tests on every change | The same checks run against the WordPress theme before each release |

## Run it on your computer

You need Python 3.10 or newer and Node.js 20 or newer.

```bash
npm ci                                  # fonts, search library and axe-core
pip install -r requirements.txt         # Jinja2 and Playwright
python build.py                         # builds the site into _site/
python -m http.server -d _site 8000     # then open http://localhost:8000
```

To run the tests:

```bash
python -m playwright install chromium
python tests/test_site.py
```

The tests serve the site at `/hac-research-library/`, the same address GitHub Pages uses. To publish somewhere else, set `SITE_BASE` (for example `SITE_BASE=/ python build.py`), which the 404 page needs.

## Content and licenses

- Code: [MIT License](LICENSE), copyright Sirocco, LLC.
- Publication titles, dates, files and links: Housing Assistance Council. See [CONTENT-NOTICE.md](CONTENT-NOTICE.md).
- Summaries: written by Sirocco Labs for this concept.
- Oswald and Montserrat typefaces: SIL Open Font License 1.1.
- MiniSearch: MIT License. axe-core (tests only): Mozilla Public License 2.0.

## Contact

Sirocco Labs, Minneapolis, Minnesota. Email hello@siroccolabs.com.
