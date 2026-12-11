"""Builds static/books/epg-*.json and open-*.json from open books on Pressbooks sites, read through their public API.

    python brain/build_pressbooks.py static/books                 all books below
    python brain/build_pressbooks.py static/books epg-economics   one of them

The books are the e-PG Pathshala management series (UGC, Government of India), published by INFLIBNET Centre at
ebooks.inflibnet.ac.in under CC BY-NC 4.0, written for Indian courses, and, for subjects the Indian books do not cover, open textbooks of BCcampus (British Columbia), whose
licences are given below. A book whose metadata names another licence than the one written here is refused.
Each chapter is one part of a book. In a chapter, a short line set wholly in bold ("MEANING OF ACCOUNTING:") is a heading;
learning objectives, summaries, references, quizzes, video links, tables and figures are left out, and so is a sentence that
points at a figure or a table. Requests go one at a time with a pause between them.
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser

EPG = 'https://ebooks.inflibnet.ac.in'
BY_EPG = 'e-PG Pathshala (UGC), INFLIBNET Centre'
# id, address of the book, title, by, licence (as in the book's metadata, checked again on every build)
# Only the books of the series whose metadata says CC BY-NC 4.0; on 6 December 2026 the other eleven (accounting, HRM, strategy,
# MIS, communication, entrepreneurship, services marketing, business environment, organisation behaviour, marketing and
# quantitative techniques) said "All Rights Reserved", and are not used.
BOOKS = [
    ('epg-operations', f'{EPG}/mgmtp04', 'Operations Management', BY_EPG, 'by-nc/4.0'),
    ('epg-management', f'{EPG}/mgmtp05', 'Principles and Practices of Management', BY_EPG, 'by-nc/4.0'),
    ('epg-international', f'{EPG}/mgmtp08', 'International Business Operations', BY_EPG, 'by-nc/4.0'),
    ('epg-economics', f'{EPG}/mgmtp11', 'Managerial Economics', BY_EPG, 'by-nc/4.0'),
    # Added on 7 December 2026. BCcampus's list of books, read through the same API, gave these; the HRM book of its second
    # edition is CC BY-NC-ND (no changes allowed) and is not used.
    ('open-hrm', 'https://pressbooks.bccampus.ca/hrm1stcanadianedition', 'Introduction to Human Resource Management, First Canadian Edition', 'BCcampus', 'by-nc-sa/4.0'),
    ('open-marketing', 'https://opentextbc.ca/principlesofmarketingh5p', 'Principles of Marketing, H5P Edition', 'BCcampus', 'by-nc-sa/4.0'),
    ('open-consumer', 'https://opentextbc.ca/introconsumerbehaviour', 'Introduction to Consumer Behaviour', 'BCcampus', 'by-nc-sa/4.0'),
    ('open-digital-marketing', 'https://opentextbc.ca/foundationsdigitalmarketing', 'Foundations in Digital Marketing', 'BCcampus', 'by/4.0'),
    ('open-strategy', 'https://opentextbc.ca/strategicmanagement', 'Mastering Strategic Management, First Canadian Edition', 'BCcampus', 'by-nc-sa/4.0'),
    ('open-business', 'https://pressbooks.bccampus.ca/businessessentials', 'Business Essentials', 'BCcampus', 'by-nc-sa/4.0'),
    ('open-ecommerce', 'https://opentextbc.ca/electroniccommerce', 'Electronic Commerce: The Strategic Perspective', 'BCcampus', 'by/4.0'),
]
NAMES = {'by/4.0': 'CC BY 4.0', 'by-sa/4.0': 'CC BY-SA 4.0', 'by-nc/4.0': 'CC BY-NC 4.0', 'by-nc-sa/4.0': 'CC BY-NC-SA 4.0'}
SKIP = re.compile(r'^(?:learning (?:objectives?|outcomes?)|objectives?|summary|conclusion|references?|bibliography|suggested readings?|further readings?|web ?links?|you can view|self[- ]check|quiz|questions?|exercises?|assignments?|did you know|points? to (?:remember|ponder)|key words?|glossary|case stud(?:y|ies)|multiple choice|mcqs?|answers?|table of contents|quadrant|e-?text|video|key takeaways?|(?:media |text )?attributions?|discussion questions?|review questions?|chapter (?:summary|case|review|questions?)|fortune 500|activit(?:y|ies)|(?:managerial decision|individual|group|team|end[- ]of[- ]chapter) (?:exercises?|activit(?:y|ies))|how would you handle|what.s the right|ethical dilemma|test yourself|check your understanding|try it|reflect(?:ion)?(?: questions?)?|critical thinking|additional resources|footnotes?)\b', re.I)
POINTER = re.compile(r'\b(?:figure|fig\.|table|chart|exhibit|diagram|graph)\s*(?:no\.?\s*)?\d|\b(?:the )?(?:figure|table|diagram|graph|chart) (?:below|above|given)|\b(?:shown|given|illustrated) (?:below|above)|\bas follows:?$|\bin this (?:module|chapter|unit|lesson)\b|\bthe next (?:module|chapter|unit)\b', re.I)
JUNK = re.compile(r'youtu|https?://|www\.|click here|scan the qr|interactive element', re.I)
SENTENCE = re.compile(r'(?<=[.!?])\s+(?=[A-Z“"(])')


def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'build-book/1.0 (VINAS study site; one request at a time)'})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            # WordPress answers 400 for a page after the last one.
            if e.code == 400 and 'page=' in url:
                return []
            time.sleep(3 * (attempt + 1))
        except OSError:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(url)


class Reader(HTMLParser):
    """The blocks of a chapter in order: ('h', text) for a heading, ('p', text) or ('i', text) for text and points."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.kind, self.skip, self.bold, self.total = [], [], None, 0, 0, 0

    def handle_starttag(self, tag, attrs):
        if tag in ('table', 'figure', 'script', 'style', 'iframe', 'video', 'nav', 'sup'):
            self.skip += 1
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.start('h')
        elif tag == 'li':
            self.start('i')
        elif tag == 'p':
            self.start('p')
        elif tag in ('strong', 'b'):
            self.bold += 1
        elif tag == 'br' and self.kind:
            self.buf.append((' ', bool(self.bold)))

    def handle_endtag(self, tag):
        if tag in ('table', 'figure', 'script', 'style', 'iframe', 'video', 'nav', 'sup'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'p'):
            self.end()
        elif tag in ('strong', 'b'):
            self.bold = max(0, self.bold - 1)

    def handle_data(self, data):
        if self.kind and not self.skip:
            self.buf.append((data, bool(self.bold)))

    def start(self, kind):
        self.end()
        self.kind = kind

    def end(self):
        if self.kind:
            text = re.sub(r'\s+', ' ', ''.join(t for t, _ in self.buf)).strip()
            bold = ''.join(t for t, b in self.buf if b).strip()
            if text:
                kind = self.kind
                # A short line set wholly in bold is a heading.
                if kind == 'p' and bold and re.sub(r'\s+', ' ', bold) == text and len(text.split()) <= 12:
                    kind = 'h'
                self.out.append((kind, text))
        self.buf, self.kind = [], None


