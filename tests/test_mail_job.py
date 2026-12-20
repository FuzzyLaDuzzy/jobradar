"""Which company and job an email names (mail_job.py), in the words each sender uses. Every company here is made up."""

import pytest

from jobradar import mail_job


def said(sender, subject, text="", name="", direction="in", me=""):
    return mail_job.read({"sender": sender, "subject": subject, "name": name, "direction": direction, "me": me,
                          "host": sender.split("@")[1]}, text)


@pytest.mark.parametrize("expected,sender,name,subject,text", [
    # job boards
    (("Acme", "Data Engineer"), "jobs-noreply@linkedin.com", "LinkedIn", "Ana, sua candidatura foi enviada à Acme",
     "Sua candidatura foi enviada à Acme\n\nData Engineer\nAcme\nBraga\nVisualizar vaga: https://x"),
    (("Acme", "Data Engineer"), "jobs-noreply@linkedin.com", "LinkedIn", "Ana, your application was sent to Acme",
     "Your application was sent to Acme\n\nData Engineer\nAcme\nBraga"),
    (("Acme Portugal", "Dev – React/Angular | Braga (Hybrid)"), "jobs-noreply@linkedin.com", "LinkedIn",
     "Sua candidatura a Dev – React/Angular | Braga (Hybrid) na Acme Portugal", "Sua atualização da Acme Portugal"),
    (("Acme", ""), "jobs-noreply@linkedin.com", "LinkedIn", "Sua candidatura foi vista pela Acme", ""),
    (("Acme", "Data Engineer (Full-time | Braga)"), "jobs-noreply@linkedin.com", "LinkedIn", "Sua candidatura foi vista pela Acme",
     "Sua candidatura foi vista\nParabéns\nData Engineer (Full-time | Braga) Acme · Braga, Portugal"),
    (("Acme - Ecommerce", "AI & Web Developer"), "no-reply@itjobs.pt", "ITJobs", "ITJobs - Candidatura enviada - AI & Web Developer",
     "Olá Ana,\nA tua candidatura ao anúncio AI & Web Developer, da empresa Acme - Ecommerce, foi enviada com sucesso."),
    (("Acme", "Dynamics 365"), "no-reply@landing.jobs", "Landing.Jobs", "Your application for Dynamics 365 at Acme has been received", ""),
    (("Acme", "Dynamics 365"), "no-reply@landing.jobs", "Landing.Jobs", "Your application for Dynamics 365 has been turned down by Acme", ""),
    (("IAcme", "AI Engineer – Agentic Development (M/F)"), "x@emprego.sapo.pt", "SAPO Emprego", "Candidatura a  AI Engineer – Agentic Development (M/F) - Braga",
     "A sua candidatura ao anúncio\nAI Engineer – Agentic Development (M/F) - Braga\nIAcme • Braga • ID: 35\nfoi concluída"),
    (("Pico Saúde, S.A.", "Fullstack Developer"), "indeedapply@indeed.com", "Candidate-se via Indeed", "Candidatura via Indeed: Fullstack Developer",
     "Candidatura enviada\nFullstack Developer\nPico Saúde, S.A.\n- Braga\nOs seguintes itens foram enviados para Pico Saúde, S.A.. Boa sorte!"),
    (("Codeacme", "Candidatura espontânea"), "forms-receipts-noreply@google.com", "Recibos de respostas do Forms",
     "Agradecemos o preenchimento deste formulário: Spontaneous Application @ Codeacme.", ""),
    # recruiting platforms
    (("Acme Group", "GenAI Engineer - Automation (f/m/div.)"), "notification@smartrecruiters.com", "Equipa de recrutamento da Acme Group",
     "Obrigado por se candidatar à Acme Services S.A. / Thank you for applying to Acme Services S.A.",
     "Dear Ana,\nThank you for the opportunity to consider you for this recruitment process GenAI Engineer - Automation (f/m/div.). We will"),
    (("Acme Group", "Data Analyst (f/m/div.)"), "notification@smartrecruiters.com", "Equipa de recrutamento da Acme Group",
     "Atualização sobre a tua candidatura / Update on Your Application",
     "Candidatura – Data Analyst (f/m/div.) - R. Exemplo, 4700-000, Braga, Portugal\nOlá Ana,"),
    (("Acme", "AWS Cloud Engineer"), "no-reply@recruiting.acme.com", "Acme", "A sua Candidatura à Acme - AWS Cloud Engineer REF12345S", "Caro(a) Ana"),
    (("Acme", "AWS Cloud Engineer"), "no-reply@recruiting.acme.com", "Maria Reis from Acme", "Your Application at Acme - AWS Cloud Engineer REF12345S", ""),
    (("Acme", "Technology Graduate Programme - Braga"), "acme@myworkday.com", "Acme Recruiting", "Thanks for your interest in Acme!",
     "Hi Ana,\nThanks for applying for the role of Technology Graduate Programme - Braga. Our team will review"),
    (("Acme", "Full Stack Developer (React + Node.js)"), "acme@myworkday.com", "Acme Recruiting", "We’re sorry your Acme application isn’t progressing further",
     "Thank you for applying to the role of Full Stack Developer (React + Node.js) . After careful consideration"),
    (("Acme", "Application Developer"), "acme@myworkday.com", "Acme Recruiting", "News on your Acme Application",
     "We wanted to let you know that we are no longer\nrecruiting for the Application Developer\nposition . As a result, we will not be moving forward"),
    (("Velacme", "Factory Systems Engineer"), "velacme@myworkday.com", "WorkdayHR", "Update on your Velacme Application – Factory Systems Engineer",
     "thank you once again for applying for\nour Factory Systems Engineer position."),
    (("Lumacme", "Junior Software Engineer I"), "z@myworkday.com", "Lumacme HRIS", "Thank you for your application to the Junior Software Engineer I position at Lumacme!", ""),
    (("Corvacme", "Back End Software Engineer"), "b@myworkday.com", "Corvacme Workday", "Thank You For Applying!",
     "Business Process: Job Application: Ana Reis - JR1000001 Back End Software Engineer (C000001) on 08/12/2026"),
    (("Acme", "Technology Graduate Programme - Braga"), "x@acme.paradox.ai", "Amethyst", "Your virtual interview at Acme for R00000001 Technology Graduate Programme - Braga is tomorrow!", ""),
    (("Hopacme", "Quality Analyst in Braga (Hybrid)"), "no-reply@app.bamboohr.com", "Hopacme", "Thank you for applying at Hopacme!",
     "Thank you for applying to the Quality Analyst in Braga (Hybrid) at Hopacme! Your application is now with our team"),
    (("Tide", "Back-end Engineer"), "noreply@candidates.workablemail.com", "Workable", "Thanks for applying to Tide",
     "Tide\nYour application for the Back-end Engineer job was submitted successfully."),
    (("Tide", "Gameplay Programmer"), "noreply@candidates.workablemail.com", "Tide", "Gameplay Programmer - Tide", "Hi Ana,"),
    (("Dev.Acme", "Junior Engineer (Angular, Node.js)"), "x@inbound.workablemail.com", "Dev.Acme Career", "Junior Engineer (Angular, Node.js) - OP00001 - Dev.Acme", ""),
    (("Dev.Acme", "Junior Engineer (Angular, Node.js)"), "x@candidates.workablemail.com", "Workable", "Thanks for applying to Dev.Acme",
     "Dev.Acme\nYour application for the Junior Engineer (Angular, Node.js) - OP00001 job was submitted successfully."),
    (("Fruacme", "Full-Stack Developer"), "x@fruacme.teamtailor-mail.com", "Sara Costa - Fruacme", "[Fruacme] Thank you for your application!  🙌",
     "Hey Ana, Thank you so much for applying for the Full-Stack Developer role at Fruacme! We truly"),
    (("Fruacme", ""), "x@fruacme.teamtailor-mail.com", "Sara Costa - Fruacme", "[Fruacme] We’re glad to review your application! 🌱", "Stay tuned to your inbox!"),
    (("Vital Acme", "Java Fullstack Engineer"), "x@vitalacme.teamtailor-mail.com", "Joana Lima - Vital Acme", "We have received your application!",
     "Your application for the Java Fullstack Engineer vacancy was successfully received."),
    (("Vital Acme", "Java Fullstack Engineer"), "x@vitalacme.teamtailor-mail.com", "Joana Lima - Vital Acme", "Vital Acme Recruitment Process",
     "Unfortunately, the Java Fullstack Engineer position you applied for is now filled."),
    (("Polvacme", "Software Engineer - Database"), "no-reply@ashbyhq.com", "Polvacme Hiring Team", "An update on your application",
     "Thank you again for your interest in the Software Engineer - Database position and for the time"),
    (("Cashacme", ""), "no-reply@ashbyhq.com", "Cashacme Hiring Team", "We've got your application, Ana. Here's what happens next.",
     "Your application for {{Job Consideration's Posting Title}} just landed with us. Thanks for applying to Cashacme. Our recruiters"),
    (("Cruz Solutions", ""), "no-reply@ashbyhq.com", "Cruz Solutions Hiring Team", "Recruitment Process @ Cruz Solutions", "Thank you for submitting your application."),
    (("DISTACME", "AI Developer - Integrations & Automation"), "x@viazohorecruit.eu", "Paula Rocha", "Candidatura recebida",
     "A candidatura à vaga de AI Developer - Integrations & Automation foi recebida com sucesso. Agradecemos o seu interesse em fazer parte da equipa DISTACME."),
    (("Loja Acme", ""), "x@eu.factorial.app", "Factorial", "Loja Acme - Recebemos a sua Candidatura", "Agradecemos o interesse demonstrado na oportunidade para a função\nem aberto"),
    (("Ideacme", "Candidatura espontânea"), "x@ideacme.on.crisp.email", "Ideacme", "Re: New Candidate Submission · spontaneous", "Thank you again for your interest in Ideacme."),
    # the company's own address
    (("Rubacme", "Internship 2027: Software Engineer (Python)"), "x@rubacme.com", "Rubacme Recruitment",
     "Application to Internship 2027: Software Engineer (Python) position confirmed", "Thank you for your interest in Rubacme!"),
    (("G7B", "Fullstack Developer"), "rh@g7b.pt", "Recrutamento", "FW: FULLSTACK DEVELOPER",
     "o processo de recrutamento para esta vaga de Fullstack Developer, já se encontra encerrado. Oportunidades futuras na G7B."),
    (("Autoacme", "Principal Engineer, AI Solutions"), "x@talent.autoacme.com", "", "Ana, we have received your application",
     "We’re thrilled to have received your application for Principal Engineer, AI Solutions, and are excited to learn. At Autoacme, you"),
    (("Ponte Acme", "Data Engineer - Group Finance"), "x@ponteacme.pt", "Ponteacme PT", "Obrigado pela sua candidatura",
     "recebida em Quarta para a oportunidade Data Engineer - Group Finance, com a referência JN-1. Ponte Acme"),
    (("Jobacme", "Software Engineer: Backend"), "x@jobacme.com", "Jobacme Talent Team", "Next Steps for Your Job Application: Software Engineer: Backend at Jobacme", ""),
    (("Lusacme", "Junior Fullstack Developer"), "rh@support.lusacme.com", "Carla via RT", "[lusacme.com #13] Junior Fullstack Developer (Ref 001-2026) - Ana Reis [[13]] (Q: rh)",
     "We thank you for your interest in Lusacme."),
    (("Lusacme", "Candidatura espontânea"), "rh@support.lusacme.com", "Marta via RT", "[lusacme.com #14] Spontaneous Application - Ana Reis (Q: rh)", "your interest in Lusacme."),
    (("Xelacme IT", "Full Stack Developer"), "x@xelacme-it.com", "Xelacme IT", "Confirmação de candidatura: Full Stack Developer", "Primeiro Nome"),
    (("Bloomacme", ""), "rh@bloomacme.com", "Bloomacme", "Candidatura recebida com sucesso", "no seguimento da tua candidatura à nossa vaga."),
    # what isn't a job
    (("Velacme", ""), "x@velacme.com", "Velacme", "Hello", "we encourage you to apply for future positions at Velacme. Your application for this role"),
    (("", ""), "maria@gmail.com", "Maria", "Olá", "Tudo bem?"),
])
def test_the_company_and_the_job_an_email_names(expected, sender, name, subject, text):
    assert said(sender, subject, text, name) == expected


