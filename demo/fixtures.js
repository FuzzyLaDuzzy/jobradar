// JobRadar's live demo: sample data. Every company, job and person here is made up (demo/README.md).
(function () {
  const DAY = 86400000;
  const ago = (days) => new Date(Date.now() - days * DAY).toISOString().slice(0, 10);
  const seen = (days) => new Date(Date.now() - days * DAY).toISOString().slice(0, 19) + "+00:00";

  // [company, title, place, source, score, status, days ago, contract, work model, reasons, salary, years, other fields]
  const rows = [
    ["Minho Robotics", "Junior Backend Engineer (Python)", "Braga", "workable", 88, "nova", 2, "Full-time", "hybrid",
      ["júnior/estágio", "zona preferida", "python, fastapi, sql, docker"], [1400, 1800], 0],
    ["Braga Data Labs", "Data Analyst – Power BI", "Braga", "sapo", 81, "nova", 1, "Full-Time", "on-site",
      ["júnior/estágio", "zona preferida", "sql, power bi, python"], null, 0],
    ["Cávado Software", "Full Stack Developer (Vue + Node)", "Barcelos", "smartrecruiters:CavadoSoftware", 77, "guardada", 5,
      "Full-time", "hybrid", ["zona preferida", "vue, node, typescript, postgresql"], [1300, 1700], 1],
    ["Norte AI", "Graduate AI Engineer", "Braga", "lever:norteai", 85, "candidatei", 9, "Full-time", "hybrid",
      ["júnior/estágio", "zona preferida", "python, llm, machine learning"], null, 0],
    ["Guimarães Web", "Frontend Developer (React)", "Guimarães", "workable", 72, "nova", 3, "Full-time", "remote",
      ["zona preferida", "react, typescript, css"], null, 0],
    ["Lusitânia Cloud", "Cloud Engineer Trainee", "Braga", "greenhouse:lusitaniacloud", 79, "entrevista", 14, "Internship",
      "on-site", ["júnior/estágio", "zona preferida", "kubernetes, docker, linux, aws"], [1100, 1100], 0],
    ["Gerês Games", "Junior Game Developer (C#)", "Braga", "sapo", 58, "nova", 6, "Full-Time", "on-site",
      ["júnior/estágio", "zona preferida", "c#"], null, 0],
    ["Sé Analytics", "Junior Data Engineer", "Braga", "teamtailor:seanalytics", 83, "nova", 1, "Full-time", "hybrid",
      ["júnior/estágio", "zona preferida", "python, sql, airflow, data engineering"], [1500, 1900], 0],
    ["Bom Jesus Fintech", "Backend Developer (Java)", "Braga", "workable", 64, "nova", 4, "Full-time", "hybrid",
      ["zona preferida", "java, spring, sql"], null, 2],
    ["Atlântico Health", "QA Automation Engineer", "Famalicão", "smartrecruiters:AtlanticoHealth", 61, "nova", 8,
      "Full-time", "on-site", ["zona preferida", "test automation, playwright, python"], null, 0],
    ["Ponte de Lima Labs", "Software Engineering Intern", "Braga", "workinbraga", 75, "nova", 2, "Internship", "on-site",
      ["júnior/estágio", "zona preferida", "python, git"], null, 0],
    ["Cávado Software", "DevOps Engineer", "Barcelos", "smartrecruiters:CavadoSoftware", 66, "nova", 10, "Full-time",
      "hybrid", ["zona preferida", "devops, kubernetes, ci/cd"], null, 2],
    ["Norte AI", "MLOps Engineer", "Porto (híbrido)", "lever:norteai", 54, "descartada", 12, "Full-time", "hybrid",
      ["mlops, python, docker"], null, 3, { discard_reason: "local" }],
    ["Braga Data Labs", "BI Developer", "Braga", "sapo", 69, "nova", 5, "Full-Time", "hybrid",
      ["zona preferida", "sql, power bi, data"], null, 0],
    ["Minho Robotics", "Embedded Software Engineer", "Braga", "workable", 57, "nova", 7, "Full-time", "on-site",
      ["zona preferida", "c, embedded, linux"], null, 2],
    ["Guimarães Web", "Junior PHP Developer", "Guimarães", "sapo", 52, "nova", 15, "Full-Time", "on-site",
      ["júnior/estágio", "zona preferida", "php, sql"], null, 0],
    // a weak one (under scoring.WEAK): the New tab hides it behind "1 job with a low score hidden · Show"
    ["Atlântico Health", "SAP ABAP Developer", "Famalicão", "smartrecruiters:AtlanticoHealth", 16, "nova", 6, "Full-time",
      "on-site", ["sap, abap"], null, 3],
    // ★ Saved: one from a site that stopped being read ("Not confirmed since…") and one that closed
    ["Ponte de Lima Labs", "Junior Python Developer", "Braga", "recruitee:pontedelimalabs", 74, "guardada", 9, "Full-time",
      "hybrid", ["júnior/estágio", "zona preferida", "python, sql, git"], null, 0, { unconfirmed: seen(5) }],
    ["Gerês Games", "Tools Programmer (Python)", "Braga", "sapo", 63, "guardada", 20, "Full-Time", "on-site",
      ["zona preferida", "python, c#"], null, 0, { active: false }],
    // older applications, so 📈 Statistics has something to count
    ["Guimarães Web", "Junior Web Developer", "Guimarães", "workable", 60, "rejeitada", 24, "Full-time", "hybrid",
      ["júnior/estágio", "zona preferida", "typescript, css"], null, 0],
    ["Bom Jesus Fintech", "Data Engineer Trainee", "Braga", "workable", 71, "rejeitada", 31, "Internship", "on-site",
      ["júnior/estágio", "zona preferida", "sql, python"], null, 0],
    ["Cávado Software", "Backend Developer (Node)", "Barcelos", "smartrecruiters:CavadoSoftware", 68, "candidatei", 38,
      "Full-time", "hybrid", ["zona preferida", "node, typescript, postgresql"], null, 1],
  ];

  const SKILLS_TEXT = {
    python: "Python", fastapi: "FastAPI", sql: "SQL", docker: "Docker", "power bi": "Power BI", vue: "Vue.js",
    node: "Node.js", typescript: "TypeScript", postgresql: "PostgreSQL", llm: "LLMs", "machine learning": "machine learning",
    react: "React", css: "CSS", kubernetes: "Kubernetes", linux: "Linux", aws: "AWS", "c#": "C#", airflow: "Airflow",
    java: "Java", spring: "Spring", playwright: "Playwright", git: "Git", "ci/cd": "CI/CD", c: "C", embedded: "embedded systems",
    php: "PHP", mlops: "MLOps", devops: "DevOps", "test automation": "test automation", data: "data modelling",
    "data engineering": "data pipelines", sap: "SAP", abap: "ABAP",
  };
  const TRAINING = ["Minho Robotics", "Norte AI", "Sé Analytics", "Lusitânia Cloud"]; // so Bliss has ads to tell apart
  const describe = (company, title, place, reasons) => {
    const tech = (reasons[reasons.length - 1] || "").split(", ").map((s) => SKILLS_TEXT[s] || s).filter(Boolean);
    return `About ${company}\n${company} is a fictional company made up for JobRadar's demo, based in ${place}.\n\n` +
      `The role\nAs ${title}, you'll join a small team that ships every week and reviews code together.\n\n` +
      `What you'll use\n${tech.map((t) => "• " + t).join("\n")}\n\n` +
      `What we offer\n• Mentoring from day one\n• Hybrid work and flexible hours\n• ` +
      (TRAINING.includes(company) ? "Training budget and conference days" : "Health insurance and 25 days of holidays");
  };

  const job = (r, i) => {
    const [company, title, place, source, score, status, days, contract, model, reasons, pay, years, other] = r;
    const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    return {
      uid: `${source}:demo-${i + 1}`, source, external_id: `demo-${i + 1}`, company, title, location: place,
      url: `https://github.com/FuzzyLaDuzzy/jobradar#demo-${slug}`, posted_at: ago(days),
      description: describe(company, title, place, reasons), contract, experience: "", work_model: model, logo: "",
      kw_score: score, llm_score: null, llm_reason: null, score, reasons, flags: years ? { years_required: years } : {},
      status, notes: status === "entrevista" ? "Interview on Thursday at 10:00 (video call)." : "",
      first_seen: seen(Math.min(days, 6)), last_seen: seen(0), active: true, unconfirmed: null, matches: 1,
      applied_at: ["candidatei", "entrevista", "rejeitada"].includes(status) ? seen(days - 1) : null, also_on: [],
      salary: pay ? { min: pay[0], max: pay[1], text: pay[0] === pay[1] ? `${pay[0]} €/month` : `${pay[0]}–${pay[1]} €/month` } : null,
      ...other,
    };
  };

  // what the demo's search "finds": three jobs that appear when you press Find jobs
  const fresh = [
    ["Sé Analytics", "Analytics Engineer (dbt)", "Braga", "teamtailor:seanalytics", 80, "nova", 0, "Full-time", "hybrid",
      ["júnior/estágio", "zona preferida", "sql, python, data engineering"], [1500, 2000], 0],
    ["Minho Robotics", "Python Developer – Robot Fleet", "Braga", "workable", 86, "nova", 0, "Full-time", "hybrid",
      ["júnior/estágio", "zona preferida", "python, fastapi, docker"], null, 0],
    ["Lusitânia Cloud", "Site Reliability Engineer Intern", "Braga", "greenhouse:lusitaniacloud", 73, "nova", 0,
      "Internship", "on-site", ["júnior/estágio", "zona preferida", "linux, kubernetes, python"], null, 0],
  ];

  const sources = ["workable", "sapo", "smartrecruiters:CavadoSoftware", "lever:norteai", "greenhouse:lusitaniacloud",
    "teamtailor:seanalytics", "smartrecruiters:AtlanticoHealth", "workinbraga", "netempregos", "landingjobs", "itjobs"];
  const counts = { workable: [82, 4, 2], sapo: [19, 4, 2], netempregos: [17, 0, 0], landingjobs: [54, 0, 0], itjobs: [64, 0, 0] };

  window.DEMO_DATA = {
    names: SKILLS_TEXT,
    jobs: rows.map(job),
    fresh: fresh.map((r, i) => job(r, rows.length + i)),
    runs: sources.map((source, i) => {
      const [fetched, kept, made] = counts[source] || [6 + i, 1 + (i % 3), i % 2];
      return { id: i + 1, source, started_at: seen(0.1), finished_at: seen(0.1), fetched, kept, new: made, status: "ok", message: null };
    }),
    cut: [
      ["Senior Backend Engineer", "Cávado Software", "Barcelos", "título sénior (senior)", "título sénior", "senior"],
      ["Lead Data Scientist", "Norte AI", "Porto", "título sénior (lead)", "título sénior", "lead"],
      ["Sales Development Representative", "Bom Jesus Fintech", "Braga", "fora da área", "fora da área", ""],
      ["Frontend Developer", "Algarve Apps", "Faro", "fora da zona", "fora da zona", ""],
      ["Data Engineer", "Tejo Data", "Lisboa", "fora da zona", "fora da zona", ""],
      ["Engineering Manager", "Minho Robotics", "Braga", "título sénior (manager)", "título sénior", "manager"],
      ["Customer Support (FR)", "Atlântico Health", "Braga", "excluída (customer support)", "excluída", "customer support"],
      ["Principal Architect", "Lusitânia Cloud", "Braga", "título sénior (principal)", "título sénior", "principal"],
    ].map(([title, company, location, reason, kind, word], i) => ({ uid: `cut:demo-${i}`, source: "workable", company, title,
      location, url: "https://github.com/FuzzyLaDuzzy/jobradar", posted_at: ago(i + 2), reason, seen: seen(0.1), kind, word, category: "" })),
    pages: [
      { name: "Ponte de Lima Labs", url: "https://example.com/ponte-de-lima-labs/careers", added: ["Junior Software Engineer (Braga)"],
        hits: ["Junior Software Engineer (Braga)"], relevant: true, changed_at: seen(1), checked_at: seen(0.1), error: null },
      { name: "Gerês Games", url: "https://example.com/geres-games/jobs", added: [], hits: [], relevant: false,
        changed_at: null, checked_at: seen(0.1), error: null },
    ],
    profile: {
      name: "Alex Martins (demo)", signature: "alex.martins@example.com · github.com/alex-demo",
      summary: "Recent graduate in Informatics Engineering (University of Minho) looking for a junior backend or data role in Braga.",
      facts: "- Final project: a job finder in Python and FastAPI with 300+ tests.\n- Internship: 3 months on a data pipeline in SQL and Airflow.",
      skills: ["python", "sql", "fastapi", "git", "linux", "vue", "typescript"],
      focus: ["backend", "data engineering", "ai"], education: ["MSc Informatics Engineering, University of Minho (2026)"],
      projects: ["JobRadar-like job finder (Python, FastAPI, Vue)"], experience: ["Data intern, 3 months (SQL, Airflow)"],
      positions: ["software", "developer", "backend", "data", "python"], locations: ["braga", "guimaraes", "barcelos", "famalicao"],
      allow_remote: false, max_years: 0, country: "pt", roles: ["Backend Engineer", "Data Engineer"], levels: ["internship", "junior"],
    },
    market: { jobs: 21, skills: [
      ["Python", 9, true], ["SQL", 8, true], ["Docker", 5, true], ["Kubernetes", 4, false], ["TypeScript", 4, true],
      ["Power BI", 3, false], ["AWS", 3, false], ["React", 3, false], ["Java", 2, false], ["Airflow", 2, false],
      ["Playwright", 2, false], ["Linux", 2, true], ["Inglês", 12, null],
    ].map(([name, jobs, have]) => ({ name, jobs, have })).sort((a, b) => b.jobs - a.jobs) },
  };
})();
