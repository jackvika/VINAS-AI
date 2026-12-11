"""Builds static/concepts.json, a map of the course's concepts: what each one is made of, by the books' own headings.

    python brain/build_concepts.py static/books static/concepts.json

Two kinds of heading give a link from a concept to its parts:
- a section headed with a kind of part and a concept ("Elements of Directing", "Techniques of Controlling", "Types of Inflation"):
  each point under it that opens with a short name ("Leadership: The ability to influence ...", "Budgetary Control - ...") is
  one part of that kind;
- a chapter of the class notes or of the e-PG Pathshala books named for a concept ("Directing Function of Management"), whose
  sections are short names and not facets ("Supervision", "Leadership", "Motivation", "Communication"): each section is a part.
A link found in the class notes comes first; one found only once in a textbook and nowhere else is left out. Features,
importance, advantages and the like are not parts, and are not kept.
"""
import collections
import json
import os
import re
import sys

KINDS = {
    'elements': 'elements', 'components': 'elements', 'parts': 'elements', 'constituents': 'elements', 'pillars': 'elements',
    'functions': 'functions', 'roles': 'functions',
    'types': 'types', 'kinds': 'types', 'forms': 'types', 'classification': 'types', 'categories': 'types', 'designs': 'types',
    'techniques': 'techniques', 'methods': 'techniques', 'tools': 'techniques', 'approaches': 'techniques',
    'principles': 'principles', 'levels': 'levels', 'steps': 'steps', 'stages': 'steps', 'phases': 'steps',
    'barriers': 'barriers', 'theories': 'theories', 'sources': 'sources', 'models': 'models', 'skills': 'skills', 'scope': 'scope',
}
FACET = re.compile(r'^(?:meaning|definitions?|concept|nature|features?|characteristics|importance|significance|need|objectives?|scope|'
                   r'advantages?|disadvantages?|merits?|demerits?|limitations?|benefits?|introduction|conclusion|summary|examples?|'
                   r'differences?|difference between|relationship|relevance|criticism|evaluation|process|steps?|types?|uses|purpose|'
                   r'key|main|related|exam|memory|why|how|what|when|who|common|important|basic|overview|background|history|evolution|'
                   r'positive|negative|consequences|implications|contributions?|problems?|issues?|challenges|role|functions?|principles?|'
                   r'factors?|elements?|techniques?|methods?|essentials?|requisites?|levels?|source|note|case|activity|table|figure)\b', re.I)
JOIN = re.compile(r'^(?P<kinds>[a-z]+(?:\s*(?:,|/|and|&)\s*[a-z]+)*)\s+of\s+(?:the\s+)?(?P<topic>.+)$', re.I)
NAME = re.compile(r'^(?:\d{1,2}[.)]\s*)?(?P<name>[A-Z][^:–—]{1,60}?)\s*(?::|\s[-–—]\s)')
JUNK = re.compile(r'^(?:conclusions?|learn more|where|symbolically|assumptions?|animation|vocabulary|tips?|answer|note|example|in short|'
                  r'thus|hence|books?|short answer|model questions?|for example|for instance|to |a |an |the following|it |this |these |'
                  r'they |there |[a-z]\. )', re.I)


def key(t):
    """A concept's name as it is looked up; keyOf in static/ask.js does the same."""
    t = t.lower().replace('’', "'").replace('organis', 'organiz').replace('direction', 'directing')
    t = re.sub(r"\s*\(.*?\)|[^a-z0-9' &-]+", ' ', t)
    t = re.sub(r'^(?:the|an?) ', '', re.sub(r'\s+', ' ', t).strip())
    return re.sub(r'(?<=[a-z]{3})s$', '', t)


def concept(title):
    """The concept a chapter or section is named for, and the kind of part it lists ('' for none)."""
    t = re.sub(r'\s*\(.*?\)|^(?:unit|chapter|module)\s*\d+\s*[:.-]\s*|^\d+(?:\.\d+)*\s*', '', title).strip()
    t = re.split(r'\s*:\s*', t)[0]
    t = re.sub(r'\s+(?:function|process) of management$|\s+in management$', '', t, flags=re.I)
    m = JOIN.match(t)
    if m:
        words = [w for w in re.split(r'\s*(?:,|/|and|&)\s*', m['kinds'].lower()) if w]
        kinds = [KINDS.get(w) for w in words]
        if all(k or FACET.match(w) for k, w in zip(kinds, words)):
            got = [k for k in kinds if k]
            return m['topic'].strip(), (got[-1] if got else '')
    return t, ''


def good(name):
    words = name.split()
    return 1 <= len(words) <= 5 and not FACET.match(name) and not JUNK.match(name) and not re.search(r'[?!;]|\d{3}|^(?:step|stage|phase)\s*\d', name, re.I) and name[0].isupper()


def edges(book):
    """(concept, kind, part) links of one book."""
    out = []
    notes = book['id'].startswith('notes-') and not book['id'].startswith('notes-answers')
    for m in book['modules']:
        # Points under a heading that names a kind of part.
        by = collections.OrderedDict()
        for section, kind, text in m['text']:
            by.setdefault(section, []).append((kind, text))
        for section, lines in by.items():
            if ':' in section:
                continue
            topic, kind = concept(section)
            if not kind or not topic or len(topic.split()) > 6:
                continue
            for _, text in lines:
                n = NAME.match(text)
                if n and good(n['name'].strip()):
                    out.append((topic, kind, n['name'].strip()))
        # A chapter of the notes named for a concept, its sections its parts.
        if notes:
            topic, kind = concept(m['title'])
            names = [s for s in by if s and ':' not in s and good(s)]
            if topic and len(topic.split()) <= 5 and not re.search(r'[-–]\s*[IVX]+$|\band\b|&', topic) and 3 <= len(names) <= 10 and len(names) >= 0.6 * len([s for s in by if s]):
                out += [(topic, kind or 'parts', s) for s in names]
    return out


def main(folder, target):
    order = sorted(os.listdir(folder), key=lambda f: (not f.startswith('notes-'), not f.startswith('epg-'), f))
    links = collections.OrderedDict()      # (concept key, kind) -> {'name', 'parts': {part key: [name, books]}}
    for f in order:
        if not f.endswith('.json'):
            continue
        book = json.load(open(os.path.join(folder, f), encoding='utf-8'))
        for topic, kind, part in edges(book):
            if key(part) == key(topic):
                continue
            entry = links.setdefault((key(topic), kind), {'name': topic, 'parts': collections.OrderedDict()})
            got = entry['parts'].setdefault(key(part), [part, set()])
            got[1].add(book['id'])
    out = {}
    for (k, kind), entry in links.items():
        trusted = lambda books: any(re.match(r'^(?:notes|epg)-', b) for b in books) or len(books) >= 2
        parts = [name for name, books in entry['parts'].values() if trusted(books)]
        if len(parts) < 2 or len(parts) > 14:
            continue
        one = out.setdefault(k, {'name': entry['name'], 'parts': {}})
        one['parts'][kind] = parts
    # What each concept is a part of.
    for k, one in out.items():
        for kind, parts in one['parts'].items():
            for p in parts:
                if key(p) in out:
                    out[key(p)].setdefault('in', [])
                    if [k, kind] not in out[key(p)]['in']:
                        out[key(p)]['in'].append([k, kind])
    with open(target, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    print(len(out), 'concepts', sum(len(p) for o in out.values() for p in o['parts'].values()), 'links', f'{os.path.getsize(target) / 1e3:.0f} kB')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
