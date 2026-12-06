"""Builds static/books/<id>.json from an open textbook given as a PDF with a table of contents, such as a Pressbooks print PDF.

    python brain/build_pdf_book.py <book.pdf> static/books <id> "<title>" "<by>" "<licence>" <source url>

    python brain/build_pdf_book.py Introduction-to-Human-Resource-Management.pdf static/books hrm-intro
        "Introduction to Human Resource Management" "Dylan Polkinghorne, UW-Green Bay (Pressbooks)" "CC BY-NC-SA 4.0"
        https://wisconsin.pressbooks.pub/introhrm/

Each section of the table of contents under a chapter is one part of the book. Within it, the size of the type tells a heading
from running text: the section's own title is the largest, a heading is larger than the text, and page headers, footers and
footnotes are smaller. A line that starts with a number or a bullet is a point. Learning objectives, key takeaways, exercises,
cases and boxes of questions are left out, and so is a sentence that only points elsewhere ("We discuss this in Chapter 5").
The PDF is not kept in the repository; only the JSON is.

Books named after the source URL are other editions of the same text: a paragraph that they mostly say already is left out.

    python brain/build_pdf_book.py Full.pdf static/books hrm-beginning "Beginning Management of Human Resources" "..." "CC BY-NC-SA 3.0"
        https://biz.libretexts.org/ static/books/hrm-intro.json
"""
import json
import os
import re
import sys

import pymupdf

# Parts and boxes that teach nothing to a reader of answers.
SKIP = re.compile(r'^(?:\d+(?:\.\d+)*\s+)?(?:cases? and problems|chapter (?:summary|review|case|exercises?)|key takeaways?|exercises?|learning objectives?|human resource recall|fortune 500 focus|how would you handle this\??|team activity|chapter case|case stud(?:y|ies)|discussion questions?|review questions?|references?|bibliography|glossary|endnotes?|footnotes?|attributions?|licen[cs]e|contents|about the (?:book|author)s?|acknowledg(?:e)?ments?|appendix.*|index)$', re.I)
POINTER = re.compile(r'\b(?:Chapter \d+|Section \d+(?:\.\d+)+|Figure \d+\.\d+|Table \d+\.\d+|Note \d+\.\d+|this chapter|this section|the next chapter|the next section)\b', re.I)
JUNK = re.compile(r'interactive element|view this youtube|youtube video online|youtube.com/watch|scan the qr|click to see|href=|class="|view this (?:video|animation)|watch this video|\(click', re.I)
ITEM = re.compile(r'^(?:\d{1,2}[.)]|[•●▪◦‣\-–]|[a-z][.)])\s+')
SENTENCE = re.compile(r'(?<=[.!?])\s+(?=[A-Z“"(])')


def slug(s):
    return re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', s.lower().replace("'", '').replace('’', ''))).strip('-')


def body_size(doc, pages):
    """The size of the running text: the size with the most characters."""
    counts = {}
    for i in pages:
        for b in doc[i].get_text('dict')['blocks']:
            for l in b.get('lines', []):
                for s in l['spans']:
                    if s['text'].strip():
                        k = round(s['size'], 1)
                        counts[k] = counts.get(k, 0) + len(s['text'])
    return max(counts, key=counts.get)


def lines_of(doc, start, end, text_size):
    """Each line of the pages as (kind, text): 'title', 'head', 'bold', 'text' or None for what is left out."""
    out = []
    for i in range(start, end):
        for b in doc[i].get_text('dict')['blocks']:
            first = True
            for l in b.get('lines', []):
                spans = [s for s in l['spans'] if s['text'].strip()]
                if not spans:
                    continue
                main = max(spans, key=lambda s: len(s['text']))
                size = round(main['size'], 1)
                # Footnote marks set small within a line are not words.
                t = ''.join(s['text'] for s in l['spans'] if round(s['size'], 1) >= text_size - 2.5 or not s['text'].strip())
                t = re.sub(r'\s+', ' ', t).strip()
                if not t:
                    continue
                # Page headers and footers: "99 | 4.1 THE RECRUITMENT PROCESS" (Pressbooks), "3 (1.2.1)" (LibreTexts).
                if size < text_size - 1.5 or re.match(r'^\d+ \| |.* \| \d+$|^\d+ \(\d+(?:\.\d+)*\)$', t):
                    kind = None
                elif size >= text_size * 1.8:
                    kind = 'title'
                elif size >= text_size + 2.5:
                    kind = 'head'
                elif all(s['flags'] & 16 for s in spans) and len(t.split()) <= 10 and not t.endswith('.'):
                    kind = 'bold'
                else:
                    kind = 'text'
                out.append((kind, t, first, i))
                first = False
    return out


