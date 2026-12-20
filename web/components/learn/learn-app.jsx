"use client";
import Link from "next/link";
import { Fragment, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import BrandMark from "@/components/brand-mark";
import { IconLabel } from "@/components/icons";
import ThemeSwitch from "@/components/theme-switch";

const STORE_KEY = "tb-learn-v1";
const STORE_EVENT = "tb-learn";
const EMPTY = Object.freeze({ read: [], quiz: {} });
let cachedRaw;
let cachedValue = EMPTY;

function normalise(value) {
    if (!value || typeof value !== "object") return EMPTY;
    const read = Array.isArray(value.read) ? value.read.filter((x) => typeof x === "string").slice(0, 500) : [];
    const quiz = value.quiz && typeof value.quiz === "object" ? value.quiz : {};
    return { read, quiz };
}
function readProgress() {
    let raw = null;
    try {
        raw = window.localStorage.getItem(STORE_KEY);
    } catch {
        raw = null;
    }
    if (raw !== cachedRaw) {
        cachedRaw = raw;
        try {
            cachedValue = raw ? normalise(JSON.parse(raw)) : EMPTY;
        } catch {
            cachedValue = EMPTY;
        }
    }
    return cachedValue;
}
function writeProgress(next) {
    try {
        window.localStorage.setItem(STORE_KEY, JSON.stringify(next));
    } catch {
    }
    window.dispatchEvent(new Event(STORE_EVENT));
}
function subscribeProgress(callback) {
    window.addEventListener(STORE_EVENT, callback);
    window.addEventListener("storage", callback);
    return () => {
        window.removeEventListener(STORE_EVENT, callback);
        window.removeEventListener("storage", callback);
    };
}
function subscribeHash(callback) {
    window.addEventListener("hashchange", callback);
    return () => window.removeEventListener("hashchange", callback);
}
const readHash = () => decodeURIComponent(window.location.hash.slice(1));
const serverHash = () => "";
const serverProgress = () => EMPTY;

function Inline({ text }) {
    const parts = String(text).split(/\*\*(.+?)\*\*/g);
    return parts.map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>));
}

function Block({ block }) {
    if (block.p) return <p><Inline text={block.p}/></p>;
    if (block.ul) return <ul>{block.ul.map((item, i) => <li key={i}><Inline text={item}/></li>)}</ul>;
    if (block.ol) return <ol>{block.ol.map((item, i) => <li key={i}><Inline text={item}/></li>)}</ol>;
    if (block.table) {
        const [head, ...rows] = block.table;
        return <div className="learn-table-wrap"><table className="learn-table">
          <thead><tr>{head.map((cell, i) => <th key={i} scope="col"><Inline text={cell}/></th>)}</tr></thead>
          <tbody>{rows.map((row, r) => <tr key={r}>{row.map((cell, c) => <td key={c} data-label={head[c]}><Inline text={cell}/></td>)}</tr>)}</tbody>
        </table></div>;
    }
    return null;
}

function TermChips({ keys, terms, onTerm }) {
    const items = keys.map((key) => terms.get(key)).filter(Boolean);
    if (!items.length) return null;
    return <div className="learn-chips">{items.map((term) => <button key={term.key} type="button" className="learn-chip" onClick={() => onTerm(term.key)}>{term.name}</button>)}</div>;
}

