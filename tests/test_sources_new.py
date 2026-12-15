"""Recruitee (Mercedes-Benz.io), Zoho Recruit (Edigma), Eurotux, Teamtailor (Nutrium), Balanças Marques (with SDILAB),
Workable (search by place), Work in Braga, IEFP (internships), Greenhouse (Sword Health), Sapo Emprego and
Breezy (Critical Software) and Factorial (Forte Store, Peek Health), from real answers cut down to a few fields."""

import html
import json

import httpx
import pytest

from jobradar.sources import (balancasmarques, breezy, eurotux, factorial, greenhouse, iefp, recruitee, sapo, smartrecruiters, teamtailor,
                              with_area, workable, workinbraga, zohorecruit)

# --- Recruitee ---------------------------------------------------------------

MBIO_OFFER = {
    "id": 2802906, "slug": "analytics-engineer-fmx", "title": "Analytics Engineer (f/m/x)",
    "company_name": "Mercedes-Benz.io GmbH", "location": "Hybrid, Lisboa, Portugal", "city": "Hybrid",
    "careers_url": "https://mbio.recruitee.com/o/analytics-engineer-fmx",
    "published_at": "2026-10-29 17:15:54 UTC", "created_at": "2026-10-29 17:01:49 UTC",
    "employment_type_code": "fulltime_permanent", "experience_code": "mid_level",
    "remote": False, "hybrid": True, "on_site": False,
    "description": "<p><strong>HEY THERE!</strong><br>We are Mercedes-Benz.io.</p>",
    "requirements": "<ul><li>SQL and dbt</li></ul>",
    # one job, two places: the `location` above only names Lisboa
    "locations": [{"city": "Hybrid", "state": "Lisboa", "country": "Portugal"},
                  {"city": "Hybrid", "state": "Braga", "country": "Portugal"}],
}


def test_recruitee_reads_every_place_of_a_job(make_client):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={"offers": [MBIO_OFFER]})

    [job] = recruitee.fetch(make_client(handler), {"company": "mbio", "name": "Mercedes-Benz.io"})
    assert seen == ["https://mbio.recruitee.com/api/offers/"]  # one request, descriptions included
    assert (job.uid, job.company, job.location) == ("recruitee:mbio:2802906", "Mercedes-Benz.io", "Lisboa, Braga")
    assert (job.posted_at, job.work_model) == ("2026-10-29", "hybrid")
    assert (job.contract, job.experience) == ("Fulltime permanent", "Mid level")
    assert "We are Mercedes-Benz.io." in job.description and "SQL and dbt" in job.description
    assert job.url == "https://mbio.recruitee.com/o/analytics-engineer-fmx"


def test_recruitee_city_when_there_is_no_list():
    job = recruitee.to_job("x", {"id": 1, "title": "Dev", "city": "Braga", "locations": []})
    assert job.location == "Braga" and job.company == "x"


# --- Zoho Recruit ------------------------------------------------------------

EDIGMA_JOBS = [
    {"id": "42419000004875003", "Posting_Title": "AI Software Developer – Integrações & Automação Inteligente",
     "City": "Braga", "State": "Braga", "Country": "Portugal", "Date_Opened": "2026-10-22", "Job_Type": "Full time",
     "Work_Experience": "1-3 years", "Remote_Job": False, "Publish": True,
     "Job_Description": "<p>Sobre a função</p><p>Procuramos um(a) developer para soluções de AI.</p>"},
    {"id": "42419000004070001", "Posting_Title": "Técnico/a de Suporte (Lisboa)", "City": "Lisboa",
     "Date_Opened": "2026-04-22", "Job_Type": "Full time", "Remote_Job": False, "Publish": False,
     "Job_Description": "Não publicada"},
]
EDIGMA_PAGE = ('<html><body><input type="hidden" value="{}" id="jobs"></body></html>'
               .format(html.escape(json.dumps(EDIGMA_JOBS, ensure_ascii=False), quote=True)))


def test_zohorecruit_reads_the_jobs_in_the_page(make_client):
    jobs = zohorecruit.fetch(make_client(lambda request: httpx.Response(200, text=EDIGMA_PAGE)),
                             {"name": "Edigma", "url": "https://careers.edigma.com/jobs/Careers/"})
    [job] = jobs  # the unpublished one is left out
    assert job.title == "AI Software Developer – Integrações & Automação Inteligente"
    assert (job.location, job.posted_at, job.contract, job.experience) == ("Braga", "2026-10-22", "Full time", "1-3 years")
    assert job.url == "https://careers.edigma.com/jobs/Careers/42419000004875003"
    assert job.description == "Sobre a função\nProcuramos um(a) developer para soluções de AI."


def test_zohorecruit_page_without_jobs(make_client):
    with pytest.raises(RuntimeError, match="Zoho Recruit"):
        zohorecruit.fetch(make_client(lambda request: httpx.Response(200, text="<html></html>")),
                          {"name": "Edigma", "url": "https://careers.edigma.com/jobs/Careers"})


# --- Eurotux -----------------------------------------------------------------

def _item(slug, text):
    return (f'<li class="elementor-icon-list-item"><a href="https://eurotux.com/careers/{slug}/" target="_blank">'
            f'<span class="elementor-icon-list-icon"><i class="fas fa-user"></i></span>'
            f'<span class="elementor-icon-list-text">{text}</span></a></li>')


EUROTUX_LIST = ("<ul>" + _item("windows-systems-administrator-ref-001-2026-job-offer", "Windows Systems Administrator (Ref 001-2026)")
                + _item("devops-aws-braga-ref0032026-joboffer", "DevOps AWS - Braga (Ref 003-2026)")
                + _item("networking-administrator-braga-ref-010-2026-job-offer", "Networking Administrator – Braga (Ref 010-2026)")
                + _item("systems-administrator-enduser-ref-012-2026-job-offer", "Systems Administrator - EndUser (Ref 012-2026)")
                + _item("politica-de-privacidade-2022", "Política de Privacidade") + "</ul>")
