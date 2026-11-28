JobRadar finds jobs in Portugal on many sites at once, for any job title and any level (internship, junior, mid-level, senior or lead), and scores each one against your profile.

**New in this version**
- **Factorial careers sites**: JobRadar now reads companies that publish their jobs on Factorial (`<company>.factorialhr.pt`), such as Peek Health. The place comes from each job's own page, because a card may name only a parish. `python -m jobradar discover` and **Follow company** look for companies there too.
- **Fixed**: a site that asks for a browser check now says so on **+ Add job**, instead of an error.
- **Fixed**: a watched page is watched once, with or without a final `/`; a link with a user name and password in it is refused; the progress bar waits for the watched pages.
- **Fixed**: a text Bliss was writing when the app closed now says it was interrupted, with **Another version**.

**From 1.6**
- **Watched careers pages**: for companies without a job platform the app can read, ☰ Menu → 👁 **Watched pages** takes the company's name and its careers page. Every search reads those pages again and tells you when a new line looks like a job title with your area or level words: in the sources line, in Bliss's summary and in the Windows notification. A page whose `robots.txt` forbids reading it, or that needs JavaScript to show its text, can't be watched, and the window says why.

**Android**: download `JobRadar-…-android.apk` below and open it.

**Windows**: download `JobRadar-…-windows-setup.exe` below and run it. If Windows says "Windows protected your PC", choose **More info → Run anyway**.

**macOS / Linux**: run this in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/FuzzyLaDuzzy/jobradar/main/install.sh | sh
```

New versions install over the old one and keep your data.
