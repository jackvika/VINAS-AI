"""Builds static/books/ind-as.json: the Indian Accounting Standards on financial statements, as notified.

    python brain/build_ind_as.py static/books

The Ind AS are made by the Central Government under section 133 of the Companies Act, 2013, and published in the Gazette of
India as the Annexure to the Companies (Indian Accounting Standards) Rules, 2015, with later amendments. Matter published in
the Official Gazette may be reproduced under section 52(1)(q) of the Copyright Act, 1957. The Ministry's own site turns away
scripts, so the text is read from ca2013.com, which sets out each standard as amended. Struck-out text (what an amendment
replaced) and the site's own notes on amendments are left out, and so are the paragraph numbers, the appendices and the
comparison with IFRS. A short line set wholly in bold at the head of a paragraph ("Complete set of financial statements")
is a heading. Requests go one at a time with a pause between them.
"""
import html
import json
import os
import re
import sys
import time
import urllib.request
from html.parser import HTMLParser

SITE = 'https://ca2013.com'
STANDARDS = [
    ('Ind AS 1', 'Presentation of Financial Statements', '/indian-accounting-standard-ind-1/'),
    ('Ind AS 7', 'Statement of Cash Flows', '/indian-accounting-standard-ind-7'),
    ('Ind AS 8', 'Accounting Policies, Changes in Accounting Estimates and Errors', '/rule/indian-accounting-standard-ind-8-2/'),
]
STOP = re.compile(r'^(?:appendix|comparison with|illustrative|implementation guidance|basis for conclusions)\b', re.I)
SKIP = re.compile(r'^\[?(?:refer appendix|not used|omitted|deleted)\b', re.I)


