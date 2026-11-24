---
source_url: https://interviewplan.ai/blog/business-analyst-requirements-gathering-interview-questions-date-2026-11-19
title: Business analyst requirements gathering interview questions, with sample answers
fetched_at: 2026-11-24T13:55:47+00:00
chars: 13065
chunks: 34
---

Business analyst requirements gathering interview questions test how you find stakeholders, choose elicitation techniques, run workshops, write testable requirements, resolve conflicts and get sign-off. Strong answers follow a clear process, name a real technique for each step, and back it with one short example from your own project.

Requirements gathering is the core of almost every business analyst interview, whether you are sitting a round at Infosys, a bank's captive centre in Pune or a product startup in Bengaluru. Interviewers rarely ask you to define it. They ask how you would run a workshop, what you do when two stakeholders disagree, and how you know nothing is missing.

Below are 14 questions grouped by stage, each with a sample answer you can adapt to your own projects. For the wider BA round, including SQL and domain questions, see our business analyst interview questions page.

## What do interviewers look for in requirements gathering answers?

The panel is checking whether you have actually done this work or only read about it. They listen for:

A repeatable process: prepare, elicit, document, validate, manage change.

The right technique for the situation: not every problem needs a workshop.

Testable output: requirements a developer can build and a tester can verify.

Stakeholder judgement: knowing who decides, who influences and who just needs updates.

Real examples: one specific story beats five textbook definitions.

## How do you prepare before talking to stakeholders? (Questions 1 to 3)

### 1. How do you start requirements gathering on a new project?

Sample answer: I start by understanding the business goal and the problem behind the request, not the solution someone has already imagined. I read the project charter or business case, check existing documents and systems, and list the stakeholders. Then I plan which elicitation techniques fit each group and share a short schedule so people know when they will be involved.

### 2. How do you identify and analyse stakeholders?

Sample answer: I list everyone who is affected by the change, who funds it, who approves it and who will support it after go-live. Then I place them on a power and interest grid. High power, high interest people such as the product owner get close involvement. End users get workshops or surveys. I also build a simple RACI so it is clear who signs off on requirements.

### 3. What do you review before your first workshop?

Sample answer: Existing process documents, old requirement specs, support tickets, audit findings and reports from the current system. Document analysis gives me a baseline, so I spend workshop time on gaps and decisions rather than asking people to explain things already written down.

## Which elicitation techniques should you use, and when? (Questions 4 to 7)

### 4. What elicitation techniques have you used?

Name techniques you have really used and say when each one fits. A small comparison like this works well if the panel asks you to elaborate:

Technique

Best for

Watch out for

One-to-one interviews

Senior stakeholders, sensitive topics, deep detail

Takes time; views can conflict across people

Workshops (JAD sessions)

Aligning several teams and making decisions fast

Loud voices dominate without a good facilitator

Observation (job shadowing)

Understanding how work really happens

People behave differently when watched

Surveys and questionnaires

Large, spread-out user groups

Shallow answers; poor for complex needs

Prototypes and wireframes

UI-heavy features and unclear needs

Users may treat the mock-up as final

Document and system analysis

Legacy replacements and compliance work

Documents are often out of date

### 5. How do you run a requirements workshop?

Send an agenda and the goal of the session two days before, with any pre-reading.

Invite only people who can contribute or decide, ideally six to ten.

Open by restating the business objective and the scope boundaries.

Walk through the current process, then discuss pain points and the future state.

Capture decisions, open questions and owners live on a shared screen.

Close by reading back key decisions, then send minutes the same day.

### 6. What if a key stakeholder is too busy to meet?

Sample answer: I ask for 20 focused minutes instead of an hour, and I send my questions in advance with my current understanding already written down, so they only need to confirm or correct it. If that still fails, I agree a delegate who can speak for them, and I record that decision so sign-off is not disputed later.

### 7. What questions do you ask in a stakeholder interview?

What problem are we solving, and what happens if we do nothing?

Walk me through how you do this task today, step by step.

Where do delays, errors or rework happen?

What does success look like six months after go-live?

Are there rules, regulations or reports that depend on this process?

Who else should I speak to?

## How do you document and validate requirements? (Questions 8 to 10)

### 8. What is the difference between business, functional and non-functional requirements?

Sample answer: A business requirement states the outcome the organisation wants, such as reducing loan approval time. A functional requirement describes what the system must do, such as auto-calculating eligibility from salary and existing EMIs. A non-functional requirement describes how well it must do it: performance, security, availability, usability. BABOK also adds stakeholder requirements and transition requirements, such as data migration and training.

### 9. How do you write a good requirement?

Sample answer: It must be clear, testable, necessary, feasible and traceable to a business need. I avoid words like fast, easy or user friendly unless I can measure them. On Agile projects I write user stories with acceptance criteria, for example:

As a loan officer, I want the system to calculate eligibility automatically, so that I can respond to applicants on the same day. Acceptance criteria: given salary and current EMIs are entered, when I click Check eligibility, then the maximum loan amount is shown within three seconds, and an applicant with an EMI to income ratio above the bank's limit is flagged as not eligible with the reason.

### 10. How do you validate requirements and get sign-off?