EUROTUX_DETAIL = ('<script type="application/ld+json">{"datePublished":"2020-06-26T16:45:08+00:00",'
                  '"dateModified":"2026-08-05T10:29:15+00:00"}</script><nav>JOB OPPORTUNITIES INTERNSHIPS</nav>'
                  '<h1>DevOps AWS &#8211; Braga (Ref 003-2026) &#8211; Job Offer</h1>'
                  '<p>Its main responsibilities are:</p><ul><li>Infrastructure management with Ansible and Terraform.</li></ul>'
                  '<p>Submit your application</p><p>SUBSCRIBE TO OUR NEWSLETTER</p>')


def test_eurotux_list_and_detail(make_client):
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200, text=EUROTUX_LIST if request.url.path.endswith("job-opportunities/") else EUROTUX_DETAIL)

    jobs = eurotux.fetch(make_client(handler), {}, prefilter=lambda job: "DevOps" in job.title)
    assert [(j.title, j.location) for j in jobs] == [
        ("Windows Systems Administrator", ""), ("DevOps AWS", "Braga"),
        ("Networking Administrator", "Braga"),  # an en dash works too
        ("Systems Administrator - EndUser", "")]  # "EndUser" is part of the name, not a place
    devops = jobs[1]
    assert devops.uid == "eurotux:devops-aws-braga-ref0032026-joboffer" and devops.company == "Eurotux"
    assert devops.posted_at == "2026-08-05"  # dateModified: the 2020 page is reused for each new job
    assert "Ansible and Terraform" in devops.description and "NEWSLETTER" not in devops.description
    assert seen == ["/careers/job-opportunities/", "/careers/devops-aws-braga-ref0032026-joboffer/"]  # no page for the other


# --- Teamtailor --------------------------------------------------------------

TEAMTAILOR_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations"><channel><title>Nutrium</title>
<item>
  <title>Android Developer</title>
  <description><![CDATA[<p>Welcome to Nutrium.</p><ul><li>Kotlin and Jetpack Compose</li></ul>]]></description>
  <pubDate>Wed, 14 Oct 2026 10:12:31 +0100</pubDate>
  <link>https://careers.nutrium.com/jobs/8543944-android-developer</link>
  <guid isPermaLink="false">77e7f98c-61cc-4783-9efc-842a9e9ab6de</guid>
  <remoteStatus>fully</remoteStatus>
  <tt:department>Engineering</tt:department>
  <tt:locations><tt:location><tt:name>Portugal</tt:name><tt:city>Braga</tt:city><tt:country>Portugal</tt:country></tt:location></tt:locations>
</item>
<item>
  <title>Platform Security Engineer</title>
  <description><![CDATA[<p>Cloud security at Coverflex.</p>]]></description>
  <pubDate>Wed, 30 Sep 2026 09:00:00 +0100</pubDate>
  <link>https://coverflex.teamtailor.com/jobs/7000001-platform-security-engineer</link>
  <remoteStatus>hybrid</remoteStatus>
  <tt:locations></tt:locations>
