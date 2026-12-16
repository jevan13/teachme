"use strict";

function showExam(paper, answers, grade = null) {
  const entry = document.createElement("article");
  entry.className = "exam-exchange";
  const title = document.createElement("h1");
  title.tabIndex = -1;
  title.textContent = paper.subject + " Paper " + paper.paper;
  const summary = document.createElement("p");
  summary.className = "exam-meta";
  summary.textContent = "SEC G3 " + paper.syllabus_code + " · " + paper.duration_minutes
    + " min · " + paper.max_marks + " marks · " + paper.scope;
  const syllabus = document.createElement("a");
  syllabus.href = paper.syllabus_url;
  syllabus.target = "_blank";
  syllabus.rel = "noopener noreferrer";
  syllabus.textContent = "SEAB syllabus and reference materials";
  const newPaper = document.createElement("a");
  newPaper.href = "/exams";
  newPaper.className = "exam-back";
  newPaper.textContent = "New paper";
  entry.append(newPaper, title, summary, syllabus);
  for (const instruction of paper.instructions) {
    const paragraph = document.createElement("p");
    paragraph.textContent = instruction;
    entry.append(paragraph);
  }

  const form = document.createElement("form");
  const allAnswers = document.createElement("fieldset");
  allAnswers.className = "exam-answers";
  const accessibleSection = document.createElement("legend");
  accessibleSection.className = "visually-hidden";
  accessibleSection.textContent = "Exam answers";
  allAnswers.append(accessibleSection);
  let previousSection;
  for (const question of paper.questions) {
    if (question.section !== previousSection) {
      const section = document.createElement("h3");
      section.textContent = question.section + (question.optional ? " · Choose one" : "");
      allAnswers.append(section);
      previousSection = question.section;
    }
    const item = document.createElement("fieldset");
    item.className = "exam-question";
    const number = document.createElement("legend");
    number.textContent = "Question " + question.number + " · " + question.marks
      + (question.marks === 1 ? " mark" : " marks");
    const prompt = document.createElement("p");
    prompt.textContent = question.prompt;
    item.append(number, prompt);
    if (question.options.length) {
      for (const [index, option] of question.options.entries()) {
        const letter = "ABCD"[index];
        const label = document.createElement("label");
        label.className = "exam-option";
        const choice = document.createElement("input");
        choice.type = "radio";
        choice.name = String(question.number);
        choice.value = letter;
        choice.checked = answers[question.number] === letter;
        label.append(choice, document.createTextNode(letter + ". " + option));
        item.append(label);
      }
    } else if (question.parts?.length) {
      for (const part of question.parts) {
        const label = document.createElement("label");
        label.className = "exam-part";
        const prompt = document.createElement("span");
        prompt.textContent = "(" + part.id + ") " + part.prompt + " [" + part.marks + "]";
        const answer = document.createElement(part.kind === "explanation" ? "textarea" : "input");
        if (part.kind === "explanation") answer.rows = 2;
        answer.name = question.number + ":" + part.id;
        answer.maxLength = 4000;
        answer.value = answers[question.number]?.[part.id] || "";
        label.append(prompt, answer);
        item.append(label);
      }
    } else {
      const answer = document.createElement("textarea");
      answer.name = String(question.number);
      answer.rows = 2;
      answer.maxLength = 4000;
      answer.setAttribute("aria-label", "Answer to question " + question.number);
      answer.value = answers[question.number] || "";
      item.append(answer);
    }
    allAnswers.append(item);
  }
  const mark = document.createElement("button");
  mark.className = "exam-primary";
  mark.type = "submit";
  mark.textContent = "Mark exam";
  const progress = document.createElement("p");
  progress.className = "status";
  progress.setAttribute("role", "status");
  function readAnswers() {
    const answers = {};
    for (const [name, value] of new FormData(form)) {
      const answer = value.trim();
      if (!answer) continue;
      const [number, part] = name.split(":");
      if (part) {
        answers[number] ??= {};
        answers[number][part] = answer;
      } else {
        answers[number] = answer;
      }
    }
    return answers;
  }
  form.addEventListener("input", () => saveLocal(draftKey(paper.exam_id), readAnswers()));
  form.append(allAnswers, mark, progress);
  entry.append(form);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (mark.disabled) return;
    const answers = readAnswers();
    if (!Object.keys(answers).length) {
      status(progress, "Enter at least one answer to mark the exam.", true);
      return;
    }
    mark.disabled = true;
    allAnswers.disabled = true;
    status(progress, "Marking your exam...");
    try {
      const result = await request("/exams/" + encodeURIComponent(paper.exam_id) + "/mark", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers }),
      });
      status(progress, "");
      mark.textContent = "Exam marked";
      saveLocal(draftKey(paper.exam_id), {});
      showExamGrade(entry, result);
    } catch (error) {
      status(progress, error.message, true);
      mark.disabled = false;
      allAnswers.disabled = false;
    }
  });
  examSetup.hidden = true;
  workspace.replaceChildren(entry);
  if (grade) {
    allAnswers.disabled = true;
    mark.disabled = true;
    mark.textContent = "Exam marked";
    showExamGrade(entry, grade);
  } else {
    title.focus();
  }
}