Sample answer: I run walkthroughs with stakeholders, show wireframes or a clickable prototype where the UI matters, and review acceptance criteria with the QA lead so every requirement is testable. I maintain a requirements traceability matrix linking each requirement to its business objective, design item and test case. Sign-off is recorded in Jira or Confluence, with the version number, so we have one agreed baseline.

## How do you handle conflicts, gaps and changing requirements? (Questions 11 to 14)

### 11. What do you do when two stakeholders want conflicting things?

Sample answer: First I make sure the conflict is real by restating each view and the reason behind it. Often both needs can be met in a different way. If not, I bring both people together with data on impact, cost and risk, link the options back to the agreed business goal, and if they still disagree I escalate to the decision owner named in the RACI. I document the decision and why it was made.

### 12. How do you prioritise requirements?

Sample answer: I use MoSCoW for releases, Must, Should, Could, Won't this time, and a simple value versus effort grid when the backlog is large. Regulatory and compliance items usually go straight to Must. I make sure stakeholders agree on what counts as a Must before we start sorting, otherwise everything becomes a Must.

### 13. How do you handle scope creep and late changes?

Sample answer: Every new request goes through impact analysis: effort, timeline, cost, dependencies and test impact. In Agile teams the change goes to the backlog and the product owner reprioritises it. In fixed-scope projects, common in IT services, it goes through a formal change request. I never refuse a change outright, but I make the trade-off visible.

### 14. How do you make sure you have not missed any requirements?

Sample answer: I check coverage from several angles: each step of the process map, each user role, each exception path such as rejections and timeouts, reporting needs, and non-functional areas like access control and audit logs. I review the traceability matrix for business objectives with no linked requirement, and I ask testers to review early because they spot gaps quickly.

## Sample answer: walk me through how you gathered requirements on a project

This question appears in almost every BA round. Here is how Sneha, a BA with four years in banking projects, answers it in STAR format in about 90 seconds:

At my last company we were replacing a manual vendor onboarding process that used email and Excel. My task was to gather requirements for a workflow tool across procurement, finance and compliance. I started with document analysis and shadowed two procurement executives for a day, which showed that most delays came from missing tax documents. Then I ran three workshops, one per team, and a joint session to settle conflicts on approval limits. I wrote 42 user stories with acceptance criteria and kept a traceability matrix in Confluence. We got sign-off in three weeks, and after go-live the team told us onboarding that used to take about ten days was down to four.

Notice the structure: context, her specific responsibility, named techniques, a conflict handled, a concrete artefact and a result framed as her own project outcome. Our STAR method examples show more ways to shape stories like this.

## What mistakes should you avoid in these answers?

Listing every technique you know without saying when you would use each one.

Describing requirements gathering as a single meeting rather than a cycle.

Skipping non-functional requirements entirely.

Saying you would simply do what the most senior stakeholder wants.

Giving only theory, with no project, team or outcome you can name.

Forgetting validation and sign-off, which is where many real projects fail.

## How should you practise before the interview?

Pick two real projects and prepare one story for each of these themes: a workshop you ran, a conflict you resolved, a requirement you missed and how you fixed it, and a late change you managed. Say each story aloud and time it. Ninety seconds is a good target.

A timed mock interview scores each answer so you can see whether you are too long or too vague. If your round includes Agile ceremonies, our project manager interview questions cover backlog and change control from the other side of the table. During the real call, the Interview Copilot for behavioral interviews can help you recall your own examples clearly, as long as you follow each employer's interview rules.

Ready to rehearse? Create a free InterviewPlan AI account with 5 live minutes and 100 AI credits, no card needed, and upload your resume and the job description to get likely BA questions with model answers built from your own experience.

## Frequently asked questions

### What are the main requirements gathering techniques for a business analyst?

The most common are stakeholder interviews, workshops, observation or job shadowing, surveys, prototypes and document analysis. Interviewers care less about the full list and more about whether you can explain which technique fits which situation, and give one example of using it on a real project.

### How do I answer requirements gathering questions as a fresher?

Use academic projects, internships or a process you improved at college or in a part-time job. Explain how you found out what people needed, how you wrote it down and how you checked it was right. A clear process with a small real example works better than borrowed theory.

### What is a requirements traceability matrix?

A requirements traceability matrix is a table that links each requirement to its business objective, design item and test cases. It helps you prove every requirement is built and tested, and shows the impact when a requirement changes. Many teams keep it in Excel, Jira or Confluence.

### Should I talk about BABOK in a BA interview?

Mention BABOK only if it helps your answer, for example when explaining requirement types or elicitation. Panels in India and abroad value practical experience more than framework names. If you hold an ECBA or CBAP certification, bring it up naturally rather than reciting definitions.

### How long should my answer to a requirements gathering question be?

Aim for 60 to 90 seconds for most answers, and up to two minutes for a full project walkthrough. State your approach first, then give one specific example. If the interviewer wants more detail, they will ask a follow-up question.

P.S.

## Reading helps. Practising out loud helps more.

Start free with 5 live minutes and 100 AI credits for Resume AI, Job Search, Auto-Apply, mock interviews and Behavioral Coach.
