const { createApp } = Vue;

const STORAGE_KEY = "jobradar.filters";
const SOURCE_NAMES = {
  itjobs: "ITJobs", sysmatch: "Sysmatch", landingjobs: "Landing.jobs", netempregos: "Net-Empregos", sapo: "Sapo Emprego", randstad: "Randstad",
  manual: "Adicionada por ti", watch: "páginas vigiadas", balancasmarques: "Balanças Marques", workable: "Workable", workinbraga: "Work in Braga",
  smartrecruiters_search: "SmartRecruiters", iefp: "IEFP", linkedin_alerts: "LinkedIn (alerta)", indeed_alerts: "Indeed (alerta)",
  email: "O teu email",
};
const WORK_MODELS = { remote: "Remoto", hybrid: "Híbrido", "on-site": "Presencial", onsite: "Presencial" };
const EMPTY_JOB = () => ({ title: "", company: "", url: "", location: "", notes: "", description: "", posted_at: "" });
const WELCOME_KEY = "jobradar.welcomed";
// the Applications tab: applied, and how it went (like APPLIED in jobradar/db.py)
const APPLIED = ["candidatei", "entrevista", "oferta", "rejeitada"];
const FOLLOW_UP_DAYS = 7; // an application with no reply for this long gets the follow-up reminder
// under review with no email for this long goes to "No reply": 34 of the 37 answers that came (15/12/2026) came sooner
const SILENT_DAYS = 30;
const SAVED_DAYS = 3; // a job saved for this long without applying gets a reminder too
// a new job seen this long ago and still not decided on waits behind a line: 31 of the 40 applications with a date
// (21/12/2026) came sooner, and the 9 later ones were all of jobs seen in the app's first four days
const OLD_DAYS = 14;
const daysSince = (when) => Math.floor((Date.now() - Date.parse(when)) / 86400000);
const ANSWERS = ["rejeicao", "entrevista", "pedido"]; // what an email says when it isn't automatic (KINDS in jobradar/replies.py)
const STATS_WEEKS = 16; // 📈 the weeks shown, this one last

function mondayOf(time) {
  const day = new Date(time);
  day.setHours(0, 0, 0, 0);
  day.setDate(day.getDate() - ((day.getDay() + 6) % 7));
  return day;
}

// 📈 how your applications went. An interview counts for good, also after a rejection: from the emails, or from the
// date you marked it. One was sent on the day you applied or on its first email, the earlier of the two.
function applicationStats(jobs, conversations, now = Date.now()) {
  const talks = new Map(conversations.map((c) => [c.job.uid, c]));
  const stats = { sent: 0, replied: 0, interviews: 0, offers: 0, rejected: 0, waiting: 0, silent: 0, yours: 0, undated: 0, byEmail: 0 };
  const waits = [];
  const weeks = new Map();
  const sources = new Map();
  for (const job of jobs) {
    if (!APPLIED.includes(job.status)) continue;
    const { mails = [], outcome = "recebida" } = talks.get(job.uid) || {};
    const answers = mails.filter((m) => m.direction === "in" && ANSWERS.includes(m.kind));
    const dates = [job.applied_at, ...mails.map((m) => m.sent_at)].filter(Boolean).map((d) => Date.parse(d));
    const start = dates.length ? Math.min(...dates) : null;
    const replied = job.status !== "candidatei" || answers.length > 0;
    stats.sent++;
    if (replied) stats.replied++;
    if (job.interviewed_at || ["entrevista", "oferta"].includes(job.status) || answers.some((m) => m.kind === "entrevista")) stats.interviews++;
    if (job.status === "oferta") stats.offers++;

    if (job.status === "rejeitada" || outcome === "rejeicao") stats.rejected++; // like 📬, before you accept the status
    else if (job.status !== "candidatei" || outcome !== "recebida") stats.yours++;
    else if (start === null) stats.undated++;
    else if (now - Math.max(...dates) >= SILENT_DAYS * 86400000) stats.silent++;
    else stats.waiting++;

    // an answer with nothing before it: there's no telling how long it took
    if (answers.length && Date.parse(answers[0].sent_at) > start) waits.push((Date.parse(answers[0].sent_at) - start) / 86400000);
    if (start !== null) {
      const week = mondayOf(start).getTime();
      weeks.set(week, (weeks.get(week) || 0) + 1);
    }
    if (job.source === "email") {
      stats.byEmail++; // the email doesn't say which site it was
    } else {
      const site = sources.get(job.source) || { source: job.source, sent: 0, replied: 0 };
      site.sent++;
      if (replied) site.replied++;
      sources.set(job.source, site);
    }
  }

  waits.sort((a, b) => a - b);
  const middle = waits.length / 2;
  stats.days = waits.length ? Math.round((waits[Math.ceil(middle) - 1] + waits[Math.floor(middle)]) / 2) : null;

  stats.weeks = [];
  for (const day = mondayOf(now); weeks.size && stats.weeks.length < STATS_WEEKS && day >= Math.min(...weeks.keys()); day.setDate(day.getDate() - 7)) {
    stats.weeks.unshift({ start: day.getTime(), sent: weeks.get(day.getTime()) || 0 });
  }

  const sites = [...sources.values()].sort((a, b) => b.sent - a.sent || b.replied - a.replied);
  const single = sites.filter((s) => s.sent === 1);
  stats.sources = sites.filter((s) => s.sent > 1);
  if (single.length) stats.sources.push({ source: "", sent: single.length, replied: single.filter((s) => s.replied).length });
  return stats;
}

// The colours to choose from in the ☰ Menu: each key is a data-palette of style.css.
const PALETTES = [
  { key: "midnight", name: "Meia-noite" },
  { key: "phosphor", name: "Fósforo" },
  { key: "atlantic", name: "Atlântico" },
  { key: "vineyard", name: "Vinha" },
  { key: "granite", name: "Granito" },
];
// The API keys and how to get each one (welcome screen, and 🔑 in the settings).
const KEY_GUIDES = [
  {
    key: "ITJOBS_API_KEY", name: "ITJobs.pt", url: "https://www.itjobs.pt/api", site: "itjobs.pt/api",
    what: "Liga a fonte ITJobs.pt, o maior site de emprego em informática em Portugal. Grátis.",
    steps: [
      "Abre itjobs.pt/api.",
      "Na secção «API Key», escreve o teu email e carrega em «Submit».",
      "A chave chega por email: cola-a aqui.",
    ],
  },
  {
    key: "GEMINI_API_KEY", name: "Google Gemini", url: "https://aistudio.google.com/apikey", site: "aistudio.google.com",
    what: "IA grátis: avalia cada vaga, escreve a mensagem de candidatura e prepara a entrevista. Opcional.",
    steps: [
      "Abre aistudio.google.com/apikey e entra com a tua conta Google.",
      "Carrega em «Create API key» (se pedir, aceita os termos e escolhe ou cria um projeto).",
      "Copia a chave e cola-a aqui. O plano grátis tem limites por minuto e por dia.",
    ],
  },
  {
    key: "ANTHROPIC_API_KEY", name: "Anthropic (Claude)", url: "https://console.anthropic.com/settings/keys",
    site: "console.anthropic.com",
    what: "Alternativa paga ao Gemini. Opcional.",
    steps: [
      "Abre console.anthropic.com, cria uma conta e junta créditos em «Billing».",
      "Em «API keys», carrega em «Create Key» e copia a chave.",
      "Cola-a aqui e, no ⚙, muda scoring.llm.provider para anthropic.",
    ],
  },
  // the job alerts by email: the Gmail where LinkedIn and Indeed send them, read-only (sources/email_alerts.py)
  {
    key: "GMAIL_ADDRESS", name: "Gmail: o teu endereço", url: "https://www.linkedin.com/jobs/", site: "linkedin.com/jobs",
    type: "email",
    what: "O Gmail com que te candidatas: traz as respostas das empresas e os alertas do LinkedIn e do Indeed. Opcional.",
    steps: [
      "Cria alertas de vagas no LinkedIn (Empregos → «Criar alerta») e no Indeed («Receber novas vagas por email»).",
      "Escreve aqui o endereço do Gmail onde esses emails chegam.",
    ],
  },
  {
    key: "GMAIL_APP_PASSWORD", name: "Gmail: palavra-passe de app", url: "https://myaccount.google.com/apppasswords",
    site: "myaccount.google.com/apppasswords",
    what: "Com ela, o JobRadar lê os emails e deixa nos rascunhos as respostas que mandares guardar. Não envia, não apaga e não marca nada como lido.",
    steps: [
      "Esta palavra-passe dá acesso ao email todo: fica só neste aparelho, e podes cancelá-la quando quiseres na página da Google onde a criaste.",
      "Liga a verificação em dois passos na tua conta Google.",
      "Em myaccount.google.com/apppasswords, cria uma palavra-passe de app (nome: JobRadar).",
      "Cola aqui os 16 caracteres (os espaços não contam).",
    ],
  },
];
const EMPTY_KEYS = () => Object.fromEntries(KEY_GUIDES.map((g) => [g.key, ""]));

