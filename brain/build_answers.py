"""Builds static/books/notes-answers-*.json: the model answers in the site owner's own BBA Semester 1 notes.

    python brain/build_answers.py <folder of PDFs> static/books

brain/build_notes.py leaves out the exam practice at the end of each set of notes, because its questions and answer keys
teach nothing by themselves. But the written answers there ("Short Answer Questions and Answers", "Terminal Questions &
Model Answers", the expanded 5- and 10-mark answers of the predictive notes) are answers in the college's own pattern, with
Indian examples. This takes those answers, each under its question, into one book of model answers per subject. Where a
set of notes gives the questions in one list and the answers by number in another, the two are paired by their numbers.
Answer keys, multiple choice, case studies and "how to answer" outlines stay out.
"""
import json
import os
import re
import sys
from collections import Counter

import pymupdf

TITLES = {
    'management': 'Model Answers: Principles and Practices of Management',
    'business-law': 'Model Answers: Business Law',
    'accounting': 'Model Answers: Financial Accounting',
    'economics': 'Model Answers: Business Economics',
    'communication': 'Model Answers: Business Communication',
}
UNITS = {
    'management': ['Introduction to Management', 'Functions and Processes of Management', 'Management and Administration'],
    'business-law': ['Introduction to Business Law', 'Sale of Goods Act, 1930', 'Indian Partnership Act, 1932'],
    'accounting': ['Introduction to Accounting and its Role in Business', 'Principles and Concepts of Accounting', 'Double-Entry Accounting System'],
    'economics': ['Introduction to Economics', 'Business Cycle', 'Inflation and Recession'],
    'communication': ['Introduction to Business Communication', 'Formal and Informal Communication', 'Reading and Listening Skills'],
}
# For each file: its subject, its unit, and its groups of answers. A group is (where the answers begin, where they end,
# where its list of questions begins, where that list ends); the questions are None where each answer follows its question.
FILES = {
    'FA_Unit1_Introduction_to_Accounting_enriched (1).pdf': ('accounting', 1, [
        ('Short answer Questions', 'Long answer questions', 'Short answer questions', 'Long answer questions'),
        ('Long answer questions', '13. REFERENCES', 'Long answer questions', '12. ANSWERS')]),
    'Unit 1 - Introduction to Business Communication (Visual Edition) (1).pdf': ('communication', 1, [
        ('12.2 Answers – Terminal Questions', '13. REFERENCES', '11. TERMINAL QUESTIONS', '12. ANSWERS')]),
    'Unit 1 - Introduction to Business Law (Enriched).pdf': ('business-law', 1, [
        ('8.2 Answers for Short Questions', '8.3 Answers for Long Questions', '7.1 Short Answer Questions', '7.2 Long Answer Questions'),
        ('8.3 Answers for Long Questions', '9. REFERENCES', '7.2 Long Answer Questions', '8. ANSWERS')]),
    'Unit 1 Introduction to Business Law.pdf': ('business-law', 1, [('Short answer questions and answers', 'Long answer questions: how to answer', None, None)]),
    # A table of word meanings follows its last answer; it begins with "Strategy".
    'Unit 1 Introduction to Management – principle and practices of management notes.pdf': ('management', 1, [('Short answer questions and answers', 'Strategy', None, None)]),
    'Unit 1-Introduction_to_Management.pdf': ('management', 1, [
        ('9.2 Answers for Short Answer Questions', '9.3 Answers for Long Answer Questions', None, None),
        ('9.3 Answers for Long Answer Questions', '10. CASE STUDY', None, None)]),
    'Unit 1_ Introduction to Business Communication.pdf': ('communication', 1, [('Terminal Questions and Answers', 'Answer Key for Self-Assessment', None, None)]),
    'Unit 1_ Introduction to Economics.pdf': ('economics', 1, [('Short Answer Questions and Answers', 'Long Answer Questions: Answering Guidelines', None, None)]),
    'Unit 2 Sale of Goods Act, 1930.pdf': ('business-law', 2, [('Short answer questions and answers', 'Long answer questions: how to answer', None, None)]),
    'Unit 2_ Formal and Informal Communication.pdf': ('communication', 2, [('Terminal Questions & Answers', 'Self-Assessment Questions (SAQs 1–12) Answer Key', None, None)]),
    'Unit 2_ Functions and Processes of Management.pdf': ('management', 2, [('Short Answer Questions and Answers', 'Long Answer Questions: How to Answer', None, None)]),
    'Unit 2_ Principles and Concepts of Accounting.pdf': ('accounting', 2, [('Short Answer Questions and Answers', 'Long Answer Questions: Answering Guidelines', None, None)]),
    'Unit 3_ Indian Partnership Act, 1932.pdf': ('business-law', 3, [('Short Answer Questions and Answers', 'Long Answer Questions: Answering Guidelines', None, None)]),
    'Unit 3_ Management and Administration.pdf': ('management', 3, [('Short Answer Questions and Answers', 'Long Answer Questions: Answering Guidelines', None, None)]),
    'Unit 3_ Reading and Listening Skills.pdf': ('communication', 3, [('Terminal Questions & Model Answers', 'Answer Key: Self-Assessment', None, None)]),
    'Unit_1_Introduction_to_Economics_Enriched.pdf': ('economics', 1, [
        ('Short-Answer Type Questions', 'Long Answer Type Questions', 'Short Answer Type Questions', 'Long-Answer Type Questions'),
        ('Long Answer Type Questions', 'REFERENCES', 'Long-Answer Type Questions', 'KEY ANSWERS')]),
    # Its expanded answers replace the shorter ones before them, so only they are taken.
    'BBA_Sem1_Management_Exam_Predictive_Notes_Final.pdf': ('management', 1, [
        ('PART 4 — SECTION B: EXPANDED SHORT ANSWERS', 'PART 5 — SECTION C: EXPANDED LONG ANSWERS', None, None),
        ('PART 5 — SECTION C: EXPANDED LONG ANSWERS', None, None, None)]),
}
ASKS = re.compile(r'^(?:define|explain|what|distinguish|differentiate|outline|describe|discuss|compare|contrast|detail|identify|state|how|why|list|analy[sz]e|examine|assess|evaluate|write|give|mention|justify|briefly|summari[sz]e|elaborate|enumerate|illustrate|who|which|when|is|are|can|does|do|should)\b', re.I)
NUMBER = re.compile(r'^(?:Q\s?|Answer\s+)?(\d{1,2})\s*[.:)]\s*(.*)$')
BULLET = re.compile(r'^[●○•▪◦■➢➤✓✔]\s*')
REFER = re.compile(r'\s*\((?:For details,? )?refer[^)]*\)\.?|\s*\(Refer[^)]*\)\.?', re.I)
# A run-in heading of a long answer ("Introduction Management coordinates ...", "Step 2: Establish objectives The ...").
STARTS = {'the', 'a', 'an', 'this', 'these', 'in', 'one', 'each', 'neither', 'both', 'it', 'managers', 'there'}


