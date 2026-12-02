JobRadar finds jobs in Portugal on many sites at once, for any job title and any level (internship, junior, mid-level, senior or lead), and scores each one against your profile.

**▶ [Try it in your browser](https://fuzzyladuzzy.github.io/porfolio/jobradar-demo/)**: the real interface with made-up jobs, nothing to install and nothing leaves the page.

**New in this version**
- **Practice interviews with Bliss**: 🎤 on any job (or ask Bliss) gives you five questions an interviewer would ask for that job, one at a time, read aloud when the voice is on. Answer by typing or by talking, and each answer gets a score from 1 to 5, what went well, what was missing and a stronger answer built only from your profile's facts. At the end, your average.
- **Save to JobRadar from any site**: + Add job has a 📌 button to drag to your bookmarks bar. On a job's page (LinkedIn, Indeed, a company's site), click it and the job opens in + Add job, filled in, for you to check. It is saved only when you press Add.
- **Bliss does what you ask**: "add Docker to my skills", "I applied to this one", "watch acme.pt/careers", "stop showing me Randstad". With ⚡ on, what you ask for happens at once with **Undo**; what Bliss only suggests waits for **Confirm**. 🔊 starts reading within about a second, and the 🔊 at the top reads every answer on its own.
- **Motion across the whole interface**: cards come in one after another, scores and counts roll up, a saved or discarded job leaves the way you sent it. Off when your system asks for reduced motion.
- **Fixed**: a title that offers two levels ("Consultant / Senior Consultant") is no longer cut as senior.
- **Fixed**: a new posting with the same company and title as one you applied to says so, with the date and how it went.
- **Fixed**: a source that never had jobs is a note in the sources window, not a warning.
- **Fixed**: Deloitte titles show "&" instead of `&amp;`; a watched page that can't be read says why (503, 403, a timeout, a browser check); a busy Gemini leaves the scoring for the next search instead of an error.

**From 1.7**
- **Factorial careers sites**: JobRadar reads companies that publish their jobs on Factorial (`<company>.factorialhr.pt`), such as Peek Health, and **Follow company** looks for companies there too.

**Android**: download `JobRadar-…-android.apk` below and open it.

**Windows**: download `JobRadar-…-windows-setup.exe` below and run it. If Windows says "Windows protected your PC", choose **More info → Run anyway**.

**macOS / Linux**: run this in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/FuzzyLaDuzzy/jobradar/main/install.sh | sh
```

New versions install over the old one and keep your data.