// Texts are written in Portuguese and looked up here by that same text (like jobradar/i18n.py);
// a missing one shows in Portuguese. tests/test_i18n.py checks every t("...") has its English.
const EN = {
  // header and source chips
  "Vagas na tua zona, filtradas e pontuadas para ti": "Jobs in your area, filtered and scored for you",
  "Atualizado {when}": "Updated {when}",
  "Menu": "Menu",
  "+ Adicionar vaga por link": "+ Add job by link",
  "Tema claro": "Light theme",
  "Tema escuro": "Dark theme",
  "Cores": "Colours",
  "Meia-noite": "Midnight",
  "Fósforo": "Phosphor",
  "Atlântico": "Atlantic",
  "Vinha": "Vineyard",
  "Granito": "Granite",
  "Fontes": "Sources",
  "{n} relevantes": "{n} relevant",
  "O que cada fonte trouxe na última procura: relevantes são as que passaram os teus filtros.":
    "What each source brought in the last search: relevant means it passed your filters.",
  "{n} sem vagas relevantes": "{n} with no relevant jobs",
  "Filtros": "Filters",
  "Estado": "Status",
  "★ Guardada": "★ Saved",
  "✕ Descartada": "✕ Discarded",
  "A procurar…": "Searching…",
  "Procurar vagas": "Find jobs",
  "Definições": "Settings",
  "{kept} relevantes de {fetched}": "{kept} relevant of {fetched}",
  " · {n} novas": " · {n} new",
  "Erro: {error}": "Error: {error}",
  "A ler as fontes: {done} de {total}": "Reading the sources: {done} of {total}",
  "A começar…": "Starting…",
  "ainda a ler {names}": "still reading {names}",
  "{n} fontes": "{n} sources",
  "{n} com problemas": "{n} failing",
  "Igual à tua candidatura de {date}: {status}": "Same as your application of {date}: {status}",
  "Igual a uma candidatura tua: {status}": "Same as one of your applications: {status}",
  "A IA está a avaliar as vagas novas…": "The AI is scoring the new jobs…",
  // tabs and toolbar
  "Estado das vagas": "Job status",
  "Todas": "All", "Novas": "New", "Guardadas": "Saved", "Candidaturas": "Applied", "Descartadas": "Discarded",
  "Pesquisar título, empresa ou tecnologia…": "Search title, company or technology…",
  "Fonte": "Source",
  "Todas as fontes": "All sources",
  "Ordenar": "Sort",
  "Melhor encaixe": "Best fit",
  "Mais recentes": "Most recent",
  "Encaixe mín.": "Min. fit",
  "Mostrar indisponíveis": "Show unavailable",
  // job list
  "Ainda não há vagas": "No jobs yet",
  "Carrega em": "Press",
  "para ler todas as fontes configuradas.": "to read every source you set up.",
  "Nenhuma vaga com estes filtros": "No jobs match these filters",
  "Experimenta baixar o encaixe mínimo ou mudar de separador.": "Try a lower minimum fit or another tab.",
  "Nova": "New",
  "Localização por confirmar": "Location to be confirmed",
  "Candidatei-me a {date}": "Applied on {date}",
  "também em {source}": "also on {source}",
  "Pede {n}+ anos": "Asks for {n}+ years",
  "Já não está publicada": "No longer published",
  "Por confirmar desde {date}": "Not confirmed since {date}",
  "O JobRadar não lê este site desde esse dia: abre a vaga para ver se ainda está publicada.": "JobRadar hasn't read this site since then: open the job to see if it's still listed.",
  "Descrição": "Description",
  "Sem descrição. Abre a vaga para ver os detalhes.": "No description. Open the job to see the details.",
  "Notas (ex.: enviei o CV a 30/10, contacto da recrutadora…)": "Notes (e.g. sent my CV on 30/10, the recruiter's contact…)",
  "A escrever…": "Writing…",
  "A guardar…": "Keeping it…",
  "↻ Outra versão da mensagem": "↻ Another version of the message",
  "Licença MIT": "MIT License",
  "🧩 Ajustar o CV": "🧩 Tailor my CV",
  "✂ Cortadas": "✂ Cut",
  "Modelo de IA": "AI model",
  "Fontes que parecem avariadas": "Sources that look broken",
  "Foi cortada pela palavra “{word}”.": "It was cut by the word “{word}”.",
  "Deixar de cortar “{word}”": "Stop cutting “{word}”",
  "O título é de outro nível (“{word}”).": "The title is for another level (“{word}”).",
  "Procurar também {level}": "Also look for {level}",
  "O título não tem nenhuma das tuas palavras de área. Acrescentar uma?": "The title has none of your field's words. Add one?",
  "Fica fora da tua zona.": "It's outside your area.",
  "Acrescentar “{place}” à zona": "Add “{place}” to your area",
  "Filtro mudado: vale a partir da próxima procura.": "Filter changed: it applies from the next search.",
  "Não foi possível mudar o filtro: {error}": "Couldn't change the filter: {error}",
  "Se for normal (a fonte não tem vagas na tua zona), podes tirá-la das fontes no ⚙.":
    "If that's expected (the source has no jobs in your area), you can remove it from the sources in ⚙.",
  "{source}: deu erro nas últimas {n} procuras ({error})": "{source}: failed in the last {n} searches ({error})",
  "{source}: não trouxe vagas nas últimas {n} procuras (antes trazia {before})":
    "{source}: brought no jobs in the last {n} searches (it used to bring {before})",
  "{source}: ainda não trouxe nenhuma vaga em {n} procuras. O site pode ter mudado, ou não tem vagas na tua zona.":
    "{source}: hasn't brought a single job in {n} searches. The site may have changed, or it has no jobs in your area.",
  "Gemini (Google, grátis)": "Gemini (Google, free)",
  "Claude (Anthropic, pago)": "Claude (Anthropic, paid)",
  "por omissão": "default",
  "Avalia as vagas novas e escreve as mensagens, os ajustes ao CV e a preparação da entrevista. Se um modelo maior estiver ocupado, as mensagens passam para o Gemini 3.5 Flash Lite.":
    "It scores new jobs and writes the messages, the CV tailoring and the interview prep. If a bigger model is busy, messages switch to Gemini 3.5 Flash Lite.",
  "Modelo de IA: {model}": "AI model: {model}",
  "Não foi possível mudar o modelo: {error}": "Couldn't change the model: {error}",
  "Salário indicado no anúncio": "Salary stated in the posting",
  "Salário ≥": "Salary ≥",
  "€/mês": "€/month",
  "Salário mínimo por mês": "Minimum salary per month",
  "As tuas candidaturas, guardadas, descartadas e notas, numa folha para o Excel":
    "Your applications, saved and discarded jobs and notes, in a sheet for Excel",
  "⬇ Exportar CSV": "⬇ Export CSV",
  "O que a última procura leu e os filtros cortaram, com o motivo. Se uma vaga te interessar, guarda-a.":
    "What the last search read and the filters cut, with the reason. If a job interests you, save it.",
  "Motivo": "Reason",
  "Todos os motivos": "All reasons",
  "Nenhuma vaga cortada com estes filtros.": "No cut jobs with these filters.",
  "Guardada ✓": "Saved ✓",
  "＋ Guardar": "＋ Save",
  "Mostrar mais ({n})": "Show more ({n})",
  "A ler…": "Reading…",
  "Ler do link": "Read from link",
  "Descrição lida do link ({n} caracteres).": "Description read from the link ({n} characters).",
  "↻ Analisar de novo": "↻ Analyse again",
  "A analisar…": "Analysing…",
  "Reescrever em inglês": "Rewrite in English",
  "Reescrever em português": "Rewrite in Portuguese",
  "✉ Gerar mensagem de candidatura": "✉ Write application message",
  "A preparar…": "Preparing…",
  "↻ Preparar de novo": "↻ Prepare again",
  "🎯 Preparar entrevista": "🎯 Prepare for the interview",
  "Rascunho da mensagem": "Message draft",
  "Copiar": "Copy",
  "Abrir ↗": "Open ↗",
  "★ Guardar": "★ Save",
  "✓ Candidatei-me": "✓ Applied",
  "✕ Descartar": "✕ Discard",
  "🎤 Entrevista": "🎤 Interview",
  "🏆 Oferta": "🏆 Offer",
  "⛔ Rejeitada": "⛔ Rejected",
  "Entrevistas": "Interviews",
  "Ofertas": "Offers",
  "Rejeitadas": "Rejected",
  "Sem resposta": "No reply yet",
  "Taxa de resposta": "Reply rate",
  "Estatísticas": "Statistics",
  "Como correm as tuas candidaturas": "How your applications are going",
  "Até onde chegaram": "How far they got",
  "Enviadas": "Sent",
  "Com resposta": "Answered",
  "Resposta é uma rejeição, uma entrevista ou um pedido de informação: o «recebemos a tua candidatura» automático não conta. Uma entrevista conta mesmo que depois te rejeitem.":
    "An answer is a rejection, an interview or a question: the automatic “we got your application” doesn't count. An interview counts even if you are rejected later.",
  "Metade das respostas chegou em {n} dias ou menos.": "Half of the answers came within {n} days.",
  "Metade das respostas chegou até ao dia seguinte.": "Half of the answers came by the next day.",
  "Como estão agora": "Where they stand now",
  "Sem resposta há mais de {n} dias": "No reply for over {n} days",
  "Sem data": "No date",
  "Enviadas por semana": "Sent each week",
  "Semana de {date}: {n}": "Week of {date}: {n}",
  "esta semana": "this week",
  "Onde te respondem": "Who answers you",
  "Outros sites": "Other sites",
  "{n} de {total}": "{n} of {total}",
  "Não entram as que a app só conhece pelo teu email ({n}), porque ele não diz em que site foram.":
    "The ones the app only knows from your email ({n}) are left out, because it doesn't say which site they were on.",
  "Sem resposta há {n} dias: escrever follow-up": "No reply for {n} days: write a follow-up",
  "Guardada há {n} dias: escrever a candidatura": "Saved {n} days ago: write the application",
  "1 vaga com pouco encaixe escondida": "1 job with a low score hidden",
  "{n} vagas com pouco encaixe escondidas": "{n} jobs with a low score hidden",
  "1 vaga com pouco encaixe na lista": "1 job with a low score in the list",
  "{n} vagas com pouco encaixe na lista": "{n} jobs with a low score in the list",
  "1 vaga por decidir há mais de 2 semanas escondida": "1 job undecided for over 2 weeks hidden",
  "{n} vagas por decidir há mais de 2 semanas escondidas": "{n} jobs undecided for over 2 weeks hidden",
  "1 vaga por decidir há mais de 2 semanas na lista": "1 job undecided for over 2 weeks in the list",
  "{n} vagas por decidir há mais de 2 semanas na lista": "{n} jobs undecided for over 2 weeks in the list",
  "Mostrar": "Show",
  "Esconder": "Hide",
  "🚫 Não mostrar esta empresa": "🚫 Don't show this company",
  "As vagas da {company} deixam de aparecer.": "No more jobs from {company}.",
  "✉ Email de seguimento": "✉ Follow-up email",
  "↻ Outro email de seguimento": "↻ Another follow-up email",
  "Republicada": "Reposted",
  "A empresa voltou a publicar esta vaga: o estado e as notas passaram para aqui.":
    "The company posted this job again: its status and notes moved here.",
  // settings and add job
  "Fechar": "Close",
  "chave encontrada": "key found",
  "falta ITJOBS_API_KEY no .env": "ITJOBS_API_KEY missing from .env",
  "IA (avaliação e mensagens): {state}": "AI (scoring and messages): {state}",
  "desligada (opcional, GEMINI_API_KEY ou ANTHROPIC_API_KEY)": "off (optional, GEMINI_API_KEY or ANTHROPIC_API_KEY)",
  "Edita a zona, o tipo de trabalho, as fontes e o teu perfil. Depois de guardar, carrega em":
    "Edit your area, kind of job, sources and profile. After saving, press",
  "Cancelar": "Cancel",
  "Guardar": "Save",
  "Adicionar vaga": "Add job",
  "Para vagas que encontraste noutro sítio (LinkedIn, um amigo…). Fica nas Guardadas e acompanhas como as outras.":
    "For jobs you found somewhere else (LinkedIn, a friend…). It goes to Saved and you track it like the others.",
  "Título *": "Title *",
  "ex.: Junior Backend Developer": "e.g. Junior Backend Developer",
  "Empresa": "Company",
  "Link da vaga": "Job link",
  "Localização": "Location",
  "ex.: Lisboa (híbrido)": "e.g. Lisbon (hybrid)",
  "Notas": "Notes",
  "Adicionar": "Add",
  // app.js
  "Adicionada por ti": "Added by you",
  "Remoto": "Remote", "Híbrido": "Hybrid", "Presencial": "On-site",
  "Erro {code}": "Error {code}",
  "Não foi possível carregar as vagas: {error}": "Couldn't load the jobs: {error}",
  "{n} vagas novas encontradas": "{n} new jobs found",
  "Sem vagas novas desde a última procura": "No new jobs since the last search",
  "Não foi possível guardar: {error}": "Couldn't save: {error}",
  "Notas guardadas": "Notes saved",
  "Não foi possível guardar as notas: {error}": "Couldn't save the notes: {error}",
  "Não foi possível gerar: {error}": "Couldn't generate: {error}",
  "Copiado": "Copied",
  "Não foi possível copiar: seleciona o texto e usa Ctrl+C": "Couldn't copy: select the text and press Ctrl+C",
  "Vaga adicionada às Guardadas": "Job added to Saved",
  "Não foi possível adicionar: {error}": "Couldn't add: {error}",
  "Definições guardadas": "Settings saved",
  "Não foi possível mudar a língua: {error}": "Couldn't change the language: {error}",
  "Palavras-chave: {n}": "Keywords: {n}",
  "Avaliação IA: {n}": "AI score: {n}",
  "agora mesmo": "just now",
  "há {n} min": "{n} min ago",
  "há {n} h": "{n} h ago",
  "ontem": "yesterday",
  "há {n} dias": "{n} days ago",
  "data desconhecida": "unknown date",
  "publicada hoje": "posted today",
  "publicada ontem": "posted yesterday",
  "publicada há {n} dias": "posted {n} days ago",
  // welcome screen and API keys
  "Boas-vindas ao JobRadar": "Welcome to JobRadar",
  "Chaves de API": "API keys",
  "O JobRadar procura vagas na tua zona em vários sites. Algumas fontes e a IA precisam de uma chave de API: junta as que quiseres, todas são opcionais.":
    "JobRadar looks for jobs in your area on several sites. Some sources and the AI need an API key: add the ones you want, they're all optional.",
  "As chaves ficam só no ficheiro .env deste computador e a app nunca as mostra.":
    "The keys stay only in the .env file on this computer, and the app never shows them.",
  "configurada": "set",
  "em falta": "missing",
  "Abrir {site} ↗": "Open {site} ↗",
  "Já configurada: cola outra para a substituir": "Already set: paste another one to replace it",
  "Cola aqui a chave": "Paste the key here",
  "Depois, escolhe a tua zona, o tipo de trabalho e o teu perfil no ⚙.":
    "Then choose your area, the kind of job and your profile with ⚙.",
  "Agora não": "Not now",
  "Tema": "Theme",
  "Claro": "Light",
  "Escuro": "Dark",
  "Guardar chaves": "Save keys",
  "Chaves guardadas": "Keys saved",
  "Não foi possível guardar as chaves: {error}": "Couldn't save the keys: {error}",
  "Liga a fonte ITJobs.pt, o maior site de emprego em informática em Portugal. Grátis.":
    "Turns on the ITJobs.pt source, the largest IT job board in Portugal. Free.",
  "Abre itjobs.pt/api.": "Open itjobs.pt/api.",
  "Na secção «API Key», escreve o teu email e carrega em «Submit».": "In the “API Key” section, type your email and press “Submit”.",
  "A chave chega por email: cola-a aqui.": "The key arrives by email: paste it here.",
  "IA grátis: avalia cada vaga, escreve a mensagem de candidatura e prepara a entrevista. Opcional.":
    "Free AI: scores each job, writes the application message and prepares the interview. Optional.",
  "Abre aistudio.google.com/apikey e entra com a tua conta Google.": "Open aistudio.google.com/apikey and sign in with your Google account.",
  "Carrega em «Create API key» (se pedir, aceita os termos e escolhe ou cria um projeto).":
    "Press “Create API key” (if asked, accept the terms and choose or create a project).",
  "Copia a chave e cola-a aqui. O plano grátis tem limites por minuto e por dia.":
    "Copy the key and paste it here. The free tier has limits per minute and per day.",
  "Alternativa paga ao Gemini. Opcional.": "Paid alternative to Gemini. Optional.",
  "Abre console.anthropic.com, cria uma conta e junta créditos em «Billing».":
    "Open console.anthropic.com, create an account and add credits under “Billing”.",
  "Em «API keys», carrega em «Create Key» e copia a chave.": "Under “API keys”, press “Create Key” and copy the key.",
  "Cola-a aqui e, no ⚙, muda scoring.llm.provider para anthropic.":
    "Paste it here and, with ⚙, change scoring.llm.provider to anthropic.",
  // ＋ follow a company
  "＋ Seguir empresa": "＋ Follow company",
  "Procurar o site de carreiras da {company} e receber as vagas dela diretamente":
    "Find {company}'s careers site and get its jobs straight from there",
  "Seguir {company}": "Follow {company}",
  "Procuro o site de carreiras da empresa em 10 plataformas com API pública. Se a app o souber ler, passas a receber as vagas dela diretamente, com a descrição completa.":
    "I look for the company's careers site on 10 platforms with a public API. If the app can read it, you get its jobs straight from there, with the full description.",
  "A procurar… (uns segundos)": "Looking… (a few seconds)",
  "Já segues esta empresa.": "You already follow this company.",
  "Não encontrei a {company} em nenhuma das plataformas. As vagas dela continuam a chegar pelos sites de emprego.":
    "I didn't find {company} on any of the platforms. Its jobs keep coming through the job boards.",
  "menciona {place}": "mentions {place}",
  "Seguir": "Follow",
  "A app ainda não lê esta plataforma.": "The app doesn't read this platform yet.",
  "Não foi possível procurar: {error}": "Couldn't look it up: {error}",
  "A {company} passa a ser lida na próxima procura.": "{company} will be read on the next search.",
  "Não foi possível seguir: {error}": "Couldn't follow it: {error}",
  // 📊 market
  "Mercado": "Market",
  "O que as vagas pedem": "What the jobs ask for",
  "Competências mais pedidas nas {n} vagas relevantes e publicadas que a app encontrou, e as que o teu perfil já tem.":
    "The skills asked for most in the {n} relevant, still-published jobs the app found, and the ones your profile already has.",
  "Só as que me faltam": "Only the ones I'm missing",
  "Ainda não há vagas para contar. Carrega em Procurar vagas.": "No jobs to count yet. Press Find jobs.",
  "{n} vagas": "{n} jobs",
  "tens": "you have it",
  "falta": "missing",
  "idioma": "language",
  "Quando aprenderes uma, acrescenta-a no 👤 Perfil: passa a dar pontos nas vagas que a pedem.":
    "When you learn one, add it in 👤 Profile: it then adds points to the jobs that ask for it.",
  "Não foi possível contar as competências: {error}": "Couldn't count the skills: {error}",
  // 👤 profile
  "Perfil": "Profile",
  "O teu perfil": "Your profile",
  "É o que a pontuação, a mensagem de candidatura e a preparação da entrevista usam.":
    "It's what the score, the application message and the interview prep use.",
  "A ler o CV…": "Reading the CV…",
  "Arrasta o teu CV (PDF) para aqui ou clica para o escolher": "Drag your CV (PDF) here or click to choose it",
  "O {ai} lê o CV e preenche os campos em baixo: revê-os antes de guardar. O CV é enviado ao {ai} e não fica guardado.":
    "{ai} reads the CV and fills in the fields below: check them before saving. The CV is sent to {ai} and isn't kept.",
  "Para ler o CV é precisa uma chave de IA (🔑 nas definições). Também podes preencher à mão.":
    "Reading the CV needs an AI key (🔑 in the settings). You can also fill it in by hand.",
  "Quem és": "Who you are",
  "Nome": "Name",
  "Contactos (para a assinatura das mensagens)": "Contacts (for the messages' signature)",
  "telefone · linkedin.com/in/… · github.com/…": "phone · linkedin.com/in/… · github.com/…",
  "O que sabes": "What you know",
  "Competências": "Skills",
  "Temas que te interessam (valem mais pontos)": "Topics you care about (worth more points)",
  "Formação": "Education",
  "Projetos": "Projects",
  "Experiência": "Experience",
  "+ acrescentar": "+ add",
  "Remover": "Remove",
  "Escreve e carrega em Enter": "Type and press Enter",
  "Resumo (o que a IA lê para pontuar as vagas)": "Summary (what the AI reads to score jobs)",
  "Mais factos (texto livre)": "More facts (free text)",
  "O que procuras": "What you're looking for",
  "Posições (palavras que o título da vaga tem de ter)": "Positions (words the job title must have)",
  "Zona (a primeira é a principal)": "Area (the first one is the main one)",
  "aceitar também vagas 100% remotas": "also accept fully remote jobs",
  "Nível": "Level",
  "Estágio": "Internship",
  "Júnior": "Junior",
  "Intermédio": "Mid-level",
  "Sénior": "Senior",
  "Liderança": "Lead",
  "Escolhe um ou mais. Nenhum ou todos = qualquer nível.": "Pick one or more. None or all = any level.",
  "Máximo de anos de experiência pedidos (0 = sem limite)": "Most years of experience a job can ask for (0 = no limit)",
  "Uma vaga que pede mais anos vai para as ✂ Cortadas.": "A job asking for more goes to ✂ Cut.",
  "Funções que procuras (ex.: Backend Engineer)": "Roles you're after (e.g. Backend Engineer)",
  "Títulos de vaga: dão mais pontos e entram mesmo sem as palavras de posição.":
    "Job titles: they add points and get in even without the position words.",
  "Guardar perfil": "Save profile",
  "Perfil guardado. As pontuações novas aparecem na próxima procura.": "Profile saved. The new scores show up on the next search.",
  "CV lido: revê os campos e carrega em Guardar perfil.": "CV read: check the fields and press Save profile.",
  "Não foi possível ler o CV: {error}": "Couldn't read the CV: {error}",
  "Não foi possível guardar o perfil: {error}": "Couldn't save the profile: {error}",
  "Não foi possível abrir o perfil: {error}": "Couldn't open the profile: {error}",
  "O CV tem mais de 5 MB.": "The CV is larger than 5 MB.",
  // ⚡ triage: the new jobs, or the saved ones, one at a time
  "{n} guardadas para rever": "{n} saved jobs to review",
  "Rever uma a uma": "Review one by one",
  "★ Manter": "★ Keep",
  "1 guardada já não está publicada": "1 saved job is no longer listed",
  "{n} guardadas já não estão publicadas": "{n} saved jobs are no longer listed",
  "Tirar das Guardadas": "Remove from Saved",
  "1 vaga saiu das Guardadas. Se voltar a ser publicada, aparece nas Novas.": "1 job left Saved. If it's posted again, it shows up in New.",
  "{n} vagas saíram das Guardadas. Se voltarem a ser publicadas, aparecem nas Novas.": "{n} jobs left Saved. If they're posted again, they show up in New.",
  "{n} vagas novas por decidir": "{n} new jobs to decide on",
  "Triagem rápida": "Quick triage",
  "Triagem": "Triage",
  "{i} de {n}": "{i} of {n}",
  "Saltar": "Skip",
  "Desfazer": "Undo",
  "Vaga aberta": "Open job",
  "Porque descartaste esta vaga?": "Why did you discard this job?",
  "Descartaste “{title}”. Porquê?": "You discarded “{title}”. Why?",
  "Porquê?": "Why?",
  "Anos a mais": "Too many years",
  "Tipo de trabalho": "Kind of work",
  "Salário": "Pay",
  "Local": "Place",
  "Anotado: {reason}.": "Noted: {reason}.",
  "Outras novas que pedem {years}+ anos: {n}.": "Other new jobs asking for {years}+ years: {n}.",
  "Outras novas da {company}: {n}.": "Other new jobs at {company}: {n}.",
  "Cortar também os títulos com uma destas palavras? Entre parênteses, quantas outras novas a têm.": "Cut the titles with one of these words too? In brackets, how many other new jobs have it.",
  "Esconder as que pedem {years}+ anos": "Hide the ones asking for {years}+ years",
  "No telemóvel, desliza a vaga: para a direita guarda, para a esquerda descarta.": "On a phone, swipe the job: right saves it, left discards it.",
  "Acabaste a triagem": "Triage done",
  "{saved} guardadas · {discarded} descartadas · {applied} candidaturas · {skipped} saltadas": "{saved} saved · {discarded} discarded · {applied} applied · {skipped} skipped",
  "Ver as guardadas": "See saved jobs",
  // score reasons, stored in Portuguese by jobradar/scoring.py
  "júnior/estágio": "junior/internship",
  "nível pretendido": "your level",
  "função pretendida": "your role",
  "estágio profissional": "professional internship",
  "zona preferida": "preferred area",
  // Bliss, the assistant
  "Falar com o Bliss": "Talk to Bliss",
  "Bliss, o assistente do JobRadar": "Bliss, JobRadar's assistant",
  "Sobre o Bliss": "About Bliss",
  "Nova conversa": "New conversation",
  "O Bliss foi criado por Flávio Silva, mestre em Engenharia Informática pela Universidade do Minho, que também fez o JobRadar.":
    "Bliss was made by Flávio Silva, MSc in Informatics Engineering from the University of Minho, who also made JobRadar.",
  "Portefólio": "Portfolio",
  "As respostas vêm da IA escolhida no ⚙, com um resumo dos teus dados (sem as notas nem os teus contactos). A conversa fica só neste aparelho.":
    "The answers come from the AI chosen in ⚙, with a summary of your data (without your notes or contact details). The conversation stays on this device only.",
  "Tirar esta vaga da conversa": "Take this job out of the conversation",
  "Olá! Sou o Bliss, o assistente do JobRadar, criado por Flávio Silva. Pergunta-me o que quiseres sobre a tua procura de emprego ou sobre a app.":
    "Hi! I'm Bliss, JobRadar's assistant, made by Flávio Silva. Ask me anything about your job search or the app.",
  "O Bliss está a escrever…": "Bliss is typing…",
  "Escreve ao Bliss…": "Write to Bliss…",
  "Mensagem para o Bliss": "Message to Bliss",
  "Enviar": "Send",
  "💬 Perguntar ao Bliss sobre esta vaga": "💬 Ask Bliss about this job",
  // what Bliss does when you ask (⚡), its Undo, and reading aloud (🔊)
  "⚡ Faz logo o que pedes (com Anular). Carrega para pedir confirmação.":
    "⚡ Does what you ask right away (with Undo). Tap to be asked first instead.",
  "⚡ Pede confirmação antes de mudar. Carrega para fazer logo o que pedes.":
    "⚡ Asks before changing anything. Tap to have what you ask done right away.",
  "🔊 Lê as respostas em voz alta. Carrega para parar.": "🔊 Reads the answers aloud. Tap to stop.",
  "🔊 Ler as respostas em voz alta": "🔊 Read the answers aloud",
  "Nota em «{title}»: {text}": "Note on “{title}”: {text}",
  "Guardar «{title}»": "Save “{title}”",
  "Guardar a vaga de {url}": "Save the job at {url}",
  "Vigiar a página de carreiras da {name}": "Watch {name}'s careers page",
  "Deixar de mostrar vagas de: {words}": "Stop showing jobs from: {words}",
  "Cortar títulos com: {words}": "Cut titles with: {words}",
  "Cortar anúncios com: {words}": "Cut postings with: {words}",
  "Competências: {changes}": "Skills: {changes}",
  "Não deu para mudar o estado.": "Couldn't change the status.",
  "O Bliss ainda não sabe fazer isto.": "Bliss can't do this yet.",
  "Não deu para anular: {error}": "Couldn't undo: {error}",
  "↩ Anular": "↩ Undo",
  "↩ Anulado": "↩ Undone",
  // 🎤 mock interview, and talking to Bliss
  "Faz-me uma entrevista de treino": "Give me a practice interview",
  "Junta Docker às minhas competências": "Add Docker to my skills",
  "Entrevista de treino para «{title}»: 5 perguntas, uma de cada vez. Responde por escrito ou carrega no 🎤 para falar.":
    "Practice interview for “{title}”: 5 questions, one at a time. Type your answers or tap 🎤 to speak.",
  "Muito bem: estás pronto.": "Very good: you're ready.",
  "Bom ponto de partida: revê as respostas mais fortes.": "A good start: go over the stronger answers.",
  "Vale a pena treinar outra vez, com as respostas mais fortes à frente.": "Worth practising again, with the stronger answers in front of you.",
  "Fim da entrevista de treino: média de {avg} em 5. {verdict}": "End of the practice interview: {avg} out of 5 on average. {verdict}",
  "Entrevista de treino terminada.": "Practice interview ended.",
  "Este navegador não reconhece a voz: escreve a mensagem.": "This browser can't recognise speech: type the message.",
  "O microfone não está disponível ({error}).": "The microphone isn't available ({error}).",
  "Pergunta {step} de {total}": "Question {step} of {total}",
  "Nota {score} de 5": "Score {score} out of 5",
  "O que fizeste bem": "What went well",
  "O que faltou": "What was missing",
  "Uma resposta mais forte": "A stronger answer",
  "Entrevista de treino": "Practice interview",
  "🎤 Entrevista de treino": "🎤 Practice interview",
  "a preparar as perguntas…": "preparing the questions…",
  "pergunta {i} de {n}": "question {i} of {n}",
  "Terminar": "End",
  "Escreve a tua resposta…": "Type your answer…",
  "Falar em vez de escrever": "Speak instead of typing",
  "Parar de ouvir": "Stop listening",
  // 📌 Save to JobRadar, from other sites
  "Vinda de {site}: confirma os campos e carrega em Adicionar.": "From {site}: check the fields and press Add.",
  "Guardar vagas do LinkedIn, Indeed ou de qualquer site com um clique": "Save jobs from LinkedIn, Indeed or any site in one click",
  "Arrasta este botão para a barra de favoritos do navegador. Depois, na página de uma vaga, carrega nele: a vaga abre aqui, preenchida, para confirmares.":
    "Drag this button to your browser's bookmarks bar. Then, on a job's page, click it: the job opens here, filled in, for you to check.",
  "Arrasta o botão para a barra de favoritos: é lá que se usa.": "Drag the button to your bookmarks bar: that's where it works.",
  "Guardar no JobRadar": "Save to JobRadar",
  "Se selecionares texto na página antes de carregar, é ele que fica como descrição. Funciona com o JobRadar aberto.":
    "If you select text on the page before clicking, that becomes the description. JobRadar needs to be running.",
  "Não deu para ler a vaga que veio do outro site.": "Couldn't read the job sent from the other site.",
  "Quero um trabalho de software engineer na zona de {area}": "I want a software engineer job in the {area} area",
  "Quero um trabalho de software engineer": "I want a software engineer job",
  "Que vagas devo ver primeiro?": "Which jobs should I look at first?",
  "Porque tenho poucas vagas novas?": "Why do I have few new jobs?",
  "A vaga está escondida pelos filtros: limpa os filtros para a ver.":
    "The job is hidden by the filters: clear them to see it.",
  "Confirmar": "Confirm",
  "✓ Feito": "✓ Done",
  "Mudar «{title}» para {status}": "Change «{title}» to {status}",
  "Procurar vagas agora": "Search for jobs now",
  "✉ {kind} para «{title}»": "✉ {kind} for «{title}»",
  "Escrever": "Write",
  "Outra versão": "Another version",
  "Vaga não encontrada": "Job not found",
  "Gmail: o teu endereço": "Gmail: your address",
  "O Gmail com que te candidatas: traz as respostas das empresas e os alertas do LinkedIn e do Indeed. Opcional.":
    "The Gmail you apply with: it brings the companies' replies and the LinkedIn and Indeed alerts. Optional.",
  "Cria alertas de vagas no LinkedIn (Empregos → «Criar alerta») e no Indeed («Receber novas vagas por email»).":
    "Create job alerts on LinkedIn (Jobs → «Create alert») and on Indeed («Get new jobs by email»).",
  "Escreve aqui o endereço do Gmail onde esses emails chegam.": "Type here the Gmail address those emails reach.",
  "Gmail: palavra-passe de app": "Gmail: app password",
  "Com ela, o JobRadar lê os emails e deixa nos rascunhos as respostas que mandares guardar. Não envia, não apaga e não marca nada como lido.":
    "With it, JobRadar reads your emails and leaves the replies you ask it to keep in your drafts. It doesn't send, delete or mark anything as read.",
  "Esta palavra-passe dá acesso ao email todo: fica só neste aparelho, e podes cancelá-la quando quiseres na página da Google onde a criaste.":
    "This password gives access to all your email: it stays on this device, and you can cancel it at any time on the Google page where you created it.",
  "📬 Respostas": "📬 Replies",
  "Liga o Gmail para veres aqui as respostas": "Connect Gmail to see the replies here",
  "O JobRadar junta as candidaturas que encontra no teu email, também as que fizeste fora daqui, e diz-te o que as empresas responderam. Não envia, não apaga e não marca nada como lido.":
    "JobRadar gathers the applications it finds in your email, also the ones you made elsewhere, and tells you what the companies answered. It doesn't send, delete or mark anything as read.",
  "O teu email": "Your email",
  "Encontrada no teu email": "Found in your email",
  "Em análise": "Under review",
  "À tua espera": "Waiting for you",
  "Rejeitada": "Rejected",
  "Oferta": "Offer",
  "Os emails dizem o nome da vaga e a resposta": "The emails name the job and the answer",
  "Atualizar 1 estado": "Update 1 status",
  "Atualizar {n} estados": "Update {n} statuses",
  "1 estado atualizado": "1 status updated",
  "{n} estados atualizados": "{n} statuses updated",
  "Que vaga é?": "Which job is it?",
  "Mudar de candidatura": "Move to another application",
  "É de outra candidatura…": "It's another application's…",
  "Candidatura vista": "Application viewed",
  "Ligar o Gmail": "Connect Gmail",
  "A ver o email…": "Checking email…",
  "↻ Ver agora": "↻ Check now",
  "Por confirmar": "To confirm",
  "(sem assunto)": "(no subject)",
  "(email sem texto)": "(email without text)",
  "Candidatura": "Application",
  "Entrevista": "Interview",
  "É desta candidatura": "It's this application",
  "Não é sobre uma candidatura": "Not about an application",
  "Abrir no Gmail": "Open in Gmail",
  "Ainda não há respostas": "No replies yet",
  "Quando uma empresa te escrever sobre uma candidatura, a conversa aparece aqui.":
    "When a company writes to you about an application, the conversation shows up here.",
  "{n} por ler": "{n} unread",
  "Escolhe uma conversa.": "Choose a conversation.",
  "Voltar às conversas": "Back to the conversations",
  "Responder no Gmail": "Reply in Gmail",
  "A tua resposta": "Your reply",
  "Escreve a resposta, ou só uma ideia («sexta às 15h») para a IA escrever por ti": "Write your reply, or just an idea (“Friday at 3 pm”) for the AI to write it",
  "Escreve outra vez à empresa, ou deixa a IA escrever o seguimento": "Write to the company again, or let the AI write the follow-up",
  "Se pedires à IA, ela lê só este email.": "If you ask the AI, it reads only this email.",
  "A IA não lê estes emails: só recebe as datas.": "The AI doesn't read these emails: it only gets the dates.",
  "Nada é enviado daqui: revês e envias no Gmail.": "Nothing is sent from here: you check it and send it in Gmail.",
  "Voltar ao texto anterior": "Back to the previous text",
  "Escrever com a IA": "Write with AI",
  "Guardar nos rascunhos": "Keep in drafts",
  "Está nos rascunhos do Gmail, para {to}.": "It's in Gmail's drafts, for {to}.",
  "Rever e enviar": "Check and send",
  "Falta preencheres o que está entre [parênteses retos].": "What is in [square brackets] is still for you to fill in.",
  "Emails": "Emails",
  "Tu": "You",
  "O que diz este email": "What this email says",
  "Não é sobre isto": "Not about this",
  "O email não diz o nome desta vaga: confirma que é dela.": "The email doesn't name this job: check that it's about it.",
  "Parece uma rejeição.": "This looks like a rejection.",
  "Parece um convite para entrevista.": "This looks like an interview invitation.",
  "Marcar como rejeitada": "Mark as rejected",
  "Marcar como entrevista": "Mark as interview",
  "Candidatura recebida": "Application received",
  "Pedem informação": "They ask for something",
  "Rejeição": "Rejection",
  "Resposta": "Reply",
  "O email ainda não foi lido. É lido em cada procura de vagas.": "Email not checked yet. It's checked at every job search.",
  "Visto {when}. É lido também em cada procura de vagas.": "Checked {when}. It's also checked at every job search.",
  "Não foi possível ver o email {when}: {error}": "Couldn't check the email {when}: {error}",
  "Chegaram respostas: vê o separador 📬 Respostas": "Replies arrived: see the 📬 Replies tab",
  "1 email novo": "1 new email",
  "{n} emails novos": "{n} new emails",
  "Sem respostas novas": "No new replies",
  "Liga a verificação em dois passos na tua conta Google.": "Turn on 2-Step Verification in your Google account.",
  "Em myaccount.google.com/apppasswords, cria uma palavra-passe de app (nome: JobRadar).":
    "At myaccount.google.com/apppasswords, create an app password (name: JobRadar).",
  "Cola aqui os 16 caracteres (os espaços não contam).": "Paste the 16 characters here (spaces don't count).",
  "LinkedIn (alerta)": "LinkedIn (alert)",
  "Indeed (alerta)": "Indeed (alert)",
  "Gmail (alertas e respostas): {state}": "Gmail (alerts and replies): {state}",
  "ligados": "connected",
  "desligados (opcional, GMAIL_ADDRESS e GMAIL_APP_PASSWORD)": "off (optional, GMAIL_ADDRESS and GMAIL_APP_PASSWORD)",
  "Não foi possível escrever outra versão: {error}": "Couldn't write another version: {error}",
  "Mensagem de candidatura": "Application message",
  "Carta de apresentação": "Cover letter",
  "Email de seguimento": "Follow-up email",
  "Preparação da entrevista": "Interview prep",
  "Ajustes ao CV": "CV adjustments",
  // watched pages
  "Páginas vigiadas": "Watched pages",
  "A escrita foi interrompida: carrega em «Outra versão».": "The writing was interrupted: press “Another version”.",
  "páginas vigiadas": "watched pages",
  "1 página vigiada": "1 watched page",
  "{n} páginas vigiadas": "{n} watched pages",
  " · {n} mudaram": " · {n} changed",
  " · 1 mudou": " · 1 changed",
  "Páginas de carreiras de empresas sem plataforma de vagas. Em cada procura, a app lê-as de novo e avisa quando aparece uma linha com as tuas palavras de área ou de nível.":
    "Careers pages of companies without a job platform. At every search, the app reads them again and tells you when a line with your area or level words appears.",
  "mudou {when}": "changed {when}",
  "erro na última leitura": "error at the last read",
  "sem mudanças · lida {when}": "no changes · read {when}",
  "lida na próxima procura": "read at the next search",
  "Deixar de vigiar": "Stop watching",
  "Ainda não vigias nenhuma página.": "You're not watching any page yet.",
  "Endereço da página": "Page address",
  "Vigiar página": "Watch page",
  "A {name} fica vigiada a partir da próxima procura.": "{name} is watched from the next search.",
  "A {name} já estava a ser vigiada.": "{name} was already being watched.",
  "Não foi possível vigiar a página: {error}": "Couldn't watch the page: {error}",
  "Não foi possível deixar de vigiar: {error}": "Couldn't stop watching: {error}",
  "{names} mudou a página de carreiras.": "{names} changed its careers page.",
  "{names} mudaram a página de carreiras.": "{names} changed their careers pages.",
  "Desde a última vez: 1 vaga nova.": "Since last time: 1 new job.",
  "Desde a última vez: {n} vagas novas.": "Since last time: {n} new jobs.",
  "1 candidatura chegou aos 7 dias sem resposta.": "1 application reached 7 days with no reply.",
  "{n} candidaturas chegaram aos 7 dias sem resposta.": "{n} applications reached 7 days with no reply.",
  "Mudar a procura:": "Change the search:",
  "Palavras de área": "Field words",
  "Zona": "Area",
  "Cargos": "Roles",
  "Níveis": "Levels",
  "sem mudanças": "no changes",
  "Remoto: {value}": "Remote: {value}",
  "País": "Country",
  "País: {value}": "Country: {value}",
  "Só para Portugal: desligadas enquanto o país for {country} ({sources}).": "Portugal only: switched off while the country is {country} ({sources}).",
  "sim": "yes",
  "não": "no",
  "Procura atualizada.": "Search updated.",
  "Encontrei {n} vagas novas.": "I found {n} new jobs.",
  "Toca outra vez no 🔊 para ouvir.": "Tap 🔊 again to listen.",
  "Ouvir": "Listen",
  "Parar": "Stop",
};