def text_of(path):
    """The lines of a PDF, without its running headers, footers and page numbers."""
    doc = pymupdf.open(path)
    pages = [[re.sub(r'\s+', ' ', x.replace('​', ' ').replace('\xad', '')).strip() for x in p.get_text().split('\n')] for p in doc]
    seen = Counter(x for p in pages for x in set(p) if x)
    lines = []
    for p in pages:
        for x in p:
            if not x or re.fullmatch(r'(?:page )?\d{1,3}(?: of \d{1,3})?', x, re.I) or (seen[x] >= 3 and len(x) < 90 and not NUMBER.match(x)):
                continue
            lines.append(x)
    return lines


def region(lines, start, end, before=None):
    """The lines after the last line that is the start (before a given line, if any), up to the end."""
    hits = [i for i, x in enumerate(lines[:before]) if x.rstrip(' :').lower() == start.lower() or x.lower().startswith(start.lower())]
    if not hits:
        return None, []
    i = hits[-1] + 1
    j = next((k for k in range(i, len(lines)) if end and (lines[k].rstrip(' :').lower() == end.lower() or lines[k].lower().startswith(end.lower()))), len(lines))
    return hits[-1], lines[i:j]


def entries(lines):
    """Numbered entries: {number: [lines]}, in their order."""
    out, cur = [], None
    # Answers numbered "Q1." or "Answer 1:" are told from the points inside them ("1. Goal-oriented: ...") by that word.
    first = next((NUMBER.match(x) for x in lines if NUMBER.match(x)), None)
    style = re.match(r'^(Q\s?|Answer\s+)', first.group(0)).group(1).strip()[0] if first and re.match(r'^(Q\s?|Answer\s+)\d', first.group(0)) else ''
    for x in lines:
        m = NUMBER.match(x)
        if m and style and not x.startswith(style):
            m = None
        # "1. Survey: ..." inside an answer is a step of it, not the next answer: the numbers of answers run in order.
        if m and (cur is None or int(m.group(1)) == cur[0] + 1):
            cur = (int(m.group(1)), [m.group(2)] if m.group(2) else [])
            out.append(cur)
        elif cur is not None:
            cur[1].append(x)
    return out