def get(path):
    req = urllib.request.Request(SITE + path, headers={'User-Agent': 'build-book/1.0 (VINAS study site; one request at a time)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8', errors='replace').replace('�', ' ')


class Reader(HTMLParser):
    """Paragraphs as (bold head, text): what each <p> or <li> says, with what is set in bold at its start."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.on, self.skip, self.bold, self.lead = [], [], False, 0, 0, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.skip:
            if tag in ('span', 'del', 'script', 'style', 'a'):
                self.skip += 1
            return
        if tag in ('del', 'script', 'style') or (tag == 'span' and 'ca-tip-body' in (a.get('class') or '')) or (tag == 'a' and self.on):
            self.skip = 1
        elif tag in ('p', 'li', 'h2', 'h3', 'h4'):
            self.flush()
            self.on = True
        elif tag in ('strong', 'b'):
            self.bold += 1
        elif tag == 'br' and self.on:
            # What stood in bold before the first line break may be a heading.
            if self.lead is None:
                self.lead = ''.join(t for t, b in self.buf if b).strip() if self.buf and all(b for t, b in self.buf if t.strip()) else ''
            self.buf.append(('\n', False))

    def handle_endtag(self, tag):
        if self.skip:
            if tag in ('span', 'del', 'script', 'style', 'a'):
                self.skip -= 1
            return
        if tag in ('p', 'li', 'h2', 'h3', 'h4'):
            self.flush()
        elif tag in ('strong', 'b'):
            self.bold = max(0, self.bold - 1)

    def handle_data(self, data):
        if self.on and not self.skip:
            self.buf.append((data, self.bold > 0))

    def flush(self):
        if self.on and self.buf:
            text = ''.join(t for t, _ in self.buf)
            self.out.append((self.lead or '', text))
        self.buf, self.on, self.lead = [], False, None


def clean(t):
    t = re.sub(r'\s+', ' ', t).strip()
    # The paragraph number ("10 A complete set", "38A An entity") goes; a list mark ("(a)") stays.
    t = re.sub(r'^\d{1,3}[A-Z]{0,2}\s+(?=[A-Z(])', '', t)
    # ... also where no space was left after it: "113An entity shall".
    t = re.sub(r'^\d{1,3}(?=[A-Z][a-z])', '', t)
    t = re.sub(r'\s*\[(?:Refer|refer)[^\]]*\]', '', t)
    return t.strip()


def standard(code, name, path):
    raw = get(path)
    # A standard is set out in the page's first tab, or, on its older pages, in the body of the post.
    start = raw.find('<div id="tab-2"')
    if start < 0 or '<strong>Objective' not in raw[start:start + 20000]:
        start = raw.find('<div class="entry-content">')
    end = raw.find("mailmunch-forms-after", start)
    r = Reader()
    r.feed(raw[start:end if end > 0 else None])
    r.flush()
    text, section, parent, lead_in = [], '', '', ''
    for lead, body in r.out:
        lines = [x for x in body.split('\n')]
        head = clean(lead)
        # A short line wholly in bold ("Notes", "Balance Sheet") heads the sections that follow it.
        if head and head == clean(' '.join(lines)) and len(head.split()) <= 8 and not re.match(r'^\d|^\(', head) and not head.endswith(('.', ':')):
            if STOP.match(head):
                break
            parent, section, lead_in = head, head, ''
            continue
        # A heading is a name, not a sentence: "An entity shall classify all other assets as non-current." is a rule.
        if head and len(head.split()) <= 10 and not re.match(r'^\d|^\(', head) and not head.endswith('.') and len(lines) > 1:
            if STOP.match(head):
                break
            section = f'{parent}: {head}' if parent and parent.lower() not in head.lower() else head
            lines, lead_in = lines[1:], ''
        t = clean(' '.join(lines))
        # A heading run into its paragraph with the number between: "Purpose of financial statements 9 Financial statements are ...".
        run = re.match(r'^([A-Z][A-Za-z,’\'/ -]{3,70}?)\s+\d{1,3}[A-Z]{0,2}\s+(?=[A-Z(])', t)
        if run and not run.group(1).rstrip().endswith('.'):
            if STOP.match(run.group(1)):
                break
            section, t, lead_in = run.group(1).strip(), t[run.end():], ''
        if STOP.match(t) and len(t.split()) <= 8:
            break
        if not t or SKIP.match(t) or t.startswith('Indian Accounting Standard') or 'paragraphs set in bold type' in t or len(t.split()) < 3:
            continue
        # The points of a list, each under the line that leads into it: "The notes shall: (a) present ...; (b) disclose ..."
        # become "The notes shall present ..." and "The notes shall disclose ...", each a sentence of its own. Without such a
        # line a point ("A balance sheet as at the end of the period") stays a point.
        if re.match(r'^\([a-z]{1,3}\)\s', t):
            for point in re.split(r';\s*(?:and\s+|or\s+)?(?=\([a-z]{1,3}\)\s)', t):
                point = re.sub(r'^\([a-z]{1,3}\)\s+', '', point).strip().rstrip(' ;,.')
                point = re.sub(r'[;,]?\s+(?:and|or)$', '', point)
                if len(point.split()) < 2:
                    continue
                if lead_in:
                    text.append([section, 'p', f'{lead_in} {point[0].lower()}{point[1:]}.'])
                else:
                    text.append([section, 'i', point[0].upper() + point[1:]])
            continue
        lead_in = t[:-1].strip() if t.endswith(':') and len(t.split()) <= 8 else ''
        if lead_in or len(t.split()) < 6:
            continue
        text.append([section, 'p', t])
    return {'chapter': int(code.split()[-1]), 'in': 'Indian Accounting Standards', 'title': f'{code}, {name}', 'slug': SITE + path, 'text': text}


def build(folder):
    modules = []
    for code, name, path in STANDARDS:
        m = standard(code, name, path)
        modules.append(m)
        print(f'{code:9s} {len(m["text"]):4d} lines {sum(len(t[2].split()) for t in m["text"]):6d} words', flush=True)
        time.sleep(2)
    path = os.path.join(folder, 'ind-as.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'id': 'ind-as', 'title': 'Indian Accounting Standards (Ind AS)', 'by': 'Ministry of Corporate Affairs, Government of India',
                   'licence': 'Official Gazette of India, reproduced under section 52(1)(q) of the Copyright Act, 1957', 'source': SITE, 'base': '', 'modules': modules},
                  f, ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    build(sys.argv[1])
