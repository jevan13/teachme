"use strict";

const askForm = document.querySelector("#ask-form");
const collectionSelect = document.querySelector("#collection");
const chapterSelect = document.querySelector("#chapter");
const questionInput = document.querySelector("#question");
const defaultPlaceholder = questionInput.placeholder;
const fileInput = document.querySelector("#pdf");
const askButton = document.querySelector("#ask");
const uploadButton = document.querySelector("#upload");
const clearButton = document.querySelector("#clear");
const askStatus = document.querySelector("#ask-status");
const uploadStatus = document.querySelector("#upload-status");
const conversation = document.querySelector("#conversation");

let collections = [];
const conversationKey = "teachme.activeConversation";
let conversationId = savedConversationId();
let pendingMessage = null;
let awaitingQuizTopic = false;
let loading = true;
let restoreFailed = false;
let asking = false;
let uploading = false;

function savedConversationId() {
  try {
    return localStorage.getItem(conversationKey);
  } catch {
    return null;
  }
}

function rememberConversation(id) {
  conversationId = id;
  try {
    if (id) localStorage.setItem(conversationKey, id);
    else localStorage.removeItem(conversationKey);
  } catch {
    // The current chat remains available in this tab.
  }
}

function controlState() {
  const selected = collections.find((item) => item.id === collectionSelect.value);
  collectionSelect.disabled = asking || collections.length === 0;
  chapterSelect.disabled = asking || !selected?.chapters.length;
  askButton.disabled = loading || asking || restoreFailed || collections.length === 0 || !questionInput.value.trim();
  questionInput.placeholder = awaitingQuizTopic ? "Enter a test topic" : defaultPlaceholder;
  uploadButton.disabled = uploading;
  askForm.setAttribute("aria-busy", String(asking));
  clearButton.hidden = !conversationId;
  clearButton.disabled = loading || asking;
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
  rememberConversation(null);
  pendingMessage = null;
  awaitingQuizTopic = false;
  restoreFailed = false;
  questionInput.value = "";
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
  // Measure after the composer returns to its normal height.
  requestAnimationFrame(() => {
    conversation.scrollTop = conversation.scrollHeight;
  });
}

function showExchange(message, result) {
  awaitingQuizTopic = result.reason === "quiz_topic";
  if (result.exam_workspace) {
    showAnswer(message.question, { answer: "Exam setup opened in the Exams tab.", citations: [] });
  } else if (result.clarification) {
    showAnswer(message.question, { answer: result.clarification, citations: [] });
  } else if (result.quiz_id) {
    showAnswer(message.question, {
      answer: result.question + "\n\nAvailable marks: " + result.max_marks,
      citations: [],
    });
  } else {
    showAnswer(message.question, result);
  }
}

async function restoreConversation() {
  if (!conversationId) return;
  const saved = await request("/conversations/" + encodeURIComponent(conversationId));
  for (const { message, result } of saved.turns) showExchange(message, result);
  pendingMessage = saved.pending;
  const latestMessage = pendingMessage || saved.turns.at(-1)?.message;
  if (latestMessage) {
    const { collection, chapter } = latestMessage;
    if (collections.some(item => item.id === collection)) collectionSelect.value = collection;
    showChapters();
    if ([...chapterSelect.options].some(option => option.value === chapter)) chapterSelect.value = chapter;
  }
  if (pendingMessage) {
    questionInput.value = pendingMessage.question;
    status(askStatus, "A reply was interrupted. Send the saved message to resume it, or enter a new question.");
  }
}

for (const example of document.querySelectorAll(".composer-example button")) {
  example.addEventListener("click", () => {
    if (asking) return;
    questionInput.value = example.textContent;
    controlState();
    questionInput.focus();
  });
}

collectionSelect.addEventListener("change", showChapters);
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
  const collection = collectionSelect.value || null;
  const chapter = chapterSelect.value || null;
  status(askStatus, "Reading your request...");
  try {
    if (!conversationId) {
      const created = await request("/conversations", { method: "POST" });
      rememberConversation(created.id);
    }
    if (question !== pendingMessage?.question || collection !== pendingMessage.collection
      || chapter !== pendingMessage.chapter) {
      pendingMessage = { id: crypto.randomUUID(), question, collection, chapter };
    }
    const { message, result } = await request("/conversations/" + encodeURIComponent(conversationId) + "/turns", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pendingMessage),
    });
    pendingMessage = null;
    showExchange(message, result);
    questionInput.value = "";
    status(askStatus, "");
    if (result.exam_workspace) {
      const params = new URLSearchParams({ paper: String(result.paper) });
      if (result.subject) params.set("subject", result.subject);
      window.location.assign("/exams?" + params);
    }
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
    status(uploadStatus, result.filename + " uploaded. An admin must review and index it before you can search it.");
  } catch (error) {
    status(uploadStatus, error.message, true);
  } finally {
    uploading = false;
    fileInput.value = "";
    controlState();
  }
});

async function initializeChat() {
  await loadCollections().catch(error => status(askStatus, error.message, true));
  try {
    await restoreConversation();
  } catch (error) {
    if (error.status === 404) {
      rememberConversation(null);
    } else {
      restoreFailed = true;
      status(askStatus, "Could not reopen this chat. Reload to try again, or start a new chat.", true);
    }
  } finally {
    loading = false;
    controlState();
  }
}

initializeChat();