</item>
</channel></rss>"""


def test_teamtailor_feed(make_client):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, text=TEAMTAILOR_RSS)

    android, security = teamtailor.fetch(make_client(handler), {"company": "nutrium", "name": "Nutrium"})
    assert seen == ["https://nutrium.teamtailor.com/jobs.rss"]  # one request, descriptions included
    assert (android.uid, android.company, android.location) == ("teamtailor:nutrium:8543944", "Nutrium", "Braga")
    assert (android.posted_at, android.work_model) == ("2026-10-14", "remote")
    assert android.url == "https://careers.nutrium.com/jobs/8543944-android-developer"
    assert android.description == "Welcome to Nutrium.\nKotlin and Jetpack Compose"
    assert (security.location, security.work_model) == ("", "hybrid")  # no city: the filters look in the text


def test_teamtailor_on_its_own_domain(make_client):
    seen = []
    teamtailor.fetch(make_client(lambda r: seen.append(str(r.url)) or httpx.Response(200, text="<rss></rss>")),
                     {"company": "criticaltechworks", "url": "https://join.criticaltechworks.com/"})
    assert seen == ["https://join.criticaltechworks.com/jobs.rss"]


# --- Balanças Marques --------------------------------------------------------

def _card(slug, title):
    return (f'<button type="button" class="job-share" data-url="/vagas/{slug}/" data-title="{title}" '
            f'aria-label="Partilhar oferta"><img src="/share.svg"></button>'
            f'<a href="/vagas/{slug}/" class="card red job-cover-card"><div class="job-card-media"></div></a>')


BM_LIST = (_card("agentic-development-engineer", "Agentic Development Engineer (AI-Native Engineering)")
           + _card("serralheiro", "Serralheiros/Soldadores") + _card("candidaturaespontanea", "Candidatura Espontânea"))


def _meta(label, value):
    return (f'<div class="job-meta-item"><span class="job-meta-label">{label}</span>\n'
            f'    <span class="job-meta-value">{value}                            </span></div>')


BM_DETAIL = ('<div class="search-box"><form action="/pesquisa" method="get"></form></div>'
             '<h1>Agentic Development Engineer (AI-Native Engineering)  </h1>'
             '<button type="button" class="job-share1"><span>Partilhar</span></button><div class="job-meta">'
             + _meta("Empresa", "SDILAB") + _meta("Data", "2026-09-28") + _meta("Refer&ecirc;ncia", "SDI-AINE-2026")
             + _meta("Regime", "Full time | Presencial") + _meta("Pa&iacute;s", "Portugal") + _meta("Cidade", "Braga")
             + '</div><div class="value-content"><h2>Quem somos</h2><p>Somos a software house que desenvolve o ETPOS.</p></div>'
             '<button type="button" class="job-share1 job-social-share"><span>Partilhar</span></button>'
             '<div id="contacts"><h6><b>FORMULÁRIO DE CANDIDATURA</b></h6><form class="ajax-submit"></form></div>')


def test_balancasmarques_list_and_detail(make_client):
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200, text=BM_LIST if request.url.path == "/recrutamento" else BM_DETAIL)

    jobs = balancasmarques.fetch(make_client(handler), {}, prefilter=lambda job: "Engineer" in job.title)
    assert [j.title for j in jobs] == ["Agentic Development Engineer (AI-Native Engineering)", "Serralheiros/Soldadores"]
    assert seen == ["/recrutamento", "/vagas/agentic-development-engineer/"]  # no page for the welders
    job = jobs[0]
    assert (job.uid, job.company, job.location) == ("balancasmarques:agentic-development-engineer", "SDILAB", "Braga")
    assert (job.posted_at, job.contract, job.work_model) == ("2026-09-28", "Full time", "on-site")
    assert job.url == "https://www.balancasmarques.com/vagas/agentic-development-engineer/"
    assert job.description == "Quem somos\nSomos a software house que desenvolve o ETPOS."
    assert jobs[1].company == "Balanças Marques"  # list data only, until the detail says otherwise


# --- Workable (search by place) ----------------------------------------------

WORKABLE_PAGE_1 = {"totalSize": 3, "nextPageToken": "tok2", "jobs": [
    {"id": "f8579e19", "title": "Telecom Billing Software Engineer", "employmentType": "Full-time",
     "description": "<p>Join 1GLOBAL.</p>", "requirementsSection": "<ul><li>Java</li></ul>", "benefitsSection": "",
     "url": "https://jobs.workable.com/view/abc/telecom-billing-software-engineer-in-braga-at-1global",
     "locations": ["Braga, Braga, Portugal"], "location": {"city": "Braga", "subregion": "Braga", "countryName": "Portugal"},
     "created": "2026-10-16T09:12:00.000Z", "workplace": "on_site",
     "company": {"title": "1GLOBAL", "image": "https://workablehr.s3.amazonaws.com/uploads/account/logo/1/logo"}},
    {"id": "a1b2c3d4", "title": "LQA Game Tester (Italian) - Freelance Remote", "employmentType": "Other",
     "description": "<p>Side is a global video game services provider.</p>", "url": "https://jobs.workable.com/view/def/lqa",
     "locations": ["TELECOMMUTE", "Braga, Braga, Portugal"], "location": {"city": "Braga", "countryName": "Portugal"},
     "created": "2026-09-18T10:00:00.000Z", "workplace": "remote", "company": {"title": "Side"}}]}
WORKABLE_PAGE_2 = {"totalSize": 3, "jobs": [
    {"id": "e5f6", "title": "UI/UX Designer", "location": {"city": "Maia"}, "created": "2026-10-20T08:00:00.000Z",
     "workplace": "hybrid", "url": "https://jobs.workable.com/view/ghi/ui", "company": {"title": "Critical Manufacturing"}},
    WORKABLE_PAGE_1["jobs"][0]]}  # the next page can repeat a job


def test_workable_searches_the_area_page_by_page(make_client):
    seen = []

    def handler(request):
        seen.append(dict(request.url.params))
        return httpx.Response(200, json=WORKABLE_PAGE_2 if request.url.params.get("pageToken") else WORKABLE_PAGE_1)

    entry = with_area("workable", {}, {"locations_primary": ["braga"], "locations": ["braga", "guimaraes"]})
    jobs = workable.fetch(make_client(handler), entry)
    assert seen == [{"location": "braga"}, {"location": "braga", "pageToken": "tok2"}]
    assert [j.title for j in jobs] == ["Telecom Billing Software Engineer", "LQA Game Tester (Italian) - Freelance Remote",
                                       "UI/UX Designer"]
    billing, tester, designer = jobs
    assert (billing.uid, billing.company, billing.location) == ("workable:f8579e19", "1GLOBAL", "Braga")
    assert (billing.posted_at, billing.contract, billing.work_model) == ("2026-10-16", "Full-time", "on-site")
    assert billing.description == "Join 1GLOBAL.\nJava" and billing.logo.endswith("/logo")
    assert (tester.contract, tester.work_model) == ("", "remote")  # "Other" says nothing
    assert (designer.location, designer.work_model) == ("Maia", "hybrid")  # nearby: the filters decide


# --- Work in Braga -----------------------------------------------------------

def _offer(node, title, company):
    return (f'<div class="job-offer-card"><a href="https://workinbraga.pt/node/{node}">\n'
            f'    <div class="job-offer-regime">Regime Integral</div>\n'
            f'    <div class="job-offer-title">{title}</div>\n'
            f'    <div class="job-offer-company">{company}</div>\n  </a></div>')


WIB_PAGE_0 = (_offer("8880", "Security Researcher", "Checkmarx Portugal ")
              + _offer("8853", "Assistente Comercial Internacional - Backoffice (m ...", "Grupo Navarra")
              + '<a href="?job=&amp;professional_category=All&amp;page=1">Seguinte</a>')
WIB_PAGE_1 = _offer("8875", "Consultor/a de Conformidade e Regulamenta&ccedil;&atilde;o ", "Eurotux Inform&aacute;tica, S.A.")
WIB_DETAIL = ('<article class="node node--type-job-offer"><div class="col-sm-8"><div class="col-sm-12 job-card-header">'
              '<div class="job-offer-header"><h3>Checkmarx Portugal </h3><h1>Security Researcher</h1></div>'
              '<div class="job-regime col-sm-3"><p>Regime Integral</p></div>'
              '<div class="job-posted-date col-sm-3"><p>Colocado em 24/09/2026</p></div></div>'
              '<div class="col-sm-12 job-card-content"><div class="job-role-description"><p><strong>Who are we?</strong></p></div>'
              '<div class="job-required-skills"><h2>Competências necessárias:</h2><ul><li>Application Security</li></ul></div></div>'
              '<div class="col-sm-12 job-card-actions"><a href="/node/add/job_application?id=8880">Candidatar-me</a></div></div>'
              '<div class="col-sm-4 right-side-wrapper"><div class="company-logo"> <img src="/sites/default/files/logo.png?itok=x" ></div>'
              '<div class="company-email"><a href="mailto:recruiter@example.com">Contacto</a></div></div></article>')


def test_workinbraga_list_and_detail(make_client):
    seen = []

    def handler(request):
        seen.append(str(request.url).replace("https://workinbraga.pt", ""))
        if request.url.path == "/job-offers":
            return httpx.Response(200, text=WIB_PAGE_1 if request.url.params["page"] == "1" else WIB_PAGE_0)
        return httpx.Response(200, text=WIB_DETAIL)

    jobs = workinbraga.fetch(make_client(handler), {}, prefilter=lambda job: "Security" in job.title)
    assert seen == ["/job-offers?page=0", "/job-offers?page=1", "/node/8880"]  # no page for the other offers
    researcher, assistant, consultant = jobs
    assert (researcher.uid, researcher.company, researcher.location) == ("workinbraga:8880", "Checkmarx Portugal", "Braga")
    assert (researcher.posted_at, researcher.contract) == ("2026-09-24", "Regime Integral")
    assert researcher.description == "Who are we?\nCompetências necessárias:\nApplication Security"
    assert "recruiter@" not in researcher.description  # the company card is left out
    assert researcher.logo == "https://workinbraga.pt/sites/default/files/logo.png?itok=x"
    assert assistant.title == "Assistente Comercial Internacional - Backoffice (m"  # cut by the list, no "..."
    assert (consultant.title, consultant.company) == ("Consultor/a de Conformidade e Regulamentação", "Eurotux Informática, S.A.")


# --- Greenhouse --------------------------------------------------------------

GREENHOUSE_JOBS = {"meta": {"total": 2}, "jobs": [
    {"id": 4434773009, "title": "Software Engineer", "company_name": "Sword", "location": {"name": "Hybrid - Lisbon"},
     "absolute_url": "https://job-boards.greenhouse.io/swordhealth/jobs/4434773009",
     "first_published": "2026-10-09T05:39:26-04:00", "updated_at": "2026-10-26T08:28:09-04:00",
     "content": "&lt;p&gt;At Sword, we&amp;rsquo;re building AI Care.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;"},
    {"id": 4434773010, "title": "Data Analyst", "company_name": "Sword", "location": {"name": "Remote - Portugal"},
     "absolute_url": "https://job-boards.greenhouse.io/swordhealth/jobs/4434773010", "updated_at": "2026-10-20T10:00:00-04:00",
     "content": ""}]}


def test_greenhouse_board(make_client):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, json=GREENHOUSE_JOBS)

    engineer, analyst = greenhouse.fetch(make_client(handler), {"company": "swordhealth", "name": "Sword Health"})
    assert seen == ["https://boards-api.greenhouse.io/v1/boards/swordhealth/jobs?content=true"]  # one request
    assert (engineer.uid, engineer.company, engineer.location) == ("greenhouse:swordhealth:4434773009", "Sword Health",
                                                                   "Hybrid - Lisbon")
    assert (engineer.posted_at, engineer.work_model) == ("2026-10-09", "hybrid")
    assert engineer.description == "At Sword, we’re building AI Care.\nPython"  # escaped HTML, read as HTML
    assert (analyst.posted_at, analyst.work_model) == ("2026-10-20", "remote")  # no first_published: updated_at


# --- SmartRecruiters search (by place) ----------------------------------------

def _sr_hit(search_id, posting_id, company, name, city):
    return {"id": search_id, "name": name, "releasedDate": "2026-11-03T11:52:54.902Z",
            "company": {"identifier": company, "name": company},
            "location": {"city": city, "region": "Braga", "country": "pt", "remote": False, "hybrid": True},
            "typeOfEmployment": {}, "experienceLevel": {},
            "actions": {"details": f"https://api.smartrecruiters.com/v1/companies/{company}/postings/{posting_id}"}}


SR_SEARCH = {"offset": 0, "limit": 100, "totalFound": 3, "content": [
    _sr_hit("744000159365001", "13693764001", "BoschGroup", "Junior Software Engineer", "Braga"),  # followed already
    _sr_hit("744000159365002", "13693764002", "Inetum", "Junior Java Developer", "Braga"),
    _sr_hit("744000159365003", "13693764003", "Eurofins", "Laboratory Technician", "Braga")]}
SR_DETAIL = {"id": "13693764002", "postingUrl": "https://jobs.smartrecruiters.com/Inetum/744000159365002-junior-java-developer",
             "typeOfEmployment": {"label": "Full-time"}, "experienceLevel": {"label": "Entry Level"},
             "jobAd": {"sections": {"jobDescription": {"text": "<p>Java and Spring.</p>"}}}}


def test_smartrecruiters_search_by_place(make_client):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(200, json=SR_SEARCH if "sr-jobs/search" in request.url.path else SR_DETAIL)

    entry = with_area("smartrecruiters_search", {}, {"locations_primary": ["braga"], "locations": ["braga"]},
                      {"smartrecruiters": [{"company": "BoschGroup", "country": "pt"}]})
    jobs = smartrecruiters.search(make_client(handler), entry, prefilter=lambda job: "Java" in job.title)
    assert [j.company for j in jobs] == ["Inetum", "Eurofins"]  # Bosch is left to its own entry
    assert seen == ["https://jobs.smartrecruiters.com/sr-jobs/search?keyword=braga&limit=100",
                    "https://api.smartrecruiters.com/v1/companies/Inetum/postings/13693764002"]  # no detail for the lab
    java = jobs[0]
    assert java.uid == "smartrecruiters_search:13693764002"  # the posting's id, from the detail link
    assert (java.location, java.work_model) == ("Braga, Braga, PT", "hybrid")
    assert (java.contract, java.experience) == ("Full-time", "Entry Level")  # empty in the search, from the detail
    assert java.description == "Java and Spring."
    assert java.url == "https://jobs.smartrecruiters.com/Inetum/744000159365002-junior-java-developer"


# --- IEFP (internships) -------------------------------------------------------

def _iefp_card(offer_id, title, place, area, qualification):
    return (f'<article class="card card-oferta" id="ofertacard_{offer_id}"><div class="card-header">'
            f'<div class="col-xs-6">Oferta de Estágio</div><div class="col-xs-6 text-right">ID: {offer_id}</div>'
            f'<div class="d-flex align-items-center"><strong>{title}</strong></div></div>'
            f'<div class="card-body"><div class="text-uppercase"><i class="fa fa-map-marker"></i>Localização</div>'
            f'<div><strong>   {place}   </strong></div>'
            f'<div class="text-uppercase">Área de formação</div><div><strong><span class="text-capitalize">{area}</span></strong></div>'
            f'<li>Habilitação: <span class="text-lowercase">   {qualification}  </span></li></div></article>')


def _iefp_page(current, count, cards):
    return (f'<input type="hidden" name="currentPage" value="{current}"><input type="hidden" name="pageCount" value="{count}">'
            + "".join(cards))


IEFP_PAGE_1 = _iefp_page(1, 2, [_iefp_card("1108747", "Programador de Software", "BRAGA", "Engenharia e Técnicas Afins", "Licenciatura"),
                                _iefp_card("1104766", "Cozinheiro", "BRAGA", "Humanidades", "Ensino Secundário")])
IEFP_PAGE_2 = _iefp_page(2, 2, [_iefp_card("1093249", "Analista de Sistemas", "BRAGA", "Engenharia e Técnicas Afins", "Licenciatura")])
IEFP_DETAIL = ('<h3>  Programador de Software  (M/F)  </h3><div>  BRAGA - U.F. DE NOGUEIRA, FRAI&Atilde;O E LAMA&Ccedil;&Atilde;ES  </div>'
               '<div class="text-muted text-uppercase">Duração</div><div><strong>   6 meses   </strong></div>'
               '<div class="text-muted text-uppercase">Nível</div><div><strong>  6  </strong></div>'
               '<div><small>Nº de Vagas</small></div><div class="fs-3">  1  </div>')


def test_iefp_reads_every_page_and_details_only_for_kept(make_client):
    seen = []

    def handler(request):
        body = request.content.decode()
        seen.append(f"{request.method} {request.url.path}?{request.url.query.decode()} {body}".strip())
        if request.url.path.endswith("/detalheOfertasEstagio.do"):
            return httpx.Response(200, text=IEFP_DETAIL)
        if request.method == "GET":
            return httpx.Response(200, text="<form name=\"pesquisaForm\"></form>")  # opens the session
        return httpx.Response(200, text=IEFP_PAGE_2 if "action=1" in body else IEFP_PAGE_1)

    entry = with_area("iefp", {}, {"locations": ["braga"]})
    jobs = iefp.fetch(make_client(handler), entry, prefilter=lambda job: "Programador" in job.title)
    assert [j.title for j in jobs] == ["Programador de Software", "Cozinheiro", "Analista de Sistemas"]
    assert seen[0] == "GET /IEFP/pesquisas/search.do?cat=ofertaEstagio"
    assert "concelho_facet=BRAGA" in seen[1] and "action" not in seen[1]
    assert "action=1" in seen[2] and "currentPage=1" in seen[2]  # the next page: the last answer's page
    assert seen[3] == "GET /IEFP/pesquisas/detalheOfertasEstagio.do?idOferta=1108747"
    assert len(seen) == 4  # no detail for the cook nor for the job the prefilter left out
    job = jobs[0]
    assert (job.uid, job.company, job.location) == ("iefp:1108747", "IEFP (entidade não divulgada)", "Braga")
    assert (job.contract, job.experience, job.posted_at) == ("Estágio profissional · 6 meses", "Licenciatura (nível 6)", None)
    assert job.url == "https://iefponline.iefp.pt/IEFP/pesquisas/detalheOfertasEstagio.do?idOferta=1108747"
    assert "Engenharia e Técnicas Afins" in job.description and "FRAIÃO E LAMAÇÃES" in job.description
    assert "Vagas: 1." in job.description
    assert jobs[2].contract == "Estágio profissional" and jobs[2].experience == "Licenciatura"  # list data only


def test_iefp_place_names():
    [job] = iefp.parse_list(_iefp_card("1", "Rececionista", "VIANA DO CASTELO", "Turismo", "Licenciatura"))
    assert job.location == "Viana do Castelo"


# --- Sapo Emprego ------------------------------------------------------------

def _sapo_offer(offer_id, title, company="IUTalent", place="Braga", **extra):
    return {"id": offer_id, "publication_date": "2026-11-11", "job_district": "Braga", "job_municipality": "",
            "location": place, "job_work_hours": "Full-Time", "offer_name": title,
            "job_description": "Procuramos alguém para a <b>equipa</b>", "company_name": company, "anonymous": False,
            "remote_work": False, "canonical": f"offer-{offer_id}",
            "link": f"https://emprego.sapo.pt/offers/offer-{offer_id}?id={offer_id}", **extra}


def _sapo_page(offers, total):
    """The results page: the JSON in single-quoted Vue attributes, so a quote inside is an entity."""
    def attr(value):
        return html.escape(json.dumps(value, ensure_ascii=False), quote=True)
    pagination = {"total": total, "page": 1, "size": 9, "offers_total": total}
    return (f"<offers-results\n    :offers='{attr(offers)}'\n    :company='[]'\n"
            f"    :pagination='{attr(pagination)}'\n></offers-results>")


SAPO_PAGE_1 = _sapo_page(
    [_sapo_offer("a1", "Backend Developer (M/F) - Braga"),
     {"id": "ad-1", "is_highlighted": True},  # an ad among the offers: no offer_name
     _sapo_offer("a2", "SAP Basis Consultant", company="Grupo D'Ouro", place="Lisboa, Coimbra ou Braga"),
     _sapo_offer("a3", "Assistente Administrativo", anonymous=True, company_name="Segredo")]
    + [_sapo_offer(f"f{n}", f"Técnico de Redes {n}", remote_work=True) for n in range(6)], total=10)
SAPO_PAGE_2 = _sapo_page([_sapo_offer("a4", "Data Analyst - Power BI", place="Vila Nova de Famalicão")], total=10)
SAPO_DETAIL = ('<script type="application/ld+json">\n{"@context": "https://schema.org", "@type": "JobPosting",'
               ' "description": "<p>Python e FastAPI.</p><ul><li>2 anos</li></ul>",'
               ' "hiringOrganization": {"@type": "Organization", "name": "IUTalent",'
               ' "logo": "https://thumbs.web.sapo.io?epic=logo"}}\n</script>')


def test_sapo_reads_every_page_and_details_only_for_kept(make_client):
    seen = []

    def handler(request):
        seen.append(request.url)
        if request.url.path == "/offers":
            return httpx.Response(200, text=SAPO_PAGE_2 if request.url.params["pagina"] == "2" else SAPO_PAGE_1)
        return httpx.Response(200, text=SAPO_DETAIL)

    entry = with_area("sapo", {"categories": ["informatica-tecnologias"]},
                      {"locations": ["braga", "guimaraes", "porto"]})
    jobs = sapo.fetch(make_client(handler), entry, prefilter=lambda job: "Developer" in job.title, pause=0)
    lists = [url for url in seen if url.path == "/offers"]
    assert [dict(url.params) for url in lists] == [
        {"local": "braga,porto", "categoria": "informatica-tecnologias", "pagina": "1"},  # districts only
        {"local": "braga,porto", "categoria": "informatica-tecnologias", "pagina": "2"}]  # 10 jobs: 2 pages of 9
    assert [str(url) for url in seen if url.path != "/offers"] == ["https://emprego.sapo.pt/offers/offer-a1?id=a1"]

    by_id = {job.external_id: job for job in jobs}
    assert len(jobs) == 10 and "ad-1" not in by_id
    developer = by_id["a1"]
    assert (developer.uid, developer.company, developer.location) == ("sapo:a1", "IUTalent", "Braga")
    assert (developer.posted_at, developer.contract, developer.work_model) == ("2026-11-11", "Full-Time", "")
    assert developer.description == "Python e FastAPI.\n2 anos"  # the whole description, from the job's page
    assert developer.logo == "https://thumbs.web.sapo.io?epic=logo"
    assert (by_id["a2"].company, by_id["a2"].location) == ("Grupo D'Ouro", "Lisboa, Coimbra ou Braga")
    assert by_id["a2"].description == "Procuramos alguém para a equipa"  # not kept: the start, from the list
    assert by_id["a3"].company == "Empresa confidencial"  # an anonymous offer doesn't name the company
    assert by_id["f0"].work_model == "remote"
    assert by_id["a4"].location == "Vila Nova de Famalicão"


def test_sapo_districts_and_an_entry_of_its_own():
    assert sapo.districts(["braga", "Guimarães", "Viana do Castelo", "Bragança", "lisboa"]) == [
        "braga", "viana-do-castelo", "braganca", "lisboa"]  # a town is not a district: the search would ignore it
    entry = with_area("sapo", {"districts": ["porto"]}, {"locations": ["braga"]})
    assert entry["districts"] == ["porto"]  # the entry's own districts win over the area


def test_sapo_without_districts_or_categories_reads_the_newest(make_client):
    seen = []

    def handler(request):
        page = request.url.params["pagina"]
        seen.append(dict(request.url.params))
        return httpx.Response(200, text=_sapo_page([_sapo_offer(f"{page}-{n}", "Cozinheiro") for n in range(9)], 5000))

    jobs = sapo.fetch(make_client(handler), {"location_names": ["maia"]}, prefilter=lambda job: False, max_pages=3,
                      pause=0)
    assert seen == [{"pagina": "1"}, {"pagina": "2"}, {"pagina": "3"}]  # the whole country, newest first, up to max_pages
    assert len(jobs) == 27


def test_sapo_waits_and_tries_again_when_asked_to_slow_down(make_client):
    one_job = _sapo_page([_sapo_offer("a4", "Data Analyst - Power BI")], total=1)
    answers = iter([httpx.Response(429, headers={"Retry-After": "0"}), httpx.Response(200, text=one_job),
                    httpx.Response(429, headers={"Retry-After": "0"}), httpx.Response(429, headers={"Retry-After": "0"})])

    def handler(request):
        return next(answers)

    [job] = sapo.fetch(make_client(handler), {"districts": ["braga"]}, pause=0)  # the list: on the second try
    assert job.title == "Data Analyst - Power BI"
    assert job.description == "Procuramos alguém para a equipa"  # its page said 429 twice: the start, from the list


# --- Breezy ------------------------------------------------------------------

def _breezy_place(city=None, model=None):
    return {"country": {"name": "Portugal", "id": "PT"}, "city": city,
            "remote_details": {"value": model} if model else None}


BREEZY_JOBS = [
    {"id": "3f8b6ae5c03201", "friendly_id": "3f8b6ae5c03201-software-engineer", "name": "Software Engineer ",
     "url": "https://critical-software.breezy.hr/p/3f8b6ae5c03201-software-engineer",
     "published_date": "2026-10-22T10:26:54.065Z", "type": {"id": "fullTime", "name": "Full-Time"},
     "location": _breezy_place("Coimbra", "hybrid"),
     "locations": [_breezy_place("Coimbra", "hybrid"), _breezy_place("Porto", "hybrid")],
     "company": {"name": "Critical Software", "friendly_id": "critical-software"}},
    {"id": "a21a05ea33a601", "friendly_id": "a21a05ea33a601-business-development-manager",
     "name": "Business Development Manager", "url": "https://critical-software.breezy.hr/p/a21a05ea33a601-bdm",
     "published_date": "2026-09-04T14:12:35.547Z", "type": {"id": "fullTime", "name": "Tempo integral"},
     "location": _breezy_place(None, "remote"), "locations": [_breezy_place(None, "remote")],
     "company": {"name": "Critical Software"}},
]
BREEZY_DETAIL = ('<script type="application/ld+json">{"@context": "https://schema.org/", "@type": "JobPosting",'
                 ' "description": "<p>Safety-critical C++.</p><ul><li>Embedded</li></ul>"}</script>')


def test_breezy_list_and_detail_only_for_kept(make_client):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path == "/json":
            return httpx.Response(200, json=BREEZY_JOBS)
        return httpx.Response(200, text=BREEZY_DETAIL)

    engineer, manager = breezy.fetch(make_client(handler), {"company": "critical-software", "name": "Critical Software"},
                                     prefilter=lambda job: "Engineer" in job.title)
    assert seen == ["https://critical-software.breezy.hr/json",
                    "https://critical-software.breezy.hr/p/3f8b6ae5c03201-software-engineer"]  # no page for the manager
    assert (engineer.uid, engineer.company, engineer.title) == (
        "breezy:critical-software:3f8b6ae5c03201", "Critical Software", "Software Engineer")
    assert (engineer.location, engineer.work_model, engineer.contract) == ("Coimbra, Porto", "hybrid", "Full-Time")
    assert (engineer.posted_at, engineer.description) == ("2026-10-22", "Safety-critical C++.\nEmbedded")
    assert (manager.location, manager.work_model, manager.description) == ("Portugal", "remote", "")


def test_sapo_names_the_grupo_jpm_brand_in_the_title_as_the_company():
    """Sapo lists the Balanças Marques group's jobs as "Grupo JPM", the brand at the start of the title: the
    company's own page (the balancasmarques source) has the brand as the company and the title without it."""
    def one(title, company="Grupo JPM"):
        job = sapo.to_job(_sapo_offer("x", title, company=company))
        return job.company, job.title
    assert one("BM - Backend Developer") == ("Balanças Marques", "Backend Developer")
    assert one("SDILAB | Full Stack Developer") == ("SDILAB", "Full Stack Developer")
    assert one("Agentic Development Engineer (AI-Native Engineering)") == (
        "Grupo JPM", "Agentic Development Engineer (AI-Native Engineering)")  # no brand named: the group
    assert one("SAP - Basis Consultant", company="Dellent") == ("Dellent", "SAP - Basis Consultant")  # others untouched