function Quiz({ lesson, best, onDone }) {
    const [answers, setAnswers] = useState({});
    const total = lesson.quiz.length;
    const answered = Object.keys(answers).length;
    const score = lesson.quiz.reduce((n, q, i) => n + (answers[i] === q.answer ? 1 : 0), 0);
    const choose = (qi, oi) => {
        if (answers[qi] !== undefined) return;
        const next = { ...answers, [qi]: oi };
        setAnswers(next);
        if (Object.keys(next).length === total) {
            onDone(lesson.quiz.reduce((n, q, i) => n + (next[i] === q.answer ? 1 : 0), 0), total);
        }
    };
    return <section className="learn-quiz" aria-labelledby={`quiz-${lesson.id}`}>
      <h3 id={`quiz-${lesson.id}`}>Check yourself</h3>
      {lesson.quiz.map((q, qi) => {
            const chosen = answers[qi];
            return <fieldset key={qi} className="learn-question">
          <legend><span>Q{qi + 1}.</span> {q.q}</legend>
          <div className="learn-options">{q.options.map((option, oi) => {
                    const state = chosen === undefined ? "" : oi === q.answer ? "correct" : oi === chosen ? "wrong" : "muted";
                    return <button key={oi} type="button" className={`learn-option ${state}`} disabled={chosen !== undefined} aria-pressed={chosen === oi}
                      onClick={() => choose(qi, oi)}><span className="learn-option-key">{state === "correct" ? "✓" : state === "wrong" ? "✗" : String.fromCharCode(65 + oi)}</span>{option}</button>;
                })}</div>
          {chosen !== undefined && <p className={`learn-why ${chosen === q.answer ? "correct" : "wrong"}`}><b>{chosen === q.answer ? "Correct." : "Not quite."}</b> {q.why}</p>}
        </fieldset>;
        })}
      <div className="learn-quiz-foot">
        {answered === total ? <><b className={score === total ? "positive" : ""}>Score {score}/{total}</b><button type="button" className="learn-link-button" onClick={() => setAnswers({})}>Retake</button></>
            : <span>{answered}/{total} answered{best ? ` · best so far ${best[0]}/${best[1]}` : ""}</span>}
      </div>
    </section>;
}

function TermDetail({ term, terms, lessonsByTerm, onTerm }) {
    const taught = lessonsByTerm.get(term.key) || [];
    return <article className="learn-term">
      <p className="learn-kicker">{term.cat}</p>
      <h2>{term.name}</h2>
      <p className="learn-term-short">{term.short}</p>
      <p>{term.body}</p>
      {term.read && <><h4>How to read it</h4><p>{term.read}</p></>}
      {term.where && <><h4>Where in tiberius</h4><p className="learn-muted">{term.where}</p></>}
      {taught.length > 0 && <><h4>Taught in</h4><ul className="learn-taught">{taught.slice(0, 5).map((lesson) => <li key={lesson.id}><a href={`#lesson/${lesson.id}`}>{lesson.code} {lesson.title}</a></li>)}</ul></>}
      {term.related.length > 0 && <><h4>Related</h4><TermChips keys={term.related} terms={terms} onTerm={onTerm}/></>}
    </article>;
}