def questions(lines):
    return {n: ' '.join(body).strip() for n, body in entries(lines)}


def tidy(t):
    t = REFER.sub('', t)
    t = re.sub(r'\$\\rightarrow\$|\$\s*\\rightarrow\s*\$', '→', t)
    t = re.sub(r'\$[^$]{0,40}\$', '', t)
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'^Answer\s*:\s*', '', t, flags=re.I)
    return t


def split_question(body):
    """The question and the lines of the answer, where an entry holds both."""
    first = ' '.join(body)
    m = re.match(r'^(.{10,260}?[.?!"”])\s*Answer\s*:\s*(.*)$', first, re.S)
    if m:
        return m.group(1).strip(), [m.group(2)]
    joined = []
    for k, x in enumerate(body):
        joined.append(x)
        if BULLET.match(body[k + 1] if k + 1 < len(body) else '') or re.search(r'[?.]["”]?$', x) or (k + 1 < len(body) and re.match(r'^Answer\s*:', body[k + 1], re.I)):
            break
    q = ' '.join(joined).strip()
    if ASKS.match(q) and len(q.split()) <= 45 and len(joined) < len(body):
        return q, body[len(joined):]
    # The question and the start of its answer on one line: "1. Define business law and state its objective. Business law is ..."
    # A short phrase ending in a full stop names what the answer is about: "Section 18 and unascertained goods, with an example."
    m = re.match(r'^(.{8,300}?[?.])\s+(?=[A-Z(“"])', first)
    if m:
        head = m.group(1)
        named = len(head.split()) <= 12 and not re.search(r'\b(?:is|are|was|were|refers?|means|has|have|involves?|includes?)\b', head)
        if (ASKS.match(head) or head.endswith('?') or named) and len(head.split()) <= 40 and len(first[m.end():].split()) >= 8:
            return head, drop(body, m.end())
    return '', body


def drop(body, n):
    """The lines of body without their first n characters, counted as they are joined with spaces."""
    out = list(body)
    while out and n > 0:
        if n >= len(out[0]) + 1:
            n -= len(out[0]) + 1
            out.pop(0)
        else:
            out[0] = out[0][n:].strip()
            n = 0
    return [x for x in out if x]


def paragraphs(body):
    """The lines of an answer as paragraphs and points: a bullet starts a point; a short line ending a sentence ends a paragraph."""
    out, cur = [], []
    wide = max((len(x) for x in body), default=0)
    for x in body:
        # A numbered point ("2. Hierarchy of authority: ...", "Step 3: ...") starts a paragraph of its own.
        if cur and re.match(r'^(?:\d{1,2}\.\s+[A-Z]|Step \d+:)', x):
            out.append(' '.join(cur))
            cur = []
        if BULLET.match(x) or re.match(r'^[●○•]$', x):
            if cur:
                out.append(' '.join(cur))
            cur = [BULLET.sub('', x)] if BULLET.sub('', x).strip(' ●○•') else []
            continue
        cur.append(x)
        # A line that ends a sentence well short of the others ends its paragraph.
        if re.search(r'[.!?]["”)]?$', x) and len(x) < 0.8 * wide:
            out.append(' '.join(cur))
            cur = []
    if cur:
        out.append(' '.join(cur))
    return [tidy(p) for p in out if tidy(p)]