# --- Factorial (Forte Store, Peek Health) ------------------------------------------------------------------

def _fac_card(slug, title, place, remote="false"):
    return (f"<li class='job-offer-item w-full' data-contract-type='other' data-controller='job-postings' "
            f"data-is-remote='{remote}' data-job-postings-url='https://fortestore.factorialhr.pt/job_posting/{slug}' "
            f"data-location-key='city:{place}' role='button'> <div class='mb-4'><div class='md:flex'> "
            f"<span class='md:w-3/6'> <div >{title} </div></span> <div class='flex-grow md:w-1/6'> <div >Local </div></div>"
            f" <a href='https://fortestore.factorialhr.pt/job_posting/{slug}'>Candidate-se agora </a></div></div></li>")


FACTORIAL_LIST = ("<html><body><div class='topNav'><a href=\"/\"><img class=\"topNav__logo\" alt=\"Forte Store logo\" "
                  "src=\"https://api.factorialhr.com/logo.png\" /></a></div><ul>"
                  + _fac_card("software-developer-321613", "Software Developer", "merelim s&#xE3;o pedro")
                  + _fac_card("colaborador-armazem-235597", "Colaborador Armaz&#xE9;m", "merelim s&#xE3;o pedro")
                  + _fac_card("candidatura-espontanea-100001", "Candidatura espont&#xE2;nea", "braga")
                  + _fac_card("frontend-developer-100002", "Frontend Developer", "remote", remote="true")
                  + "</ul></body></html>")