def paragraphs(lines):
    """Joins the lines into [section, kind, text], kind 'p' for a paragraph and 'i' for a point."""
    out = []
    section = ''
    skipping = False
    goals = False
    cur = None
    # Numbered lines before any text of a section are its learning goals, also where no label stands before them.
    opening = True
    def flush():
        nonlocal cur
        if cur:
            t = re.sub(r'\s+', ' ', cur[2]).strip()
            t = re.sub(r'(\w)- (\w)', r'\1-\2', t)
            if cur[1] == 'i':
                t = ITEM.sub('', t)
            # A sentence that points at a chapter, section, figure or table goes; the rest of the paragraph stays.
            kept = [s for s in SENTENCE.split(t) if not POINTER.search(s) and not re.match(r'^(?:Figure|Table|Source|Note)\b', s)]
            t = ' '.join(kept).strip()
            # What a printed web page leaves behind: notes on videos and interactive parts, bits of code, and tables read as text.
            words = t.split()
            if JUNK.search(t) or (words and (sum(bool(re.search(r'\d', w)) for w in words) / len(words) > 0.3 or sum(w.isupper() and len(w) > 1 for w in words) / len(words) > 0.4)):
                t = ''
            if len(t.split()) >= (2 if cur[1] == 'i' else 5):
                out.append([cur[0], cur[1], t])
        cur = None
    for kind, t, first, page in lines:
        if kind is None or kind == 'title':
            continue
        if kind in ('head', 'bold') or (kind == 'text' and re.match(r'^(?:Learning Objectives?|Key Takeaways?|Exercises?)$', t, re.I)):
            flush()
            name = t.strip()
            goals = bool(re.match(r'^learning objectives?$', name, re.I))
            # Only the numbered goals under "Learning Objectives" go; the text after them is the opening of the section.
            skipping = bool(SKIP.match(name)) and not goals
            if not skipping and kind == 'head':
                section = name
            continue
        if skipping:
            continue
        is_item = bool(ITEM.match(t))
        if opening and is_item and re.match(r'^\d', t) and not out and not cur:
            continue
        opening = False
        if goals:
            # The numbered goals that follow "Learning Objectives" are questions, not answers.
            if is_item:
                continue
            goals = False
        if is_item:
            flush()
            cur = [section, 'i', t]
        elif cur and not first and (cur[1] == 'p' or t[:1].islower()):
            cur[2] += ' ' + t
        elif cur and first and not re.search(r'[.!?:”"’)]$', cur[2]) and (cur[1] == 'p' or t[:1].islower()):
            # A paragraph that goes on into the next block or onto the next page: its sentence is not over.
            cur[2] += ' ' + t
        else:
            flush()
            cur = [section, 'p', t]
    flush()
    # A heading that only names the book's own parts is no help.
    return [x if not re.match(r'^\d+(?:\.\d+)*\s', x[0]) else [re.sub(r'^\d+(?:\.\d+)*\s+', '', x[0]), x[1], x[2]] for x in out]


def known_sentences(paths):
    """The sentences of books already here, to leave out what another edition of the same text says again."""
    out = set()
    for p in paths:
        book = json.load(open(p, encoding='utf-8'))
        out |= {norm(x) for m in book['modules'] for _, _, t in m['text'] for x in SENTENCE.split(t)}
    return out


def norm(s):
    return re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()


def build(pdf, folder, book_id, title, by, licence, source, *known):
    doc = pymupdf.open(pdf)
    told = known_sentences(known)
    toc = doc.get_toc()
    if not toc:
        raise SystemExit('The PDF has no table of contents.')
    text_size = body_size(doc, range(min(30, doc.page_count), min(80, doc.page_count)))
    modules = []
    chapter, within = 0, ''
    # A chapter is "Chapter 1: ..." (Pressbooks) or "1: ..." (LibreTexts); a section is "1.2 ..." or "1.2: ...", at whatever level.
    is_chapter = lambda n: re.match(r'^(?:chapter\s+)?\d+\s*:\s', n, re.I)
    is_section = lambda n: re.match(r'^\d+\.\d+:?\s', n)
    entries = [(level, re.sub(r'\s+', ' ', name).strip(), page) for level, name, page in toc]
    for k, (level, name, page) in enumerate(entries):
        if level == 1 and is_chapter(name):
            chapter += 1
            within = re.sub(r'^(?:chapter\s+)?\d+\s*:\s*', '', name, flags=re.I)
            continue
        head = re.sub(r'^\d+(?:\.\d+)*:?\s+', '', name)
        # "1.1: Introduction" opens a chapter with a story, and answers nothing.
        if not is_section(name) or not chapter or SKIP.match(head) or re.match(r'^introduction$', head, re.I):
            continue
        end = next((p for (_, n, p) in entries[k + 1:] if (is_chapter(n) or is_section(n) or SKIP.match(n)) and p > page), doc.page_count + 1)
        text = paragraphs(lines_of(doc, page - 1, end - 1, text_size))
        seen, kept = set(), []
        for line in text:
            parts = [x for x in SENTENCE.split(line[2]) if len(x.split()) >= 4]
            # A paragraph that another book here already says, for the most part, is left out; a point is kept with its list.
            if told and line[1] == 'p' and parts and sum(norm(x) in told for x in parts) / len(parts) >= 0.5:
                continue
            if told and line[1] == 'i' and norm(line[2]) in told:
                continue
            if line[2] not in seen:
                seen.add(line[2])
                kept.append(line)
        if sum(len(t.split()) for _, _, t in kept) > (40 if told else 80):
            modules.append({'chapter': chapter, 'in': within, 'title': head, 'slug': f'{chapter}-{len(modules) + 1}-{slug(head)}', 'text': kept})
    path = os.path.join(folder, f'{book_id}.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'id': book_id, 'title': title, 'by': by, 'licence': licence, 'source': source, 'base': source.rstrip('/') + '/#', 'modules': modules},
                  f, ensure_ascii=False, separators=(',', ':'))
    words = sum(len(t.split()) for m in modules for _, _, t in m['text'])
    print(f'{book_id:30s} {len(modules):4d} sections {words:7d} words {os.path.getsize(path) / 1e6:.2f} MB')


if __name__ == '__main__':
    if len(sys.argv) < 8:
        raise SystemExit(__doc__)
    build(*sys.argv[1:])
