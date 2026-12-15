"use strict";

const askForm = document.querySelector("#ask-form");
const collectionSelect = document.querySelector("#collection");
const chapterSelect = document.querySelector("#chapter");
const questionInput = document.querySelector("#question");
const fileInput = document.querySelector("#pdf");
const askButton = document.querySelector("#ask");
const uploadButton = document.querySelector("#upload");
const clearButton = document.querySelector("#clear");
const askStatus = document.querySelector("#ask-status");
const uploadStatus = document.querySelector("#upload-status");
const conversation = document.querySelector("#conversation");

let collections = [];
let history = [];
let asking = false;
let uploading = false;

async function request(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the request and try again.");
  }
  return data;
}

function status(element, message, error = false) {
  element.textContent = message;
  element.toggleAttribute("data-error", error);
}

function controlState() {
  const selected = collections.find((item) => item.id === collectionSelect.value);
  collectionSelect.disabled = asking || collections.length === 0;
  chapterSelect.disabled = asking || !selected?.chapters.length;
  askButton.disabled = asking || collections.length === 0 || !questionInput.value.trim();
  uploadButton.disabled = uploading;
  clearButton.hidden = conversation.childElementCount === 0;
  clearButton.disabled = asking;
}

function addSource(parent, label) {
  const content = label.startsWith("[") && label.endsWith("]") ? label.slice(1, -1) : label;
  let link;
  try {
    const url = new URL(content);
    if (url.protocol === "https:" || url.protocol === "http:") {
      link = document.createElement("a");
      link.href = url.href;
      const slug = url.hash.slice(1) || url.pathname.split("/").filter(Boolean).pop();
      link.textContent = slug ? slug.replace(/-/g, " ") : url.hostname;
      link.className = "source-link";
      link.title = url.href;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
    }
  } catch {
    // PDF citations are displayed as plain labels.
  }
  parent.append(link ?? document.createTextNode(content));
}

function showChapters() {
  const selected = collections.find((item) => item.id === collectionSelect.value);
  chapterSelect.replaceChildren(new Option("All chapters", ""));
  for (const chapter of selected?.chapters ?? []) {
    const title = selected.chapter_titles?.[chapter];
    const label = title ? chapter + " · " + title : "Chapter " + chapter;
    chapterSelect.add(new Option(label, chapter));
  }
  controlState();
}

function clearConversation() {
  history = [];
  conversation.replaceChildren();
  status(askStatus, "");
  controlState();
}

async function loadCollections() {
  collections = await request("/documents");
  collectionSelect.replaceChildren(new Option("All subjects", ""));
  for (const collection of collections) {
    collectionSelect.add(new Option(collection.label, collection.id));
  }
  showChapters();
  if (!collections.length) {
    status(askStatus, "No study subjects are available.");
  }
}

function showAnswer(question, result) {
  const entry = document.createElement("article");
  entry.className = "exchange";
  const heading = document.createElement("h2");
  heading.textContent = question;
  const answer = document.createElement("p");
  answer.className = "answer";
  answer.textContent = result.answer;
  entry.append(heading, answer);
  if (result.citations.length) {
    const citations = document.createElement("ul");
    citations.className = "citations";
    citations.setAttribute("aria-label", "Sources");
    for (const source of result.citations) {
      const item = document.createElement("li");
      addSource(item, source);
      citations.append(item);
    }
    entry.append(citations);
  }
  conversation.append(entry);
  conversation.scrollTop = conversation.scrollHeight;
}

collectionSelect.addEventListener("change", () => {
  history = [];
  showChapters();
});
chapterSelect.addEventListener("change", () => {
  history = [];
});
clearButton.addEventListener("click", () => {
  clearConversation();
  questionInput.focus();
});
questionInput.addEventListener("input", controlState);
questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!askButton.disabled) askForm.requestSubmit();
  }
});

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (askButton.disabled || !question) return;
  asking = true;
  controlState();
  questionInput.disabled = true;
  status(askStatus, "Searching the notes...");
  try {
    const result = await request("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        collection: collectionSelect.value || null,
        chapter: chapterSelect.value || null,
        history,
      }),
    });
    showAnswer(question, result);
    history = [...history, { question, answer: result.answer.slice(0, 16000) }].slice(-5);
    questionInput.value = "";
    status(askStatus, "");
  } catch (error) {
    status(askStatus, error.message, true);
  } finally {
    asking = false;
    questionInput.disabled = false;
    controlState();
    questionInput.focus();
  }
});

uploadButton.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  if (uploading || !file) return;
  const body = new FormData();
  body.append("file", file);
  uploading = true;
  controlState();
  status(uploadStatus, "Uploading the PDF...");
  try {
    const result = await request("/documents", { method: "POST", body });
    status(uploadStatus, "Saved " + result.filename + " to uploads/.");
  } catch (error) {
    status(uploadStatus, error.message, true);
  } finally {
    uploading = false;
    fileInput.value = "";
    controlState();
  }
});

loadCollections().catch((error) => {
  status(askStatus, error.message, true);
});
