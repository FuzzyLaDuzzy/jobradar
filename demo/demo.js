// JobRadar's live demo: answers every /api/ request of the interface here in the browser, from made-up data
// (fixtures.js). No server, no AI, nothing leaves the page: the AI texts and Bliss's answers are written by the
// small scripts below. A reload starts over.
(function () {
  const D = window.DEMO_DATA;
  const realFetch = window.fetch.bind(window);
  const copy = (x) => JSON.parse(JSON.stringify(x));
  const norm = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const now = () => new Date().toISOString().slice(0, 19) + "+00:00";
  const unique = (list) => list.filter((v, i) => list.findIndex((w) => norm(w) === norm(v)) === i);
  const cap = (s) => s.replace(/(^|\s)\S/g, (c) => c.toUpperCase());

  const wanted = new URLSearchParams(location.search).get("lang");
  const state = {
    language: ["pt", "en"].includes(wanted) ? wanted : norm(navigator.language).startsWith("pt") ? "pt" : "en",
    jobs: copy(D.jobs), fresh: copy(D.fresh), runs: copy(D.runs), cut: copy(D.cut), pages: copy(D.pages),
    profile: copy(D.profile), ai: "anthropic",
    filters: { exclude_title_keywords: ["senior", "lead", "manager", "principal"], exclude_keywords: ["customer support"],
      exclude_companies: [] },
    search: null, // the search running now: { started }
    limit: 0, // the most years a job can ask for, as of the last search (👤 Profile; 0: no limit)
    better: new Map(), // mock interview: question → the stronger answer shown in its feedback
  };
  const L = (pt, en) => (state.language === "pt" ? pt : en);
  const me = () => state.profile.name.replace(/\s*\(demo\)$/, "");
  const first = () => me().split(" ")[0];
  const tech = (job) => (job.reasons[job.reasons.length - 1] || "").split(", ").filter((s) => s && s !== "zona preferida");
  const mine = (job) => tech(job).filter((t) => state.profile.skills.some((s) => norm(s) === norm(t)));
  const named = (list) => list.map((s) => D.names[s] || s);
  // whether a text (already norm'd) names a term, as a word of its own: JavaScript isn't Java
  const says = (n, term) => new RegExp(`(^|[^a-z0-9#+])${norm(term).replace(/[^a-z0-9 ]/g, "\\$&")}s?(?![a-z0-9#+])`).test(n);
  const join = (list) => (list.length < 2 ? list.join("") : list.slice(0, -1).join(", ") + L(" e ", " and ") + list[list.length - 1]);

  // ---- the answers ----
  const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  const fail = (status, detail) => json({ detail }, status);
  const findJob = (uid) => state.jobs.find((j) => j.uid === uid);
  const LABELS = { "título sénior": "senior title", "fora da área": "not your kind of job", "fora da zona": "outside your area",
    excluída: "excluded", "anos de experiência": "years of experience" };
  const SOURCES = () => state.runs.map((r) => r.source);
  const LEVEL_ORDER = ["internship", "junior", "mid", "senior", "lead"];

  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    const at = url.pathname.indexOf("/api/");
    if (at < 0) return realFetch(input, init);
    const method = (init.method || "GET").toUpperCase();
    let body = {};
    try {
      body = init.body ? JSON.parse(init.body) : {};
    } catch {
      /* not JSON: the routes that need a body say so */
    }
    await wait(120 + Math.random() * 180); // a server's pace, so the loading states show
    try {
      return await route(method, url.pathname.slice(at), url.searchParams, body);
    } catch (e) {
      return fail(500, String((e && e.message) || e));
    }
  };

  async function route(method, path, query, body) {
    const key = `${method} ${path}`;
    if (key === "GET /api/jobs") { // an excluded company's jobs leave, unless saved or applied to; weak: a low score
      const out = (j) => ["nova", "descartada"].includes(j.status) && state.filters.exclude_companies.some((c) => says(norm(j.company), c));
      return json(state.jobs.filter((j) => !out(j) && !overLimit(j)).map((j) => ({ ...j, weak: j.score < 20, salary: pay(j) })));
    }
    if (key === "GET /api/runs") return json(state.runs);
    if (key === "GET /api/health") return json([]);
    if (key === "GET /api/cut") return json(cutJobs());
    if (key === "GET /api/replies") return json(replies());
    if (key === "POST /api/replies/check") return json({ new: 0 });
    if (key === "POST /api/replies/seen") {
      state.mails.filter((m) => m.job_uid === body.job_uid).forEach((m) => (m.seen = 1));
      return json({ ok: true });
    }
    if (key === "POST /api/replies/write" || key === "POST /api/replies/draft") {
      const talk = replies().conversations.find((c) => c.job.uid === body.job_uid);
      if (!talk) return fail(404, L("Email não encontrado", "Email not found"));
      if (path.endsWith("/draft")) return json({ to: talk.mails.find((m) => m.direction === "in").sender });
      await wait(500 + Math.random() * 500);
      const yours = talk.mails.find((m) => m.id === talk.answer).direction === "out"; // then it's a follow-up, under the same subject
      const language = body.language || state.language;
      return json({ text: yours ? write("followup", findJob(body.job_uid), language).replace(/^.*\n+/, "") : answerMail(body.text, language), language });
    }
    if (key === "POST /api/replies/title") return fail(404, L("Vaga não encontrada", "Job not found"));
    if (method === "PATCH" && path.startsWith("/api/replies/")) return fixMail(decodeURIComponent(path.slice(13)), body);
    if (key === "GET /api/pages") return json(state.pages);
    if (key === "POST /api/pages") return watchPage(body);
    if (key === "DELETE /api/pages") {
      const before = state.pages.length;
      state.pages = state.pages.filter((p) => p.url !== query.get("url"));
      return state.pages.length < before ? json({ ok: true }) : fail(404, L("Esta página não está a ser vigiada.", "This page isn't being watched."));
    }
    if (key === "POST /api/filters") return filters(body);
    if (key === "POST /api/jobs/from-url") {
      return fail(400, L("A demonstração não abre links: preenche os campos à mão.", "The demo doesn't open links: fill in the fields by hand."));
    }
    if (key === "POST /api/jobs") return addJob(body);
    if (key === "POST /api/discover") return discover(body.company || "");
    if (key === "POST /api/sources") return json({ ok: true });
    if (key === "GET /api/market") return json(market());
    if (key === "GET /api/profile") return json(profile());
    if (key === "PUT /api/profile") {
      for (const k of Object.keys(state.profile)) if (k in body) state.profile[k] = body[k];
      return json(profile());
    }
    if (key === "POST /api/profile/cv") {
      return fail(400, L("A demonstração não lê CVs: aqui nada sai do teu navegador.", "The demo doesn't read CVs: nothing leaves your browser here."));
    }
    if (key === "POST /api/bliss") return json(bliss(body));
    if (path.startsWith("/api/bliss/voice")) return fail(400, L("A demonstração não tem voz.", "The demo has no voice."));
    if (key === "POST /api/refresh") return refresh();
    if (key === "GET /api/refresh/progress") return json(progress());
    if (key === "GET /api/scoring") return json({ running: false });
    if (key === "GET /api/config") return json({ yaml: configText(), keys: keys() });
    if (key === "PUT /api/config") return fail(400, L("A demonstração não guarda o config.yaml.", "The demo doesn't save config.yaml."));
    if (key === "GET /api/keys") return json(keys());
    if (key === "PUT /api/keys") return fail(400, L("A demonstração não guarda chaves.", "The demo doesn't keep keys."));
    if (key === "GET /api/ai") return json(ai());
    if (key === "PUT /api/ai") {
      if (!ai().choices.some((c) => c.id === body.choice)) return fail(400, L("Modelo de IA desconhecido.", "Unknown AI model."));
      state.ai = body.choice;
      return json({ current: state.ai });
    }
    if (key === "GET /api/language") return json({ language: state.language });
    // the demo searches in Portugal: the country can't be changed here (the profile isn't saved either)
    if (key === "GET /api/countries") {
      return json({ current: "pt", off: [], countries: [{ code: "pt", name: "Portugal" }, { code: "es", name: L("Espanha", "Spain") }] });
    }
    if (key === "PUT /api/language") {
      if (!["pt", "en"].includes(body.language)) return fail(400, "language: pt / en");
      state.language = body.language;
      paintBar();
      return json({ language: state.language });
    }
    if (key === "GET /api/export.csv") return new Response(csv(), { headers: { "Content-Type": "text/csv; charset=utf-8" } });

    const m = path.match(/^\/api\/jobs\/(.+?)(?:\/(message|letter|followup|interview|cv|practice|practice\/answer))?$/);
    if (m) {
      const job = findJob(decodeURIComponent(m[1]));
      if (!job) return fail(404, L("Vaga não encontrada", "Job not found"));
      const language = query.get("language") || body.language || null;
      if (method === "PATCH" && !m[2]) return json(updateJob(job, body));
      if (method === "POST" && m[2] === "practice") return json({ questions: practiceQuestions(job, language) });
      if (method === "POST" && m[2] === "practice/answer") return json(practiceFeedback(job, body, language));
      if (method === "POST" && m[2]) {
        await wait(500 + Math.random() * 500); // an AI takes a moment to write
        return json({ text: write(m[2], job, language) });
      }
    }
    return fail(404, "Not Found");
  }

  const pay = (job) => job.salary && { ...job.salary, text: job.salary.text.replace("/month", L("/mês", "/month")) };

  function profile() {
    return { profile: state.profile, example: false, ai: "Gemini (Google)" };
  }

  // ---- 📬 replies: the companies' emails about two applications (as replies.py) ----
  const ago = (days, hour) => { const d = new Date(Date.now() - days * 864e5); d.setUTCHours(hour, 12, 0, 0); return d.toISOString().slice(0, 19) + "+00:00"; };
  function demoMails() {
    const cloud = state.jobs.find((j) => j.company === "Lusitânia Cloud" && j.status === "entrevista");
    const ai = state.jobs.find((j) => j.company === "Norte AI" && j.status === "candidatei");
    const mail = (id, job, days, hour, direction, kind, name, sender, subject, text) =>
      ({ id, job_uid: job && job.uid, sure: 1, seen: direction === "out" || days > 3 ? 1 : 0, direction, kind, name, sender, subject, text, sent_at: ago(days, hour) });
    const them = "Lusitânia Cloud Talent", at = "talent@lusitaniacloud.example";
    return [
      mail("demo-1", cloud, 13, 9, "in", "recebida", them, at, L("Recebemos a tua candidatura", "We got your application"),
        L("Olá! Obrigado pela candidatura a Cloud Engineer Trainee. A equipa vai analisá-la e responde em breve.",
          "Hi! Thanks for applying to Cloud Engineer Trainee. The team will look at it and get back to you soon.")),
      mail("demo-2", cloud, 3, 14, "in", "entrevista", them, at, L("Entrevista: Cloud Engineer Trainee", "Interview: Cloud Engineer Trainee"),
        L("Gostámos do teu perfil e queremos conhecer-te. Tens disponibilidade para uma conversa de 30 minutos na quinta-feira, às 10h?",
          "We liked your profile and would like to meet you. Are you free for a 30-minute call on Thursday at 10:00?")),
      mail("demo-3", cloud, 2, 18, "out", "outra", "", "", L("Re: Entrevista: Cloud Engineer Trainee", "Re: Interview: Cloud Engineer Trainee"),
        L("Olá! Quinta às 10h é ótimo. Obrigado!", "Hi! Thursday at 10:00 works great. Thank you!")),
      mail("demo-4", ai, 8, 11, "in", "recebida", "Norte AI", "jobs@norteai.example", L("Candidatura recebida", "Application received"),
        L("Obrigado pelo interesse em Graduate AI Engineer. Vamos rever todas as candidaturas e entramos em contacto.",
          "Thanks for your interest in Graduate AI Engineer. We are reviewing every application and will be in touch.")),
    ].filter((m) => m.job_uid);
  }
  function mailOutcome(mails) { // replies.outcome
    let now = "recebida";
    for (const m of mails) {
      if (m.direction === "out") now = now === "pedido" ? "recebida" : now;
      else if (["rejeicao", "entrevista"].includes(m.kind) || (m.kind === "pedido" && now !== "entrevista")) now = m.kind;
      else if (m.kind === "recebida" && now === "rejeicao") now = "recebida";
    }
    return now;
  }
  function replies() {
    state.mails = state.mails || demoMails();
    const applied = state.jobs.filter((j) => ["candidatei", "entrevista", "oferta", "rejeitada"].includes(j.status));
    const conversations = applied.map((job) => {
      const mails = state.mails.filter((m) => m.job_uid === job.uid);
      if (!mails.length) return null;
      const stands = mailOutcome(mails);
      const yours = { rejeitada: "rejeicao", entrevista: "entrevista", oferta: "oferta" }[job.status];
      const target = { rejeicao: ["rejeitada", ["candidatei", "entrevista"]], entrevista: ["entrevista", ["candidatei"]] }[stands];
      const suggest = target && target[1].includes(job.status) ? target[0] : null;
      return { job: { uid: job.uid, title: job.title, company: job.company, status: job.status, url: job.url, applied_at: job.applied_at,
        source: job.source, untitled: false }, mails, answer: mails[mails.length - 1].id, unseen: mails.filter((m) => m.direction === "in" && !m.seen).length,
        suggest, named: !!suggest, outcome: suggest ? stands : yours || stands };
    }).filter(Boolean).sort((a, b) => (a.mails[a.mails.length - 1].sent_at < b.mails[b.mails.length - 1].sent_at ? 1 : -1));
    return { conversations, unsure: [], connected: true, last: { status: "ok", finished_at: ago(0, new Date().getUTCHours() - 1) },
      jobs: applied.map((j) => ({ uid: j.uid, title: j.title, company: j.company })) };
  }
  function answerMail(notes, language) { // message.reply: what you typed, or the choice left to you
    const said = /\n/.test(notes) ? "" : String(notes || "").trim(); // a whole email is the draft being rewritten
    const pick = (pt, en) => (language === "pt" ? pt : en);
    return pick(`Olá,\n\nObrigado pelo contacto. ${said ? said[0].toUpperCase() + said.slice(1) + "." : "Para uma conversa, tenho disponibilidade [dia e hora]."}\n\nCom os melhores cumprimentos,\n${me()}`,
      `Hello,\n\nThank you for getting in touch. ${said ? said[0].toUpperCase() + said.slice(1) + "." : "For a call, I'm available [day and time]."}\n\nBest regards,\n${me()}`);
  }
  function fixMail(id, change) {
    const m = (state.mails || []).find((x) => x.id === id);
    if (!m) return fail(404, L("Email não encontrado", "Email not found"));
    if (change.ignored) state.mails = state.mails.filter((x) => x !== m);
    if (change.kind) m.kind = change.kind;
    if (change.job_uid) m.job_uid = change.job_uid;
    return json({ ok: true });
  }

  function keys() {
    return { ITJOBS_API_KEY: true, GEMINI_API_KEY: false, ANTHROPIC_API_KEY: true, GMAIL_ADDRESS: true, GMAIL_APP_PASSWORD: true };
  }

  function ai() {
    const gemini = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"].map((model, i) => ({
      id: `gemini:${model}`, provider: "gemini", model, message_model: model, default: i === 0,
      label: "Gemini " + model.replace("gemini-", "").split("-").map((w) => w[0].toUpperCase() + w.slice(1)).join(" ") }));
    return { current: state.ai, choices: [...gemini, { id: "anthropic", provider: "anthropic", model: "claude-haiku-5-5",
      message_model: "claude-opus-5-5", default: false, label: L("Claude: Haiku 5.5 avalia, Opus 5.5 escreve", "Claude: Haiku 5.5 scores, Opus 5.5 writes") }] };
  }

  // asks for more years than the limit; the ones saved or applied to stay
  const overLimit = (j) => state.limit > 0 && (j.flags.years_required || 0) > state.limit && ["nova", "descartada"].includes(j.status);
  function cutJobs() {
    const over = state.jobs.filter(overLimit).map((j) => ({ ...j, kind: "anos de experiência", word: String(j.flags.years_required), seen: j.last_seen }));
    return [...state.cut, ...over].map((c) => {
      const label = state.language === "pt" ? c.kind : LABELS[c.kind] || c.kind;
      return { ...c, category: label, reason: c.word ? `${label} (${c.word})` : label };
    });
  }

  function market() {
    const m = copy(D.market);
    for (const s of m.skills) {
      if (s.name === "Inglês" && state.language === "en") s.name = "English";
      if (s.have !== null) s.have = state.profile.skills.some((k) => norm(k) === norm(s.name));
    }
    return m;
  }

  function watchPage(body) {
    const url = String(body.url || "").trim();
    if (!/^https?:\/\/[^/]+\.[^/]+/.test(url)) return fail(400, L("O link tem de ser uma página na internet (https://…).", "The link has to be a page on the internet (https://…)."));
    const known = state.pages.find((p) => p.url === url);
    if (known) return json({ ...known, created: false });
    const page = { name: String(body.name || "").trim() || new URL(url).hostname, url, added: [], hits: [], relevant: false,
      changed_at: null, checked_at: null, error: null };
    state.pages.push(page);
    return json({ ...page, created: true });
  }

  // the exclusion lists, and one more word in the area words, the zone or the levels (as /api/filters)
  function filters({ action, field, word }) {
    if (field === "max_years") {
      const before = state.profile.max_years || 0;
      state.profile.max_years = action === "add" && before ? Math.min(before, Number(word)) : Number(word);
      return json({ field, values: [state.profile.max_years], before, changed: state.profile.max_years !== before });
    }
    const excluding = field in state.filters;
    const linked = { title_keywords: "positions", locations: "locations", levels: "levels" }[field];
    if ((action === "remove" && !excluding) || (!excluding && !linked) || !word) return fail(400, L("entrada inválida", "invalid entry"));
    const list = excluding ? state.filters[field] : state.profile[linked];
    const before = [...list];
    let values = before.filter((v) => action !== "remove" || norm(v) !== norm(word));
    if (action === "add" && !values.some((v) => norm(v) === norm(word))) values.push(word);
    if (field === "levels") values = LEVEL_ORDER.filter((l) => values.includes(l));
    const changed = JSON.stringify(values) !== JSON.stringify(before);
    if (excluding) state.filters[field] = values;
    else state.profile[linked] = values;
    return json({ field, values, changed });
  }

  function addJob(body) {
    if (!String(body.title || "").trim()) return fail(422, L("Falta o título.", "The title is missing."));
    const key = body.url || String(Math.random());
    let hash = 0;
    for (const ch of key) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
    const uid = `manual:${hash.toString(16)}`;
    const text = norm(`${body.title} ${body.description}`);
    const hits = state.profile.skills.filter((s) => text.includes(norm(s)));
    const score = Math.min(95, 35 + 10 * hits.length);
    let job = findJob(uid);
    if (!job) {
      job = { uid, source: "manual", external_id: hash.toString(16), company: body.company || "", title: body.title,
        location: body.location || "", url: body.url || "", posted_at: body.posted_at || null, description: body.description || "",
        contract: "", experience: "", work_model: "", logo: "", kw_score: score, llm_score: null, llm_reason: null, score,
        reasons: hits.length ? [hits.join(", ")] : [], flags: {}, status: "guardada", notes: body.notes || "",
        first_seen: now(), last_seen: now(), active: true, matches: 1, applied_at: null, also_on: [], salary: null };
      state.jobs.push(job);
    } else if (body.notes) {
      job.notes = body.notes;
    }
    return json(job, 201);
  }

  function updateJob(job, body) {
    if (body.status) {
      job.status = body.status;
      if (["candidatei", "entrevista", "oferta", "rejeitada"].includes(body.status)) job.applied_at = job.applied_at || now();
      else if (["nova", "guardada"].includes(body.status)) job.applied_at = null;
      if (["entrevista", "oferta"].includes(body.status)) job.interviewed_at = job.interviewed_at || now();
      else if (["nova", "guardada", "candidatei"].includes(body.status)) job.interviewed_at = null;
    }
    if (job.status !== "descartada") job.discard_reason = null;
    else if (typeof body.reason === "string") job.discard_reason = body.reason || null;
    if (typeof body.notes === "string") job.notes = body.notes;
    return job;
  }

  function discover(company) {
    const slug = norm(company).replace(/[^a-z0-9]+/g, "");
    const followed = SOURCES().some((s) => s.includes(":") && norm(s.split(":")[1]).includes(slug));
    return json({ company, followed, found: followed ? [] : [
      { platform: "teamtailor", slug, jobs: 3, place: "Braga", entry: slug },
      { platform: "workable", slug, jobs: 1, place: null, entry: slug }] });
  }

  // ---- 🔍 Find jobs: about three seconds, source by source, and the first one brings three new jobs ----
  const SEARCH_MS = 2800;
  function progress() {
    const names = SOURCES();
    if (!state.search) return { running: false, total: names.length, done: names.length, waiting: [] };
    const done = Math.min(names.length - 1, Math.floor(((Date.now() - state.search.started) / SEARCH_MS) * names.length));
    return { running: true, total: names.length, done, waiting: names.slice(done) };
  }

  async function refresh() {
    if (state.search) return fail(409, L("Já há uma atualização a correr.", "A search is already running."));
    state.search = { started: Date.now() };
    await wait(SEARCH_MS);
    const found = state.fresh.filter((j) => !state.filters.exclude_companies.some((c) => norm(c) === norm(j.company)));
    for (const job of found) {
      job.first_seen = job.last_seen = now();
      state.jobs.push(job);
    }
    state.fresh = [];
    state.limit = state.profile.max_years;
    for (const run of state.runs) {
      run.started_at = run.finished_at = now();
      run.new = found.filter((j) => j.source === run.source).length;
      run.kept += run.new;
    }
    state.search = null;
    return json({ runs: state.runs, scoring: false });
  }

  function configText() {
    const p = state.profile;
    const list = (xs) => `[${xs.join(", ")}]`;
    return `# ${L("Demonstração do JobRadar: aqui este ficheiro só se lê.", "JobRadar's demo: this file is read-only here.")}
# ${L("Na app, ⚙ Definições edita o teu config.yaml.", "In the app, ⚙ Settings edits your own config.yaml.")}
language: ${state.language}
search:
  title_keywords: ${list(p.positions)}
  locations: ${list(p.locations)}
  allow_remote: ${p.allow_remote}
  levels: ${list(p.levels)}
  max_years: ${p.max_years}
  exclude_title_keywords: ${list(state.filters.exclude_title_keywords)}
  exclude_keywords: ${list(state.filters.exclude_keywords)}
  exclude_companies: ${list(state.filters.exclude_companies)}
profile:
  skills: ${list(p.skills)}
  focus: ${list(p.focus)}
scoring:
  llm:
    provider: ${state.ai === "anthropic" ? "anthropic" : "gemini"}
sources:
  workable: [braga]
  sapo: [braga]
  smartrecruiters: [CavadoSoftware, AtlanticoHealth]
  lever: [norteai]
  greenhouse: [lusitaniacloud]
  teamtailor: [seanalytics]
  workinbraga: [all]
  netempregos: [braga]
  landingjobs: [all]
  itjobs: [braga]
`;
  }

  function csv() {
    const names = { nova: L("Nova", "New"), guardada: L("Guardada", "Saved"), candidatei: L("Candidatei", "Applied"),
      entrevista: L("Entrevista", "Interview"), oferta: L("Oferta", "Offer"), rejeitada: L("Rejeitada", "Rejected"),
      descartada: L("Descartada", "Discarded") };
    const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = [[L("Estado", "Status"), L("Empresa", "Company"), L("Vaga", "Job"), L("Localização", "Location"),
      L("Salário", "Salary"), L("Fonte", "Source"), "Link", L("Publicada", "Posted"), L("Candidatei em", "Applied on"),
      L("Encaixe", "Fit"), L("Notas", "Notes")]];
    for (const j of state.jobs.filter((x) => x.status !== "nova" || x.notes)) {
      rows.push([names[j.status], j.company, j.title, j.location, j.salary ? pay(j).text : "", j.source, j.url,
        j.posted_at || "", (j.applied_at || "").slice(0, 10), j.score, j.notes]);
    }
    return "﻿" + rows.map((r) => r.map(cell).join(";")).join("\r\n");
  }

  // the demo's bar above the app (demo/build.py), in the app's language
  function paintBar() {
    for (const el of document.querySelectorAll("[data-demo-en]")) el.textContent = state.language === "pt" ? el.dataset.demoPt : el.dataset.demoEn;
  }
  paintBar();

  // ⬇ Export CSV is a plain link to the server: here the file is made in the page
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest('a[href$="api/export.csv"]');
    if (!a) return;
    e.preventDefault();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv()], { type: "text/csv" }));
    link.download = L("jobradar-candidaturas.csv", "jobradar-applications.csv");
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }, true);

  // the made-up emails aren't in the visitor's Gmail
  document.addEventListener("click", (e) => {
    if (!e.target.closest || !e.target.closest('a[href^="https://mail.google.com"]')) return;
    e.preventDefault();
    alert(L("Isto é a demonstração: na app, este link abre a conversa no teu Gmail.", "This is the demo: in the app, this link opens the conversation in your Gmail."));
  }, true);

  // ---- ✉ the AI texts, pre-written around the job and the profile ----
  function write(kind, job, language) {
    const talk = replies().conversations.find((c) => c.job.uid === job.uid); // before the language changes: it makes the emails
    const last = talk && talk.mails[talk.mails.length - 1];
    const was = state.language;
    if (language) state.language = language;
    try {
      const skills = join(named(mine(job)));
      const date = (job.applied_at || now()).slice(0, 10);
      const day = (at) => new Date(at).toLocaleDateString(L("pt-PT", "en-GB"), { day: "numeric", month: "long" });
      const texts = {
        message: () => L(
          `Olá equipa da ${job.company},\n\nChamo-me ${me()}, terminei o mestrado em Engenharia Informática na Universidade do Minho e vi a vaga de ${job.title}. ` +
          `${skills ? `Já trabalho com ${skills}, que o anúncio pede, ` : ""}e no projeto final fiz um agregador de vagas em Python e FastAPI, com mais de 300 testes.\n\n` +
          `Gostava muito de conversar sobre a vaga. O meu CV segue em anexo.\n\nCom os melhores cumprimentos,\n${me()}\n${state.profile.signature}`,
          `Hello ${job.company} team,\n\nMy name is ${me()}. I've just finished an MSc in Informatics Engineering at the University of Minho and saw your ${job.title} opening. ` +
          `${skills ? `I already work with ${skills}, which the posting asks for, ` : ""}and my final project was a job finder in Python and FastAPI with more than 300 tests.\n\n` +
          `I'd love to talk about the role. My CV is attached.\n\nBest regards,\n${me()}\n${state.profile.signature}`),
        letter: () => L(
          `Exmos. Senhores,\n\nCandidato-me à vaga de ${job.title} na ${job.company}. Terminei este ano o mestrado em Engenharia Informática na Universidade do Minho, ` +
          `onde o projeto final foi um agregador de vagas em Python e FastAPI, com mais de 300 testes automáticos e uma interface em Vue.\n\n` +
          `No estágio passei três meses num pipeline de dados em SQL e Airflow: aprendi a trabalhar com dados reais, revisões de código e entregas semanais${skills ? `, e é por isso que ${skills} são o meu dia a dia` : ""}.\n\n` +
          `Quero começar numa equipa onde possa aprender depressa e entregar desde a primeira semana, e a ${job.company} em ${job.location} encaixa no que procuro.\n\n` +
          `Com os melhores cumprimentos,\n${me()}\n${state.profile.signature}`,
          `Dear ${job.company} team,\n\nI'm applying for the ${job.title} role. I finished my MSc in Informatics Engineering at the University of Minho this year; ` +
          `my final project was a job finder in Python and FastAPI with more than 300 automated tests and a Vue interface.\n\n` +
          `During my internship I spent three months on a data pipeline in SQL and Airflow, working with real data, code reviews and weekly releases${skills ? `, which is why ${skills} are part of my everyday work` : ""}.\n\n` +
          `I want to start in a team where I can learn fast and ship from the first week, and ${job.company} in ${job.location} is exactly that.\n\n` +
          `Kind regards,\n${me()}\n${state.profile.signature}`),
        followup: () => L( // message.talk: when you wrote last, it reminds them of that
          `Assunto: Candidatura a ${job.title} – ${me()}\n\nOlá,\n\n${last && last.direction === "out" ? `Respondi ao vosso email sobre a vaga de ${job.title} a ${day(last.sent_at)}` : `Candidatei-me à vaga de ${job.title} a ${day(date)}`} e queria saber se há novidades. ` +
          `Continuo com muito interesse e posso enviar mais informação ou combinar uma conversa quando der jeito.\n\nCumprimentos,\n${me()}`,
          `Subject: ${job.title} application – ${me()}\n\nHello,\n\n${last && last.direction === "out" ? `I replied to your email about the ${job.title} role on ${day(last.sent_at)}` : `I applied for the ${job.title} role on ${day(date)}`} and wanted to ask if there's any news. ` +
          `I'm still very interested and happy to send more details or have a quick call whenever suits you.\n\nThank you,\n${me()}`),
        interview: () => L(
          `Preparar a entrevista para «${job.title}» na ${job.company}\n\nO que é provável perguntarem\n• Porquê a ${job.company} e porquê esta vaga\n` +
          named(tech(job)).slice(0, 3).map((t) => `• Um projeto onde usaste ${t}`).join("\n") +
          `\n• Uma vez em que algo correu mal e o que fizeste\n\nO que rever\n` + named(tech(job)).map((t) => `• ${t}: o básico e um exemplo teu`).join("\n") +
          `\n\nPerguntas para lhes fazeres\n• Como é o primeiro mês de quem entra nesta função?\n• Como revêem código e com que frequência entregam?`,
          `How to prepare for «${job.title}» at ${job.company}\n\nWhat they'll likely ask\n• Why ${job.company}, and why this role\n` +
          named(tech(job)).slice(0, 3).map((t) => `• A project where you used ${t}`).join("\n") +
          `\n• A time something went wrong and what you did\n\nWhat to revise\n` + named(tech(job)).map((t) => `• ${t}: the basics and one example of yours`).join("\n") +
          `\n\nQuestions to ask them\n• What does the first month look like for someone in this role?\n• How do you review code, and how often do you ship?`),
        cv: () => L(
          `Ajustar o CV para «${job.title}»\n\n• Na linha de competências, põe primeiro ${skills || named(tech(job)).slice(0, 3).join(", ")}.\n` +
          `• No projeto final, diz o número: «mais de 300 testes automáticos».\n• No estágio, junta o resultado: o que o pipeline passou a fazer.\n` +
          `• ${named(tech(job).filter((t) => !mine(job).includes(t))).length ? `Falta-te ${join(named(tech(job).filter((t) => !mine(job).includes(t))))}: se já usaste, mostra onde.` : "Tens tudo o que o anúncio pede: mostra-o logo no resumo."}`,
          `Tailoring your CV for «${job.title}»\n\n• In the skills line, put ${skills || named(tech(job)).slice(0, 3).join(", ")} first.\n` +
          `• In the final project, give the number: "more than 300 automated tests".\n• In the internship, add the result: what the pipeline now does.\n` +
          `• ${named(tech(job).filter((t) => !mine(job).includes(t))).length ? `You're missing ${join(named(tech(job).filter((t) => !mine(job).includes(t))))}: if you've used it, say where.` : "You have everything the posting asks for: say so in the summary."}`),
      };
      return texts[kind]();
    } finally {
      state.language = was;
    }
  }

  // ---- 🎤 mock interview: five questions for the job, and feedback from what the answer has ----
  function practiceQuestions(job, language) {
    const was = state.language;
    if (language) state.language = language;
    try {
      const t = named(tech(job));
      const main = t[0] || "Python";
      const technical = {
        python: L("Como estruturavas uma pequena API REST em Python, e como a testavas?", "How would you structure a small REST API in Python, and how would you test it?"),
        sql: L("Uma consulta que demorava 1 segundo passou a demorar 30. Como descobres porquê?", "A query that used to take 1 second now takes 30. How do you find out why?"),
        docker: L("O que acontece entre o docker build e o teu serviço responder em produção?", "What happens between docker build and your service answering requests in production?"),
        kubernetes: L("Um pod reinicia em ciclo depois de uma entrega. Por onde começas?", "A pod keeps restarting after a deploy. Where do you start?"),
      }[norm(main)] || L(`Explica-me como usarias ${main} num projeto novo, do zero até produção.`, `Walk me through how you'd use ${main} on a new project, from nothing to production.`);
      const qs = [
        [L(`Porque queres entrar na ${job.company} como ${job.title}?`, `Why do you want to join ${job.company} as ${job.title}?`),
          L("Motivação concreta: o que sabes da empresa e o que a vaga tem a ver contigo.", "Concrete motivation: what you know about the company and why the role fits you."),
          L(`Fiz o meu projeto final em ${t.slice(0, 2).join(" e ") || "Python"}, e a ${job.company} usa isso todos os dias. Quero começar numa equipa pequena que entrega todas as semanas, porque foi assim que aprendi mais no estágio.`,
            `My final project was in ${t.slice(0, 2).join(" and ") || "Python"}, and ${job.company} uses that every day. I want to start in a small team that ships every week, because that's how I learned the most in my internship.`)],
        [L(`Fala-me de um projeto onde usaste ${main}.`, `Tell me about a project where you used ${main}.`),
          L("Um exemplo real: o problema, o que fizeste tu e o resultado.", "A real example: the problem, what you did yourself, and the result."),
          L(`No projeto final fiz um agregador de vagas com ${main}: escrevi a recolha das fontes e mais de 300 testes. O resultado foi uma app que encontra vagas novas duas vezes por dia sem intervenção.`,
            `In my final project I built a job finder with ${main}: I wrote the source collectors and more than 300 tests. The result was an app that finds new jobs twice a day with no one touching it.`)],
        [technical, L("Raciocínio técnico passo a passo, com as ferramentas certas.", "Step-by-step technical reasoning, with the right tools."),
          L("Começava por medir, não por adivinhar: reproduzir o problema, ver os registos e as métricas, isolar a mudança que o causou e só depois corrigir, com um teste que o apanhe da próxima vez.",
            "I'd start by measuring, not guessing: reproduce it, read the logs and metrics, isolate the change that caused it, and only then fix it, with a test that catches it next time.")],
        [L("Conta-me uma vez em que discordaste de um colega sobre uma decisão técnica.", "Tell me about a time you disagreed with a teammate about a technical decision."),
          L("Trabalho em equipa: ouvir, argumentar com dados e chegar a uma decisão.", "Teamwork: listening, arguing with data, and reaching a decision."),
          L("No estágio discordei sobre correr o pipeline de hora a hora. Propus medirmos uma semana: os dados mostraram que de quatro em quatro horas chegava e poupava metade do custo, e a equipa adotou.",
            "In my internship I disagreed about running the pipeline every hour. I suggested measuring for a week: the data showed every four hours was enough and halved the cost, so the team adopted it.")],
        [L("Onde te vês daqui a dois anos, e o que queres aprender aqui?", "Where do you see yourself in two years, and what do you want to learn here?"),
          L("Ambição realista e ligada à vaga.", "Realistic ambition, tied to the role."),
          L(`Daqui a dois anos quero ser alguém a quem a equipa entrega uma funcionalidade de ponta a ponta. Aqui quero aprender ${t.slice(0, 2).join(" e ") || "a entregar"} a sério, em produção.`,
            `In two years I want to be someone the team trusts with a feature end to end. Here I want to learn ${t.slice(0, 2).join(" and ") || "how to ship"} properly, in production.`)],
      ];
      for (const [q, , better] of qs) state.better.set(q, better);
      return qs.map(([q, about]) => ({ q, about }));
    } finally {
      state.language = was;
    }
  }

  function practiceFeedback(job, body, language) {
    const was = state.language;
    if (language) state.language = language;
    try {
      const answer = String(body.answer || "");
      const n = norm(answer);
      const words = answer.trim().split(/\s+/).filter(Boolean).length;
      const example = /(por exemplo|for example|quando|when|projeto|project|estagio|internship|na faculdade|at university|no meu|in my|on my)/.test(n);
      const result = /(\d|result|reduzi|reduced|improv|melhor|passou de|went from|poupei|saved)/.test(n);
      const fit = tech(job).some((t) => says(n, t)) || n.includes(norm(job.company));
      const score = Math.max(1, Math.min(5, 1 + (words >= 20) + (words >= 50) + example + result + fit - (words < 8)));
      const good = [words >= 20 && L("Respondeste com calma e com detalhe.", "You took your time and gave detail."),
        example && L("Deste um exemplo teu.", "You gave an example of your own."),
        result && L("Mostraste um resultado.", "You showed a result."),
        fit && L("Ligaste a resposta à vaga.", "You tied the answer to the job.")].filter(Boolean);
      const missing = [words < 20 && L("É curta: conta a situação, o que fizeste e o resultado.", "It's short: say the situation, what you did, and the result."),
        !example && L("Falta um exemplo concreto do teu percurso.", "It needs a concrete example from your own experience."),
        !result && L("Diz um número ou um resultado: o que mudou por tua causa.", "Give a number or a result: what changed because of you."),
        !fit && L(`Liga-a ao que a ${job.company} faz ou pede.`, `Tie it to what ${job.company} does or asks for.`)].filter(Boolean);
      return {
        score,
        good: good.join(" ") || L("Respondeste: é o primeiro passo.", "You answered: that's the first step."),
        missing: missing.join(" "),
        better: state.better.get(body.question) || "",
      };
    } finally {
      state.language = was;
    }
  }

  // ---- 💬 Bliss: a small script that reads what you wrote, finds the job you mean and proposes the actions ----
  function bliss(body) {
    const said = [...(body.messages || [])].reverse().find((m) => m.role === "user");
    const text = said ? said.text : "";
    const n = norm(text);
    const open = state.jobs.filter((j) => !["descartada", "rejeitada"].includes(j.status));
    const best = [...open].sort((a, b) => b.score - a.score);
    // the job you mean: by its title, or its company (and a skill of it, when the company has several): the best fit first
    const ranked = [...best, ...state.jobs.filter((j) => !open.includes(j))];
    const mentioned = ranked.find((j) => n.includes(norm(j.title)))
      || ranked.find((j) => n.includes(norm(j.company)) && tech(j).some((t) => says(n, t)))
      || ranked.find((j) => n.includes(norm(j.company)));
    const current = body.job && findJob(body.job);
    const job = mentioned || current;
    const out = (text, extra = {}) => ({ text, jobs: [], quotes: [], actions: [], ...extra });
    const shown = (list) => list.map((j) => `«${j.title}» (${j.company})`);

    if (/(entrevista de treino|treinar (para )?(a |uma )?entrevista|mock interview|practice interview|interview me|entrevista-me)/.test(n)) {
      const pick = job || open.find((j) => j.status === "entrevista") || best[0];
      return out(L(`Vamos a isso: entrevista de treino para «${pick.title}» na ${pick.company}.`,
        `Let's do it: a mock interview for «${pick.title}» at ${pick.company}.`), { actions: [{ type: "practice", uid: pick.uid, asked: true }] });
    }
    let hit = n.match(/(?:nao quero|deixa de mostrar|esconde|stop showing|hide|don't show|dont show|no more)\s+(?:me\s+)?(?:mais\s+)?(?:vagas|jobs)\s+(?:d[aeo]s?|from|at|by)\s+(.+?)[.!]?$/);
    if (hit) {
      const company = (state.jobs.find((j) => norm(j.company) === hit[1].trim()) || {}).company || cap(hit[1].trim());
      return out(L(`Deixo de te mostrar vagas da ${company}.`, `I'll stop showing you jobs from ${company}.`),
        { actions: [{ type: "exclude", field: "exclude_companies", words: [company], asked: true }] });
    }
    hit = n.match(/(?:corta|esconde|cut|hide)\s+(?:os\s+|the\s+)?(?:titulos|vagas|titles|jobs)\s+(?:com|with)\s+(.+?)[.!]?$/);
    if (hit) {
      const words = hit[1].split(/\s*(?:,|\be\b|\band\b|\bou\b|\bor\b)\s*/).filter(Boolean).slice(0, 5);
      return out(L(`Corto os títulos com ${join(words)}.`, `I'll cut titles with ${join(words)}.`),
        { actions: [{ type: "exclude", field: "exclude_title_keywords", words, asked: true }] });
    }
    hit = text.match(/(?:junta|adiciona|acrescenta|add|put)\s+(.+?)\s+(?:às|as|a|to|in)\s+(?:minhas\s+|my\s+)?(?:competências|competencias|skills)/i);
    if (hit) {
      const add = hit[1].split(/\s*(?:,|\be\b|\band\b)\s*/).filter(Boolean).slice(0, 6);
      return out(L(`Junto ${join(add)} às tuas competências.`, `Adding ${join(add)} to your skills.`),
        { actions: [{ type: "skills", add, asked: true }] });
    }
    hit = text.match(/(?:tira|remove|take)\s+(.+?)\s+(?:das|from|out of)\s+(?:minhas\s+|my\s+)?(?:competências|competencias|skills)/i);
    if (hit) {
      const remove = hit[1].split(/\s*(?:,|\be\b|\band\b)\s*/).filter(Boolean).slice(0, 6);
      return out(L(`Tiro ${join(remove)} das tuas competências.`, `Taking ${join(remove)} out of your skills.`),
        { actions: [{ type: "skills", remove, asked: true }] });
    }
    const kind = /(carta|cover letter|letter)/.test(n) ? "letter" : /(follow.?up|seguimento|sem resposta|no reply|chase)/.test(n) ? "followup"
      : /(prepar|preparation)/.test(n) && /(entrevista|interview)/.test(n) ? "interview" : /\bcv\b|curriculo|resume/.test(n) ? "cv"
        : /(mensagem|message|email|e-mail|escreve|write)/.test(n) ? "message" : null;
    if (kind) {
      const pick = job || (kind === "followup" ? open.find((j) => j.status === "candidatei") : null) || best[0];
      return out(L(`Escrevo já para «${pick.title}» na ${pick.company}.`, `Writing it now for «${pick.title}» at ${pick.company}.`),
        { actions: [{ type: "write", kind, uid: pick.uid, asked: true }] });
    }
    // what the ads say: a benefit, with the sentence copied from each ad, or skills ("Docker but not Kubernetes")
    if (/\b(que|quais|qual|which|what|any|alguma)\b/.test(n)) {
      const ads = best.filter((j) => j.active);
      const [yes, no] = [[], []]; // what each part of the question asks for, and what comes after a "not"
      for (const part of n.split(/\b(?:mas|but)\b/)) {
        const [before, ...after] = part.split(/\b(?:nao|sem|not|without|don['’]?t|doesn['’]?t)\b/);
        yes.push(before);
        no.push(...after);
      }
      const benefit = [[/(formacao|training)/, "Training budget"], [/(seguro|insurance)/, "Health insurance"],
        [/(flexivel|flexiveis|flexible)/, "flexible hours"], [/mentor/, "Mentoring"]].find(([asked]) => asked.test(n));
      if (benefit) {
        const line = (j) => (j.description || "").split("\n").find((l) => l.includes(benefit[1]));
        const without = benefit[0].test(no.join(" "));
        const found = ads.filter((j) => !line(j) === without);
        return out(without ? L("São estas: o anúncio não fala disso.", "These ones: the ad doesn't mention it.")
          : L(`Encontrei ${found.length} vagas que dizem isso no anúncio, a que mais encaixa contigo primeiro.`,
            `I found ${found.length} jobs whose ad says so, the best fit for you first.`),
          { jobs: found, quotes: without ? [] : found.slice(0, 4).map((j) => ({ uid: j.uid, text: line(j).replace("• ", "") })) });
      }
      const skills = (parts) => Object.keys(D.names).filter((s) => s.length > 1 && s !== "data" && says(parts.join(" "), s)).map((s) => D.names[s]);
      const has = (j) => (s) => (j.description || "").split("\n").includes("• " + s);
      const [wanted, unwanted] = [skills(yes), skills(no)];
      if (wanted.length || unwanted.length) {
        const either = wanted.length > 1 && /\b(ou|or)\b/.test(yes.join(" "));
        const found = ads.filter((j) => (either ? wanted.some(has(j)) : wanted.every(has(j))) && !unwanted.some(has(j)));
        return out(found.length ? L("São estas, a que mais encaixa contigo primeiro.", "These ones, the best fit for you first.")
          : L("Nenhum anúncio pede isso.", "No ad asks for that."), { jobs: found });
      }
    }
    hit = text.match(/(?:nota|note)\s*[:\-–]\s*(.+)$/i);
    if (hit && job) {
      return out(L(`Junto a nota a «${job.title}».`, `Adding the note to «${job.title}».`),
        { actions: [{ type: "note", uid: job.uid, text: hit[1].trim(), asked: true }] });
    }
    if (/(procura (vagas )?agora|procura outra vez|search (again|now)|find (new )?jobs|look for jobs now)/.test(n)) {
      return out(L("A procurar vagas agora.", "Searching for jobs now."), { actions: [{ type: "refresh", asked: true }] });
    }
    const status = /(candidatei|ja me candidatei|i applied|applied (to|for))/.test(n) ? "candidatei"
      : /(tenho (uma )?entrevista|got an interview|have an interview)/.test(n) ? "entrevista"
        : /(descarta|nao me interessa|not interested|discard)/.test(n) ? "descartada"
          : /(guarda|save) (esta|a vaga|this|the job|it)|\b(guarda|save)\b.*\b(vaga|job)\b/.test(n) ? "guardada" : null;
    if (status && job) {
      const word = { candidatei: L("Candidatei", "Applied"), entrevista: L("Entrevista", "Interview"),
        descartada: L("Descartada", "Discarded"), guardada: L("Guardada", "Saved") }[status];
      return out(L(`Passo «${job.title}» na ${job.company} para ${word}.`, `Moving «${job.title}» at ${job.company} to ${word}.`),
        { jobs: [job], actions: [{ type: "status", uid: job.uid, status, asked: true }] });
    }
    hit = text.match(/(?:quero|procuro|gostava de)\s+(?:um\s+)?(?:trabalho|emprego|vaga)\s+(?:de|como|em)\s+(.+?)(?:\s+(?:na zona de|na zona|em|perto de)\s+([^,.!?]+))?[.!?]?$/i)
      || text.match(/(?:i want|i'm looking for|looking for|find me)\s+(?:a\s+)?(.+?)\s+(?:job|role|position)(?:\s+(?:in|near|around)\s+([^,.!?]+))?[.!?]?$/i);
    if (hit) {
      const role = cap(hit[1].trim());
      const place = hit[2] && norm(hit[2].trim());
      const action = { type: "search", roles: unique([...state.profile.roles, role]), asked: true };
      if (place && !state.profile.locations.includes(place)) action.locations = [...state.profile.locations, place];
      return out(L(`Junto «${role}» aos cargos que procuras${place ? ` na zona de ${cap(place)}` : ""}. Depois é só procurar.`,
        `Adding «${role}» to the roles you look for${place ? ` around ${cap(place)}` : ""}. Then just search.`), { actions: [action] });
    }
    if (/(primeiro|melhor|first|best|top|recomend|recommend|devo ver|should i)/.test(n)) {
      const top = best.filter((j) => j.status === "nova").slice(0, 3);
      return out(L(`Começava por estas três, que são as que mais encaixam no teu perfil: ${join(shown(top))}. ` +
        `A primeira pede quase tudo o que já sabes (${join(named(mine(top[0])))}).`,
        `I'd start with these three, the best fit for your profile: ${join(shown(top))}. ` +
        `The first asks for almost everything you already know (${join(named(mine(top[0])))}).`), { jobs: top });
    }
    if (/(poucas|tao poucas|so few|few|not many|nao aparecem|why.*(no|not)|porque.*nao)/.test(n)) {
      const senior = state.cut.filter((c) => c.kind === "título sénior").length;
      const away = state.cut.filter((c) => c.kind === "fora da zona").length;
      return out(L(`A última procura leu ${state.runs.length} fontes e os filtros cortaram ${cutJobs().length} vagas (separador ✂): ` +
        `${senior} por títulos sénior e ${away} fora da tua zona. Se quiseres mais, junta o nível Intermédio no 👤 Perfil, ` +
        `aceita remoto, ou diz-me «quero um trabalho de data engineer em Porto».`,
        `The last search read ${state.runs.length} sources and the filters cut ${cutJobs().length} jobs (✂ tab): ` +
        `${senior} for senior titles and ${away} outside your area. For more, add the Mid level in 👤 Profile, ` +
        `allow remote, or tell me "I want a data engineer job in Porto".`));
    }
    return out(L(
      "Nesta demonstração respondo com um guião simples (na app a sério é o Gemini ou o Claude que responde). Experimenta: " +
      "«Que vagas devo ver primeiro?», «Que vagas dão formação?», «Quais pedem Docker mas não Kubernetes?», «Faz-me uma entrevista de treino», «Junta Docker às minhas competências», " +
      "«Não quero vagas da Gerês Games», «Escreve uma carta para a Minho Robotics» ou «Candidatei-me à Sé Analytics».",
      "In this demo I answer from a simple script (in the real app, Gemini or Claude answers). Try: " +
      "\"Which jobs should I look at first?\", \"Which jobs offer training?\", \"Which ask for Docker but not Kubernetes?\", \"Give me a mock interview\", \"Add Docker to my skills\", " +
      "\"Stop showing jobs from Gerês Games\", \"Write a cover letter for Minho Robotics\" or \"I applied to Sé Analytics\"."));
  }
})();
