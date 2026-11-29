# JobRadar's live demo

JobRadar's real interface (`jobradar/static`) running with no server: `demo.js` answers every `/api/` request
in the browser, from the sample data in `fixtures.js`. The portfolio serves it at
<https://fuzzyladuzzy.github.io/porfolio/jobradar-demo/>.

- **Made up**: every company, job and person in `fixtures.js` is fictional (Alex Martins is not a real person).
- **No AI**: the messages, cover letters, interview questions, feedback and Bliss's answers are written by small
  scripts in `demo.js`, from the job and the profile. Bliss understands a handful of requests; anything else gets
  a list of things to try.
- **Nothing leaves the page**: no request reaches a server, links aren't opened, CVs aren't read and keys aren't
  kept. A reload starts over.

## Build it

```
python demo/build.py ../porfolio/public/jobradar-demo
```

It copies `jobradar/static`, makes its paths relative (so it works from any folder), adds the demo bar and loads
`fixtures.js` and `demo.js` before `app.js`. Build it again after changing the interface; `tests/test_demo.py` fails
when the interface calls a route the demo doesn't answer.
