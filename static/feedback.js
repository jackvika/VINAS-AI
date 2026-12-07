// What readers mark in answers. A line marked wrong for a topic is left out of later answers on that topic: for everyone, through
// a shared table (Supabase, the "feedback" table of supabase/feedback.sql), and in this browser. The key below is the project's
// publishable key, made to stand in a page; what it may do is set by the table's row level security, which lets anyone add a
// mark and read the marks, and nothing else. A copy of the site on this computer (xampp, the tests) keeps its marks to the
// browser and does not write to the shared table.
const Feedback = (() => {
    const BASE = 'https://kfgqflhanjbkmwilwvkj.supabase.co';
    const KEY = 'sb_publishable_56r37BHIjDeoifv1Pa8BRQ_4fPVyBmA';
    const LOCAL = 'vinas-feedback';
    const shared = location.protocol === 'https:' && !/^(?:localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);
    /** Text as it is compared: small letters, words only. */
    const norm = (t) => String(t || '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
    // Topic -> the sentences marked wrong for it.
    const marks = new Map();
    const put = (topic, sentence) => {
        const k = norm(topic);
        if (!k || !norm(sentence)) return;
        if (!marks.has(k)) marks.set(k, new Set());
        marks.get(k).add(norm(sentence));
    };
    let mine = [];
    try {
        mine = JSON.parse(localStorage.getItem(LOCAL) || '[]').filter((x) => Array.isArray(x) && x.length === 2);
        for (const [t, s] of mine) put(t, s);
    } catch { mine = []; }

    let loading = null;
    /** Reads the marks of everyone, once a visit; an answer waits for it no longer than a few seconds. */
    function load() {
        if (!shared) return Promise.resolve();
        if (!loading) {
            loading = fetch(`${BASE}/rest/v1/feedback?select=topic,sentence&verdict=eq.-1&limit=5000`, { headers: { apikey: KEY }, credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(6000) })
                .then((r) => (r.ok ? r.json() : []))
                .then((rows) => { for (const r of Array.isArray(rows) ? rows : []) put(r.topic, r.sentence); })
                .catch(() => {});
        }
        return loading;
    }

    /** The sentences marked wrong for a topic, as norm() gives them. */
    const blocked = (topic) => new Set(marks.get(norm(topic)) || []);

    /** Marks a sentence of an answer: -1 wrong for the topic, 1 good. True when it is kept. */
    async function mark({ topic, question, sentence, source = '', verdict }) {
        if (verdict < 0) {
            put(topic, sentence);
            mine = [...mine, [String(topic).slice(0, 200), String(sentence).slice(0, 1200)]].slice(-2000);
            try { localStorage.setItem(LOCAL, JSON.stringify(mine)); } catch { /* not allowed here */ }
        }
        if (!shared) return true;
        try {
            const r = await fetch(`${BASE}/rest/v1/feedback`, {
                method: 'POST',
                headers: { apikey: KEY, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
                body: JSON.stringify({ topic: String(topic).slice(0, 200), question: String(question).slice(0, 600), sentence: String(sentence).slice(0, 1200), source: String(source).slice(0, 500), verdict: verdict < 0 ? -1 : 1 }),
                credentials: 'omit',
                referrerPolicy: 'no-referrer',
                signal: AbortSignal.timeout(8000),
            });
            return r.ok;
        } catch {
            return false;
        }
    }

    return { load, blocked, mark, norm, shared };
})();