FACTORIAL_DETAIL = (
    "<h1 class=\"text-xl2 font-bold\">Software Developer </h1></div> </div> </div>"
    "<div class='pl-4 pr-4 block w-full sm:hidden'> <div class='mb-8'><ul>"
    "<li class='flex items-center border-b'> <span class='m-1'> </span> <span class='inline-block align-middle mr-2 ml-2'>Sem termo </span> </li>"
    "<li class='flex items-center border-b'> <span class='m-1'> </span> <span class='inline-block align-middle mr-2 ml-2'>Tempo integral </span> </li>"
    "<li class='flex items-center border-b'> <span class='self-start m-1'> </span> <span class='inline-block align-middle mr-2 ml-2'>H&#xED;brido (Braga, Portugal) </span> </li>"
    "<li class='flex items-center border-b'> <span class='m-1'> </span> <span class='inline-block align-middle mr-2 ml-2'>Engineering </span> </li>"
    "</ul> </div> </div> <div class='pl-4 pr-4 block w-full sm:block sm:w-7/12'> <div class='styledText'>"
    "<p>A tecnologia &#xE9; um dos pilares que suporta o nosso crescimento.</p><ul><li>PHP com Laravel</li><li>MySQL</li></ul>"
    "</div> <div class='flex flex-wrap justify-center'> <a class='buttonThemed' href='/apply/software-developer-321613'>Candidate-se agora </a>"
    "</div></div>")