def test_your_own_email_says_where_you_applied():
    out = dict(direction="out", me="Ana Reis")
    assert said("rh@antacme.com", "Candidatura a Programador Fullstack - Ana Reis", "Bom dia", **out) == ("Antacme", "Programador Fullstack")
    assert said("rh@numeralacme.com", "Candidatura - Java Fullstack (Braga)", "vaga na Numeral Acme", **out) == ("Numeral Acme", "Java Fullstack (Braga)")
    assert said("joao@gmail.com", "Candidatura", "Olá", **out) == ("", "")


@pytest.mark.parametrize("same,a,b", [
    (True, "Back-end Engineer", "Backend Engineer"),
    (True, "Data Analyst (f/m/div.)", "Data Analyst - Braga"),
    (True, "AI Engineer – Agentic Development (M/F) - Braga", "AI Engineer - Agentic Development"),
    (True, "Java Fullstack (Braga)", "Java Fullstack"),
    (False, "Software Engineer (Python)", "Software Engineer (Java)"),
    (False, "Data Engineer", "Data Analyst"),
])
def test_the_same_job_written_in_two_ways(same, a, b):
    assert (mail_job.title_key(a) == mail_job.title_key(b)) is same


def test_the_same_company_written_in_two_ways():
    assert mail_job.same_company("Pico Saúde, S.A.", "Pico Saude")
    assert mail_job.same_company("IU Acme", "IUAcme")
    assert mail_job.same_company("Wexacme", "WexacmeBooking")  # its own short name
    assert not mail_job.same_company("Tide", "Tidelab")
    assert not mail_job.same_company("", "Acme")


@pytest.mark.parametrize("real,subject,text", [
    (True, "Candidatura", "Recebemos a tua candidatura."),
    (True, "We have received your application!", ""),
    (False, "Complete your application - Final reminder", "Finish my application"),
    (False, "Ana, lembre-se de concluir sua candidatura para a Acme", ""),
    (False, "As novidades de dezembro", "Vê o novo produto."),
])
def test_whether_an_email_is_about_an_application_you_made(real, subject, text):
    assert mail_job.about_an_application(subject, text) is real
