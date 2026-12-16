"use strict";

async function request(path, options) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Check the request and try again.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function status(element, message, error = false) {
  element.textContent = message;
  element.toggleAttribute("data-error", error);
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