def test_factorial_lists_the_jobs_and_reads_the_kept_ones(make_client):
    seen = []

    def handler(request):
        seen.append(request.url.path)
        assert request.url.host == "fortestore.factorialhr.pt"
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else FACTORIAL_DETAIL)

    jobs = factorial.fetch(make_client(handler), {"company": "fortestore"},
                           prefilter=lambda job: "Developer" in job.title)
    # the spontaneous application is not a job; the warehouse job keeps its list data (no page read for it)
    assert [j.title for j in jobs] == ["Software Developer", "Colaborador Armazém", "Frontend Developer"]
    assert seen == ["/", "/job_posting/software-developer-321613", "/job_posting/frontend-developer-100002"]
    job = jobs[0]
    assert (job.uid, job.company, job.url) == ("factorial:fortestore:321613", "Forte Store",
                                                "https://fortestore.factorialhr.pt/job_posting/software-developer-321613")
    assert (job.location, job.work_model, job.contract) == ("Braga, Portugal", "hybrid", "Sem termo, Tempo integral")
    assert job.posted_at is None  # Factorial shows no date
    assert job.description == "A tecnologia é um dos pilares que suporta o nosso crescimento.\nPHP com Laravel\nMySQL"
    assert (jobs[1].location, jobs[1].work_model) == ("Merelim São Pedro", "")  # from the list: the card's city