function loadFilters() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
}

const BLISS_KEY = "jobradar.bliss"; // the conversation with Bliss: only on this device, the last 50 messages
const BLISS_KEEP = 50;
const BLISS_HISTORY = 10; // the last messages that go to the AI
const PAGES_SEEN_KEY = "jobradar.pagesSeen"; // when the watched pages window was last opened: "· n changed" counts from then
const BLISS_SEEN_KEY = "jobradar.blissSeen"; // when the panel was last opened here: the summary says what changed since
const BLISS_GREETING = () => ({ role: "bliss", text: "", local: true, greeting: true }); // written here, no AI call
// ⚡ Do it: what you ask Bliss for happens at once, with Undo (off: everything waits for Confirm). On by default
const BLISS_AUTO_KEY = "jobradar.blissAuto";
// 🔊 Read aloud: each answer is read as soon as it arrives (needs GEMINI_API_KEY). Off by default
const BLISS_READ_KEY = "jobradar.blissRead";

function loadFlag(key, fallback) {
  try {
    const saved = localStorage.getItem(key);
    return saved === null ? fallback : saved === "1";
  } catch {
    return fallback;
  }
}

function saveFlag(key, on) {
  try {
    localStorage.setItem(key, on ? "1" : "0");
  } catch {
    // private mode: it lasts until the app closes
  }
}

// Bliss's voice as Gemini makes it: 16-bit mono PCM pieces, played one after the other with Web Audio.
// Kept outside Vue's state: a proxied AudioContext refuses its own methods.
let voiceContext = null;
let voicePlayback = null; // { stop() } of the answer being read aloud as it streams
let recognizer = null; // 🎤 the browser's speech recognition while it listens (outside Vue's state, like the audio)
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

function pcmToFloat(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.length - (bytes.length % 2));
  const out = new Float32Array(view.byteLength / 2);
  for (let i = 0; i < out.length; i++) out[i] = view.getInt16(i * 2, true) / 32768;
  return out;
}

function joinBytes(a, b) {
  const out = new Uint8Array(a.length + b.length);
  out.set(a);
  out.set(b, a.length);
  return out;
}