function TermDrawer({ term, terms, lessonsByTerm, onTerm, onClose }) {
    useEffect(() => {
        const onKey = (event) => { if (event.key === "Escape") onClose(); };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [onClose]);
    return <div className="learn-drawer-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <aside className="learn-drawer" role="dialog" aria-modal="true" aria-label={term.name}>
        <div className="learn-drawer-bar"><a href={`#term/${term.key}`} onClick={onClose}>Open in glossary</a><button type="button" onClick={onClose} autoFocus>Close</button></div>
        <TermDetail term={term} terms={terms} lessonsByTerm={lessonsByTerm} onTerm={onTerm}/>
      </aside>
    </div>;
}

function ProgressBar({ done, total, label }) {
    const pct = total ? Math.round((100 * done) / total) : 0;
    return <div className="learn-progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} aria-label={label}>
      <span style={{ width: `${pct}%` }}/>
    </div>;
}

function Overview({ course, progress, nextLesson }) {
    const done = new Set(progress.read);
    const { stats } = course;
    return <div className="learn-overview">
      <p className="learn-kicker">The tiberius course</p>
      <h1>Learn the stock market, from your first share to options Greeks</h1>
      <p className="learn-lede">{stats.lessons} lessons in {stats.modules} modules, written for the Indian market. About {Math.round(stats.minutes / 60)} hours of reading,
        {" "}{stats.questions} quiz questions and a glossary of every term you will meet in tiberius. The same course lives in the terminal app under F6.</p>
      <div className="learn-continue">
        <div><b>{progress.read.length}/{stats.lessons}</b> lessons done<ProgressBar done={progress.read.length} total={stats.lessons} label="Course progress"/></div>
        {nextLesson && <a className="learn-cta" href={`#lesson/${nextLesson.id}`}>{progress.read.length ? "Continue" : "Start"}: {nextLesson.code} {nextLesson.title}</a>}
      </div>
      <ol className="learn-modules">
        {course.modules.map((m) => {
            const finished = m.lessons.filter((x) => done.has(x.id)).length;
            return <li key={m.id}>
            <a href={`#lesson/${m.lessons[0].id}`}>
              <span className="learn-module-num">{String(m.number).padStart(2, "0")}</span>
              <span className="learn-module-body"><b>{m.title}</b><span>{m.summary}</span></span>
              <span className={`learn-level ${m.level.toLowerCase()}`}>{m.level}</span>
              <span className="learn-module-count">{finished}/{m.lessons.length}</span>
            </a>
          </li>;
        })}
      </ol>
      <p className="learn-note">Research and education, not investment advice. Rules and tax rates change; lessons note the date of rules where it matters.</p>
    </div>;
}

function LessonView({ lesson, module, terms, progress, prev, next, onTerm, onDone }) {
    const done = progress.read.includes(lesson.id);
    return <article className="learn-lesson">
      <p className="learn-kicker">Module {module.number} · {module.title} · lesson {lesson.number} of {module.lessons.length}</p>
      <h1>{lesson.title}</h1>
      <p className="learn-meta"><span className={`learn-level ${module.level.toLowerCase()}`}>{module.level}</span><span>~{lesson.minutes} min read</span>{done && <span className="positive">✓ Done</span>}</p>
      {lesson.sections.map((section, i) => <section key={i} className={section.heading === "Try it" ? "learn-try" : section.heading ? "learn-section" : ""}>
          {section.heading && <h3>{section.heading === "Try it" ? "Try it in tiberius" : section.heading}</h3>}
          {section.blocks.map((block, j) => <Block key={j} block={block}/>)}
        </section>)}
      {lesson.terms.length > 0 && <section className="learn-section"><h3>Key terms</h3><TermChips keys={lesson.terms} terms={terms} onTerm={onTerm}/></section>}
      <Quiz key={lesson.id} lesson={lesson} best={progress.quiz[lesson.id]} onDone={onDone}/>
      <nav className="learn-pager" aria-label="Lesson navigation">
        {prev ? <a href={`#lesson/${prev.id}`}><small>Previous</small>{prev.code} {prev.title}</a> : <a href="#"><small>Back to</small>Course overview</a>}
        {next ? <a href={`#lesson/${next.id}`} className="next"><small>Next</small>{next.code} {next.title}</a> : <a href="#glossary" className="next"><small>Finished</small>Browse the glossary</a>}
      </nav>
    </article>;
}

function GlossaryView({ glossary, query, category, onCategory, onQuery }) {
    const q = query.trim().toLowerCase();
    const list = glossary.terms.filter((t) => (!category || t.cat === category) && (!q || t.name.toLowerCase().includes(q) || t.short.toLowerCase().includes(q)
        || t.aliases.some((a) => a.toLowerCase().includes(q))));
    return <div className="learn-glossary">
      <p className="learn-kicker">Glossary</p>
      <h1>{glossary.terms.length} terms, in plain English</h1>
      <input className="learn-search wide" type="search" value={query} onChange={(event) => onQuery(event.target.value)} placeholder="Find a term: P/E, VWAP, theta, repo rate…" aria-label="Search glossary"/>
      <div className="learn-cats" role="group" aria-label="Category">
        <button type="button" aria-pressed={!category} onClick={() => onCategory("")}>All</button>
        {glossary.categories.map((cat) => <button key={cat} type="button" aria-pressed={category === cat} onClick={() => onCategory(cat)}>{cat}</button>)}
      </div>
      <ul className="learn-term-list">{list.map((t) => <li key={t.key}><a href={`#term/${t.key}`}><b>{t.name}</b><span>{t.short}</span><small>{t.cat}</small></a></li>)}</ul>
      {!list.length && <p className="learn-muted">No term matches. Ask tiberius AI from the terminal for anything not covered here.</p>}
    </div>;
}

export default function LearnApp({ course, glossary }) {
    const route = useSyncExternalStore(subscribeHash, readHash, serverHash);
    const progress = useSyncExternalStore(subscribeProgress, readProgress, serverProgress);
    const [search, setSearch] = useState(null);
    const [glossaryQuery, setGlossaryQuery] = useState("");
    const [category, setCategory] = useState("");
    const [drawer, setDrawer] = useState(null);
    const [navOpen, setNavOpen] = useState(false);

    const data = useMemo(() => {
        const lessons = course.modules.flatMap((m) => m.lessons);
        const terms = new Map(glossary.terms.map((t) => [t.key, t]));
        const lessonsByTerm = new Map();
        lessons.forEach((lesson) => lesson.terms.forEach((key) => {
            if (!lessonsByTerm.has(key)) lessonsByTerm.set(key, []);
            lessonsByTerm.get(key).push(lesson);
        }));
        return { lessons, terms, lessonsByTerm, modules: new Map(course.modules.map((m) => [m.id, m])) };
    }, [course, glossary]);

    const [kind, ...rest] = route.split("/");
    const param = rest.join("/");
    const searchFromRoute = kind === "search" ? param : "";
    const activeSearch = search === null ? searchFromRoute : search;
    const lesson = kind === "lesson" ? data.lessons.find((x) => x.id === param) : null;
    const term = kind === "term" ? data.terms.get(param) : null;
    const done = new Set(progress.read);
    const nextLesson = data.lessons.find((x) => !done.has(x.id)) || null;

    useEffect(() => {
        window.scrollTo({ top: 0 });
    }, [route]);

    const markDone = (lessonId, score, total) => {
        const current = readProgress();
        const best = current.quiz[lessonId];
        const quiz = !best || score > best[0] ? { ...current.quiz, [lessonId]: [score, total] } : current.quiz;
        const read = current.read.includes(lessonId) ? current.read : [...current.read, lessonId];
        writeProgress({ read, quiz });
    };
    const reset = () => {
        if (window.confirm("Clear your course progress and quiz scores in this browser?")) writeProgress({ read: [], quiz: {} });
    };

    const q = activeSearch.trim().toLowerCase();
    const matchingTerms = q ? glossary.terms.filter((t) => t.name.toLowerCase().includes(q) || t.aliases.some((a) => a.toLowerCase().includes(q))).slice(0, 8) : [];
    const lessonIndex = lesson ? data.lessons.indexOf(lesson) : -1;
    let main;
    if (lesson) {
        main = <LessonView lesson={lesson} module={data.modules.get(lesson.module)} terms={data.terms} progress={progress}
          prev={data.lessons[lessonIndex - 1]} next={data.lessons[lessonIndex + 1]} onTerm={setDrawer}
          onDone={(score, total) => markDone(lesson.id, score, total)}/>;
    }
    else if (term) {
        main = <><p className="learn-back"><a href="#glossary">← All terms</a></p><TermDetail term={term} terms={data.terms} lessonsByTerm={data.lessonsByTerm} onTerm={(key) => { window.location.hash = `term/${key}`; }}/></>;
    }
    else if (kind === "search" && param) {
        const needle = param.trim().toLowerCase();
        const hitLessons = data.lessons.filter((x) => x.title.toLowerCase().includes(needle) || x.terms.some((k) => k.includes(needle.replace(/\s+/g, "_")))
            || x.sections.some((sec) => sec.blocks.some((b) => (b.p || "").toLowerCase().includes(needle)))).slice(0, 12);
        const hitTerms = glossary.terms.filter((t) => t.name.toLowerCase().includes(needle) || t.aliases.some((a) => a.toLowerCase() === needle)
            || t.short.toLowerCase().includes(needle)).slice(0, 12);
        main = <div className="learn-glossary">
          <p className="learn-kicker">Search</p>
          <h1>Results for “{param}”</h1>
          {hitTerms.length > 0 && <><h3>Terms</h3><ul className="learn-term-list">{hitTerms.map((t) => <li key={t.key}><a href={`#term/${t.key}`}><b>{t.name}</b><span>{t.short}</span><small>{t.cat}</small></a></li>)}</ul></>}
          {hitLessons.length > 0 && <><h3>Lessons</h3><ul className="learn-term-list">{hitLessons.map((x) => <li key={x.id}><a href={`#lesson/${x.id}`}><b>{x.code} {x.title}</b><span>{data.modules.get(x.module).title}</span><small>~{x.minutes} min</small></a></li>)}</ul></>}
          {!hitTerms.length && !hitLessons.length && <p className="learn-muted">Nothing matches. Try a shorter word, or ask tiberius AI from the terminal.</p>}
        </div>;
    }
    else if (kind === "glossary") {
        main = <GlossaryView glossary={glossary} query={glossaryQuery} onQuery={setGlossaryQuery} category={category} onCategory={setCategory}/>;
    }
    else {
        main = <Overview course={course} progress={progress} nextLesson={nextLesson}/>;
    }

    return <main className="learn-shell">
      <header className="terminal-header learn-header">
        <Link className="brand-lockup learn-brand" href="/"><span className="brand-name"><BrandMark/>tiberius</span><span className="brand-tag">Learn the market</span></Link>
        <div className="header-right">
          <button type="button" className="logout-button learn-nav-toggle iconable icon-sm" title="Lessons" aria-expanded={navOpen} onClick={() => setNavOpen((open) => !open)}><IconLabel name="lessons">Lessons</IconLabel></button>
          <a className="logout-button iconable icon-sm" href="#glossary" title="Glossary"><IconLabel name="glossary">Glossary</IconLabel></a>
          <ThemeSwitch/>
          <Link className="logout-button ask-button iconable icon-sm" href="/" title="Back to terminal"><IconLabel name="back">Back to terminal</IconLabel></Link>
        </div>
      </header>
      <div className="learn-layout">
        <aside className={`learn-sidebar${navOpen ? " open" : ""}`} aria-label="Course contents">
          <input className="learn-search" type="search" value={activeSearch} onChange={(event) => setSearch(event.target.value)} placeholder={`Search ${data.lessons.length} lessons and ${glossary.terms.length} terms`} aria-label="Search the course"/>
          <a href="#" className={`learn-side-home${!lesson && kind !== "glossary" && !term ? " active" : ""}`} onClick={() => setNavOpen(false)}>
            <span>Course overview</span><small>{progress.read.length}/{data.lessons.length}</small>
          </a>
          <ProgressBar done={progress.read.length} total={data.lessons.length} label="Course progress"/>
          {matchingTerms.length > 0 && <div className="learn-side-terms"><p>Terms</p>{matchingTerms.map((t) => <button key={t.key} type="button" onClick={() => { setDrawer(t.key); setNavOpen(false); }}>{t.name}</button>)}</div>}
          <nav className="learn-toc">
            {course.modules.map((m) => {
            const items = m.lessons.filter((x) => !q || x.title.toLowerCase().includes(q) || x.terms.some((k) => k.includes(q.replace(/\s+/g, "_"))));
            if (!items.length) return null;
            const finished = m.lessons.filter((x) => done.has(x.id)).length;
            const isCurrent = lesson?.module === m.id;
            return <details key={m.id} open={Boolean(q) || isCurrent || undefined}>
                <summary><span>{m.number}. {m.title}</span><small>{finished}/{m.lessons.length}</small></summary>
                <ul>{items.map((x) => <li key={x.id}><a href={`#lesson/${x.id}`} aria-current={lesson?.id === x.id ? "page" : undefined} onClick={() => setNavOpen(false)}>
                    <span className={done.has(x.id) ? "learn-tick done" : "learn-tick"} aria-hidden="true">{done.has(x.id) ? "✓" : ""}</span>{x.code} {x.title}</a></li>)}</ul>
              </details>;
        })}
          </nav>
          <button type="button" className="learn-link-button learn-reset" onClick={reset}>Reset progress</button>
        </aside>
        <section className="learn-main" aria-live="polite">{main}</section>
      </div>
      {drawer && data.terms.get(drawer) && <TermDrawer term={data.terms.get(drawer)} terms={data.terms} lessonsByTerm={data.lessonsByTerm} onTerm={setDrawer} onClose={() => setDrawer(null)}/>}
    </main>;
}