def test_factorial_name_and_own_domain_come_from_the_entry(make_client):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else FACTORIAL_DETAIL)

    jobs = factorial.fetch(make_client(handler), {"company": "peekhealth", "name": "Peek Health",
                                                  "url": "https://careers.peekmed.com/"}, prefilter=lambda job: False)
    assert set(hosts) == {"careers.peekmed.com"} and jobs[0].company == "Peek Health"
    assert jobs[0].url == "https://fortestore.factorialhr.pt/job_posting/software-developer-321613"  # as the page links it
    assert jobs[2].work_model == "remote"  # data-is-remote on the card


def test_factorial_a_parish_on_the_card_doesnt_cut_the_job(make_client):
    # Forte Store's card says only "Merelim São Pedro", a parish of Braga: the page says the rest
    from jobradar.filters import quick_reject

    def handler(request):
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else FACTORIAL_DETAIL)

    search = {"locations": ["braga"], "title_keywords": ["developer"]}
    jobs = factorial.fetch(make_client(handler), {"company": "fortestore"}, prefilter=lambda j: quick_reject(j, search) is None)
    assert jobs[0].location == "Braga, Portugal" and quick_reject(jobs[0], search) is None


def test_factorial_reads_a_plain_place_under_the_title(make_client):
    # Forte Store's page: no work model, the place alone ("Merelim São Pedro , Braga, Portugal")
    detail = FACTORIAL_DETAIL.replace("Sem termo ", "Outro ").replace("H&#xED;brido (Braga, Portugal) ", "Merelim S&#xE3;o Pedro , Braga, Portugal ")

    def handler(request):
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else detail)

    [job] = [j for j in factorial.fetch(make_client(handler), {"company": "fortestore"}) if j.title == "Software Developer"]
    assert (job.location, job.work_model, job.contract) == ("Merelim São Pedro, Braga, Portugal", "", "Outro, Tempo integral")