// the pieces as one WAV, so listening again plays it with no new request
function wavBlob(pieces, rate) {
  const size = pieces.reduce((sum, p) => sum + p.length, 0);
  const buffer = new ArrayBuffer(44 + size);
  const v = new DataView(buffer);
  const text = (at, s) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); v.setUint32(4, 36 + size, true); text(8, "WAVE"); text(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  text(36, "data"); v.setUint32(40, size, true);
  let at = 44;
  for (const p of pieces) {
    new Uint8Array(buffer, at, p.length).set(p);
    at += p.length;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

function loadBliss() {
  try {
    const saved = JSON.parse(localStorage.getItem(BLISS_KEY) || "[]");
    // a text being written when the app closed was saved empty: it says so, with "Another version"
    return Array.isArray(saved) ? saved.map((m) => (m.write && !m.text && !m.error ? { ...m, error: true, interrupted: true } : m)) : [];
  } catch {
    return [];
  }
}

const PROFILE_SEEN_KEY = "jobradar.profileSeen";
// sources that list other companies' jobs by the company's name: their cards offer "Follow company"
// (not Sysmatch or Randstad: they are agencies and their jobs name the agency, never the client)
const FOLLOWABLE = new Set(["itjobs", "landingjobs", "netempregos", "sapo", "workinbraga", "manual", "linkedin_alerts",
  "indeed_alerts"]);
const PLATFORM_NAMES = {
  smartrecruiters: "SmartRecruiters", lever: "Lever", bamboohr: "BambooHR", recruitee: "Recruitee",
  greenhouse: "Greenhouse", workable: "Workable", ashby: "Ashby", personio: "Personio", breezy: "Breezy HR", teamtailor: "Teamtailor",
  factorial: "Factorial",
};
const MAX_CV_BYTES = 5 * 1024 * 1024;
const ITEM_LISTS = ["education", "projects", "experience"];
// 👤 Profile → Level, in order (like LEVELS in jobradar/levels.py); names in Portuguese, translated by t()
const LEVELS = [
  { id: "internship", name: "Estágio" }, { id: "junior", name: "Júnior" }, { id: "mid", name: "Intermédio" },
  { id: "senior", name: "Sénior" }, { id: "lead", name: "Liderança" },
];

const WIDE = "(min-width: 1600px)"; // as in style.css

// ✕ why a job was discarded (db.DISCARD_REASONS), in the order of the keys 1-5
const REASONS = [["anos", "Anos a mais"], ["tipo", "Tipo de trabalho"], ["empresa", "Empresa"], ["salario", "Salário"], ["local", "Local"]];

// a title's words, as the filters compare them: whole, without the ones that say nothing
const EMPTY_WORDS = new Set(("the and for with of in at or to on it de da do das dos para com em e na no ou m/f mf hm sr jr outros outras").split(" "));
function titleWords(title) {
  return [...new Set((title || "").toLowerCase().split(/[^\p{L}\p{N}.#+]+/u))]
    .filter((w) => w.length >= 2 && !EMPTY_WORDS.has(w) && !/^\d+$/.test(w));
}

// the filter a reason suggests, null when there's none (the AI reads the reason anyway). others: how many of your
// other new jobs each choice takes. A word from a job you saved or applied to is never offered, nor a level or the place
const LEVEL_WORDS = ["junior", "júnior", "trainee", "intern", "internship", "graduate", "estágio", "estagio", "estagiário"];
function discardTip(job, reason, jobs) {
  const others = (match) => jobs.filter((j) => j.uid !== job.uid && j.status === "nova" && j.active && match(j)).length;
  const years = job.flags.years_required;
  if (reason === "anos" && years >= 2) {
    return { field: "max_years", years, words: [{ word: String(years - 1), others: others((j) => j.flags.years_required >= years) }] };
  }
  if (reason === "empresa") {
    return { field: "exclude_companies", words: [{ word: job.company, others: others((j) => j.company === job.company) }] };
  }
  if (reason !== "tipo") return null;
  const wanted = jobs.filter((j) => !["nova", "descartada"].includes(j.status)).flatMap((j) => titleWords(j.title));
  const skip = new Set([...wanted, ...LEVEL_WORDS, ...titleWords(job.location)]);
  const words = titleWords(job.title).filter((w) => !skip.has(w)).slice(0, 4)
    .map((word) => ({ word, others: others((j) => titleWords(j.title).includes(word)) }));
  return words.length ? { field: "exclude_title_keywords", words } : null;
}

function fileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]); // drop "data:application/pdf;base64,"
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

// A list of short words as removable tags: Enter, a comma or leaving the field adds what was typed.
// Bliss's face, "Radar vivo" (the gradients #bliss-bg and #bliss-sweep are in index.html).
// talking: while 🔊 reads an answer aloud, the smile becomes a mouth that moves (style.css)
// 📌 "Save to JobRadar": the bookmark that sends the job on the page you're reading (LinkedIn, Indeed, a careers
// site) to JobRadar's + Add job, filled in for you to check. It runs on that site and reads the page (its
// schema.org JobPosting first, then the usual places; text you selected wins as the description), then opens
// JobRadar with the job in the address's #fragment, which browsers never send to any server. No comments inside:
// the page turns this function's own text into the bookmark (bookmarklet, below).
function saveToJobRadar(origin) {
  var d = document;
  var job = {};
  var text = function (selector) {
    var e = d.querySelector(selector);
    return e ? (e.innerText || e.textContent || "").trim() : "";
  };
  var plain = function (html) {
    var lines = String(html || "").replace(/<br\s*\/?>/gi, "\n").replace(/<\/(p|div|li|h[1-6]|tr)>/gi, "\n").replace(/<li[^>]*>/gi, "• ");
    return new DOMParser().parseFromString(lines, "text/html").body.textContent || "";
  };
  var visit = function (x) {
    if (!x || typeof x !== "object" || job.title) return;
    if (Array.isArray(x)) { x.forEach(visit); return; }
    if (x["@graph"]) visit(x["@graph"]);
    if ([].concat(x["@type"] || []).indexOf("JobPosting") < 0) return;
    var org = x.hiringOrganization || {};
    var address = ([].concat(x.jobLocation || [])[0] || {}).address || {};
    job.title = x.title || "";
    job.company = typeof org === "string" ? org : org.name || "";
    job.location = typeof address === "string" ? address : [address.addressLocality, address.addressRegion]
      .filter(function (v, i, all) { return v && all.indexOf(v) === i; }).join(", ");
    job.description = plain(x.description);
    job.posted_at = String(x.datePosted || "").slice(0, 10);
  };
  d.querySelectorAll("script[type='application/ld+json']").forEach(function (s) {
    try { visit(JSON.parse(s.textContent)); } catch (e) { return; }
  });
  job.title = job.title || text(".job-details-jobs-unified-top-card__job-title, .jobs-unified-top-card__job-title, .top-card-layout__title, .jobsearch-JobInfoHeader-title, [data-testid='jobsearch-JobInfoHeader-title'], h1") || d.title;
  job.company = job.company || text(".job-details-jobs-unified-top-card__company-name, .jobs-unified-top-card__company-name, .topcard__org-name-link, [data-testid='inlineHeader-companyName'], [data-company-name]");
  job.location = job.location || text(".job-details-jobs-unified-top-card__primary-description-container .tvm__text, .topcard__flavor--bullet, [data-testid='inlineHeader-companyLocation'], [data-testid='job-location']");
  job.description = job.description || text("#job-details, .jobs-description__content, .description__text, #jobDescriptionText");
  var chosen = String(window.getSelection() || "").trim();
  if (chosen.length > 60) job.description = chosen;
  var id = location.href.match(/currentJobId=(\d+)/);
  job.url = id ? "https://www.linkedin.com/jobs/view/" + id[1] + "/" : location.href.split("#")[0];
  job.from = location.hostname.replace(/^www\./, "");
  var limits = { title: 200, company: 200, location: 200, description: 15000, url: 2000, posted_at: 10, from: 100 };
  Object.keys(limits).forEach(function (k) {
    job[k] = String(job[k] || "").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, limits[k]);
  });
  var packed = btoa(unescape(encodeURIComponent(JSON.stringify(job))));
  window.open(origin + "/#add=" + encodeURIComponent(packed), "jobradar");
}

// ---- motion: the system's "reduce motion" turns every effect below off (the CSS ones too, style.css) ----
const motionOff = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
// a hidden page (a background tab) gets no animation frames: numbers go straight to their value there
const stillNumbers = () => motionOff() || document.hidden;

// numbers that roll to their value on one shared clock: dozens of them cost one frame callback
const tweens = new Set();
function tick(now) {
  for (const tw of tweens) {
    const p = Math.min(1, (now - tw.start) / tw.duration);
    tw.set(Math.round(tw.from + (tw.to - tw.from) * (1 - Math.pow(1 - p, 3)))); // ease-out
    if (p >= 1) tweens.delete(tw);
  }
  if (tweens.size) requestAnimationFrame(tick);
}
function tween(from, to, duration, set) {
  const tw = { from, to, duration, set, start: performance.now() };
  tweens.add(tw);
  if (tweens.size === 1) requestAnimationFrame(tick);
  return tw;
}

// <count-up :value="n">: from 0 when it appears, then from the old value to the new one, with a little bump
const CountUp = {
  props: { value: { type: Number, default: 0 }, duration: { type: Number, default: 900 } },
  data() {
    return { shown: stillNumbers() ? Number(this.value) || 0 : 0, bump: false };
  },
  mounted() {
    if (!stillNumbers()) this.run(0, Number(this.value) || 0);
  },
  beforeUnmount() {
    if (this.tw) tweens.delete(this.tw);
  },
  watch: {
    value(to) {
      to = Number(to) || 0;
      if (stillNumbers()) {
        if (this.tw) tweens.delete(this.tw);
        this.shown = to;
        return;
      }
      this.run(this.shown, to);
      this.bump = false;
      this.$nextTick(() => (this.bump = true));
    },
  },
  methods: {
    run(from, to) {
      if (this.tw) tweens.delete(this.tw);
      this.tw = tween(from, to, this.duration, (v) => (this.shown = v));
    },
  },
  template: `<span class="count-up" :class="{ bump }" @animationend="bump = false">{{ shown }}</span>`,
};

// a burst of colour where something good happened (★ saved, ✓ applied, 🎤 interview), and confetti rain
// over the whole screen for an offer 🏆. Plain elements with CSS animations, gone after a second or two.
const CONFETTI = ["#7fa8ff", "#ffd166", "#4fd8c4", "#ff8a80", "#6ddc8b", "#bba8ff"];
function celebrate(x, y, kind = "burst") {
  if (motionOff()) return;
  const zoom = pageZoom();
  const layer = document.createElement("div");
  layer.className = `confetti ${kind}`;
  layer.setAttribute("aria-hidden", "true");
  const count = { burst: 18, big: 40, rain: 110 }[kind] || 18;
  for (let i = 0; i < count; i++) {
    const p = document.createElement("i");
    const color = CONFETTI[i % CONFETTI.length];
    if (kind === "rain") {
      p.style.cssText = `left:${Math.random() * 100}%;--drift:${(Math.random() - 0.5) * 220}px;` +
        `--spin:${(Math.random() - 0.5) * 1440}deg;--delay:${Math.random() * 0.9}s;--dur:${2 + Math.random() * 1.6}s;background:${color}`;
    } else {
      const angle = Math.random() * Math.PI * 2;
      const reach = (kind === "big" ? 70 : 34) + Math.random() * (kind === "big" ? 120 : 56);
      p.style.cssText = `left:${x / zoom}px;top:${y / zoom}px;--dx:${Math.cos(angle) * reach}px;--dy:${Math.sin(angle) * reach - 24}px;` +
        `--spin:${(Math.random() - 0.5) * 900}deg;--delay:${Math.random() * 0.08}s;background:${color}`;
    }
    if (i % 3 === 0) p.className = "round";
    layer.appendChild(p);
  }
  document.body.appendChild(layer);
  setTimeout(() => layer.remove(), kind === "rain" ? 4800 : 1500);
}

// how much style.css enlarges the page on a big monitor: the mouse and getBoundingClientRect measure the screen,
// and a size written in a style is enlarged with the rest
const pageZoom = () => parseFloat(getComputedStyle(document.documentElement).zoom) || 1;

// a ring that spreads from where a button was pressed
function ripple(e) {
  const button = e.target.closest && e.target.closest(".btn, .bliss-job, .tabs button, .menu button");
  if (!button || button.disabled || motionOff()) return;
  const box = button.getBoundingClientRect();
  const zoom = pageZoom();
  const size = (Math.max(box.width, box.height) * 2.2) / zoom;
  const wave = document.createElement("span");
  wave.className = "ripple";
  wave.style.cssText = `width:${size}px;height:${size}px;left:${(e.clientX - box.left) / zoom - size / 2}px;top:${(e.clientY - box.top) / zoom - size / 2}px`;
  button.appendChild(wave);
  wave.addEventListener("animationend", () => wave.remove());
}

const BlissFace = {
  props: { talking: Boolean },
  template: `<svg viewBox="0 0 120 120" aria-hidden="true">
    <circle cx="60" cy="60" r="56" fill="url(#bliss-bg)"/>
    <circle cx="60" cy="60" r="42" fill="none" stroke="#fff" stroke-opacity=".14" stroke-width="2"/>
    <circle cx="60" cy="60" r="25" fill="none" stroke="#fff" stroke-opacity=".1" stroke-width="2"/>
    <path class="bliss-sweep" d="M60 60 L60 4 A56 56 0 0 1 108.5 32 Z" fill="url(#bliss-sweep)"/>
    <rect x="40" y="45" width="11" height="17" rx="5.5" fill="#fff"/>
    <rect x="69" y="45" width="11" height="17" rx="5.5" fill="#fff"/>
    <ellipse v-if="talking" class="bliss-mouth" cx="60" cy="78" rx="11" ry="7" fill="#fff"/>
    <path v-else d="M45 74 Q60 87 75 74" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/>
    <circle cx="93" cy="31" r="6" fill="#ffd166"/>
  </svg>`,
};

const ChipList = {
  props: { modelValue: Array, placeholder: String, label: String, removeLabel: String },
  emits: ["update:modelValue"],
  data: () => ({ draft: "" }),
  methods: {
    add() {
      const items = this.draft.split(",").map((s) => s.trim()).filter(Boolean);
      if (items.length) this.$emit("update:modelValue", [...new Set([...this.modelValue, ...items])]);
      this.draft = "";
    },
    remove(i) {
      this.$emit("update:modelValue", this.modelValue.filter((_, j) => j !== i));
    },
    key(e) {
      if (e.key === "Enter" || e.key === ",") {
        e.preventDefault();
        this.add();
      } else if (e.key === "Backspace" && !this.draft && this.modelValue.length) {
        this.remove(this.modelValue.length - 1);
      }
    },
  },
  template: `<div class="chips">
    <span v-for="(item, i) in modelValue" :key="item" class="chip">{{ item }}<button type="button"
      @click="remove(i)" :aria-label="removeLabel + ' ' + item">✕</button></span>
    <input v-model="draft" @keydown="key" @blur="add" :placeholder="placeholder" :aria-label="label">
  </div>`,
};

createApp({
  data() {
    const saved = loadFilters();
    return {
      lang: "pt",
      ...document.documentElement.dataset, // theme ("light" or "dark") and palette, as index.html found them
      palettes: PALETTES,
      wide: window.matchMedia(WIDE).matches, // room for the list and the open job side by side
      openUid: "", // the job open on the right: the one picked, or the first
      jobs: [],
      runs: [],
      sourcesOpen: false, // the sources' window
      pages: [], // the careers pages being watched (/api/pages)
      pagesOpen: false,
      // 📬 the companies' emails (/api/replies), and the conversation open
      mail: { connected: false, conversations: [], unsure: [], jobs: [], last: null },
      mailBusy: false,
      talkUid: "",
      answers: {}, // by application: { text, language, before, busy, to, error }, so a reply stays with its company
      mailFilter: "todas",
      jobName: "",
      pagesSeen: 0,
      pageForm: { name: "", url: "", busy: false },
      menuOpen: false, // ☰ Menu
      filtersOpen: false, // everything but the search, behind "Filters"
      cut: [], // ✂ what the filters cut in the last search, and why
      health: [], // sources that look broken
      cutReason: "",
      cutLimit: 100,
      loading: true,
      // the line under the active tab (where it is and how wide), and which way the list slides when you change tab
      ink: { left: "0px", width: "0px" },
      tabDir: "right",
      scrolled: false, // the page is scrolled: the tabs and search stay at the top, with a shadow
      refreshing: false,
      progress: null, // while searching: how many sources are read, and the ones still being read
      scoringNow: false, // the AI is scoring the last search's jobs
      error: "",
      tab: saved.tab || "todas",
      query: saved.query || "",
      source: saved.source || "",
      minScore: saved.minScore ?? 0,
      sort: saved.sort || "score",
      showInactive: saved.showInactive || false,
      minSalary: saved.minSalary || 0,
      settingsOpen: false,
      configText: "",
      ai: { current: "", choices: [] }, // ⚙ the AI model
      aiChoice: "",
      savingAi: false,
      configError: "",
      keys: {},
      savingConfig: false,
      addOpen: false,
      newJob: EMPTY_JOB(),
      addError: "",
      adding: false,
      readingLink: false,
      countryList: [], // the countries to choose from, in the app's language (/api/countries)
      country: "pt",
      offSources: [], // the config's sources switched off in the country (Portugal's job boards)
      welcomeCountry: "", // picked on the welcome screen: saved with the new zone, in the 👤 Profile
      keyStatus: {},
      keysOpen: false,
      firstRun: false,
      newKeys: EMPTY_KEYS(),
      keysError: "",
      savingKeys: false,
      follow: { open: false, company: "", busy: false, saving: false, followed: false, found: [], error: "" },
      justFollowed: [],
      marketOpen: false,
      statsOpen: false,
      market: { jobs: 0, skills: [] },
      marketMissingOnly: false,
      profileOpen: false,
      profile: null,
      profileExample: false,
      profileAi: "",
      profileError: "",
      levels: LEVELS,
      savingProfile: false,
      readingCv: false,
      cvOver: false,
      toast: "",
      toastAction: null, // the Undo of the message on screen, when it has one
      why: null, // the job just discarded, while the page asks why: { job, before, reason, tip }
      showWeak: false, // the new jobs with a low score (below scoring.WEAK), which wait behind a line
      showOld: false, // the new jobs seen more than OLD_DAYS ago, behind a line of their own
      // ⚡ triage: jobs one at a time; history: what was decided and the status before, for Undo; dx: how far a finger dragged the card
      triage: { open: false, queue: [], index: 0, history: [], dir: "", dx: 0, startX: null },
      // Bliss, the assistant: job is the one the conversation is about ({uid, title}); area is for the first suggestion
      bliss: { open: false, messages: loadBliss(), busy: false, job: null, about: false, area: "", draft: "",
        opening: false, // opening: the first moments after it opens, when the messages come in one by one
        auto: loadFlag(BLISS_AUTO_KEY, true), readAloud: loadFlag(BLISS_READ_KEY, false) },
      blissVoice: false, // 🔊 needs GEMINI_API_KEY (Gemini's voice, whatever AI writes the answers)
      // 🎤 mock interview: { uid, title, language, questions: [{q, about}], index, scores, busy } while it runs
      practice: null,
      listening: false, // 🎤 the browser is turning what you say into the message
      canListen: !!Recognition,
      speaking: null, // the message being read aloud
      blissAudio: null,
    };
  },

  computed: {
    // ITJobs only has jobs in Portugal: its key isn't asked for in another country
    keyGuides() {
      return KEY_GUIDES.filter((g) => g.key !== "ITJOBS_API_KEY" || (this.welcomeCountry || this.country) === "pt");
    },
    // a window is open: Bliss's button steps aside
    anyModal() {
      return this.sourcesOpen || this.settingsOpen || this.addOpen || this.keysOpen || this.follow.open ||
        this.marketOpen || this.statsOpen || this.profileOpen || this.triage.open || this.pagesOpen;
    },
    // 📌 the "Save to JobRadar" bookmark for this JobRadar (its address: the port, on a phone too; the folder
    // when it isn't served at the root, as the live demo)
    bookmarklet() {
      const home = location.origin + location.pathname.replace(/\/[^/]*$/, "");
      return "javascript:" + encodeURIComponent(`(${saveToJobRadar.toString()})(${JSON.stringify(home)})`);
    },
    blissSuggestions() {
      const area = this.bliss.area && this.bliss.area[0].toUpperCase() + this.bliss.area.slice(1); // "braga" → "Braga"
      return [
        area ? this.t("Quero um trabalho de software engineer na zona de {area}", { area }) : this.t("Quero um trabalho de software engineer"),
        this.t("Que vagas devo ver primeiro?"),
        this.t("Porque tenho poucas vagas novas?"),
        this.t("Faz-me uma entrevista de treino"),
        this.t("Junta Docker às minhas competências"),
      ];
    },
    darkNow() {
      return this.theme === "dark";
    },
    tabs() {
      return [
        { key: "todas", label: this.t("Todas") },
        { key: "nova", label: this.t("Novas") },
        { key: "guardada", label: this.t("Guardadas") },
        { key: "candidatei", label: this.t("Candidaturas") },
        { key: "respostas", label: this.t("📬 Respostas") },
        { key: "descartada", label: this.t("Descartadas") },
        { key: "cortadas", label: this.t("✂ Cortadas") },
      ];
    },
    visible() {
      return this.jobs.filter((j) => this.showInactive || j.active || [...APPLIED, "guardada"].includes(j.status));
    },
    counts() {
      const c = { todas: 0, nova: 0, guardada: 0, candidatei: 0, descartada: 0, cortadas: this.cut.length,
        respostas: this.mail.unsure.length + this.mail.conversations.reduce((n, c) => n + c.unseen, 0) }; // waiting for you
      for (const j of this.visible) {
        if (!this.hidden(j)) c[this.tabOf(j)]++;
        if (!["descartada", "rejeitada"].includes(j.status)) c.todas++;
      }
      return c;
    },
    sources() {
      return [...new Set(this.jobs.map((j) => j.source))].sort();
    },
    lastRefresh() {
      const times = this.runs.map((r) => r.finished_at).filter(Boolean).sort();
      return times.length ? times[times.length - 1] : null;
    },
    // how many of the new jobs have a low score. Searching, or a minimum of your own, looks through every job
    weakCount() {
      return this.tab === "nova" && !this.query && !this.minScore ? this.matching.filter((j) => j.weak).length : 0;
    },
    // how many of the other new jobs were seen more than OLD_DAYS ago
    oldCount() {
      return this.tab === "nova" && !this.query && !this.minScore ? this.matching.filter((j) => !j.weak && this.isOld(j)).length : 0;
    },
    filtered() {
      return this.weakCount || this.oldCount ? this.matching.filter((j) => !this.hidden(j)) : this.matching;
    },
    // the reply being written in the open conversation, and the email it answers
    answer() {
      return this.answers[this.talkUid];
    },
    answered() {
      return this.talk?.mails.find((m) => m.id === this.talk.answer);
    },
    talk() {
      return this.mail.conversations.find((c) => c.job.uid === this.talkUid) || null;
    },
    mailKinds() {
      return [
        { key: "recebida", name: this.t("Candidatura recebida") },
        { key: "vista", name: this.t("Candidatura vista") },
        { key: "entrevista", name: this.t("Entrevista") },
        { key: "pedido", name: this.t("Pedem informação") },
        { key: "rejeicao", name: this.t("Rejeição") },
        { key: "outra", name: this.t("Resposta") },
      ];
    },
    mailFilters() {
      return [["todas", "Todas"], ["analise", "Em análise"], ["tu", "À tua espera"], ["rejeitadas", "Rejeitadas"], ["semresposta", "Sem resposta"]].map(([key, name]) => (
        { key, name: this.t(name), count: this.mail.conversations.filter((c) => this.inFilter(c, key)).length }));
    },
    shownTalks() {
      return this.mail.conversations.filter((c) => this.inFilter(c, this.mailFilter));
    },
    // what the emails say about jobs of yours, with the job's name in them
    clearSuggestions() {
      return this.mail.conversations.filter((c) => c.suggest && c.named);
    },
    mailState() {
      const last = this.mail.last;
      if (!last) return this.t("O email ainda não foi lido. É lido em cada procura de vagas.");
      const when = this.relative(last.finished_at);
      return last.status === "error" ? this.t("Não foi possível ver o email {when}: {error}", { when, error: last.message })
        : this.t("Visto {when}. É lido também em cada procura de vagas.", { when });
    },
    matching() {
      if (["cortadas", "respostas"].includes(this.tab)) return [];
      const q = this.normalize(this.query);
      let list = this.visible.filter((j) => {
        if (this.tab === "todas" ? ["descartada", "rejeitada"].includes(j.status) : this.tabOf(j) !== this.tab) return false;
        if (this.source && j.source !== this.source) return false;
        if (j.score < this.minScore) return false;
        if (this.minSalary && !(j.salary && j.salary.max >= this.minSalary)) return false;
        if (q) {
          const hay = this.normalize([j.title, j.company, j.location, j.description, j.contract].join(" "));
          if (!q.split(/\s+/).every((w) => hay.includes(w))) return false;
        }
        return true;
      });
      const byDate = (a, b) => (b.posted_at || b.first_seen || "").localeCompare(a.posted_at || a.first_seen || "");
      list.sort(this.sort === "date" ? byDate : (a, b) => b.score - a.score || byDate(a, b));
      if (this.tab === "guardada") list.sort((a, b) => b.active - a.active); // the ones that closed go last
      return list;
    },
    openJob() {
      return (this.wide && (this.filtered.find((j) => j.uid === this.openUid) || this.filtered[0])) || null;
    },
    cutReasons() {
      const counts = {};
      for (const c of this.cut) counts[c.category] = (counts[c.category] || 0) + 1;
      return Object.entries(counts).map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);
    },
    cutFiltered() {
      const q = this.normalize(this.query);
      return this.cut.filter((c) => {
        if (this.cutReason && c.category !== this.cutReason) return false;
        if (this.source && c.source !== this.source) return false;
        const hay = this.normalize([c.title, c.company, c.location].join(" "));
        return !q || q.split(/\s+/).every((w) => hay.includes(w));
      });
    },
    cutShown() {
      return this.cutFiltered.slice(0, this.cutLimit);
    },
    runTotals() {
      const sum = (key) => this.runs.reduce((n, r) => n + (r[key] || 0), 0);
      return { kept: sum("kept"), fetched: sum("fetched"), new: sum("new"), errors: this.runs.filter((r) => r.status === "error").length };
    },
    // "never" (no job in any search) is usually a company with no openings in the zone: it gets a note in the
    // sources' window, without the ⚠
    brokenHealth() {
      return this.health.filter((h) => h.kind !== "never");
    },
    brokenSources() {
      return new Set(this.brokenHealth.map((h) => h.source));
    },
    // the "⚠ n failing" on the sources line: an error in the last search, or broken for a few searches
    failingSources() {
      return new Set([...this.brokenSources, ...this.runs.filter((r) => r.status === "error").map((r) => r.source)]);
    },
    // the sources' window: the ones with something to say first (problems, then most relevant jobs), the rest folded
    // watched pages with a change that matters since their window was last opened
    pagesChanged() {
      return this.pages.filter((p) => p.relevant && p.changed_at && Date.parse(p.changed_at) > this.pagesSeen).length;
    },
    // changes with your words first, then other changes, then no change, then errors
    sortedPages() {
      const rank = (p) => (p.error ? 3 : !p.changed_at ? 2 : p.relevant ? 0 : 1);
      return [...this.pages].sort((a, b) => rank(a) - rank(b) || (b.changed_at || "").localeCompare(a.changed_at || "") ||
        a.name.localeCompare(b.name));
    },
    sourceGroups() {
      const quiet = (r) => r.status === "ok" && !r.kept && !this.brokenSources.has(r.source);
      const rank = (r) => (this.failingSources.has(r.source) ? 0 : r.status === "ok" ? 2 : 1);
      const top = this.runs.filter((r) => !quiet(r)).sort((a, b) => rank(a) - rank(b) || b.kept - a.kept);
      return { top, none: this.runs.filter(quiet) };
    },
    // how many filters are on, for the "Filters · 2" button (the order isn't a filter)
    reasons() {
      return REASONS.map(([key, label]) => ({ key, label: this.t(label) }));
    },
    // after the answer: what a filter would do, next to its buttons
    whyText() {
      const { reason, tip, job } = this.why;
      const noted = this.t("Anotado: {reason}.", { reason: this.reasons.find((r) => r.key === reason).label });
      if (!tip) return noted;
      const n = tip.words[0].others;
      return noted + " " + (tip.field === "max_years" ? this.t("Outras novas que pedem {years}+ anos: {n}.", { years: tip.years, n })
        : tip.field === "exclude_companies" ? this.t("Outras novas da {company}: {n}.", { company: job.company, n })
        : this.t("Cortar também os títulos com uma destas palavras? Entre parênteses, quantas outras novas a têm."));
    },
    activeFilters() {
      return [this.source, this.minScore, this.minSalary, this.showInactive].filter(Boolean).length;
    },
    statuses() {
      return [
        { key: "nova", label: this.t("Nova") },
        { key: "guardada", label: this.t("★ Guardada") },
        { key: "candidatei", label: this.t("✓ Candidatei-me") },
        { key: "entrevista", label: this.t("🎤 Entrevista") },
        { key: "oferta", label: this.t("🏆 Oferta") },
        { key: "rejeitada", label: this.t("⛔ Rejeitada") },
        { key: "descartada", label: this.t("✕ Descartada") },
      ];
    },
    // the new jobs still to decide on, best first: what the ⚡ triage goes through
    triageJobs() {
      return this.visible.filter((j) => j.status === "nova" && j.active && !this.hidden(j))
        .sort((a, b) => b.score - a.score);
    },
    // the saved jobs: the open ones have a triage too, the closed ones leave the list together
    savedOpen() {
      return this.jobs.filter((j) => j.status === "guardada" && j.active).sort((a, b) => b.score - a.score);
    },
    savedClosed() {
      return this.jobs.filter((j) => j.status === "guardada" && !j.active);
    },
    triageJob() {
      return this.triage.queue[this.triage.index] || null;
    },
    triageTally() {
      const n = (status) => this.triage.history.filter((h) => h.status === status).length;
      return { saved: n("guardada"), discarded: n("descartada"), applied: n("candidatei"), skipped: n(null) };
    },
    appStats() {
      return applicationStats(this.jobs, this.mail.conversations);
    },
    // the Applications tab's summary: how your applications went
    stats() {
      const s = this.appStats;
      return [
        { label: this.t("Candidaturas"), value: s.sent },
        { label: this.t("Entrevistas"), value: s.interviews },
        { label: this.t("Ofertas"), value: s.offers },
        { label: this.t("Rejeitadas"), value: s.rejected },
        { label: this.t("Sem resposta"), value: s.sent - s.replied },
        { label: this.t("Taxa de resposta"), value: this.share(s.replied) },
      ];
    },
    // 📈 the window: how far they got, and where they stand now
    statsReached() {
      const s = this.appStats;
      return [
        { label: this.t("Enviadas"), value: s.sent },
        { label: this.t("Com resposta"), value: s.replied },
        { label: this.t("Entrevista"), value: s.interviews },
        { label: this.t("Oferta"), value: s.offers },
      ];
    },
    statsNow() {
      const s = this.appStats;
      return [
        { label: this.t("Rejeitadas"), value: s.rejected },
        { label: this.t("Em análise"), value: s.waiting },
        { label: this.t("Sem resposta há mais de {n} dias", { n: SILENT_DAYS }), value: s.silent },
        { label: this.t("À tua espera"), value: s.yours },
        { label: this.t("Sem data"), value: s.undated },
      ].filter((x) => x.value);
    },
    statsBusiest() {
      return Math.max(...this.appStats.weeks.map((w) => w.sent));
    },
  },

  watch: {
    tab: ["persist", "tabChanged"], query: "persist", source: "persist", minScore: "persist", sort: "persist", showInactive: "persist",
    lang: "updateInk", // the labels change width
    minSalary: "persist",
    cutReason() {
      this.cutLimit = 100;
    },
    "openJob.uid"() {
      this.$nextTick(() => this.$refs.detail && (this.$refs.detail.scrollTop = 0));
    },
    // on a wide screen the list moves aside for the panel (style.css)
    "bliss.open"(open) {
      document.body.classList.toggle("bliss-open", open);
    },
  },

  methods: {
    t(text, values = {}) {
      const s = (this.lang === "en" && EN[text]) || text;
      return s.replace(/\{(\w+)\}/g, (m, key) => (key in values ? values[key] : m));
    },

    persist() {
      const { tab, query, source, minScore, sort, showInactive, minSalary } = this;
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ tab, query, source, minScore, sort, showInactive, minSalary }));
      } catch {
        /* storage unavailable: filters just won't be remembered */
      }
    },

    async api(path, options = {}) {
      const res = await fetch(path, {
        headers: { "Content-Type": "application/json" },
        ...options,
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        // validation errors (422) come as a list: keep only the messages
        const detail = Array.isArray(body.detail)
          ? body.detail.map((d) => d.msg.replace(/^Value error, /, "")).join("; ")
          : body.detail;
        throw new Error(detail || this.t("Erro {code}", { code: res.status }));
      }
      return body;
    },

    setLang(lang) {
      this.lang = lang;
      document.documentElement.lang = lang;
    },

    async loadLanguage() {
      try {
        this.setLang((await this.api("/api/language")).language);
      } catch {
        /* keep Portuguese */
      }
    },

    async changeLanguage(language) {
      try {
        const chosen = (await this.api("/api/language", { method: "PUT", body: JSON.stringify({ language }) })).language;
        this.loadCountries(); // their names, in the new language
        // the words cross-fade into the other language, where the browser can (View Transitions)
        if (document.startViewTransition && !motionOff()) {
          document.startViewTransition(async () => {
            this.setLang(chosen);
            await this.$nextTick();
          });
        } else {
          this.setLang(chosen);
        }
      } catch (e) {
        this.showToast(this.t("Não foi possível mudar a língua: {error}", { error: e.message }));
      }
    },

    // ---- motion ----
    // the line under the active tab slides to it: its place and width, from the button itself
    updateInk() {
      this.$nextTick(() => {
        const active = this.$refs.tabsNav && this.$refs.tabsNav.querySelector("button.active");
        if (active) this.ink = { left: active.offsetLeft + "px", width: active.offsetWidth + "px" };
      });
    },

    // the new tab's list comes in from the side it is on
    tabChanged(now, before) {
      const order = this.tabs.map((tb) => tb.key);
      this.tabDir = order.indexOf(now) >= order.indexOf(before) ? "right" : "left";
      this.updateInk();
    },

    isOpen(job) {
      return Boolean(this.openJob) && this.openJob.uid === job.uid;
    },

    // a card glows for a moment when its status changes; how it leaves its tab says what happened
    flashCard(job, status) {
      job.leaving = ["descartada", "rejeitada"].includes(status) ? "discard" : status === "nova" ? "back" : "keep";
      job.flash = false;
      this.$nextTick(() => {
        job.flash = true;
        setTimeout(() => (job.flash = false), 900);
      });
    },

    // good news gets a burst of colour from the job's score ring (or the middle of the triage card); an offer, rain
    cheer(job, status) {
      const kind = { guardada: "burst", candidatei: "big", entrevista: "big", oferta: "rain" }[status];
      if (!kind) return;
      const where = (this.triage.open && document.querySelector(".triage-card"))
        || document.querySelector(`#job-${CSS.escape(job.uid)} .score`);
      const box = where ? where.getBoundingClientRect() : { left: innerWidth / 2, top: innerHeight / 2, width: 0, height: 0 };
      celebrate(box.left + box.width / 2, box.top + box.height / 2, kind);
    },

    // ☀/☾ and the colours: the new look spreads in a circle from where you tapped, where the browser can (View Transitions)
    switchLook(part, value, e) {
      if (!document.startViewTransition || motionOff()) return this.setLook(part, value);
      const x = e && e.clientX ? e.clientX : innerWidth - 40;
      const y = e && e.clientY ? e.clientY : 40;
      document.documentElement.style.setProperty("--reveal-x", x / pageZoom() + "px");
      document.documentElement.style.setProperty("--reveal-y", y / pageZoom() + "px");
      document.documentElement.classList.add("theme-reveal");
      const done = document.startViewTransition(() => this.setLook(part, value));
      done.finished.finally(() => document.documentElement.classList.remove("theme-reveal"));
    },

    // "theme" or "palette". Only this browser remembers it: it's how the screen looks, not a search setting
    setLook(part, value) {
      this[part] = document.documentElement.dataset[part] = value;
      try {
        localStorage.setItem("jobradar." + part, value);
      } catch {
        /* storage unavailable: back to the system's theme and the first colours next time */
      }
    },

    async load() {
      try {
        [this.jobs, this.runs, this.cut, this.health, this.pages, this.mail] = await Promise.all(
          [this.api("/api/jobs"), this.api("/api/runs"), this.api("/api/cut"), this.api("/api/health"), this.api("/api/pages"),
            this.api("/api/replies").catch(() => this.mail)]); // the emails never stop the jobs from showing
        this.error = "";
      } catch (e) {
        this.error = this.t("Não foi possível carregar as vagas: {error}", { error: e.message });
      } finally {
        this.loading = false;
      }
    },

    async refresh() {
      this.refreshing = true;
      this.error = "";
      this.progress = { total: 0, done: 0, waiting: [] };
      const poll = setInterval(async () => {
        try {
          const now = await this.api("/api/refresh/progress");
          if (this.refreshing) this.progress = now; // an answer that arrives after the search doesn't bring the bar back
        } catch {
          /* the bar just waits for the next one */
        }
      }, 600);
      try {
        const { runs, scoring } = await this.api("/api/refresh", { method: "POST" });
        const fresh = runs.reduce((n, r) => n + (r.new || 0), 0);
        const known = new Set(this.jobs.map((j) => j.uid));
        const waiting = this.counts.respostas;
        await this.load();
        // the jobs this search brought glow for a few seconds as they come in
        for (const j of this.jobs) if (!known.has(j.uid)) j.fresh = true;
        setTimeout(() => this.jobs.forEach((j) => (j.fresh = false)), 4000);
        this.showToast(this.counts.respostas > waiting ? this.t("Chegaram respostas: vê o separador 📬 Respostas")
          : fresh ? this.t("{n} vagas novas encontradas", { n: fresh }) : this.t("Sem vagas novas desde a última procura"));
        if (fresh) this.tab = "nova";
        if (scoring) this.waitForScores();
      } catch (e) {
        this.error = e.message;
      } finally {
        clearInterval(poll);
        this.progress = null;
        this.refreshing = false;
      }
    },

    // the AI scores the new jobs after the search answers: the list reloads when it's done
    async waitForScores() {
      this.scoringNow = true;
      try {
        while ((await this.api("/api/scoring")).running) await new Promise((r) => setTimeout(r, 4000));
        await this.load();
      } catch {
        /* the scores show on the next reload */
      } finally {
        this.scoringNow = false;
      }
    },

    // the status a job already has takes it back. undo: putting a job back isn't news, so no burst of colour
    async setStatus(job, status, undo = false) {
      const off = APPLIED.includes(status) && status !== "candidatei" ? "candidatei" : "nova";
      const next = job.status === status ? off : status;
      const previous = job.status;
      this.flashCard(job, next);
      job.status = next;
      try {
        const saved = await this.api(`/api/jobs/${encodeURIComponent(job.uid)}`, {
          method: "PATCH",
          body: JSON.stringify({ status: next }),
        });
        job.applied_at = saved.applied_at;
        job.saved_at = saved.saved_at;
        job.interviewed_at = saved.interviewed_at;
        job.discard_reason = saved.discard_reason;
        if (next !== previous && !undo) this.cheer(job, next);
      } catch (e) {
        job.status = previous;
        this.showToast(this.t("Não foi possível guardar: {error}", { error: e.message }));
      }
    },

    // a status picked on a card. Discarded: the page asks why, and goes on if you don't say
    async pickStatus(job, status) {
      const before = job.status;
      await this.setStatus(job, status);
      if (status === "descartada" && job.status === status) this.askWhy(job, before);
    },

    askWhy(job, before) {
      this.why = { job, before, reason: "", tip: null };
      this.hideWhyLater();
    },

    // over the list it leaves by itself, but not from under the mouse or the keyboard; in the triage it waits
    hideWhyLater() {
      clearTimeout(this._whyTimer);
      if (this.triage.open) return;
      this._whyTimer = setTimeout(() => {
        if (document.querySelector(".why:hover, .why:focus-within")) this.hideWhyLater();
        else this.why = null;
      }, 12000);
    },

    async saveReason(job, reason) {
      try {
        const saved = await this.api(`/api/jobs/${encodeURIComponent(job.uid)}`, { method: "PATCH", body: JSON.stringify({ reason }) });
        job.discard_reason = saved.discard_reason;
        return true;
      } catch (e) {
        this.showToast(this.t("Não foi possível guardar: {error}", { error: e.message }));
      }
    },

    async answerWhy(reason) {
      const { job } = this.why;
      if (this.triage.open) this.$refs.triage.focus(); // the button pressed goes away: the keys go on working
      if (!(await this.saveReason(job, reason)) || !this.why || this.why.job !== job) return;
      const tip = reason === "empresa" && !this.canHide(job) ? null : discardTip(job, reason, this.jobs);
      Object.assign(this.why, { reason, tip });
      this.hideWhyLater();
    },

    whyButton(word) {
      const { tip } = this.why;
      return tip.field === "max_years" ? this.t("Esconder as que pedem {years}+ anos", { years: tip.years })
        : tip.field === "exclude_companies" ? this.t("🚫 Não mostrar esta empresa") : `“${word.word}” (${word.others})`;
    },

    async applyWhy(word) {
      const { tip, job } = this.why;
      this.why = null;
      if (this.triage.open) this.$refs.triage.focus();
      if (tip.field === "exclude_companies") return this.hideCompany(job);
      const change = (action, value) => this.api("/api/filters", {
        method: "POST", body: JSON.stringify({ action, field: tip.field, word: String(value) }) });
      try {
        const done = await change("add", word);
        this.showToast(this.t("Filtro mudado: vale a partir da próxima procura."),
          done.changed ? () => change("remove", done.before ?? word) : null);
      } catch (e) {
        this.showToast(this.t("Não foi possível mudar o filtro: {error}", { error: e.message }));
      }
    },

    undoWhy() {
      const { job, before } = this.why;
      this.why = null;
      this.setStatus(job, before, true);
    },

    openTriage(jobs) {
      this.why = null;
      this.triage = { open: true, queue: [...jobs], index: 0, history: [], dir: "", dx: 0, startX: null };
      this.$nextTick(() => this.$refs.triage && this.$refs.triage.focus());
    },

    closeTriage(tab) {
      this.why = null;
      this.triage.open = false;
      if (tab) this.tab = tab;
    },

    // the job on screen: "guardada", "descartada" or "candidatei"; null skips it (it stays as it was)
    decide(status) {
      const tr = this.triage;
      const job = this.triageJob;
      if (!job) return;
      tr.dir = status === "descartada" ? "left" : status ? "right" : "up";
      tr.dx = 0;
      const before = job.status;
      tr.history.push({ job, status, before });
      tr.index++;
      if (status && status !== before) this.pickStatus(job, status); // keeping a saved job changes nothing
      // the last one: a burst for a finished triage
      if (tr.index >= tr.queue.length) setTimeout(() => celebrate(innerWidth / 2, innerHeight / 2.4, "big"), 250);
    },

    undoTriage() {
      const tr = this.triage;
      const last = tr.history.pop();
      if (!last) return;
      this.why = null;
      if (last.status !== last.before && last.job.status === last.status) this.setStatus(last.job, last.before, true);
      tr.dir = "back";
      tr.index--;
    },

    // the saved jobs that closed go back to New, out of sight while closed, and not to Discarded: a job posted again
    // takes the old one's status, and the discarded ones teach the AI what you don't want
    async clearClosed() {
      const closed = this.savedClosed;
      await Promise.all(closed.map((j) => this.setStatus(j, "nova")));
      if (closed.some((j) => j.status !== "nova")) return; // setStatus said which error
      const undo = () => Promise.all(closed.filter((j) => j.status === "nova").map((j) => this.setStatus(j, "guardada", true)));
      this.showToast(closed.length === 1 ? this.t("1 vaga saiu das Guardadas. Se voltar a ser publicada, aparece nas Novas.")
        : this.t("{n} vagas saíram das Guardadas. Se voltarem a ser publicadas, aparecem nas Novas.", { n: closed.length }), undo);
    },

    triageKey(e) {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const keys = {
        ArrowRight: () => this.decide("guardada"),
        ArrowLeft: () => this.decide("descartada"),
        ArrowDown: () => this.decide(null),
        c: () => this.decide("candidatei"),
        z: () => this.undoTriage(),
        Backspace: () => this.undoTriage(),
        o: () => this.triageJob && window.open(this.triageJob.url, "_blank", "noopener"),
        Escape: () => this.closeTriage(),
      };
      const reason = this.why && !this.why.reason && REASONS[e.key - 1]; // 1-5: why the last one was discarded
      const action = reason ? () => this.answerWhy(reason[0]) : keys[e.key.length === 1 ? e.key.toLowerCase() : e.key];
      if (!action) return;
      e.preventDefault();
      action();
    },

    // on a phone the card follows the finger: far enough right saves the job, left discards it
    swipeStart(e) {
      if (e.pointerType !== "mouse") this.triage.startX = e.clientX;
    },

    swipeMove(e) {
      if (this.triage.startX !== null) this.triage.dx = e.clientX - this.triage.startX;
    },

    swipeEnd() {
      const { dx } = this.triage;
      this.triage.startX = null;
      if (dx > 90) this.decide("guardada");
      else if (dx < -90) this.decide("descartada");
      else this.triage.dx = 0;
    },

    async saveNotes(job) {
      try {
        await this.api(`/api/jobs/${encodeURIComponent(job.uid)}`, {
          method: "PATCH",
          body: JSON.stringify({ notes: job.notes }),
        });
        this.showToast(this.t("Notas guardadas"));
      } catch (e) {
        this.showToast(this.t("Não foi possível guardar as notas: {error}", { error: e.message }));
      }
    },

    // kind: "message" (application message), "followup", "interview" or "cv", same endpoint name;
    // language: "pt" or "en" to choose a message's language (by default, the posting's)
    async generate(job, kind, language) {
      job[kind + "Busy"] = true;
      job[kind + "Error"] = "";
      try {
        const query = language ? `?language=${language}` : "";
        const { text } = await this.api(`/api/jobs/${encodeURIComponent(job.uid)}/${kind}${query}`, { method: "POST" });
        job[kind] = text;
        if (language) job[kind + "Language"] = language; // "Another version" keeps it
      } catch (e) {
        job[kind + "Error"] = this.t("Não foi possível gerar: {error}", { error: e.message });
      } finally {
        job[kind + "Busy"] = false;
      }
    },

    // out of all the applications sent
    share(n) {
      return this.appStats.sent ? Math.round((100 * n) / this.appStats.sent) + "%" : "–";
    },

    tabOf(job) {
      return APPLIED.includes(job.status) ? "candidatei" : job.status;
    },

    inApplications(job) {
      return APPLIED.includes(job.status);
    },

    // when you applied, or the last email since then, yours or theirs (an automatic "we got it" isn't news)
    quietSince(job) {
      const mails = this.mail.conversations.find((c) => c.job.uid === job.uid)?.mails || [];
      return mails.filter((m) => !["recebida", "vista"].includes(m.kind) && m.sent_at > job.applied_at).pop()?.sent_at || job.applied_at;
    },

    // days since then with no news (still "Applied"): from FOLLOW_UP_DAYS, the card reminds you
    waitingDays(job) {
      if (job.status !== "candidatei" || !job.applied_at) return 0;
      const days = daysSince(this.quietSince(job));
      return days >= FOLLOW_UP_DAYS ? days : 0;
    },

    isOld(j) {
      return daysSince(j.first_seen) > OLD_DAYS;
    },
    // a new job that waits behind a line: a low score, or seen long ago (one that is both waits behind the weak line)
    hidden(j) {
      return j.status === "nova" && (j.weak ? !this.showWeak : this.isOld(j) && !this.showOld);
    },
    savedDays(job) {
      if (job.status !== "guardada" || !job.active || !job.saved_at) return 0;
      const days = daysSince(job.saved_at);
      return days >= SAVED_DAYS ? days : 0;
    },

    followUp(job) {
      job.descOpen = true; // the email shows under the description
      this.generate(job, "followup", job.followupLanguage);
    },

    healthText(h) {
      const source = this.sourceName(h.source);
      if (h.kind === "error") return this.t("{source}: deu erro nas últimas {n} procuras ({error})", { source, n: h.runs, error: h.message });
      if (h.kind === "empty") return this.t("{source}: não trouxe vagas nas últimas {n} procuras (antes trazia {before})", { source, n: h.runs, before: h.before });
      return this.t("{source}: ainda não trouxe nenhuma vaga em {n} procuras. O site pode ter mudado, ou não tem vagas na tua zona.", { source, n: h.runs });
    },

    // the other language for the draft's button, from its first line: "Assunto: ..." or "Subject: ..."
    otherLanguage(text) {
      return /^\s*assunto\b/i.test(text || "") ? "en" : "pt";
    },

    async copyText(text) {
      try {
        await navigator.clipboard.writeText(text);
        this.showToast(this.t("Copiado"));
      } catch {
        this.showToast(this.t("Não foi possível copiar: seleciona o texto e usa Ctrl+C"));
      }
    },

    // a job the company posted twice, and you applied to the other one: "Like your application of 16/10: ⛔ Rejected"
    twinText(twin) {
      const status = this.statusName(twin.status);
      return twin.applied_at
        ? this.t("Igual à tua candidatura de {date}: {status}", { date: this.shortDate(twin.applied_at), status })
        : this.t("Igual a uma candidatura tua: {status}", { status });
    },

    shortDate(iso) {
      return new Date(iso).toLocaleDateString(this.lang === "en" ? "en-GB" : "pt-PT");
    },

    openAddJob() {
      this.newJob = EMPTY_JOB();
      this.addError = "";
      this.addOpen = true;
      this.$nextTick(() => this.$refs.newUrl?.focus());
    },

    // 📌 a job sent by the "Save to JobRadar" bookmark: it comes in the address (#add=…), opens in + Add job for
    // you to check, and is saved only when you press Add. Any site could make such a link, so it only fills the form.
    addFromHash() {
      const found = location.hash.match(/^#add=(.+)$/);
      if (!found) return;
      history.replaceState(null, "", location.pathname + location.search); // a reload doesn't open it again
      try {
        const job = JSON.parse(decodeURIComponent(escape(atob(decodeURIComponent(found[1])))));
        const text = (value, max) => (typeof value === "string" ? value.trim().slice(0, max) : "");
        const url = text(job.url, 2000);
        this.newJob = { ...EMPTY_JOB(), title: text(job.title, 200), company: text(job.company, 200),
          location: text(job.location, 200), url: /^https?:\/\//i.test(url) ? url : "", description: text(job.description, 20000),
          posted_at: /^\d{4}-\d{2}-\d{2}$/.test(job.posted_at || "") ? job.posted_at : "", from: text(job.from, 100) };
        this.addError = "";
        this.addOpen = true;
        this.$nextTick(() => this.$refs.newTitle?.focus());
      } catch {
        this.showToast(this.t("Não deu para ler a vaga que veio do outro site."));
      }
    },

    // ✂ tab, after saving a cut job: the filter change that would have kept it (only if you click it)
    cutTip(c) {
      const word = c.word;
      if ((c.kind === "título sénior" || c.kind === "excluída") && word) {
        return {
          text: this.t("Foi cortada pela palavra “{word}”.", { word }),
          action: "remove", field: c.kind === "título sénior" ? "exclude_title_keywords" : "exclude_keywords", words: [word],
          button: (w) => this.t("Deixar de cortar “{word}”", { word: w }),
        };
      }
      // with levels chosen in 👤 Profile: add the job's level to them
      const level = LEVELS.find((l) => l.id === c.level);
      if (c.kind === "outro nível" && level) {
        return {
          text: this.t("O título é de outro nível (“{word}”).", { word }),
          action: "add", field: "levels", words: [level.id],
          button: () => this.t("Procurar também {level}", { level: this.t(level.name) }),
        };
      }
      if (c.kind === "fora da área") {
        const words = titleWords(c.title).filter((w) => w.length >= 3).slice(0, 4);
        return words.length ? {
          text: this.t("O título não tem nenhuma das tuas palavras de área. Acrescentar uma?"),
          action: "add", field: "title_keywords", words, button: (w) => "＋ " + w,
        } : null;
      }
      const place = (c.location || "").split(",")[0].trim().toLowerCase();
      if (c.kind === "fora da zona" && place) {
        return {
          text: this.t("Fica fora da tua zona."), action: "add", field: "locations", words: [place],
          button: (w) => this.t("Acrescentar “{place}” à zona", { place: w }),
        };
      }
      return null;
    },

    async adjustFilter(c, tip, word) {
      try {
        await this.api("/api/filters", { method: "POST", body: JSON.stringify({ action: tip.action, field: tip.field, word }) });
        c.tipDone = true;
        this.showToast(this.t("Filtro mudado: vale a partir da próxima procura."));
      } catch (e) {
        this.showToast(this.t("Não foi possível mudar o filtro: {error}", { error: e.message }));
      }
    },

    // "+ Add job": the posting at the link fills in the form; you check it, then add it
    async readLink() {
      this.readingLink = true;
      this.addError = "";
      try {
        const job = await this.api("/api/jobs/from-url", { method: "POST", body: JSON.stringify({ url: this.newJob.url }) });
        Object.assign(this.newJob, job);
      } catch (e) {
        this.addError = e.message;
      } finally {
        this.readingLink = false;
      }
    },

    // the list as the server has it now. The cards that stay keep their own state (drafts, notes being written)
    async syncJobs() {
      const now = await this.api("/api/jobs");
      const uids = new Set(now.map((j) => j.uid));
      const here = new Set(this.jobs.map((j) => j.uid));
      this.jobs = [...this.jobs.filter((j) => uids.has(j.uid)), ...now.filter((j) => !here.has(j.uid))];
      // a job in the triage that left: the next one takes its place
      this.triage.queue = this.triage.queue.filter((j, i) => i < this.triage.index || uids.has(j.uid));
    },

    // not on IEFP's jobs: they don't name the company, so it would hide every one of them
    canHide(job) {
      return !!job && !!job.company && !this.inApplications(job) && !job.source.startsWith("iefp");
    },

    // 🚫 one company less: its jobs leave now and stay out of the next searches (the ones saved or applied to stay)
    async hideCompany(job) {
      const word = job.company.toLowerCase();
      const change = (action) => this.api("/api/filters", {
        method: "POST", body: JSON.stringify({ action, field: "exclude_companies", word }) });
      try {
        const { changed } = await change("add");
        await this.syncJobs();
        const undo = async () => {
          await change("remove");
          await this.syncJobs();
        };
        this.showToast(this.t("As vagas da {company} deixam de aparecer.", { company: job.company }), changed ? undo : null);
      } catch (e) {
        this.showToast(this.t("Não foi possível mudar o filtro: {error}", { error: e.message }));
      }
    },

    // ✂ tab: a job the filters cut, saved by hand; it joins Saved like any job added there
    async keepCut(c) {
      const job = { title: c.title.slice(0, 200), company: (c.company || "").slice(0, 200), url: c.url || "",
                    location: (c.location || "").slice(0, 200) };
      try {
        await this.api("/api/jobs", { method: "POST", body: JSON.stringify(job) });
        c.kept = true;
        this.jobs = await this.api("/api/jobs");
        this.showToast(this.t("Vaga adicionada às Guardadas"));
      } catch (e) {
        this.showToast(this.t("Não foi possível adicionar: {error}", { error: e.message }));
      }
    },

    async addJob() {
      this.adding = true;
      this.addError = "";
      try {
        await this.api("/api/jobs", { method: "POST", body: JSON.stringify(this.newJob) });
        this.addOpen = false;
        await this.load();
        this.showToast(this.t("Vaga adicionada às Guardadas"));
      } catch (e) {
        this.addError = this.t("Não foi possível adicionar: {error}", { error: e.message });
      } finally {
        this.adding = false;
      }
    },

    // The country of the search and the sources it switches off. A new country changes the lists too.
    async loadCountries() {
      try {
        const data = await this.api("/api/countries");
        const known = this.countryList.length > 0;
        const before = this.country;
        [this.countryList, this.country, this.offSources] = [data.countries, data.current, data.off];
        if (known && before !== data.current) this.load();
      } catch {
        /* an invalid config shows its own error */
      }
    },

    countryName(code) {
      return (this.countryList.find((c) => c.code === code) || { name: code }).name;
    },

    // Welcome screen: outside Portugal the app starts in English (the user can still switch back)
    pickCountry() {
      if (this.welcomeCountry !== "pt" && this.lang !== "en") this.changeLanguage("en");
    },

    // First run: no key set and the welcome screen never closed on this browser.
    // ready: the country, still being read (the welcome screen shows it and leaves out ITJobs abroad)
    async checkWelcome(ready = Promise.resolve()) {
      try {
        [this.keyStatus] = await Promise.all([this.api("/api/keys"), ready]);
      } catch {
        return;
      }
      let welcomed = false;
      try {
        welcomed = localStorage.getItem(WELCOME_KEY) === "1";
      } catch {
        /* storage unavailable: show it while no key is set */
      }
      if (!welcomed && !Object.values(this.keyStatus).some(Boolean)) this.openKeys(true);
      else this.offerProfile();
    },

    // While the profile is still the example one, it opens by itself once per browser.
    async offerProfile() {
      try {
        if (localStorage.getItem(PROFILE_SEEN_KEY) === "1") return;
      } catch {
        /* storage unavailable: offer it */
      }
      const data = await this.api("/api/profile").catch(() => null);
      if (data && data.example) this.openProfile(data);
    },

    // Jobs from job boards and agencies (or added by hand) name a company the app may not follow yet.
    canFollow(job) {
      return !!job.company && FOLLOWABLE.has(job.source.split(":")[0]) && !this.justFollowed.includes(job.company);
    },

    async findCompany(company) {
      this.follow = { open: true, company, busy: true, saving: false, followed: false, found: [], error: "" };
      try {
        const { followed, found } = await this.api("/api/discover", { method: "POST", body: JSON.stringify({ company }) });
        Object.assign(this.follow, { followed, found });
      } catch (e) {
        this.follow.error = this.t("Não foi possível procurar: {error}", { error: e.message });
      } finally {
        this.follow.busy = false;
      }
    },

    async followCompany(hit) {
      this.follow.saving = true;
      try {
        await this.api("/api/sources", { method: "POST", body: JSON.stringify({ kind: hit.platform, entry: hit.entry }) });
        this.justFollowed.push(this.follow.company);
        this.follow.open = false;
        this.showToast(this.t("A {company} passa a ser lida na próxima procura.", { company: this.follow.company }));
      } catch (e) {
        this.follow.error = this.t("Não foi possível seguir: {error}", { error: e.message });
      } finally {
        this.follow.saving = false;
      }
    },

    // --- 📬 the companies' emails ---
    async checkMail() {
      this.mailBusy = true;
      try {
        const { new: found } = await this.api("/api/replies/check", { method: "POST" });
        this.showToast(!found ? this.t("Sem respostas novas") : found === 1 ? this.t("1 email novo") : this.t("{n} emails novos", { n: found }));
      } catch (e) {
        this.showToast(e.message);
      }
      await this.load(); // the emails may bring applications
      this.mailBusy = false;
    },

    inFilter(c, key) {
      const group = this.silent(c) ? "semresposta" : { rejeicao: "rejeitadas", recebida: "analise" }[c.outcome] || "tu"; // tu: interview, offer, a question
      return key === "todas" || key === group;
    },

    // under review, and no email either way for SILENT_DAYS: an email that comes brings it back
    silent(c) {
      return c.outcome === "recebida" && daysSince(c.mails[c.mails.length - 1].sent_at) >= SILENT_DAYS;
    },

    outcomeName(outcome) {
      return this.t({ rejeicao: "Rejeitada", recebida: "Em análise", entrevista: "Entrevista", pedido: "Pedem informação", oferta: "Oferta" }[outcome]);
    },

    async acceptAll() {
      const talks = this.clearSuggestions;
      try {
        for (const c of talks) {
          await this.api(`/api/jobs/${encodeURIComponent(c.job.uid)}`, { method: "PATCH", body: JSON.stringify({ status: c.suggest }) });
        }
        this.showToast(talks.length === 1 ? this.t("1 estado atualizado") : this.t("{n} estados atualizados", { n: talks.length }));
      } catch (e) {
        this.showToast(this.t("Não foi possível guardar: {error}", { error: e.message }));
      }
      await this.load();
    },

    async nameJob() {
      try {
        await this.api("/api/replies/title", { method: "POST", body: JSON.stringify({ job_uid: this.talkUid, title: this.jobName }) });
        this.jobName = "";
        await this.load();
      } catch (e) {
        this.showToast(this.t("Não foi possível guardar: {error}", { error: e.message }));
      }
    },

    async openTalk(c) {
      this.jobName = "";
      this.answers[c.job.uid] ??= { text: "", language: null, before: null, busy: "", to: "", error: "" };
      this.talkUid = c.job.uid;
      this.$nextTick(() => {
        const box = this.$refs.chatMails;
        if (box) box.scrollTop = box.scrollHeight; // the latest email, like any chat
      });
      if (!c.unseen) return;
      try {
        await this.api("/api/replies/seen", { method: "POST", body: JSON.stringify({ job_uid: c.job.uid }) });
        c.unseen = 0;
      } catch {
        /* it stays as unread */
      }
    },

    // `answer` is read once: you may open another conversation while the AI writes
    async sendAnswer(busy, path, done, more) {
      const answer = this.answer;
      Object.assign(answer, { busy, to: "", error: "" });
      try {
        done(answer, await this.api(path, { method: "POST", body: JSON.stringify({ job_uid: this.talkUid, text: answer.text, ...more }) }));
      } catch (e) {
        answer.error = e.message;
      } finally {
        answer.busy = "";
      }
    },

    // rewrite: "pt" or "en", the same text in that language; it stays for the next versions (the first follows the email)
    writeAnswer(rewrite) {
      return this.sendAnswer("write", "/api/replies/write", (answer, written) =>
        Object.assign(answer, { before: { text: answer.text, language: answer.language } }, written),
        { language: rewrite || this.answer.language, rewrite: !!rewrite });
    },

    keepDraft() {
      return this.sendAnswer("keep", "/api/replies/draft", (answer, { to }) => Object.assign(answer, { text: "", language: null, before: null, to }));
    },

    // whose an email is, what it says, or that it isn't about an application
    async fixMail(m, change) {
      try {
        await this.api(`/api/replies/${m.id}`, { method: "PATCH", body: JSON.stringify(change) });
        await this.load(); // an application found in the emails follows them
        if (change.job_uid) {
          const talk = this.mail.conversations.find((c) => c.job.uid === change.job_uid);
          if (talk) this.openTalk(talk);
        }
      } catch (e) {
        this.showToast(this.t("Não foi possível guardar: {error}", { error: e.message }));
      }
    },

    async acceptSuggestion() {
      const { job, suggest } = this.talk;
      try {
        await this.api(`/api/jobs/${encodeURIComponent(job.uid)}`, { method: "PATCH", body: JSON.stringify({ status: suggest }) });
        await this.load();
      } catch (e) {
        this.showToast(this.t("Não foi possível guardar: {error}", { error: e.message }));
      }
    },

    gmailLink(m) {
      return `https://mail.google.com/mail/u/0/#all/${m.id}`;
    },

    lastLine(c) {
      const last = c.mails[c.mails.length - 1];
      if (last.kind && last.kind !== "outra") return ""; // the outcome says it
      return (last.direction === "out" ? `${this.t("Tu")}: ` : "") + (last.text || last.subject || "").slice(0, 90);
    },

    statusName(key) {
      return this.statuses.find((s) => s.key === key)?.label || key;
    },

    mailDate(iso, time = false) {
      const when = new Date(iso);
      const locale = this.lang === "en" ? "en-GB" : "pt-PT";
      if (!time && when.toDateString() === new Date().toDateString()) {
        return when.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
      }
      return when.toLocaleString(locale, { day: "numeric", month: "short", ...(time ? { hour: "2-digit", minute: "2-digit" } : {}) });
    },

    platformName(platform) {
      return PLATFORM_NAMES[platform] || platform;
    },

    openPages() {
      this.pagesOpen = true;
      this.pagesSeen = Date.now();
      try {
        localStorage.setItem(PAGES_SEEN_KEY, new Date(this.pagesSeen).toISOString());
      } catch {
        /* storage unavailable: "· n changed" just counts from the page load */
      }
    },

    pageState(p) {
      if (p.error) return this.t("erro na última leitura");
      if (p.changed_at) return this.t("mudou {when}", { when: this.relative(p.changed_at) });
      return p.checked_at ? this.t("sem mudanças · lida {when}", { when: this.relative(p.checked_at) })
        : this.t("lida na próxima procura");
    },

    // the new lines: the ones with your words first
    pageLines(p) {
      return [...p.hits, ...p.added.filter((line) => !p.hits.includes(line))].slice(0, 8);
    },

    async watchPage() {
      this.pageForm.busy = true;
      try {
        const page = await this.api("/api/pages", { method: "POST",
          body: JSON.stringify({ name: this.pageForm.name, url: this.pageForm.url }) });
        this.pages = await this.api("/api/pages");
        this.pageForm = { name: "", url: "", busy: false };
        this.showToast(page.created ? this.t("A {name} fica vigiada a partir da próxima procura.", { name: page.name })
          : this.t("A {name} já estava a ser vigiada.", { name: page.name }));
      } catch (e) {
        this.showToast(this.t("Não foi possível vigiar a página: {error}", { error: e.message }));
      } finally {
        this.pageForm.busy = false;
      }
    },

    async unwatchPage(p) {
      try {
        await this.api(`/api/pages?url=${encodeURIComponent(p.url)}`, { method: "DELETE" });
        this.pages = this.pages.filter((x) => x.url !== p.url);
      } catch (e) {
        this.showToast(this.t("Não foi possível deixar de vigiar: {error}", { error: e.message }));
      }
    },

    async openMarket() {
      try {
        this.market = await this.api("/api/market");
        this.marketOpen = true;
      } catch (e) {
        this.showToast(this.t("Não foi possível contar as competências: {error}", { error: e.message }));
      }
    },

    async openProfile(data = null) {
      this.profileError = "";
      try {
        data = data || (await this.api("/api/profile"));
      } catch (e) {
        this.showToast(this.t("Não foi possível abrir o perfil: {error}", { error: e.message }));
        return;
      }
      this.profile = data.profile;
      // the country picked on the welcome screen, with an empty zone to fill in (saved together)
      if (this.welcomeCountry && this.welcomeCountry !== this.profile.country) {
        this.profile.country = this.welcomeCountry;
        this.profile.locations = [];
      }
      this.profileExample = data.example;
      this.profileAi = data.ai;
      this.profileOpen = true;
    },

    closeProfile() {
      this.profileOpen = false;
      this.welcomeCountry = ""; // saved with the profile, or left as it was
      try {
        localStorage.setItem(PROFILE_SEEN_KEY, "1");
      } catch {
        /* it will open by itself again next time */
      }
    },

    async readCv(file) {
      this.cvOver = false;
      if (!file) return;
      this.profileError = "";
      if (file.size > MAX_CV_BYTES) {
        this.profileError = this.t("O CV tem mais de 5 MB.");
        return;
      }
      this.readingCv = true;
      try {
        const { profile } = await this.api("/api/profile/cv", {
          method: "POST",
          body: JSON.stringify({ pdf: await fileAsBase64(file) }),
        });
        // what the CV says replaces the fields; what it doesn't say (zone, level...) stays
        const before = this.profile.country;
        for (const [key, value] of Object.entries(profile)) {
          if (value && value.length) this.profile[key] = value;
        }
        // like a country changed by hand: the old zone isn't in the new country
        if (this.profile.country !== before && !(profile.locations || []).length) this.profile.locations = [];
        if (this.profileExample) this.profile.facts = ""; // the example's placeholder facts
        this.showToast(this.t("CV lido: revê os campos e carrega em Guardar perfil."));
      } catch (e) {
        this.profileError = this.t("Não foi possível ler o CV: {error}", { error: e.message });
      } finally {
        this.readingCv = false;
      }
    },

    // several levels can be on at once; none or all of them is any level
    toggleLevel(id) {
      const on = new Set(this.profile.levels);
      on.has(id) ? on.delete(id) : on.add(id);
      this.profile.levels = LEVELS.map((l) => l.id).filter((l) => on.has(l));
    },

    addItem(list) {
      this.profile[list].push("");
      this.$nextTick(() => this.$refs[list + "Item"]?.at(-1)?.focus());
    },

    async saveProfile() {
      this.savingProfile = true;
      this.profileError = "";
      const body = { ...this.profile };
      for (const list of ITEM_LISTS) body[list] = body[list].map((s) => s.trim()).filter(Boolean);
      body.max_years = body.max_years || 0;
      try {
        const data = await this.api("/api/profile", { method: "PUT", body: JSON.stringify(body) });
        this.profileExample = data.example;
        this.closeProfile();
        this.loadCountries();
        this.showToast(this.t("Perfil guardado. As pontuações novas aparecem na próxima procura."));
      } catch (e) {
        this.profileError = this.t("Não foi possível guardar o perfil: {error}", { error: e.message });
      } finally {
        this.savingProfile = false;
      }
    },

    openKeys(firstRun = false) {
      this.settingsOpen = false;
      this.firstRun = firstRun;
      if (firstRun) this.welcomeCountry = this.country;
      this.newKeys = EMPTY_KEYS();
      this.keysError = "";
      this.keysOpen = true;
    },

    closeKeys() {
      this.keysOpen = false;
      try {
        localStorage.setItem(WELCOME_KEY, "1");
      } catch {
        /* the welcome screen will show again next time */
      }
      if (!this.firstRun) return;
      // first run: keys, then the profile. A country picked here is only saved there, with its zone
      if (this.welcomeCountry !== this.country) this.openProfile();
      else {
        this.welcomeCountry = "";
        this.offerProfile();
      }
    },

    async saveKeys() {
      this.savingKeys = true;
      this.keysError = "";
      try {
        this.keyStatus = await this.api("/api/keys", { method: "PUT", body: JSON.stringify(this.newKeys) });
        this.keys = this.keyStatus;
        const gmail = this.keys.GMAIL_ADDRESS && this.keys.GMAIL_APP_PASSWORD && !this.mail.connected;
        this.newKeys = EMPTY_KEYS(); // never keep a key in the page longer than needed
        this.closeKeys();
        this.showToast(this.t("Chaves guardadas"));
        if (gmail) this.checkMail(); // just connected: the first look, which also takes "Connect Gmail" off the tab
      } catch (e) {
        this.keysError = this.t("Não foi possível guardar as chaves: {error}", { error: e.message });
      } finally {
        this.savingKeys = false;
      }
    },

    async openSettings() {
      this.configError = "";
      try {
        const data = await this.api("/api/config");
        this.configText = data.yaml;
        this.keys = data.keys;
        this.settingsOpen = true;
        this.api("/api/ai").then((ai) => {
          this.ai = ai;
          this.aiChoice = ai.current;
        }).catch(() => {}); // without it, the select just stays empty
      } catch (e) {
        this.error = e.message;
      }
    },

    async saveAi() {
      this.savingAi = true;
      try {
        await this.api("/api/ai", { method: "PUT", body: JSON.stringify({ choice: this.aiChoice }) });
        this.ai.current = this.aiChoice;
        this.configText = (await this.api("/api/config")).yaml; // the text below now has the new model
        const choice = this.ai.choices.find((c) => c.id === this.aiChoice);
        this.showToast(this.t("Modelo de IA: {model}", { model: choice ? choice.label : this.aiChoice }));
      } catch (e) {
        this.aiChoice = this.ai.current;
        this.showToast(this.t("Não foi possível mudar o modelo: {error}", { error: e.message }));
      } finally {
        this.savingAi = false;
      }
    },

    async saveConfig() {
      this.savingConfig = true;
      this.configError = "";
      try {
        await this.api("/api/config", { method: "PUT", body: JSON.stringify({ yaml: this.configText }) });
        this.settingsOpen = false;
        await this.loadLanguage(); // the language may have been changed in the file
        this.loadCountries(); // and the country
        this.showToast(this.t("Definições guardadas"));
      } catch (e) {
        this.configError = e.message;
      } finally {
        this.savingConfig = false;
      }
    },

    // Bliss: the panel opens with its greeting; job: "Ask Bliss about this job"
    openBliss(job = null) {
      if (!this.bliss.messages.length) this.bliss.messages = [BLISS_GREETING()];
      if (job) this.bliss.job = { uid: job.uid, title: job.title };
      if (!this.loading) this.summarizeSinceLastOpen(); // with the jobs loaded: otherwise next time
      this.bliss.open = true;
      this.bliss.opening = true;
      setTimeout(() => (this.bliss.opening = false), 600);
      this.menuOpen = false;
      if (!this.bliss.area) {
        this.api("/api/profile").then((p) => (this.bliss.area = (p.profile.locations || [])[0] || "")).catch(() => {});
      }
      this.api("/api/keys").then((k) => (this.blissVoice = !!k.GEMINI_API_KEY)).catch(() => {});
      this.scrollBliss();
    },

    // what changed since the panel was last opened on this device, written by the app (no AI): a new summary
    // replaces the previous one when nothing was said after it; the first opening ever just keeps the time
    async summarizeSinceLastOpen() {
      let since = NaN;
      try {
        since = Date.parse(localStorage.getItem(BLISS_SEEN_KEY) || "");
      } catch {
        /* storage unavailable: no summary */
      }
      // the list as it is now: the scheduled search may have added jobs since the page loaded
      let jobs;
      try {
        jobs = await this.api("/api/jobs");
      } catch {
        return; // keep the old time: the next opening tries again
      }
      for (const j of jobs) if (!this.jobs.some((x) => x.uid === j.uid)) this.jobs.push(j);
      try {
        this.pages = await this.api("/api/pages");
      } catch {
        /* the pages as they were loaded */
      }
      const now = Date.now();
      const summary = since ? this.blissSummary(since, now, jobs, this.pages) : null;
      if (summary) {
        const last = this.bliss.messages[this.bliss.messages.length - 1];
        if (last && last.summary) this.bliss.messages.splice(-1, 1, summary);
        else this.bliss.messages.push(summary);
        this.saveBliss();
        this.scrollBliss();
      }
      try {
        localStorage.setItem(BLISS_SEEN_KEY, new Date(now).toISOString());
      } catch {
        /* storage unavailable */
      }
    },

    // the jobs new since `since`, and the applications whose 7 days without a reply ended between `since` and
    // `now` (not every one still waiting: that would show a summary at every opening); null when there's nothing
    blissSummary(since, now, jobs = this.jobs, pages = this.pages) {
      const fresh = jobs.filter((j) => j.status === "nova" && j.active && !j.weak && Date.parse(j.first_seen) > since)
        .sort((a, b) => b.score - a.score);
      const due = (j) => Date.parse(this.quietSince(j)) + FOLLOW_UP_DAYS * 86400000;
      const reached = jobs.filter((j) => j.status === "candidatei" && j.applied_at && due(j) > since && due(j) <= now)
        .sort((a, b) => Date.parse(a.applied_at) - Date.parse(b.applied_at));
      const changed = pages.filter((p) => p.relevant && p.changed_at && Date.parse(p.changed_at) > since);
      if (!fresh.length && !reached.length && !changed.length) return null;
      const lines = [];
      if (fresh.length) {
        lines.push(fresh.length === 1 ? this.t("Desde a última vez: 1 vaga nova.")
          : this.t("Desde a última vez: {n} vagas novas.", { n: fresh.length }));
      }
      if (reached.length) {
        lines.push(reached.length === 1 ? this.t("1 candidatura chegou aos 7 dias sem resposta.")
          : this.t("{n} candidaturas chegaram aos 7 dias sem resposta.", { n: reached.length }));
      }
      if (changed.length) {
        const names = new Intl.ListFormat(this.lang === "en" ? "en-GB" : "pt-PT").format(changed.map((p) => p.name));
        lines.push(changed.length === 1 ? this.t("{names} mudou a página de carreiras.", { names })
          : this.t("{names} mudaram a página de carreiras.", { names }));
      }
      // the follow-up is a button: in the summary nothing is written until it's clicked
      return { role: "bliss", local: true, summary: true, text: lines.join("\n"), jobs: fresh.slice(0, 3).map((j) => j.uid),
        action: reached.length ? { type: "write", kind: "followup", uid: reached[0].uid } : null,
        actionState: reached.length ? "pending" : null };
    },

    closeBliss() {
      this.bliss.open = false;
      this.stopSpeaking();
    },

    newBlissChat() {
      this.stopSpeaking();
      for (const m of this.bliss.messages) if (m.audio) URL.revokeObjectURL(m.audio);
      this.bliss.messages = [BLISS_GREETING()];
      this.bliss.job = null;
      this.saveBliss();
    },

    saveBliss() {
      try {
        const kept = this.bliss.messages.slice(-BLISS_KEEP).map(({ audio, actionBusy, writing, ...m }) => m);
        localStorage.setItem(BLISS_KEY, JSON.stringify(kept));
      } catch {
        /* storage unavailable: the conversation just won't be there next time */
      }
    },

    scrollBliss() {
      this.$nextTick(() => {
        const log = this.$refs.blissLog && this.$refs.blissLog.$el; // a transition-group: its element
        if (log) log.scrollTop = log.scrollHeight;
      });
    },

    async sendBliss(text) {
      text = (text || "").trim();
      if (!text || this.bliss.busy) return;
      if (recognizer) recognizer.stop(); // sent: the 🎤 stops listening
      if (this.practice && this.practice.questions.length) return this.answerPractice(text); // an interview answer
      const asked = { role: "user", text };
      this.bliss.messages.push(asked);
      this.bliss.draft = "";
      this.bliss.busy = true;
      if (this.bliss.readAloud && this.blissVoice) this.audioContext(); // still inside the tap: sound may start later
      this.scrollBliss();
      // the last ones, as text only: never the greeting, the cards, the errors or empty answers
      const history = this.bliss.messages.filter((m) => !m.local && !m.error && m.text).slice(-BLISS_HISTORY)
        .map(({ role, text }) => ({ role, text: text.slice(0, 4000) }));
      let said = null;
      const now = []; // the actions you asked for, done after the answer shows (⚡ Do it)
      try {
        const out = await this.api("/api/bliss", {
          method: "POST",
          body: JSON.stringify({ messages: history, job: this.bliss.job && this.bliss.job.uid, auto: this.bliss.auto }),
        });
        for (const j of out.jobs) if (!this.jobs.some((x) => x.uid === j.uid)) this.jobs.push(j);
        this.bliss.messages.push({ role: "bliss", text: out.text, jobs: out.jobs.map((j) => j.uid), quotes: out.quotes || [] });
        said = this.bliss.messages[this.bliss.messages.length - 1]; // the list's own copy, as speaking compares it
        // each action is a card of its own: Confirm, or done at once with Undo
        for (const action of out.actions || []) {
          if (action.type === "write") { // changes nothing: starts now
            this.runWrite(action);
            continue;
          }
          if (action.type === "practice") { // a mock interview: changes nothing either, starts after the answer shows
            setTimeout(() => this.startPractice(action), 0);
            continue;
          }
          const card = { role: "bliss", local: true, card: true, text: "", action, actionState: "pending" };
          if (["search", "skills"].includes(action.type)) card.before = (await this.api("/api/profile")).profile;
          this.bliss.messages.push(card);
          if (action.asked && this.bliss.auto) now.push(this.bliss.messages[this.bliss.messages.length - 1]);
        }
      } catch (e) {
        // the question goes back to the box, to send again
        this.bliss.messages.splice(this.bliss.messages.indexOf(asked), 1);
        this.bliss.draft = text;
        this.bliss.messages.push({ role: "bliss", text: e.message, error: true });
      } finally {
        this.bliss.busy = false;
        this.saveBliss();
        this.scrollBliss();
      }
      if (said && said.text && this.bliss.readAloud && this.blissVoice) this.speak(said, false);
      for (const card of now) await this.confirmAction(card); // one after the other: a search change, then a search
    },

    // ---- 🎤 mock interview: the questions one at a time (read aloud when the voice is on), feedback on each answer.
    // Everything stays local in the chat: the interview never goes into Bliss's conversation history.
    practiceJob(job) {
      this.openBliss(job);
      this.startPractice({ uid: job.uid });
    },

    async startPractice(action) {
      const job = this.jobs.find((j) => j.uid === action.uid);
      if (!job) return;
      this.stopPractice(false);
      this.bliss.messages.push({ role: "bliss", local: true, text: this.t(
        "Entrevista de treino para «{title}»: 5 perguntas, uma de cada vez. Responde por escrito ou carrega no 🎤 para falar.",
        { title: job.title }) });
      this.practice = { uid: job.uid, title: job.title, language: action.language || null, questions: [], index: 0,
        scores: [], busy: true };
      const running = this.practice;
      this.scrollBliss();
      try {
        const out = await this.api(`/api/jobs/${encodeURIComponent(job.uid)}/practice`, { method: "POST",
          body: JSON.stringify({ language: action.language || null }) });
        if (this.practice !== running) return; // ended or restarted meanwhile
        running.questions = out.questions;
        running.busy = false;
        this.askPractice();
      } catch (e) {
        if (this.practice === running) this.practice = null;
        this.bliss.messages.push({ role: "bliss", text: e.message, error: true });
      } finally {
        this.saveBliss();
        this.scrollBliss();
      }
    },

    askPractice() {
      const p = this.practice;
      this.bliss.messages.push({ role: "bliss", local: true, question: { step: p.index + 1, total: p.questions.length },
        text: p.questions[p.index].q });
      const asked = this.bliss.messages[this.bliss.messages.length - 1];
      this.saveBliss();
      this.scrollBliss();
      if (this.blissVoice) this.speak(asked, false); // an interviewer asks out loud
    },

    async answerPractice(text) {
      const p = this.practice;
      if (/^(stop|parar|terminar|sair)[.!]?$/i.test(text)) {
        this.bliss.draft = "";
        return this.stopPractice(true);
      }
      const question = p.questions[p.index];
      this.bliss.messages.push({ role: "user", text, local: true });
      this.bliss.draft = "";
      this.bliss.busy = p.busy = true;
      this.stopSpeaking();
      this.scrollBliss();
      try {
        const fb = await this.api(`/api/jobs/${encodeURIComponent(p.uid)}/practice/answer`, { method: "POST",
          body: JSON.stringify({ question: question.q, about: question.about, answer: text.slice(0, 3000), language: p.language }) });
        if (this.practice !== p) return;
        p.scores.push(fb.score);
        this.bliss.messages.push({ role: "bliss", local: true, feedback: fb, text: [fb.good, fb.missing].filter(Boolean).join(" ") });
        p.index++;
        if (p.index < p.questions.length) this.askPractice();
        else this.finishPractice();
      } catch (e) {
        this.bliss.draft = text; // the answer goes back to the box, to send again
        this.bliss.messages.push({ role: "bliss", text: e.message, error: true });
      } finally {
        this.bliss.busy = false;
        if (this.practice) this.practice.busy = false;
        this.saveBliss();
        this.scrollBliss();
      }
    },

    finishPractice() {
      const scores = [...this.practice.scores];
      const avg = Math.round((10 * scores.reduce((a, b) => a + b, 0)) / scores.length) / 10;
      const verdict = avg >= 4 ? this.t("Muito bem: estás pronto.") : avg >= 3 ? this.t("Bom ponto de partida: revê as respostas mais fortes.")
        : this.t("Vale a pena treinar outra vez, com as respostas mais fortes à frente.");
      this.bliss.messages.push({ role: "bliss", local: true, practiceEnd: { avg, scores },
        text: this.t("Fim da entrevista de treino: média de {avg} em 5. {verdict}", { avg, verdict }) });
      this.practice = null;
      if (avg >= 4) setTimeout(() => celebrate(innerWidth - 190, innerHeight / 2, "big"), 250);
      const said = this.bliss.messages[this.bliss.messages.length - 1];
      if (this.blissVoice) setTimeout(() => this.speak(said, false), 300);
    },

    stopPractice(say = true) {
      if (!this.practice) return;
      this.practice = null;
      this.stopSpeaking();
      if (say) {
        this.bliss.messages.push({ role: "bliss", local: true, text: this.t("Entrevista de treino terminada.") });
        this.saveBliss();
        this.scrollBliss();
      }
    },

    // 🎤 talking instead of typing: the browser's speech recognition writes into the box, and you send it
    toggleListening() {
      if (recognizer) return recognizer.stop();
      if (!Recognition) return this.showToast(this.t("Este navegador não reconhece a voz: escreve a mensagem."));
      const rec = new Recognition();
      const language = (this.practice && this.practice.language) || this.lang;
      rec.lang = language === "en" ? "en-US" : "pt-PT";
      rec.interimResults = true;
      rec.continuous = true;
      const before = this.bliss.draft ? this.bliss.draft.trimEnd() + " " : "";
      rec.onresult = (e) => (this.bliss.draft = before + [...e.results].map((r) => r[0].transcript).join(""));
      rec.onerror = (e) => {
        if (!["aborted", "no-speech"].includes(e.error)) this.showToast(this.t("O microfone não está disponível ({error}).", { error: e.error }));
      };
      rec.onend = () => {
        recognizer = null;
        this.listening = false;
      };
      this.stopSpeaking(); // Bliss stops talking while you talk
      recognizer = rec;
      this.listening = true;
      try {
        rec.start();
      } catch {
        rec.onend();
      }
    },

    toggleBlissAuto() {
      this.bliss.auto = !this.bliss.auto;
      saveFlag(BLISS_AUTO_KEY, this.bliss.auto);
    },

    toggleBlissRead() {
      this.bliss.readAloud = !this.bliss.readAloud;
      saveFlag(BLISS_READ_KEY, this.bliss.readAloud);
      if (this.bliss.readAloud) this.audioContext(); // the tap on the button unlocks the sound for later answers
      else this.stopSpeaking();
    },

    blissText(m) {
      if (m.interrupted) return this.t("A escrita foi interrompida: carrega em «Outra versão».");
      return m.greeting ? this.t("Olá! Sou o Bliss, o assistente do JobRadar, criado por Flávio Silva. Pergunta-me o que quiseres sobre a tua procura de emprego ou sobre a app.") : m.text;
    },

    // the greeting's suggestions stay until you write something: a summary that comes after it doesn't hide them
    showSuggestions(i) {
      return this.bliss.messages.slice(i + 1).every((m) => m.summary);
    },

    // the card of an action Bliss proposes: what Confirm will do, in words
    actionSummary(m) {
      const a = m.action;
      const job = a.uid && this.jobs.find((j) => j.uid === a.uid);
      const title = job ? job.title : a.uid;
      if (a.type === "status") {
        const status = (this.statuses.find((st) => st.key === a.status) || { label: a.status }).label;
        return this.t("Mudar «{title}» para {status}", { title, status });
      }
      if (a.type === "refresh") return this.t("Procurar vagas agora");
      if (a.type === "write" || a.type === "message") {
        return this.t("✉ {kind} para «{title}»", { kind: this.writeName(a.kind || "message"), title });
      }
      if (a.type === "note") return this.t("Nota em «{title}»: {text}", { title, text: a.text });
      if (a.type === "add_job") {
        const added = m.added && this.jobs.find((j) => j.uid === m.added);
        return added ? this.t("Guardar «{title}»", { title: added.title }) : this.t("Guardar a vaga de {url}", { url: a.url });
      }
      if (a.type === "watch") return this.t("Vigiar a página de carreiras da {name}", { name: a.name });
      if (a.type === "exclude") {
        const what = { exclude_companies: this.t("Deixar de mostrar vagas de: {words}"),
          exclude_title_keywords: this.t("Cortar títulos com: {words}"),
          exclude_keywords: this.t("Cortar anúncios com: {words}") }[a.field];
        return what.replace("{words}", a.words.join(", "));
      }
      if (a.type === "skills") {
        const changes = [...(a.add || []).map((v) => "+ " + v), ...(a.remove || []).map((v) => "− " + v)];
        return this.t("Competências: {changes}", { changes: changes.join(", ") });
      }
      const names = { positions: this.t("Palavras de área"), locations: this.t("Zona"), roles: this.t("Cargos"), levels: this.t("Níveis") };
      const label = (key, v) => (key === "levels" ? this.t((LEVELS.find((l) => l.id === v) || { name: v }).name) : v);
      const lines = [this.t("Mudar a procura:")];
      for (const key of Object.keys(names)) {
        if (!a[key]) continue;
        const before = (m.before && m.before[key]) || [];
        const changes = [...a[key].filter((v) => !before.includes(v)).map((v) => "+ " + label(key, v)),
          ...before.filter((v) => !a[key].includes(v)).map((v) => "− " + label(key, v))];
        lines.push(`${names[key]}: ${changes.join(", ") || this.t("sem mudanças")}`);
      }
      if ("allow_remote" in a) lines.push(this.t("Remoto: {value}", { value: a.allow_remote ? this.t("sim") : this.t("não") }));
      if ("country" in a) lines.push(this.t("País: {value}", { value: this.countryName(a.country) }));
      return lines.join("\n");
    },

    // Confirm, or ⚡ Do it: runs the card's action; m.undo keeps what Undo needs to put things back
    async confirmAction(m) {
      m.actionBusy = true;
      try {
        m.undo = await this.runAction(m.action, m);
        m.actionState = "done";
      } catch (e) {
        m.failed = e.message; // the card says why and offers Confirm again
        this.showToast(e.message);
      } finally {
        m.actionBusy = false;
        this.saveBliss();
        this.scrollBliss();
      }
    },

    // one of Bliss's actions, through the routes the screens already use; returns what Undo needs, or null
    async runAction(a, m) {
      const jobOf = (uid) => {
        const job = this.jobs.find((j) => j.uid === uid);
        if (!job) throw new Error(this.t("Vaga não encontrada"));
        return job;
      };
      if (a.type === "status") {
        const job = jobOf(a.uid);
        const before = job.status;
        if (before === a.status) return null;
        await this.setStatus(job, a.status); // it says so itself if it fails
        if (job.status !== a.status) throw new Error(this.t("Não deu para mudar o estado."));
        return { type: "status", uid: a.uid, status: before };
      }
      if (a.type === "note") {
        const job = jobOf(a.uid);
        const before = job.notes || "";
        const saved = await this.api(`/api/jobs/${encodeURIComponent(a.uid)}`, { method: "PATCH",
          body: JSON.stringify({ notes: before ? `${before}\n${a.text}` : a.text }) });
        job.notes = saved.notes;
        return { type: "note", uid: a.uid, notes: before };
      }
      if (a.type === "search" || a.type === "skills") {
        const { profile } = await this.api("/api/profile");
        const before = JSON.parse(JSON.stringify(profile));
        if (a.type === "search") {
          for (const key of ["positions", "locations", "roles", "levels", "allow_remote", "country"]) if (key in a) profile[key] = a[key];
        } else {
          const same = (x, y) => x.toLowerCase() === y.toLowerCase();
          const gone = (s) => (a.remove || []).some((r) => same(r, s));
          profile.skills = [...(profile.skills || []).filter((s) => !gone(s)),
            ...(a.add || []).filter((v) => !(profile.skills || []).some((s) => same(s, v)))];
        }
        await this.api("/api/profile", { method: "PUT", body: JSON.stringify(profile) });
        if (a.type === "search") {
          this.loadCountries();
          this.bliss.messages.push({ role: "bliss", text: this.t("Procura atualizada."), local: true,
            action: { type: "refresh" }, actionState: "pending" });
        }
        return { type: "profile", profile: before };
      }
      if (a.type === "refresh") {
        const before = new Set(this.jobs.map((j) => j.uid));
        await this.refresh();
        if (this.error) throw new Error(this.error);
        const fresh = this.jobs.filter((j) => !before.has(j.uid));
        this.bliss.messages.push({ role: "bliss", local: true, jobs: fresh.map((j) => j.uid),
          text: fresh.length ? this.t("Encontrei {n} vagas novas.", { n: fresh.length }) : this.t("Sem vagas novas desde a última procura") });
        return null;
      }
      if (a.type === "add_job") {
        const known = this.jobs.some((j) => j.url === a.url);
        const read = await this.api("/api/jobs/from-url", { method: "POST", body: JSON.stringify({ url: a.url }) });
        const job = await this.api("/api/jobs", { method: "POST", body: JSON.stringify(read) });
        this.jobs = await this.api("/api/jobs");
        m.added = job.uid;
        return known ? null : { type: "status", uid: job.uid, status: "descartada" }; // there's no delete: discarded
      }
      if (a.type === "watch") {
        const page = await this.api("/api/pages", { method: "POST", body: JSON.stringify({ name: a.name, url: a.url }) });
        this.pages = await this.api("/api/pages");
        return page.created ? { type: "unwatch", url: page.url || a.url } : null;
      }
      if (a.type === "exclude") {
        const added = [];
        for (const word of a.words) {
          const out = await this.api("/api/filters", { method: "POST", body: JSON.stringify({ action: "add", field: a.field, word }) });
          if (out.changed) added.push(word);
        }
        if (a.field === "exclude_companies") await this.syncJobs();
        return added.length ? { type: "filters", field: a.field, words: added } : null;
      }
      if (a.type === "write" || a.type === "message") { // "message": an old one, kept on the device
        this.runWrite({ kind: a.kind || "message", uid: a.uid, language: a.language });
        return null;
      }
      throw new Error(this.t("O Bliss ainda não sabe fazer isto."));
    },

    // ↩ Undo: puts back what the action changed
    async undoAction(m) {
      const u = m.undo;
      m.actionBusy = true;
      try {
        if (u.type === "status") {
          const job = this.jobs.find((j) => j.uid === u.uid);
          if (job && job.status !== u.status) await this.setStatus(job, u.status);
        } else if (u.type === "note") {
          const job = this.jobs.find((j) => j.uid === u.uid);
          const saved = await this.api(`/api/jobs/${encodeURIComponent(u.uid)}`, { method: "PATCH", body: JSON.stringify({ notes: u.notes }) });
          if (job) job.notes = saved.notes;
        } else if (u.type === "profile") {
          await this.api("/api/profile", { method: "PUT", body: JSON.stringify(u.profile) });
          this.loadCountries();
        } else if (u.type === "unwatch") {
          await this.api(`/api/pages?url=${encodeURIComponent(u.url)}`, { method: "DELETE" });
          this.pages = this.pages.filter((p) => p.url !== u.url);
        } else if (u.type === "filters") {
          for (const word of u.words) {
            await this.api("/api/filters", { method: "POST", body: JSON.stringify({ action: "remove", field: u.field, word }) });
          }
          if (u.field === "exclude_companies") await this.syncJobs();
        }
        m.undo = null;
        m.actionState = "undone";
      } catch (e) {
        this.showToast(this.t("Não deu para anular: {error}", { error: e.message }));
      } finally {
        m.actionBusy = false;
        this.saveBliss();
      }
    },

    dismissAction(m) {
      m.actionState = "dismissed";
      this.saveBliss();
    },

    stopSpeaking() {
      if (this.blissAudio) this.blissAudio.pause();
      if (voicePlayback) voicePlayback.stop();
      this.blissAudio = null; // a voice still loading sees this and doesn't start
      voicePlayback = null;
      this.speaking = null;
    },

    // the Web Audio context, made or woken inside a tap: a phone's webview only lets sound start there
    audioContext() {
      const Context = window.AudioContext || window.webkitAudioContext;
      if (!Context) return null;
      if (!voiceContext) voiceContext = new Context();
      if (voiceContext.state === "suspended") voiceContext.resume().catch(() => {});
      return voiceContext;
    },

    // 🔊 the answer read aloud by Gemini. It plays as it arrives (the first words within about a second);
    // the whole recording is then kept in memory, so listening again costs nothing.
    // tap: false when Bliss reads an answer on his own (🔊 Read aloud): a tap on 🔊 again stops it
    async speak(m, tap = true) {
      if (tap && this.speaking === m) return this.stopSpeaking();
      this.stopSpeaking();
      this.speaking = m;
      const audio = new Audio(); // made in the tap itself, for the recording or the fallback
      this.blissAudio = audio;
      audio.onended = audio.onpause = audio.onerror = () => this.speaking === m && !voicePlayback && (this.speaking = null);
      try {
        if (!m.audio) {
          const context = this.audioContext();
          let streamed = false;
          if (context) {
            try {
              streamed = await this.speakStream(m, context);
            } catch (e) {
              if (e.name === "AbortError" || [400, 429].includes(e.status)) throw e; // the fallback would fail too
              // otherwise (a model that can't stream, an old browser): the whole WAV, as before
            }
          }
          if (streamed) return;
          const res = await fetch("/api/bliss/voice", { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: this.blissText(m).slice(0, 1500) }) });
          if (!res.ok) {
            const body = await res.json().catch(() => ({}));
            throw new Error(body.detail || this.t("Erro {code}", { code: res.status }));
          }
          m.audio = URL.createObjectURL(await res.blob());
        }
        if (this.blissAudio !== audio) return; // another one was asked for meanwhile
        audio.src = m.audio;
        await audio.play();
      } catch (e) {
        if (this.speaking === m) this.speaking = null;
        if (e.name === "AbortError") return; // stopped on purpose
        this.showToast(e.name === "NotAllowedError" ? this.t("Toca outra vez no 🔊 para ouvir.") : e.message);
      }
    },

    // plays /api/bliss/voice/stream piece by piece: true once it has played (or was stopped), false when it
    // couldn't start (no stream support), an error with .status when the server said no
    async speakStream(m, context) {
      const abort = new AbortController();
      const sources = [];
      const playback = { stop: () => { abort.abort(); for (const s of sources) { try { s.stop(); } catch { /* not started */ } } } };
      voicePlayback = playback;
      const res = await fetch("/api/bliss/voice/stream", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: this.blissText(m).slice(0, 1500) }), signal: abort.signal });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        const error = new Error(body.detail || this.t("Erro {code}", { code: res.status }));
        error.status = res.status;
        throw error;
      }
      if (!res.body || !res.body.getReader) return false;
      const rate = Number(res.headers.get("X-Sample-Rate")) || 24000;
      const reader = res.body.getReader();
      const pieces = [];
      const enough = Math.round(rate * 0.2) * 2; // about 0.2 s per buffer: fewer, longer pieces, no clicks between them
      let pending = new Uint8Array(0);
      let at = 0;
      const play = (bytes) => {
        const samples = pcmToFloat(bytes);
        if (!samples.length) return;
        const buffer = context.createBuffer(1, samples.length, rate);
        buffer.getChannelData(0).set(samples);
        const source = context.createBufferSource();
        source.buffer = buffer;
        source.connect(context.destination);
        at = Math.max(at, context.currentTime + 0.05);
        source.start(at);
        at += buffer.duration;
        sources.push(source);
      };
      for (;;) {
        const { done, value } = await reader.read();
        if (voicePlayback !== playback) return true; // stopped, or another answer was asked for
        if (value && value.length) {
          pieces.push(value);
          pending = joinBytes(pending, value);
          if (pending.length >= enough) {
            const whole = pending.length - (pending.length % 2);
            play(pending.subarray(0, whole));
            pending = pending.slice(whole);
          }
        }
        if (done) break;
      }
      play(pending);
      if (!pieces.length) return false;
      m.audio = URL.createObjectURL(wavBlob(pieces, rate)); // listening again: this, with no new request
      const finish = () => {
        if (voicePlayback !== playback) return;
        voicePlayback = null;
        if (this.speaking === m) this.speaking = null;
      };
      const last = sources[sources.length - 1];
      if (!last || context.currentTime >= at) finish();
      else last.onended = finish;
      return true;
    },

    writeName(kind) {
      return {
        message: this.t("Mensagem de candidatura"), letter: this.t("Carta de apresentação"),
        followup: this.t("Email de seguimento"), interview: this.t("Preparação da entrevista"), cv: this.t("Ajustes ao CV"),
      }[kind] || kind;
    },

    // Bliss writes one of the five texts in the chat, through the routes the job cards use (letter: /letter).
    // into: "Another version" in that message; otherwise a new one. Written texts are local: never sent to the AI.
    async runWrite(action, into = null) {
      const job = this.jobs.find((j) => j.uid === action.uid);
      if (!into) {
        this.bliss.messages.push({ role: "bliss", local: true, text: "",
          write: { kind: action.kind, uid: action.uid, language: action.language || null, title: job ? job.title : action.uid } });
      }
      const m = into || this.bliss.messages[this.bliss.messages.length - 1]; // the reactive one
      const kept = into && !into.error && into.text; // "Another version" that fails keeps the text it had
      Object.assign(m, { writing: true, error: false, interrupted: false });
      this.scrollBliss();
      try {
        // the server knows the job even when the list no longer shows it, and answers 404 when it's gone
        const { kind, language } = m.write;
        const query = language && ["message", "letter", "followup"].includes(kind) ? `?language=${language}` : "";
        m.text = (await this.api(`/api/jobs/${encodeURIComponent(action.uid)}/${kind}${query}`, { method: "POST" })).text;
      } catch (e) {
        if (kept) this.showToast(this.t("Não foi possível escrever outra versão: {error}", { error: e.message }));
        else Object.assign(m, { error: true, text: e.message });
      } finally {
        m.writing = false;
        this.saveBliss();
        this.scrollToMessage(m); // a long text starts at its top, not at the sign-off
      }
    },

    scrollToMessage(m) {
      this.$nextTick(() => {
        const log = this.$refs.blissLog && this.$refs.blissLog.$el;
        const el = log && log.querySelectorAll(".bliss-msg")[this.bliss.messages.indexOf(m)];
        if (el) log.scrollTop = el.offsetTop - log.offsetTop - 8;
      });
    },

    blissJobs(m) {
      return (m.jobs || []).map((uid) => this.jobs.find((j) => j.uid === uid)).filter(Boolean);
    },

    blissQuotes(m) {
      return (m.quotes || []).map((q) => ({ ...q, job: this.jobs.find((j) => j.uid === q.uid) })).filter((q) => q.job)
        .map((q) => ({ ...q, from: [q.job.title, q.job.company].filter(Boolean).join(" · ") }));
    },

    // a job card in the chat: the job in the list, with its description open
    showJob(job) {
      if (window.matchMedia("(max-width: 720px)").matches) this.closeBliss();
      const switching = this.tab !== this.tabOf(job);
      this.tab = this.tabOf(job);
      if (this.hidden(job)) this[job.weak ? "showWeak" : "showOld"] = true;
      job.descOpen = true;
      this.openUid = job.uid;
      // a new tab animates its list in, and the old tab's copy of the card stays until it has faded out
      setTimeout(() => {
        const card = document.getElementById("job-" + job.uid);
        if (card) card.scrollIntoView({ block: "start" }); // a smooth scroll doesn't always run (some webviews)
        else this.showToast(this.t("A vaga está escondida pelos filtros: limpa os filtros para a ver."));
      }, switching ? 450 : 0);
    },

    // undo: what the message's Undo button does; with one, it stays longer
    showToast(message, undo = null) {
      this.toast = message;
      this.toastAction = undo;
      clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => (this.toast = ""), undo ? 8000 : 3500);
    },

    async undoToast() {
      const undo = this.toastAction;
      this.toast = "";
      try {
        await undo();
      } catch (e) {
        this.showToast(this.t("Não deu para anular: {error}", { error: e.message }));
      }
    },

    // a company's own careers site needs no badge on its jobs: "Accenture" under Accenture says nothing new
    sourceIsCompany(job) {
      const source = this.normalize(this.sourceName(job.source));
      const company = this.normalize(job.company);
      return Boolean(company) && (company.includes(source) || source.includes(company));
    },

    normalize(text) {
      return (text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
    },

    sourceName(source) {
      if (SOURCE_NAMES[source]) return this.t(SOURCE_NAMES[source]);
      const value = source.split(":").slice(1).join(":") || source;
      const name = value.replace(/Group$/, "").replace(/_/g, " ");
      return name.charAt(0).toUpperCase() + name.slice(1);
    },

    scoreClass(score) {
      return score >= 70 ? "high" : score >= 45 ? "mid" : "low";
    },

    scoreTitle(job) {
      const parts = [this.t("Palavras-chave: {n}", { n: job.kw_score })];
      if (job.llm_score != null) parts.push(this.t("Avaliação IA: {n}", { n: job.llm_score }));
      return parts.join(" · ");
    },

    isNew(job) {
      if (job.status !== "nova" || !job.first_seen) return false;
      return Date.now() - new Date(job.first_seen).getTime() < 48 * 3600 * 1000;
    },

    relative(iso) {
      const diff = (Date.now() - new Date(iso).getTime()) / 1000;
      if (diff < 60) return this.t("agora mesmo");
      if (diff < 3600) return this.t("há {n} min", { n: Math.round(diff / 60) });
      if (diff < 86400) return this.t("há {n} h", { n: Math.round(diff / 3600) });
      const days = Math.round(diff / 86400);
      return days === 1 ? this.t("ontem") : this.t("há {n} dias", { n: days });
    },

    posted(job) {
      if (!job.posted_at) return this.t("data desconhecida");
      const days = Math.floor((Date.now() - new Date(job.posted_at + "T12:00:00").getTime()) / 86400000);
      if (days <= 0) return this.t("publicada hoje");
      if (days === 1) return this.t("publicada ontem");
      return this.t("publicada há {n} dias", { n: days });
    },

    workModel(value) {
      return WORK_MODELS[value] ? this.t(WORK_MODELS[value]) : value;
    },

    initials(company) {
      return (company || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
    },
  },

  mounted() {
    this.loadLanguage();
    this.load();
    const countries = this.loadCountries();
    try {
      this.pagesSeen = Date.parse(localStorage.getItem(PAGES_SEEN_KEY) || "") || 0;
    } catch {
      /* storage unavailable */
    }
    // ☰ Menu: a click anywhere (one of its items too) or Esc closes it; its own button stops the click
    document.addEventListener("click", () => (this.menuOpen = false));
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      this.menuOpen = false;
      if (this.bliss.open && !this.anyModal) this.closeBliss();
    });
    // the system went light or dark: the page follows it, until you choose one
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
      if (!localStorage.getItem("jobradar.theme")) this.theme = document.documentElement.dataset.theme = e.matches ? "dark" : "light";
    });
    const wide = window.matchMedia(WIDE);
    wide.addEventListener("change", () => (this.wide = wide.matches));
    // the open job left the list (you decided on it): the one that took its place opens; in another tab, the first
    this.$watch(() => [this.filtered, this.tab], ([now, tab], [before, was]) => {
      if (now.some((j) => j.uid === this.openUid)) return;
      const at = tab === was ? before.findIndex((j) => j.uid === this.openUid) : 0;
      this.openUid = (now[Math.min(Math.max(at, 0), now.length - 1)] || { uid: "" }).uid;
    });
    // motion: a ripple where a button is pressed; the tab line follows the tabs' sizes; a shadow once scrolled
    document.addEventListener("pointerdown", ripple, { passive: true });
    addEventListener("resize", () => this.updateInk(), { passive: true });
    addEventListener("scroll", () => (this.scrolled = scrollY > 140), { passive: true });
    if (window.ResizeObserver && this.$refs.tabsNav) {
      const seen = new ResizeObserver(() => this.updateInk());
      this.$refs.tabsNav.querySelectorAll("button").forEach((b) => seen.observe(b));
    }
    this.updateInk();
    // 📌 a job from the "Save to JobRadar" bookmark: on opening, or into this window if it was already open
    addEventListener("hashchange", () => this.addFromHash());
    // links straight to a screen: /#mercado, /#perfil
    if (location.hash.startsWith("#add=")) this.addFromHash();
    else if (location.hash === "#mercado") this.openMarket();
    else if (location.hash === "#perfil") this.openProfile();
    else this.checkWelcome(countries);
  },
})
  .component("chip-list", ChipList)
  .component("bliss-face", BlissFace)
  .component("count-up", CountUp)
  .mount("#app");
