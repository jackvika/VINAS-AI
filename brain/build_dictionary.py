"""Builds static/dictionary.json: the business terms of the course with what they mean, as the sources define them.

    python brain/build_dictionary.py <folder of notes PDFs> static

Two kinds of source. The glossaries of the site owner's class notes (a table of term and meaning near the end of each set of
notes, read from the PDFs, which are not in the repository), and the "Key terms" sections of the open textbooks in
static/books ("Span of control: the number of ..."). A term keeps every definition it has, the class notes' first, so that
an answer can begin with the one the course itself uses. The questions ask for terms by name, so each is kept under its name
in small letters.
"""
import glob
import json
import os
import re
import sys

import pymupdf

KEY = re.compile(r'^(?:key terms?|glossary|vocabulary|key concepts)\b', re.I)
ENTRY = re.compile(r'^([A-Z][^:]{1,60}?):\s+(.{12,})$')
# Where a glossary of the notes ends.
END = re.compile(r'TERMINAL QUESTIONS|Exam Practice|\bQUESTIONS\b|REFERENCES|Answer Key|SELF-ASSESSMENT|KEY ANSWERS', re.I)


def clean(t):
    return re.sub(r'\s+', ' ', (t or '').replace('​', ' ')).strip()


def notes_book(name):
    """The book of class notes a PDF belongs to, by its file name."""
    n = name.lower()
    return ('notes-accounting' if 'accounting' in n else 'notes-business-law' if re.search(r'law|sale of goods|partnership', n)
            else 'notes-economics' if 'economics' in n else 'notes-communication' if re.search(r'communication|reading|listening', n) else 'notes-management')


def from_notes(folder):
    """(term, meaning, source) from the glossary tables of the notes PDFs; a cell that runs on into the next row is joined."""
    out = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith('.pdf'):
            continue
        doc = pymupdf.open(os.path.join(folder, name))
        on, rows = False, []
        for page in doc:
            text = page.get_text()
            if re.search(r'^\s*(?:\d+\.\s*|Part \d+:\s*)?(?:GLOSSARY|Glossary)', text, re.M):
                on = True
            if not on:
                continue
            for table in page.find_tables().tables:
                for row in table.extract():
                    cells = [clean(c) for c in row]
                    if len(cells) < 2:
                        continue
                    term, meaning = cells[0], ' '.join(c for c in cells[1:] if c)
                    if not term and rows and meaning:
                        rows[-1][1] = f'{rows[-1][1]} {meaning}'
                    elif term and meaning:
                        rows.append([term, meaning])
            if END.search(text) and rows:
                on = False
        for term, meaning in rows:
            # A meaning that ran into the next row ("... shared understanding. Sender The individual ...") ends where that begins.
            meaning = re.sub(r'(?<=\.)\s+[A-Z][\w-]*(?:\s[A-Z][\w-]*){0,3}\s+(?:The|A|An)\s.*$', '', meaning)
            # A row of a table of differences ("Deals with ... | Deals with ...") is no entry of a glossary.
            if re.match(r'^(?:term|word|meaning|basis|point)\b', term, re.I) or not 1 <= len(term.split()) <= 7 or len(meaning.split()) < 4 or meaning.lower().startswith(term.lower()[:12]):
                continue
            out.append((term.strip(' :'), meaning.rstrip(' ;'), notes_book(name), '', 'Glossary of the BBA Semester 1 class notes', ''))
    return out


def from_books(folder):
    """(term, meaning, source, url) from the "Key terms" sections of the books."""
    out = []
    for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
        book = json.load(open(path, encoding='utf-8'))
        for m in book['modules']:
            for section, _, text in m['text']:
                if not KEY.match(section or ''):
                    continue
                for piece in re.split(r'(?<=\.)\s+(?=[A-Z][^:]{1,60}:\s)', text):
                    hit = ENTRY.match(piece.strip())
                    if hit and len(hit.group(1).split()) <= 7:
                        out.append((hit.group(1).strip(), hit.group(2).strip(), book['id'], book.get('base', '') + m['slug'], f"{book['title']}, {book['by']}", book.get('licence', '')))
    return out


def build(notes, static):
    entries = from_notes(notes) + from_books(os.path.join(static, 'books'))
    terms = {}
    # Each meaning: [term as written, meaning, source id, address, source as named, licence].
    for term, meaning, source, url, named, licence in entries:
        k = re.sub(r'\s+', ' ', term.lower()).strip()
        meaning = meaning[0].upper() + meaning[1:]
        if not meaning.endswith(('.', ')')):
            meaning += '.'
        have = terms.setdefault(k, [])
        if not any(m[1].lower() == meaning.lower() for m in have):
            have.append([term, meaning, source, url, named, licence])
    # The class notes' meaning first: the course's own words.
    for k in terms:
        terms[k].sort(key=lambda m: not m[2].startswith('notes'))
    path = os.path.join(static, 'dictionary.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'about': 'Business terms and their meanings: the glossaries of the BBA Semester 1 class notes, and the key terms of the open textbooks in static/books. Built by brain/build_dictionary.py.', 'terms': terms}, f, ensure_ascii=False, separators=(',', ':'))
    notes_n = sum(1 for v in terms.values() if any(m[2].startswith('notes') for m in v))
    print(f'{len(terms)} terms ({notes_n} from the class notes), {os.path.getsize(path) / 1e6:.2f} MB')
    # For reading questions: each term of two words or more, with the subjects whose books define it (static/bba.json).
    bba = json.load(open(os.path.join(static, 'bba.json'), encoding='utf-8'))
    named = []
    for k, meanings in sorted(terms.items()):
        if len(k.split()) < 2 or len(k.split()) > 5 or not re.match(r'^[a-z][a-z0-9 ,&\'’()-]*$', k):
            continue
        sources = [m[2] for m in meanings]
        codes = [c['code'] for s in sources for c in bba['courses'] if s in c['books']]
        codes = list(dict.fromkeys(codes))[:3]
        if codes:
            named.append([meanings[0][0], codes])
    path = os.path.join(static, 'terms.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'about': 'Terms of two words or more from static/dictionary.json, with the subjects (codes of static/bba.json) whose books define them, for reading questions. Built by brain/build_dictionary.py.', 'terms': named}, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(named)} terms for reading questions, {os.path.getsize(path) / 1e3:.0f} KB')


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
