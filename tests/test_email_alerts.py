"""Job alerts by email (LinkedIn, Indeed): reading their formats, and Gmail read-only."""

import email
import email.policy
from pathlib import Path

from jobradar.sources import email_alerts

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load(name):
    return email.message_from_bytes((FIXTURES / name).read_bytes(), policy=email.policy.default)


def test_linkedin_alert_gives_each_job():
    jobs = email_alerts.parse_linkedin(load("linkedin_alert.eml"))
    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("PHP Backend (Híbrido @ Braga)", "KCS iT", "Braga e Região"),
        ("Senior Frontend Developer", "Decskill", "Braga e Região")]  # not "Seu alerta… foi criado"
    assert jobs[0].external_id == "4479977342" and jobs[0].url == "https://www.linkedin.com/jobs/view/4479977342/"
    assert jobs[0].source == "linkedin_alerts" and jobs[0].posted_at == "2026-11-18"
    assert not any("Ana Exemplo" in (j.description or "") for j in jobs)


def test_linkedin_alert_in_english_by_its_structure():
    msg = load("linkedin_alert.eml")  # the same layout with English words: the structure is what counts
    body = msg.get_body(("plain",))
    english = (body.get_content().replace("Seu alerta de vaga para", "Your job alert for")
               .replace("Visualizar vaga", "View job").replace("Braga e Região", "Braga, Portugal"))
    body.set_content(english)
    assert [j.location for j in email_alerts.parse_linkedin(msg)] == ["Braga, Portugal", "Braga, Portugal"]


def test_only_linkedin_job_alerts_count():
    msg = load("linkedin_alert.eml")
    assert email_alerts.is_linkedin_alert(msg)
    msg.replace_header("X-LinkedIn-Template", "email_network_conversations_01")
    assert not email_alerts.is_linkedin_alert(msg)


def test_indeed_match_gives_the_job_with_salary_and_model():
    [job] = email_alerts.parse_indeed(load("indeed_match.eml"))
    assert (job.title, job.company, job.location) == ("Fullstack Developer - Java & Angular", "MCC Consulting", "Porto")
    assert job.work_model == "hybrid" and "Período Integral" in job.contract
    assert "1 000 € - 3 500 € por mês" in job.description.replace("\xa0", " ")  # salary.of_job reads it
    assert "Fullstack Developer com experiência sólida em Java e Angular" in job.description
    assert job.url == "https://cts.indeed.com/v3/EXEMPLO" and job.source == "indeed_alerts"
    again = email_alerts.parse_indeed(load("indeed_match.eml"))[0]
    assert again.external_id == job.external_id  # the same job in another email: the same id
