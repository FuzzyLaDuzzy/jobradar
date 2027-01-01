JobRadar finds jobs in Portugal or in another euro country, on many sites at once, for any job title and any level (internship, junior, mid-level, senior or lead), and scores each one against your profile.

**▶ [Try it in your browser](https://fuzzyladuzzy.github.io/porfolio/jobradar-demo/)**: the real interface with made-up jobs, nothing to install and nothing leaves the page.

**New in this version**
- **Say why you discard a job**: one tap (too many years, kind of work, company, pay or place; `1`–`5` in the ⚡ triage), or ignore the question. The AI reads the reason when it scores the next jobs, and the app suggests the filter that follows: a limit of years, a word to cut from titles, or a company to hide. Nothing changes until you press it, and there's an Undo.
- **Made for big screens too**: from 1600 px wide, the list is on the left and the open job on the right, with its description, notes and buttons; decide on it and the next one opens. On a 1440p monitor everything is also larger.

**Fixed**
- **LinkedIn alerts by email**: when an alert opened with a greeting, its first job was lost, and a job already on your list could disappear. In a month of real alerts, that was 105 of 114 emails; JobRadar now keeps almost twice as many jobs from them.
- The years of experience on a card are the ones the job asks for, not the smaller number it asks for a single tool.

**From 1.11 to 1.15**
- **Ask Bliss what the ads say**: "which jobs offer training?", "which ask for Docker but not Angular?". Bliss searches the text of every ad, by words and by meaning, and shows the sentences it found, copied from the ad. The search by meaning needs the Gemini key with AI scoring on, and sends the ads' text and your question to Gemini.
- **📈 Statistics of your applications**: in the Applied tab, how far each one got, how long companies take to answer, how many you send per week and which sites answer you.
- **⚡ Triage for the jobs you saved**: in the Saved tab, go through them one by one and keep, apply or discard.
- **"Not confirmed since…"**: when a site can't be read for more than 2 days, its jobs say so instead of looking open.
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