def runin(p):
    """("Introduction", "Management coordinates ...") for a paragraph that opens with a run-in heading, else ("", p)."""
    m = re.match(r'^(?:Step \d+:\s*|\d+\.\s*)', p)
    lead, rest = (m.group(0), p[m.end():]) if m else ('', p)
    w = rest.split()
    if not w or w[0].lower() in STARTS:
        return '', p
    for strong in (True, False):
        for k in range(1, min(8, len(w) - 1)):
            nxt, after = w[k], w[k + 1] if k + 1 < len(w) else ''
            if not nxt[:1].isupper() or w[k - 1].endswith(('.', ',', ':')):
                continue
            head = ' '.join(w[:k])
            if strong and (nxt.lower() in STARTS or nxt.lower().strip(':') in head.lower().split()):
                return head.strip(':'), ' '.join(w[k:])
            if not strong and (after[:1].islower() or not after):
                return head.strip(':'), ' '.join(w[k:])
    return '', p


def build(src, folder):
    books = {b: [] for b in TITLES}
    for f, (book, unit, groups) in FILES.items():
        path = os.path.join(src, f)
        if not os.path.exists(path):
            print(f'missing: {f}')
            continue
        lines = text_of(path)
        got = 0
        for start, end, qstart, qend in groups:
            at, body = region(lines, start, end)
            if at is None:
                print(f'{f}: no "{start}"')
                continue
            # A list of questions is paired with the answers by place: its numbers may run on from an earlier list (6 to 10).
            asked = list(questions(region(lines, qstart, qend, at)[1]).values()) if qstart else []
            long_ = 'LONG' in start.upper()
            for k, (n, entry) in enumerate(entries(body)):
                if k < len(asked):
                    q, rest = asked[k], entry
                else:
                    q, rest = split_question(entry)
                q = tidy(q)
                text = []
                for p in paragraphs(rest):
                    words = p.split()
                    if len(words) < 6 or sum(bool(re.search(r'\d', w)) for w in words) / len(words) > 0.3:
                        continue
                    section = ''
                    if 'Predictive' in f and long_:
                        section, p = runin(p)
                        if re.match(r'^(?:introduction|conclusion|evaluation and conclusion)$', section, re.I):
                            section = ''
                    # A point with a label ("Goal-oriented: ...") stays one line; its number goes.
                    p = re.sub(r'^\d+\.\s+(?=[A-Z][^:]{2,60}:)', '', p)
                    text.append([section, 'p', p])
                if not q or sum(len(t[2].split()) for t in text) < 25:
                    continue
                title = re.sub(r'^Q\d+\.\s*', '', q).strip().rstrip('.')
                books[book].append({'chapter': unit, 'in': f'Unit {unit}: {UNITS[book][unit - 1]}', 'title': title, 'slug': f'answers-{book}-{unit}-{len(books[book]) + 1}', 'text': text})
                got += 1
        print(f'{got:3d} answers  {f}')
    for b, modules in books.items():
        # The same question in two sets of notes: the longer answer stays.
        best = {}
        for m in modules:
            k = re.sub(r'[^a-z ]', '', m['title'].lower())
            if k not in best or sum(len(t[2].split()) for t in m['text']) > sum(len(t[2].split()) for t in best[k]['text']):
                best[k] = m
        modules = sorted(best.values(), key=lambda m: (m['chapter'], modules.index(m)))
        path = os.path.join(folder, f'notes-answers-{b}.json')
        with open(path, 'w', encoding='utf-8', newline='\n') as fh:
            json.dump({'id': f'notes-answers-{b}', 'title': TITLES[b], 'by': 'BBA Semester 1 class notes', 'licence': '', 'base': 'notes:', 'modules': modules}, fh, ensure_ascii=False, separators=(',', ':'))
        words = sum(len(t[2].split()) for m in modules for t in m['text'])
        print(f'notes-answers-{b:14s} {len(modules):3d} answers {words:6d} words')


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