def test_factorial_a_remote_card_still_has_its_page_read(make_client):
    # the card's "remote" with no place yet looked "outside the zone" to the quick filter: the page wasn't read
    from jobradar.filters import quick_reject
    listing = FACTORIAL_LIST.replace("frontend-developer-100002' data-location-key='city:remote'",
                                     "frontend-developer-100002' data-location-key='city:merelim s&#xE3;o pedro'")
    detail = FACTORIAL_DETAIL.replace("H&#xED;brido (Braga, Portugal) ", "Remoto (Braga, Portugal) ")

    def handler(request):
        return httpx.Response(200, text=listing if request.url.path == "/" else detail)

    search = {"locations": ["braga"], "title_keywords": ["developer"]}
    jobs = factorial.fetch(make_client(handler), {"company": "fortestore"}, prefilter=lambda j: quick_reject(j, search) is None)
    [front] = [j for j in jobs if j.title == "Frontend Developer"]
    assert front.description and (front.location, front.work_model) == ("Braga, Portugal", "remote")


def test_factorial_a_department_with_a_comma_is_not_the_place(make_client):
    detail = FACTORIAL_DETAIL.replace("H&#xED;brido (Braga, Portugal) </span> </li>", "</span> </li>") \
                             .replace("Engineering ", "Research, Development ")

    def handler(request):
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else detail)

    [job] = [j for j in factorial.fetch(make_client(handler), {"company": "fortestore"}) if j.title == "Software Developer"]
    assert job.location == "Merelim São Pedro"  # the card's city, not "Research, Development"


def test_factorial_a_page_without_the_apply_button_keeps_only_the_text(make_client):
    detail = FACTORIAL_DETAIL.split("<div class='flex flex-wrap")[0] + \
        "</div></div><footer>Powered by Factorial</footer><script>window.dataLayer = [];</script>"

    def handler(request):
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else detail)

    [job] = [j for j in factorial.fetch(make_client(handler), {"company": "fortestore"}) if j.title == "Software Developer"]
    assert "dataLayer" not in job.description and "Powered by" not in job.description
    assert job.description.startswith("A tecnologia")


def test_factorial_cards_without_a_link_or_with_a_relative_one(make_client):
    listing = FACTORIAL_LIST.replace("data-job-postings-url='https://fortestore.factorialhr.pt/job_posting/colaborador-armazem-235597'",
                                     "data-job-postings-url='/job_posting/colaborador-armazem-235597'") \
                            .replace("data-job-postings-url='https://fortestore.factorialhr.pt/job_posting/frontend-developer-100002'", "") \
                            .replace("<div >Software Developer </div>", "<div ><b>Software</b> Developer </div>")

    def handler(request):
        return httpx.Response(200, text=listing if request.url.path == "/" else FACTORIAL_DETAIL)

    jobs = factorial.fetch(make_client(handler), {"company": "fortestore"}, prefilter=lambda j: False)
    assert [j.title for j in jobs] == ["Software Developer", "Colaborador Armazém"]  # no link: no job; no tags
    assert jobs[1].url == "https://fortestore.factorialhr.pt/job_posting/colaborador-armazem-235597"


def test_factorial_a_kept_job_whose_page_isnt_read_doesnt_get_the_parish(make_client):
    # above max_details the page isn't read: the card's parish would cut a job the filter kept, so no place
    def handler(request):
        return httpx.Response(200, text=FACTORIAL_LIST if request.url.path == "/" else FACTORIAL_DETAIL)

    jobs = factorial.fetch(make_client(handler), {"company": "fortestore"}, prefilter=lambda j: "Developer" in j.title,
                           max_details=0)
    by = {j.title: j.location for j in jobs}
    assert by["Software Developer"] == "" and by["Colaborador Armazém"] == "Merelim São Pedro"


def test_factorial_only_opens_job_pages_on_its_own_site(make_client):
    # the links come from the company's page: one pointing elsewhere (this computer, another site) isn't opened
    listing = FACTORIAL_LIST.replace("https://fortestore.factorialhr.pt/job_posting/frontend-developer-100002",
                                     "http://127.0.0.1:8000/job_posting/frontend-developer-100002")
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(200, text=listing if request.url.path == "/" else FACTORIAL_DETAIL)

    jobs = factorial.fetch(make_client(handler), {"company": "fortestore"}, prefilter=lambda j: "Developer" in j.title)
    assert "127.0.0.1" not in hosts and hosts.count("fortestore.factorialhr.pt") == 2  # the list and one job page
    assert [j.title for j in jobs if j.description] == ["Software Developer"]


def test_workable_remote_job_without_a_city_keeps_the_country():
    item = {"id": "A1B2C3", "title": "Customer Success Specialist", "company": {"title": "Xolo"},
            "workplace": "remote", "location": {"city": "", "subregion": None, "countryName": "Spain"},
            "locations": ["TELECOMMUTE", "Spain"], "url": "https://jobs.workable.com/view/A1B2C3",
            "created": "2026-12-10T09:00:00.000Z", "description": "<p>Location: Remote in Spain</p>"}
    job = workable.to_job(item)
    assert job.location == "Spain"
    assert job.work_model == "remote"


def test_workable_job_on_site_without_a_city_keeps_no_location():
    # only a remote job takes the country as its place: an on-site one is still judged by its text
    item = {"id": "D4E5F6", "title": "Backend Developer", "company": {"title": "Acme"}, "workplace": "hybrid",
            "location": {"city": "", "countryName": "Portugal"}, "url": "https://jobs.workable.com/view/D4E5F6",
            "created": "2026-12-10T09:00:00.000Z", "description": "<p>Office in Braga</p>"}
    assert workable.to_job(item).location == ""