def heading(t):
    t = re.sub(r'^(?:figure|fig\.|table)\s*\d+\s*[:.-]\s*', '', t.strip(' :.-–'), flags=re.I)
    t = re.sub(r'^[\d.()ivx]+\s*[-.)]?\s+', '', t).strip(' :.-–')
    return t.title() if t.isupper() else t


def chapter_text(raw):
    r = Reader()
    r.feed(raw)
    r.end()
    out, section, skipping = [], '', False
    for kind, t in r.out:
        # "Learning Outcome:" set as a point or a line of its own is a heading too.
        if kind != 'h' and len(t.split()) <= 6 and t.rstrip().endswith(':') and SKIP.match(heading(t)):
            kind = 'h'
        if kind == 'h':
            name = heading(t)
            skipping = bool(SKIP.match(name))
            if not skipping:
                section = name
            continue
        if skipping or JUNK.search(t):
            continue
        kept = [s for s in SENTENCE.split(t) if not POINTER.search(s)]
        t = ' '.join(kept).strip()
        words = t.split()
        if len(words) < (2 if kind == 'i' else 6) or sum(bool(re.search(r'\d', w)) for w in words) / len(words) > 0.3:
            continue
        out.append([section, kind, t])
    seen, kept = set(), []
    for line in out:
        if line[2] not in seen:
            seen.add(line[2])
            kept.append(line)
    return kept


def build(book_id, base, title, by, expected, folder):
    meta = get(f'{base}/wp-json/pressbooks/v2/metadata')
    licence = json.dumps(meta.get('license', '')).replace(r'\/', '/')
    if f'licenses/{expected}' not in licence:
        raise SystemExit(f'{book_id}: licence not as expected: {licence[:200]}')
    name = NAMES[expected]
    parts = {p['id']: html.unescape(p['title']['rendered']) for p in get(f'{base}/wp-json/pressbooks/v2/parts?per_page=100&_fields=id,title')}
    chapters, page = [], 1
    while True:
        got = get(f'{base}/wp-json/pressbooks/v2/chapters?per_page=20&page={page}&_fields=id,title,link,part,content,menu_order')
        if not got:
            break
        chapters += got
        if len(got) < 20:
            break
        page += 1
        time.sleep(1)
    modules = []
    for n, c in enumerate(chapters, 1):
        text = chapter_text(c['content']['rendered'])
        if sum(len(t.split()) for _, _, t in text) < 80:
            continue
        head = re.sub(r'\s+', ' ', html.unescape(c['title']['rendered'])).strip()
        modules.append({'chapter': n, 'in': parts.get(c.get('part'), title), 'title': head, 'slug': c['link'], 'text': text})
    path = os.path.join(folder, f'{book_id}.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'id': book_id, 'title': title, 'by': by, 'licence': name, 'source': base + '/', 'base': '', 'modules': modules},
                  f, ensure_ascii=False, separators=(',', ':'))
    words = sum(len(t.split()) for m in modules for _, _, t in m['text'])
    print(f'{book_id:24s} {len(modules):4d} chapters {words:7d} words {os.path.getsize(path) / 1e6:.2f} MB', flush=True)


if __name__ == '__main__':
    os.makedirs(sys.argv[1], exist_ok=True)
    for book in BOOKS:
        if len(sys.argv) < 3 or book[0] in sys.argv[2:]:
            build(*book, sys.argv[1])
            time.sleep(2)
