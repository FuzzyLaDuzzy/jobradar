JobRadar finds jobs in Portugal or in another euro country, on many sites at once, for any job title and any level (internship, junior, mid-level, senior or lead), and scores each one against your profile.

**▶ [Try it in your browser](https://fuzzyladuzzy.github.io/porfolio/jobradar-demo/)**: the real interface with made-up jobs, nothing to install and nothing leaves the page.

**New in this version**
- **Ask Bliss what the ads say**: "which jobs offer training?", "which ask for Docker but not Angular?". Bliss searches the text of every ad, by words and by meaning, and shows the sentences it found, copied from the ad. The search by meaning needs the Gemini key with AI scoring on, and sends the ads' text and your question to Gemini.
- **📈 Statistics of your applications**: in the Applied tab, how far each one got (sent, answered, interview, offer), how long companies take to answer, how many you send per week and which sites answer you.
- **⚡ Triage for the jobs you saved**: in the Saved tab, go through them one by one and keep, apply or discard. The ones no longer published get their own line, to take out all at once.
- **"Not confirmed since…"**: when a site can't be read for more than 2 days, its jobs say so instead of looking open.
- **A new look**: Midnight radar, light and dark, with one colour for each status.
- **Bliss is stricter about acting on its own**: a change skips **Confirm** only when your own message names one job, one change and where to make it.

**Fixed**
- Two requests at the same moment could get each other's job, or "Job not found". It had been there since the first version.
- The years of experience a job asks for are read in more ways ("at least 5 years", "from 1 to 6 years", "Mid-level (6+ years)").
- A job published twice, the second time as "(Hybrid @ Braga)", is one card.

**From 1.11 to 1.14**
- **Reply to a company from the 📬 Replies tab**: write the answer, or type just an idea and let the AI write it in the email's language. It waits in your Gmail's drafts and you send it from there, because JobRadar never sends an email. The AI sees only the email you are answering, and only when you press **Write with AI**.
- **Follow-ups that know you've been talking**: when you were the last one to write, the follow-up email reminds the company of your answer instead of the day you applied.
- **A limit on years of experience**: in 👤 Profile, set the most years a job can ask for; a job that asks for more goes to **✂ Cut**. It's off until you set it.
- **Less waiting in New**: a new job you didn't save, apply to or discard within 2 weeks waits behind its own line. **Show** brings them back.
- **📬 Replies from the companies**: connect Gmail (an app password) and each application becomes a chat with the company's emails, also the ones you made outside JobRadar: under review, waiting for you, rejected or no reply yet. It never sends, deletes or marks anything as read, and Bliss never sees your emails.
- **LinkedIn and Indeed alerts by email**: the job alerts they send you become two sources, with the same filters and score as the rest.

**Android**: download `JobRadar-…-android.apk` below and open it.

**Windows**: download `JobRadar-…-windows-setup.exe` below and run it. If Windows says "Windows protected your PC", choose **More info → Run anyway**.

**macOS / Linux**: run this in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/FuzzyLaDuzzy/jobradar/main/install.sh | sh
```

New versions install over the old one and keep your data.
