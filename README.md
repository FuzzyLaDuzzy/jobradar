# JobRadar

[![tests](https://github.com/FuzzyLaDuzzy/jobradar/actions/workflows/tests.yml/badge.svg)](https://github.com/FuzzyLaDuzzy/jobradar/actions/workflows/tests.yml)

A local app for anyone looking for a job in Portugal or in another euro country in Europe (Spain, France, Germany, Italy, the Netherlands, Belgium, Ireland, Austria, Luxembourg, Finland), whatever the job and whatever the level: an internship, a first junior job, a mid-level or senior role, or a lead or manager position. It finds jobs in your area across job boards and company careers sites, keeps the ones that match the job titles and levels you want, scores each one against your profile, and helps you track your applications. It runs on your own computer, in Portuguese or English.

**Any job, any level.** In 👤 Profile, pick one or more levels (Internship, Junior, Mid-level, Senior, Lead, or all of them for any level) and the job titles you're after, such as "Backend Engineer", "Data Analyst" or "Product Manager". The filters, the score, the searches and the AI's messages all follow them. The field is yours too: the example settings are for IT, and for another field you change the title words in 👤 Profile and the excluded words in ⚙ Settings (a few sources, such as ITJobs, only list IT jobs).

![JobRadar](docs/screenshot.png)

**▶ [Try it in your browser](https://fuzzyladuzzy.github.io/porfolio/jobradar-demo/)**: the real interface with made-up jobs, nothing to install. The AI's answers there are pre-written and nothing leaves the page ([`demo/`](demo/README.md)).

## Where it looks

Out of the box ([`config.example.yaml`](config.example.yaml)) it reads these job boards and companies. Each one has been checked against its real site; add any other company on the same platforms in a few lines (see [Find the companies in your area](#find-the-companies-in-your-area)).

| Job boards | How |
|---|---|
| **ITJobs.pt** | Official API (free key) |
| **Landing.jobs** | Official feed |
| **Net-Empregos** | Official RSS feed |
| **Sapo Emprego** (every field, in the districts of your area) | Its search pages |
| **Randstad** (incl. Randstad Digital) | Official RSS feed |
| **Sysmatch** | Its jobs page |
| **Workable** (every company on Workable, searched in your area) | Public job search |
| **SmartRecruiters** (every company on SmartRecruiters, searched in your area) | Public job search |
| **Work in Braga** (InvestBraga's job board, where companies post themselves) | Its jobs page |
| **IEFP** (professional internships of the public employment service, in your area's municipality) | Public search form |

| Company | Platform |
|---|---|
| **Bosch** | SmartRecruiters |
| **Continental** | SmartRecruiters |
| **Farfetch** | Lever |
| **Accenture** | Workday |
| **Aptiv** | Workday |
| **Deloitte** | SAP SuccessFactors |
| **EY** | SAP SuccessFactors (sitemap) |
| **Fujitsu** | SAP SuccessFactors (sitemap) |
| **Uphold** | BambooHR |
| **Mercedes-Benz.io** | Recruitee |
| **Edigma** | Zoho Recruit |
| **Eurotux** | Its jobs page |
| **Balanças Marques** and **SDILAB** (same group) | Their jobs page |
| **Nutrium** | Teamtailor |
| **Coverflex** | Teamtailor |
| **Bloq.it** | Teamtailor |
| **Peek Health** | Factorial |
| **Devoteam** | SmartRecruiters |
| **Jscrambler** | SmartRecruiters |
| **Ubiwhere** | SmartRecruiters |
| **Tonic App** | SmartRecruiters |
| **Euronext** | Workday |
| **HUUB** | Recruitee |
| **Infraspeak** | Teamtailor |
| **Celfocus** | Teamtailor |
| **Critical TechWorks** | Teamtailor |
| **Feedzai** | Greenhouse |
| **Sword Health** | Greenhouse |
| **Cloudflare** | Greenhouse |
| **Jumia** | Greenhouse |
| **Blip** | Greenhouse |
| **Kaizen Gaming** | Greenhouse |
| **Sensei** | Greenhouse |
| **Critical Software** | Breezy HR |
| **Cegid** (Primavera) | SmartRecruiters |

When the same job shows up on two of them (a company's own page and ITJobs, say), it's one card with a link to each.

LinkedIn, Indeed and Glassdoor are left out on purpose (see [Limitations](#limitations)).

## Outside Portugal

Pick your country on the welcome screen or in 👤 Profile (`search.country` in `config.yaml`: `pt`, `es`, `fr`, `de`, `it`, `nl`, `be`, `ie`, `at`, `lu` or `fi`), then write your area, for example `[madrid]` or `[berlin]`.

- **What works there:** the Workable and SmartRecruiters job searches (every company on them, searched in your area) and the companies you follow on any platform (SmartRecruiters, Lever, Workday, SuccessFactors, Greenhouse, Teamtailor, Recruitee…). Follow the companies of your city with **＋ Follow company**.
- **What is switched off:** the Portuguese job boards (ITJobs, Landing.jobs, Net-Empregos, Sapo Emprego, Randstad, Sysmatch, Work in Braga, IEFP) and the careers pages of Eurotux and Balanças Marques. They aren't read, the sources window says so, and their jobs leave the lists (unless you saved them or applied). They come back if you choose Portugal again.
- **Remote jobs:** with "also accept fully remote jobs" on, a remote job counts when it names your country or Europe ("Remote - Europe", "EMEA").
- **Salaries:** a yearly amount is shown per month over 12 payments (14 in Portugal).
- **Limits:** there are no national job boards for the other countries yet; the interface is in Portuguese or English, and so are the level words ("junior", "internship"); salaries are read in euros only.
- **An older `config.yaml`:** if your SmartRecruiters companies have `country: pt`, delete those lines, or they keep being searched in Portugal.

## What it does

- **Reads many sources** through the public APIs and feeds that the sites themselves publish:
  - **ITJobs.pt**, the main Portuguese IT job board (free read-only key)
  - **Landing.jobs**, **Net-Empregos** and **Randstad**, through their official feeds
  - **Sysmatch**, **Work in Braga**, **Eurotux** and **Balanças Marques** (with SDILAB), from their jobs pages
  - **IEFP**'s professional internships (estágios profissionais) in your area's municipality, from its public search; IEFP shows the employer only to the candidates
  - **Workable**'s and **SmartRecruiters**' public job searches, in your area: every company that hires through them, even the ones you've never heard of
  - **Company careers sites** on SmartRecruiters, Lever, Workday, SAP SuccessFactors, BambooHR, Recruitee, Zoho Recruit, Teamtailor, Factorial and Greenhouse, from companies all over Portugal (Bosch, Farfetch, Accenture, Deloitte, Devoteam, Feedzai, Sword Health, Cloudflare, Celfocus… or any company you add); each keeps only the jobs in your area
- **Filters** by your area, the kind of job (words the title must have, or the job titles you're after), your level (internship, junior, mid-level, senior or lead: any mix of them, or any level), excluded words and companies, job age and typical scam signs. When a source doesn't say where the job is, it looks for the city in the description; when the title names a city outside your area ("Lisbon Based", "Relocate to…"), the title wins.
- **Scores each job from 0 to 100** from keywords (your level, your job titles, area, your skills and interests), with a penalty for jobs that ask for more years than your level (3+ for internships and junior jobs). With an AI key, an LLM also scores each new job against your profile and writes one sentence on why.
- **Your profile from your CV** (👤): drop your CV (PDF) and the AI fills in your name, contacts, skills, education, projects, experience and the jobs you're after; check and fix anything before saving, or fill it in by hand. Everything lands in `config.yaml`, which the score, the messages and the interview prep use.
- **Writes a draft application message** (✉) in the posting's language, using only the facts in your profile, and honest about what you're missing.
- **Prepares you for the interview** (🎯): what the job is looking for, likely technical and behavioural questions with hints from your profile, your gaps against the posting, and questions to ask the company.
- **Tailors your CV to each job** (🧩): which of your skills and projects to put first for that job, what it asks for that your profile doesn't show, and words from the posting worth using.
- **Follows a company in one click** (＋): on a job from a job board, **＋ Follow company** looks for that company's careers site on ten platforms and, if JobRadar can read it, adds it to your sources, so its jobs come straight from the company with the full description.
- **Goes through the new jobs one at a time** (⚡ Quick triage): best fit first, with the AI's reason and the description; → saves, ← discards, ↓ skips, C marks it applied and Z undoes. On a phone, swipe the job right or left. Each decision also teaches the AI scoring what you like. The ★ Saved tab has the same for the saved jobs that are still open, and one button takes out the ones that closed.
- **Shows what the jobs ask for** (📊 Market): the skills most asked for in the jobs it found, and which ones your profile already has, so you know what to learn next.
- **Shows the salary** (💶) when the posting states one, and filters by it (per month; a yearly amount counts over 14 payments).
- **Shows what the filters cut** (✂ Cut): every job the last search read and left out, with the reason, so a good job cut by mistake can still be saved; saving one offers the filter change that would have kept it, in one click.
- **Warns when a source looks broken**: an error, or no jobs, in its last 3 searches (sites change their pages), or never a single job (maybe none in your area).
- **Learns from your choices**: the AI score gets the jobs you applied to or saved, and the ones you discarded, as examples.
- **Tracks your applications**: mark jobs as saved, applied (with the date) or discarded, and keep notes apart from the description. Jobs you find elsewhere (LinkedIn, a friend…) can be added by hand.
- **Asks why you discard a job**: one tap (too many years, kind of work, company, pay or place; `1`–`5` in the triage), or ignore it. The AI reads the reason when it scores the next jobs, so "too many years" doesn't read as "no Python", and the app suggests the filter that follows: a limit of years, a word to cut from titles, or a company to hide. Nothing changes until you press it.
- **Uses a big screen**: from 1600 px wide, the list is on the left and the open job on the right, with its description, notes and buttons; decide on it and the next one opens. On a 1440p monitor everything is also larger.
- **Follows them up**: an application moves on to interview, offer or rejected, and the Applied tab sums up how they went. 📈 **Statistics** there says how far they got (an interview counts even if a rejection came later), how long an answer takes, how many you sent each week and which sites and companies answer. After 7 days with no reply, the card reminds you and the AI writes a short follow-up email. A job the company takes down and posts again keeps your status and notes.
- **Adds a job from its link**: paste it in **+ Add job** and **Read from link** fills in the title, company, place, date and description (not LinkedIn, Indeed or Glassdoor).
- **Exports to CSV** (⬇): your applications, saved and discarded jobs and notes, in a sheet for Excel.
- **Spots jobs that closed**: when a job disappears from its source, it's marked as no longer published. When a source can't be read for two days, its jobs say since when nobody knows ("Not confirmed since 15/11").
- **Watches careers pages**: for companies with no job platform the app can read, ☰ Menu → 👁 **Watched pages** takes a name and the page's address. Every search reads those pages again and keeps their text; when a new line has one of your area or level words ("Junior Backend Developer"), the page is marked as changed, Bliss mentions it and the Windows notification counts it. A new date or testimonial is recorded without a warning. Pages that the site's `robots.txt` forbids, or that need JavaScript to show their text, can't be watched, and the window says why.
- **Português or English**: ☰ Menu → 🌐 changes the whole app, the error messages and what the AI writes for you.
- **Light or dark, in five sets of colours**: ☰ Menu → ☾/☀ (until you choose, it follows your system) and the five discs under it: Midnight, Phosphor, Atlantic, Vineyard and Granite. Each browser remembers its own.
- **LinkedIn and Indeed alerts by email**: those sites don't let programs read them, but they send you job alerts. Connect your Gmail with an app password in 🔑 Keys and JobRadar reads those alerts, read-only (it never opens LinkedIn or Indeed, and never changes your mailbox). It only takes emails that really come from them (the exact sender, signed as Gmail checks), and each job goes through the same filters and score as the rest; alerts older than 30 days drop off.
- **📬 Replies from the companies**: with Gmail connected (the same app password), the 📬 tab shows each application as a chat with the company's emails, also the ones you sent outside JobRadar, and says where it stands: under review, waiting for you (an interview, a question), rejected, or no reply for 30 days. When an email clearly says it's a rejection or an interview invite for that job, **Update n statuses** changes them in one click; an email it can't place waits in **To confirm**. It reads the headers of the last days on every search (90 the first time) and opens only the emails that may be about an application: it never sends, deletes or marks anything as read. Only emails Gmail verified can add an application, and their text is shown as plain text.
- **Reply from the same chat**: write the answer, or type just an idea ("Friday at 3 pm") and let the AI write it in the email's language; **Rewrite in Portuguese** (or English) turns that same text into the other one. **Keep in drafts** leaves it in Gmail's drafts, inside that conversation, and you check it and send it from there. The AI leaves days, salary and anything else you haven't said in [square brackets], and the box reminds you to fill them in.
- **What the AI sees of your emails**: nothing, until you press **Write with AI**, and then only the email you are answering. For a follow-up it gets just the dates and whether the company asked you something or wrote about an interview. Bliss never sees them.
- **Bliss, the assistant**: the button in the corner opens a chat beside the list (the whole screen on a phone). Ask about your search and the app ("why do I have so few new jobs?", "which jobs should I look at first?"), or say what you're after ("I want a software engineer job in Braga"): Bliss shows the jobs you already have that fit and proposes changing the search. Tell Bliss what to do and it does it: "add Docker to my skills", "I applied to this one", "save this job: <link>", "watch acme.pt/careers", "stop showing me Randstad". With ⚡ on (the default), what you clearly ask for happens at once and each change has **Undo**; what Bliss only suggests, or a request that could mean something else, waits for **Confirm**. With ⚡ off, everything waits for Confirm. Links are only opened if you wrote them in the chat yourself, never ones from a job's text. Ask for a cover letter, an application message, a follow-up email, interview prep or CV adjustments and Bliss writes it in the chat, with **Copy** and **Another version**. When you open it, it sums up what changed since last time: new jobs, and applications that just reached 7 days with no reply. 🔊 reads an answer aloud with Gemini's voice, starting within about a second as the audio arrives, and Bliss moves its mouth while it talks; the 🔊 at the top reads every answer aloud on its own. Ask what the ads say ("which jobs offer training?", "which ask for Docker but not Angular?") and Bliss searches the text of all of them, by words and by meaning, and shows the sentences it found, copied from the ad. Bliss answers from a summary of your data (your profile, the jobs, the passages of the ads closest to your question, the sources and what was cut, never your notes or contact details); JobRadar keeps the conversation only on your device, and what the AI needs to answer goes to Gemini or Claude. With the Gemini key and AI scoring on, the text of the ads and your questions also go to Gemini's embeddings, for the search by meaning. It needs the Gemini key, or the Claude key to write and the Gemini key for the voice.
- **Practice interviews with Bliss**: 🎤 Practice interview on any job (or ask Bliss: "give me a practice interview for the Bosch job") asks five questions an interviewer would ask for that job, one at a time and read aloud when the voice is on. Answer by typing or by talking (🎤, the browser's speech recognition), and after each answer you get a score from 1 to 5, what went well, what was missing and a stronger answer built only from your profile's facts. At the end, your average.
- **Save to JobRadar from any site**: + Add job has a 📌 button to drag to your bookmarks bar. On a job's page on LinkedIn, Indeed or a company's site, click it and the job opens in + Add job, filled in (the page's schema.org JobPosting first, then the page itself; text you selected becomes the description), for you to check and add. The job travels in the address after #, which browsers never send to any server, and it is saved only when you press Add.

<p>
  <img src="docs/profile.png" alt="Your profile, filled in from a CV" width="49%">
  <img src="docs/market.png" alt="What the jobs ask for" width="49%">
</p>

<sub>Screenshots of the live demo: the profile, the companies and the jobs are made up.</sub>

## Install and run

**Windows, no Python needed**: download **`JobRadar-…-windows-setup.exe`** from the [latest release](https://github.com/FuzzyLaDuzzy/jobradar/releases/latest) and run it. It brings its own Python, installs for your user only (no administrator), adds JobRadar to the Start menu and can open it when you sign in and search for jobs at 9:00 and 21:00. The installer isn't code-signed yet, so Windows may say "Windows protected your PC": choose **More info → Run anyway**. Your data stays in `%LOCALAPPDATA%\JobRadar`, also when you uninstall.

**Windows, with Python**: paste this line in PowerShell (Start menu → type "PowerShell"):

```powershell
irm https://raw.githubusercontent.com/FuzzyLaDuzzy/jobradar/main/install.ps1 | iex
```

It finds Python 3.10+ (or offers to install it with winget), puts JobRadar in `%LOCALAPPDATA%\JobRadar` with its own environment, adds it to the Start menu and asks whether to open it when you sign in and to search for jobs every day at 9:00 and 21:00. Then it opens the app.

**macOS / Linux** (with Python 3.10+):

```bash
curl -fsSL https://raw.githubusercontent.com/FuzzyLaDuzzy/jobradar/main/install.sh | sh
```

It installs into `~/.local/share/jobradar`, adds a `jobradar` command and asks whether to add the daily searches to cron.

**To update**, run the same line again: your `config.yaml`, keys, jobs and backups are kept. Want to read the installer first? [install.ps1](install.ps1), [install.sh](install.sh).

### By hand

You need Python 3.10 or later.

**Windows (PowerShell):**

```powershell
git clone https://github.com/FuzzyLaDuzzy/jobradar.git
cd jobradar
python -m venv .venv
.venv\Scripts\Activate.ps1          # if this fails: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
Copy-Item .env.example .env         # then fill in the keys you have (all optional)
python -m jobradar                  # opens http://127.0.0.1:8000
```

**macOS / Linux:**

```bash
git clone https://github.com/FuzzyLaDuzzy/jobradar.git
cd jobradar
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m jobradar
```

The first run creates `config.yaml` from [`config.example.yaml`](config.example.yaml). That file is yours: git ignores it, so updating JobRadar never touches your settings. The 👤 Profile screen opens by itself: drop your CV or fill it in, set your area, the job titles and the levels you want, save, then press **Find jobs**. Until you choose levels, JobRadar looks for internships and junior jobs, as it always has. The first search takes about a minute, because JobRadar reads the full description of every job that passes the first filter.

## Set it up for you

The 👤 Profile screen covers what most people need: who you are, what you know, the kind of job (title words and the job titles you're after), the area and the levels. It only rewrites the values you changed, so the comments and the rest of `config.yaml` stay as they were. Everything else, and the same settings in full, are in `config.yaml`, which you can also edit in ☰ Menu → ⚙ Settings.

| Setting | What it does |
|---|---|
| `language` | `pt` or `en` (the same as ☰ Menu → 🌐) |
| `search.locations_primary` | Your main place(s). Company sites are searched for these, and jobs there get more points. Add the English name when there is one: `[lisboa, lisbon]` |
| `search.locations` | Every place you accept, e.g. `[lisboa, lisbon, oeiras, amadora, sintra]`. Include your district so ITJobs finds it |
| `search.allow_remote` | `true` to also accept fully remote jobs in Portugal |
| `search.title_keywords` | The kind of job: the title must contain one of these words. The example is for IT; empty list = any job |
| `search.levels` | Your level (👤 Profile → Level): any of `internship`, `junior`, `mid`, `senior`, `lead`, e.g. `[senior]` or `[mid, senior]`; all of them = any level. A job whose title, contract or level names only other levels is skipped, one that names yours gets points, and ITJobs searches for it |
| `search.roles` | Job titles you're after, e.g. `[backend engineer]`: a title with every word of one gets points, counts as your kind of job, and ITJobs searches for it |
| `search.junior_keywords` / `exclude_title_keywords` | Without `levels` (configs from before it), these set the level as they always did: words that mark a junior job (they add points), and title words to skip (senior, lead…). With `levels`, only the words in them that aren't level words still count |
| `search.exclude_keywords` / `exclude_companies` | Jobs and companies to ignore |
| `search.max_age_days` | Skip jobs older than this |
| `search.max_years` | The most years of experience a job can ask for (👤 Profile); one that asks for more goes to ✂ Cut. `0`, or no line, is no limit |
| `profile` | Your summary, skills and interests (for the score), plus your name, signature, education, projects, experience and other facts the AI may use in messages (the 👤 screen fills these in) |
| `sources` | Where to look (see below) |

Your area is written only once: ITJobs, Workday and SuccessFactors take it from `search`, unless an entry sets its own (`locations` with ITJobs district ids, `search` on Workday, `location` on SuccessFactors).

### Keys (`.env`)

The first time you open JobRadar, a welcome screen lets you pick the language and a light or dark theme, explains how to get each key and saves the ones you paste to `.env` (they never leave your computer, and the app never shows them again). You can come back to it with ⚙ → 🔑 API keys, or edit `.env` yourself.

![Welcome screen](docs/welcome.png)

| Variable | What for | Where |
|---|---|---|
| `ITJOBS_API_KEY` | The ITJobs.pt source | Free at <https://www.itjobs.pt/api> (sent by email) |
| `GEMINI_API_KEY` | Free AI: scores each job, writes messages and interview notes | <https://aistudio.google.com/apikey> |
| `ANTHROPIC_API_KEY` | The same with Claude, paid (`scoring.llm.provider: anthropic`) | <https://console.anthropic.com> |

Without keys, every source except ITJobs works, and scores use keywords only. With Gemini, JobRadar scores and writes with `gemini-3.5-flash-lite` by default; pick another model in **⚙ Settings → AI model** (the list is the one Google offers your key, newest first), or Claude (Anthropic: Haiku 5.5 scores, Opus 5.5 writes). If a bigger Gemini model is busy, messages switch to the light one. The free Gemini tier has rate limits: jobs it couldn't score are scored on the next refresh. Read Google's terms for how free-tier requests may be used in your region. Always review what the AI writes before sending it.

### Find the companies in your area

The quickest way is in the app: on a job from ITJobs, Landing.jobs or Net-Empregos, press **＋ Follow company**. From the terminal, to look up many at once:

```bash
python -m jobradar discover                         # companies already seen in your area
python -m jobradar discover "Company A" "Company B" # plus these names
```

It takes the companies that already showed up with jobs in your area (plus any names you give), checks eleven careers platforms with public pages (BambooHR, Lever, SmartRecruiters, Greenhouse, Workable, Ashby, Recruitee, Personio, Breezy, Teamtailor, Factorial), says whether the answer mentions your place, and prints the lines to add to `config.yaml`. Watch out for short names: they may match another company with the same name.

To add a company by hand, open one of its job pages and look at the domain of the apply link:

| Platform | Its identifier | In `config.yaml` |
|---|---|---|
| SmartRecruiters | `jobs.smartrecruiters.com/<id>` (case matters) | `- company: BoschGroup`<br>`  country: pt` |
| Lever | `jobs.lever.co/<site>` | `- site: farfetch` |
| Workday | the careers page, `*.myworkdayjobs.com/<Site>` | `- name: Accenture`<br>`  url: https://accenture.wd103.myworkdayjobs.com/AccentureCareers` |
| SAP SuccessFactors | sites like `jobs.<company>...` with a `/search/` page; if the search only works in a browser, `sitemap: true` reads the jobs from `sitemap.xml` | `- name: Deloitte`<br>`  url: https://jobs.deloitte.pt` |
| BambooHR | `<site>.bamboohr.com/careers` | `- name: Uphold`<br>`  site: uphold` |
| Recruitee | `<company>.recruitee.com` (the apply links say which) | `- company: mbio`<br>`  name: Mercedes-Benz.io` |
| Zoho Recruit | careers pages ending in `/jobs/Careers` | `- name: Edigma`<br>`  url: https://careers.edigma.com/jobs/Careers` |
| Teamtailor | `<company>.teamtailor.com`; a site on its own domain also works (`url:`) | `- company: nutrium`<br>`  name: Nutrium` |
| Factorial | `<company>.factorialhr.pt`; another domain also works (`url:`). Factorial shows no dates, so the age filter can't apply | `- company: peekhealth`<br>`  name: Peek Health` |
| Greenhouse | `job-boards.greenhouse.io/<company>` | `- company: swordhealth`<br>`  name: Sword Health` |
| Breezy HR | `<company>.breezy.hr` | `- company: critical-software`<br>`  name: Critical Software` |

## Run it automatically

`python -m jobradar refresh` runs a search without the interface and prints a summary per source. Net-Empregos only keeps about 24 hours of jobs, so it pays to refresh every day. Each `refresh` first saves a **backup** of the database to `backups/jobradar-YYYY-MM-DD.db` and keeps the last 7. To restore one, close the app and copy it over `jobradar.db`.

**macOS / Linux (cron)**, every day at 9:00 and 21:00:

```cron
0 9,21 * * *  cd /path/to/jobradar && .venv/bin/python -m jobradar refresh >> jobradar.log 2>&1
```

**Windows (Task Scheduler)**, from the project folder in PowerShell:

```powershell
$python = (Resolve-Path .venv\Scripts\pythonw.exe).Path
$action = New-ScheduledTaskAction -Execute $python -Argument "-m jobradar refresh" -WorkingDirectory (Get-Location).Path
$triggers = @((New-ScheduledTaskTrigger -Daily -At 9am), (New-ScheduledTaskTrigger -Daily -At 9pm))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable   # runs on boot if the PC was off
Register-ScheduledTask -TaskName "JobRadar refresh" -Action $action -Trigger $triggers -Settings $settings
```

To open JobRadar when you sign in to Windows, add a shortcut to the Startup folder:

```powershell
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Startup'))\JobRadar.lnk")
$shortcut.TargetPath = (Resolve-Path .venv\Scripts\pythonw.exe).Path
$shortcut.Arguments = "-m jobradar"
$shortcut.WorkingDirectory = (Get-Location).Path
$shortcut.IconLocation = (Resolve-Path jobradar\static\icon.ico).Path
$shortcut.Save()
```

On Windows, JobRadar also:

- opens in a window of its own (Brave, Edge or Chrome in app mode), and if it's already running, only opens the window;
- shows a notification with the best new jobs when a `refresh` finds any (clicking it opens JobRadar). The name and icon are registered for your user only, in `HKCU\Software\Classes\AppUserModelId\JobRadar`;
- writes to `jobradar.log` when started without a console (`pythonw`).

To undo: `Unregister-ScheduledTask -TaskName "JobRadar refresh"`, and delete `JobRadar.lnk` from `shell:startup`.

## On your phone (Android)

JobRadar also runs on an Android phone by itself, with no computer: the app carries Python and the same `jobradar` code, runs its server on the phone and shows it in its own window. Your keys, settings and jobs stay in the app's private storage, and out of Google's cloud backups.

**Install:** download **`JobRadar-…-android.apk`** from the [latest release](https://github.com/FuzzyLaDuzzy/jobradar/releases/latest) on your phone and open it (Android asks once to allow installs from your browser or Files). Each release has the computer installers too.

**Set it up:** the welcome screen asks for the keys, and 👤 **Profile** reads your CV. To bring everything from your computer at once, paste your `config.yaml` into ⚙. The phone keeps its own list: statuses and notes don't sync with the computer.

**Not on the phone yet:** scheduled searches and notifications (press **Find jobs**), ⬇ **Export CSV**, and Claude (the phone has Gemini only).

**How it's built** (`android/`, `.github/workflows/apps.yml`): python-for-android's webview bootstrap, built with buildozer on GitHub Actions, for `arm64-v8a` (phones) and `x86_64` (an emulator that installs the APK and checks that the app starts, its page loads, other apps are refused and its own window gets in). Any other app on a phone can reach `127.0.0.1`, so there the API answers only the app's own window, which gets a key made at each start as an HttpOnly cookie. With `ANDROID_KEYSTORE_BASE64` and `ANDROID_KEYSTORE_PASSWORD` in the repository's secrets, the builds are release APKs signed with that key, so each new version installs over the last one; without them (in a fork, say) they are debug builds. A `v` tag (`git tag v1.1.0` and `git push origin v1.1.0`) publishes a release with that version: the APK, the Windows installer (`windows/`: PyInstaller and Inno Setup, installed silently and opened by the same workflow) and the one-line installers, once the APK passed the emulator and the installer ran; its text is `.github/release-notes.md`.

## Tests

```bash
python -m pytest
```

The tests fake every API's answers, so they run without internet or keys.

## Project structure

```
jobradar/
  sources/          one connector per platform or job board
  filters.py        area, level, kind of job, exclusions, scams, years of experience asked
  levels.py         the levels and job titles you're after: their words, and what each one keeps and scores
  scoring.py        keyword score + optional AI score (Gemini or Claude)
  message.py        application message and interview notes
  bliss.py          Bliss, the assistant: a summary of your data, one AI call per message, the actions it may take
  search.py         the search in the text of the ads, for Bliss: passages, words, meaning (embeddings), skills
  profile.py        the 👤 Profile screen: its fields, where they go in config.yaml, reading a CV with the AI
  skills.py         the 📊 Market screen: the skills the jobs ask for most
  i18n.py           Português / English
  refresh.py        runs every source, filters, scores and stores; one failing source doesn't stop the rest
  discover.py       finds the careers sites of companies in your area
  watch.py          watched careers pages: their visible lines, the new ones, and whether they have your words
  db.py             SQLite: jobs, status, notes, history
  app.py            FastAPI
  static/           the interface (Vue 3, no build step)
android/            the Android app: buildozer.spec, main.py (starts the server on the phone), the CV's file chooser
windows/            the Windows installer: start.py (JobRadar.exe), JobRadar.iss (Inno Setup)
config.example.yaml the starting configuration
tests/              pytest
```

## Limitations

- **LinkedIn, Indeed and Glassdoor are left out on purpose:** they block automated access and their terms forbid scraping. Use their own job alerts, and add the jobs you like with **+ Add job**.
- Most job boards are Portuguese: in another country only the Workable and SmartRecruiters searches and the companies you follow are read (see [Outside Portugal](#outside-portugal)).
- JobRadar only reads what each site allows in its `robots.txt` and never gets around bot protection. Some sites (for example IEFP) can't be read for that reason.
- The Workday endpoint is the one its careers pages use, but it has no official documentation and may change.
- If a source fails (network, an API change), the others carry on: the sources line at the top shows ⚠, and the error is in the sources window.

## License

[MIT](LICENSE) © 2026 Flávio Silva