function showExamGrade(entry, grade) {
  const result = document.createElement("section");
  result.className = "exam-grade";
  const title = document.createElement("h3");
  title.textContent = "Score " + grade.marks + " / " + grade.max_marks;
  title.tabIndex = -1;
  result.append(title);
  for (const question of grade.questions) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Question " + question.number + " · " + question.marks + " / " + question.max_marks;
    const feedback = document.createElement("p");
    feedback.textContent = question.feedback.join("\n");
    const answer = document.createElement("p");
    answer.textContent = "Model answer\n" + question.model_answer;
    details.append(summary, feedback, answer);
    if (question.citations.length) {
      const citations = document.createElement("ul");
      citations.className = "citations";
      citations.setAttribute("aria-label", "Sources");
      for (const source of question.citations) {
        const item = document.createElement("li");
        addSource(item, source);
        citations.append(item);
      }
      details.append(citations);
    }
    result.append(details);
  }
  entry.append(result);
  title.focus();
}


const examSetup = document.querySelector("#exam-setup");
const workspace = document.querySelector("#exam-workspace");
const setupForm = document.querySelector("#generate-exam");
const statusElement = document.querySelector("#exam-status");
const subject = document.querySelector("#exam-subject");
const paper = document.querySelector("#exam-paper");
const formatDescription = document.querySelector("#paper-description");
const generate = document.querySelector("#generate-paper");
const resume = document.querySelector("#resume-paper");
const latestKey = "teachme.latestExam";
let formats = {};

function draftKey(examId) {
  return "teachme.examDraft." + examId;
}

function loadLocal(key) {
  try {
    return JSON.parse(localStorage.getItem(key));
  } catch {
    return null;
  }
}

function saveLocal(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // The paper URL and marked result are still available from the server.
  }
}

function displayFormat() {
  const selected = formats[subject.value]?.[paper.value];
  formatDescription.textContent = selected
    ? selected.format + " · " + selected.duration_minutes + " min · " + selected.marks + " marks"
    : "";
}

function openPaper(item, answers, grade) {
  const href = "/exams?exam=" + encodeURIComponent(item.exam_id);
  history.replaceState(null, "", href);
  saveLocal(latestKey, item.exam_id);
  showExam(item, answers, grade);
}

subject.addEventListener("change", displayFormat);
paper.addEventListener("change", displayFormat);

setupForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  generate.disabled = true;
  status(statusElement, "Preparing your paper...");
  try {
    const result = await request("/exams", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subject: subject.value, paper: Number(paper.value) }),
    });
    status(statusElement, "");
    openPaper(result, {}, null);
  } catch (error) {
    status(statusElement, error.message, true);
  } finally {
    generate.disabled = false;
  }
});

async function loadExamPage() {
  const params = new URLSearchParams(window.location.search);
  const selectedSubject = params.get("subject");
  const selectedPaper = params.get("paper");
  if ([...subject.options].some(option => option.value === selectedSubject)) subject.value = selectedSubject;
  if (selectedPaper === "1" || selectedPaper === "2") paper.value = selectedPaper;

  const last = loadLocal(latestKey);
  if (typeof last === "string") {
    resume.href = "/exams?exam=" + encodeURIComponent(last);
    resume.hidden = false;
  }
  const examId = params.get("exam");
  if (examId) {
    generate.disabled = true;
    status(statusElement, "Loading your saved paper...");
    try {
      const saved = await request("/exams/" + encodeURIComponent(examId));
      const answers = saved.grade ? saved.answers : loadLocal(draftKey(examId)) || {};
      status(statusElement, "");
      openPaper(saved.paper, answers, saved.grade);
      return;
    } catch (error) {
      status(statusElement, error.message, true);
    } finally {
      generate.disabled = false;
    }
  }
  try {
    formats = await request("/exams/formats");
    displayFormat();
  } catch {
    // A format preview is optional. Generation provides its own response.
  }
}

loadExamPage();
