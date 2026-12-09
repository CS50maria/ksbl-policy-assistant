/*
 * KSBL Policy Assistant – pop-up chat widget
 *
 * Add one line to any page (for example the help-desk page):
 *
 *   <script src="http://localhost:8000/widget/ksbl-chat.js"
 *           data-app-url="http://localhost:8501"></script>
 *
 *   data-api      backend address (default: where this script is loaded from)
 *   data-app-url  full Policy Assistant website, for sign-up and history
 *
 * The page's address must be listed in ALLOWED_ORIGINS in the backend's .env,
 * or the browser blocks the widget's requests.
 *
 * Users log in with their Policy Assistant account. The answers follow the
 * same role rules as the main app: the backend decides which policies a
 * student or faculty member may see. The login lasts until the tab is closed
 * (sessionStorage), or 60 minutes, whichever comes first.
 */
(function () {
  "use strict";

  if (window.__ksblChatLoaded) return;
  window.__ksblChatLoaded = true;

  var script = document.currentScript;
  var scriptUrl = new URL(script ? script.src : location.href);
  var API = ((script && script.dataset.api) || scriptUrl.origin).replace(/\/$/, "");
  var APP_URL = ((script && script.dataset.appUrl) || "http://localhost:8501").replace(/\/$/, "");
  var AVATAR = API + "/widget/ksbl_avatar.png";
  var STORE = "ksbl-chat";
  var NOT_FOUND = "I could not find this in the available policy documents.";
  var HISTORY_TO_SEND = 4;

  var SUGGESTIONS = {
    student: [
      "What happens if my attendance is below 80%?",
      "What if I miss an exam?",
      "How do I apply for a scholarship?",
      "How do I connect to campus Wi-Fi?"
    ],
    faculty: [
      "How many courses do full-time faculty teach?",
      "How much is the faculty research grant?",
      "How many annual leave days do I get?",
      "How do I connect to campus Wi-Fi?"
    ],
    admin: [
      "What is the attendance policy?",
      "How much is the faculty research grant?",
      "How many annual leave days do I get?"
    ]
  };

  // ---------------- STATE ----------------

  var state = load() || {};
  // state.token, state.user, state.conversationId, state.messages
  state.messages = state.messages || [];
  var busy = false;

  function load() {
    try { return JSON.parse(sessionStorage.getItem(STORE)); } catch (e) { return null; }
  }

  function save() {
    try {
      sessionStorage.setItem(STORE, JSON.stringify({
        token: state.token,
        user: state.user,
        conversationId: state.conversationId,
        messages: state.messages.slice(-30)
      }));
    } catch (e) { /* storage full or blocked: the chat still works */ }
  }

  function logout(message) {
    state = { messages: [] };
    save();
    renderLogin(message);
  }

  // ---------------- STYLES ----------------
  // Everything lives in a shadow root, so the host page's CSS can't change
  // the widget and the widget's CSS can't change the page.

  var CSS = [
    ":host{all:initial}",
    "*{box-sizing:border-box;font-family:'Segoe UI',system-ui,-apple-system,sans-serif}",
    ".bubble{position:fixed;right:24px;bottom:24px;width:62px;height:62px;border-radius:50%;",
    "border:none;background:#214d9b;box-shadow:0 6px 20px rgba(23,36,59,.35);cursor:pointer;",
    "display:flex;align-items:center;justify-content:center;z-index:2147483000;transition:transform .15s}",
    ".bubble:hover{transform:scale(1.06)}",
    ".bubble img{width:44px;height:44px;border-radius:50%;background:#fff}",
    ".bubble .x{color:#fff;font-size:26px;line-height:1}",
    ".hint{position:fixed;right:96px;bottom:38px;background:#fff;color:#17243b;padding:8px 12px;",
    "border-radius:12px;box-shadow:0 4px 14px rgba(23,36,59,.18);font-size:13px;z-index:2147483000}",
    ".panel{position:fixed;right:24px;bottom:98px;width:380px;max-width:calc(100vw - 32px);",
    "height:560px;max-height:calc(100vh - 120px);background:#f5f6f8;border-radius:18px;",
    "box-shadow:0 12px 40px rgba(23,36,59,.3);display:flex;flex-direction:column;overflow:hidden;",
    "z-index:2147483000;color:#17243b;font-size:14px}",
    ".panel[hidden]{display:none}",
    ".head{background:#214d9b;color:#fff;padding:12px 14px;display:flex;align-items:center;gap:10px}",
    ".head img{width:34px;height:34px;border-radius:50%;background:#fff}",
    ".head .t{flex:1;line-height:1.2}",
    ".head .t b{display:block;font-size:15px}",
    ".head .t span{font-size:12px;opacity:.85}",
    ".head button{background:rgba(255,255,255,.15);color:#fff;border:none;border-radius:8px;",
    "padding:5px 9px;cursor:pointer;font-size:12px}",
    ".head button:hover{background:rgba(255,255,255,.28)}",
    ".body{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px}",
    ".msg{max-width:88%;padding:9px 12px;border-radius:14px;line-height:1.45;word-wrap:break-word}",
    ".msg.user{align-self:flex-end;background:#214d9b;color:#fff;border-bottom-right-radius:4px}",
    ".msg.bot{align-self:flex-start;background:#fff;border:1px solid #dde3ee;border-bottom-left-radius:4px}",
    ".msg.err{align-self:flex-start;background:#fdecec;border:1px solid #f3c4c4;color:#8a1f1f}",
    ".msg p{margin:0 0 6px}.msg p:last-child{margin:0}",
    ".msg ul,.msg ol{margin:4px 0 6px;padding-left:20px}",
    ".typing{color:#6b778c;font-style:italic}",
    ".src{margin-top:8px;border-top:1px solid #e8edf6;padding-top:6px}",
    ".src>b{font-size:12px;color:#6b778c}",
    "details{margin-top:4px;background:#e8edf6;border-radius:8px;padding:5px 8px;font-size:12px}",
    "summary{cursor:pointer;font-weight:600}",
    "details div{margin-top:6px;white-space:pre-wrap;color:#33415c;max-height:160px;overflow-y:auto}",
    ".chips{display:flex;flex-direction:column;gap:6px}",
    ".chips small{color:#6b778c}",
    ".chip{text-align:left;background:#fff;border:1px solid #c9d4ea;color:#214d9b;border-radius:12px;",
    "padding:7px 10px;cursor:pointer;font-size:13px}",
    ".chip:hover{background:#e8edf6}",
    ".foot{display:flex;gap:8px;padding:10px;border-top:1px solid #dde3ee;background:#fff}",
    ".foot textarea{flex:1;resize:none;border:1px solid #dde3ee;border-radius:12px;padding:8px 10px;",
    "font-size:14px;height:40px;max-height:100px;outline:none;color:#17243b}",
    ".foot textarea:focus{border-color:#214d9b}",
    ".send{background:#214d9b;color:#fff;border:none;border-radius:12px;padding:0 14px;cursor:pointer;font-size:14px}",
    ".send:disabled{opacity:.5;cursor:default}",
    ".login{padding:22px;display:flex;flex-direction:column;gap:10px}",
    ".login h3{margin:0;font-size:17px}",
    ".login p{margin:0;color:#4a5872;font-size:13px;line-height:1.4}",
    ".login input{border:1px solid #dde3ee;border-radius:10px;padding:9px 11px;font-size:14px;color:#17243b}",
    ".login input:focus{outline:none;border-color:#214d9b}",
    ".login .send{padding:10px}",
    ".login a,.more a{color:#214d9b}",
    ".login .e{color:#8a1f1f;font-size:13px;min-height:18px}",
    ".more{text-align:center;font-size:12px;color:#6b778c;padding:4px 0 8px;background:#fff}",
    "@media (max-width:480px){.panel{right:8px;left:8px;width:auto;bottom:90px;height:calc(100vh - 110px)}}"
  ].join("");

  // ---------------- BUILD ----------------

  var host = document.createElement("div");
  host.id = "ksbl-chat-widget";
  document.body.appendChild(host);
  var root = host.attachShadow({ mode: "open" });

  var style = document.createElement("style");
  style.textContent = CSS;
  root.appendChild(style);

  var hint = el("div", "hint", "Questions about KSBL policies? Ask here");
  var bubble = el("button", "bubble");
  bubble.setAttribute("aria-label", "Open the KSBL Policy Assistant");
  var panel = el("div", "panel");
  panel.hidden = true;
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", "KSBL Policy Assistant");

  root.appendChild(hint);
  root.appendChild(panel);
  root.appendChild(bubble);
  setBubble(false);

  bubble.addEventListener("click", function () {
    var open = panel.hidden;
    panel.hidden = !open;
    hint.remove();
    setBubble(open);
    if (open) {
      if (state.token) renderChat(); else renderLogin();
    }
  });

  function setBubble(open) {
    bubble.textContent = "";
    if (open) {
      bubble.appendChild(el("span", "x", "×"));
    } else {
      var img = document.createElement("img");
      img.src = AVATAR;
      img.alt = "";
      bubble.appendChild(img);
    }
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function header(subtitle, withLogout) {
    var head = el("div", "head");
    var img = document.createElement("img");
    img.src = AVATAR;
    img.alt = "";
    head.appendChild(img);
    var title = el("div", "t");
    title.appendChild(el("b", "", "KSBL Policy Assistant"));
    title.appendChild(el("span", "", subtitle));
    head.appendChild(title);
    if (withLogout) {
      var newChat = el("button", "", "New chat");
      newChat.title = "Start a new conversation";
      newChat.addEventListener("click", function () {
        if (busy) return;
        state.messages = [];
        state.conversationId = null;
        save();
        renderChat();
      });
      head.appendChild(newChat);
      var out = el("button", "", "Log out");
      out.addEventListener("click", function () { logout(); });
      head.appendChild(out);
    }
    return head;
  }

  // ---------------- LOGIN ----------------

  function renderLogin(message) {
    panel.textContent = "";
    panel.appendChild(header("Answers from official KSBL policies", false));

    var form = el("form", "login");
    form.appendChild(el("h3", "", "Log in to ask a question"));
    form.appendChild(el("p", "", "Use your Policy Assistant account. Students and faculty see the policies that apply to them."));

    var email = el("input");
    email.type = "email";
    email.placeholder = "Email";
    email.autocomplete = "username";
    email.required = true;
    var password = el("input");
    password.type = "password";
    password.placeholder = "Password";
    password.autocomplete = "current-password";
    password.required = true;
    var error = el("div", "e", message || "");
    var submit = el("button", "send", "Log in");
    submit.type = "submit";

    form.appendChild(email);
    form.appendChild(password);
    form.appendChild(error);
    form.appendChild(submit);

    var signup = el("p");
    signup.appendChild(document.createTextNode("No account yet? "));
    var link = el("a", "", "Sign up on the Policy Assistant");
    link.href = APP_URL;
    link.target = "_blank";
    link.rel = "noopener";
    signup.appendChild(link);
    form.appendChild(signup);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      submit.disabled = true;
      error.textContent = "";

      fetch(API + "/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.value, password: password.value })
      })
        .then(function (response) {
          return response.json().catch(function () { return {}; }).then(function (data) {
            if (!response.ok) throw new Error(errorText(data, "Login failed."));
            return data;
          });
        })
        .then(function (data) {
          state = { token: data.access_token, user: data.user, messages: [], conversationId: null };
          save();
          renderChat();
        })
        .catch(function (err) {
          if (err.message === "Failed to fetch") {
            console.warn("KSBL chat widget: could not reach " + API + ". Is the backend running, " +
              "and is " + location.origin + " listed in ALLOWED_ORIGINS in its .env?");
          }
          error.textContent = err.message === "Failed to fetch"
            ? "Cannot reach the Policy Assistant server."
            : err.message;
          submit.disabled = false;
        });
    });

    panel.appendChild(form);
    email.focus();
  }

  function errorText(data, fallback) {
    if (data && typeof data.detail === "string") return data.detail;
    return fallback;
  }

  // ---------------- CHAT ----------------

  var body, input, sendButton;

  function renderChat() {
    var user = state.user || {};
    var role = user.role || "student";
    panel.textContent = "";
    panel.appendChild(header((user.name || "") + " · " + role.charAt(0).toUpperCase() + role.slice(1), true));

    body = el("div", "body");
    panel.appendChild(body);

    if (!state.messages.length) {
      body.appendChild(botBubble("Hi " + (user.name || "").split(" ")[0] + "! Ask me about KSBL policies. I answer only from the official documents, and show where each answer comes from."));
      var chips = el("div", "chips");
      chips.appendChild(el("small", "", "Try one of these:"));
      (SUGGESTIONS[role] || SUGGESTIONS.student).forEach(function (question) {
        var chip = el("button", "chip", question);
        chip.addEventListener("click", function () { ask(question); });
        chips.appendChild(chip);
      });
      body.appendChild(chips);
    }

    state.messages.forEach(function (message) { body.appendChild(renderMessage(message)); });

    var foot = el("div", "foot");
    input = el("textarea");
    input.placeholder = "Ask about a KSBL policy...";
    input.maxLength = 1000;
    input.setAttribute("aria-label", "Your question");
    input.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        ask(input.value);
      }
    });
    sendButton = el("button", "send", "Send");
    sendButton.addEventListener("click", function () { ask(input.value); });
    foot.appendChild(input);
    foot.appendChild(sendButton);
    panel.appendChild(foot);

    var more = el("div", "more");
    var link = el("a", "", "Open the full Policy Assistant");
    link.href = APP_URL;
    link.target = "_blank";
    link.rel = "noopener";
    more.appendChild(link);
    more.appendChild(document.createTextNode(" for your saved chats"));
    panel.appendChild(more);

    setBusy(busy);
    scrollDown();
    input.focus();
  }

  function setBusy(value) {
    busy = value;
    if (sendButton) sendButton.disabled = value;
  }

  function scrollDown() {
    if (body) body.scrollTop = body.scrollHeight;
  }

  function botBubble(text) {
    var bubbleNode = el("div", "msg bot");
    bubbleNode.innerHTML = formatAnswer(text);
    return bubbleNode;
  }

  function renderMessage(message) {
    if (message.role === "user") return el("div", "msg user", message.content);
    if (message.error) return el("div", "msg err", message.content);

    var node = botBubble(message.content);
    if (message.sources && message.sources.length) node.appendChild(renderSources(message.sources));
    return node;
  }

  function renderSources(sources) {
    var box = el("div", "src");
    box.appendChild(el("b", "", "Sources"));
    sources.forEach(function (source) {
      var details = el("details");
      var label = "📄 " + (source.document_name || "Document");
      if (source.page !== null && source.page !== undefined) label += " — page " + source.page;
      if (source.section) label += " · " + source.section;
      details.appendChild(el("summary", "", label));
      if (source.passage) details.appendChild(el("div", "", source.passage));
      box.appendChild(details);
    });
    return box;
  }

  // Safe, minimal Markdown: the text is escaped first, then **bold**,
  // lists and paragraphs are added. No HTML from the answer is ever used.
  function formatAnswer(text) {
    var escaped = String(text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
    escaped = escaped.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");

    var html = "";
    var list = null;
    escaped.split(/\n/).forEach(function (line) {
      var bullet = line.match(/^\s*[-*•]\s+(.*)$/);
      var numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
      var kind = bullet ? "ul" : numbered ? "ol" : null;
      if (list && kind !== list) { html += "</" + list + ">"; list = null; }
      if (kind) {
        if (!list) { html += "<" + kind + ">"; list = kind; }
        html += "<li>" + (bullet || numbered)[1] + "</li>";
      } else if (line.trim()) {
        html += "<p>" + line.replace(/^#+\s*/, "") + "</p>";
      }
    });
    if (list) html += "</" + list + ">";
    return html;
  }

  // Only finished question-and-answer pairs, so follow-ups make sense
  function recentHistory() {
    var earlier = [];
    for (var i = 0; i + 1 < state.messages.length; i++) {
      var question = state.messages[i], reply = state.messages[i + 1];
      if (question.role === "user" && reply.role === "assistant" && !reply.error) {
        earlier.push({ role: "user", content: question.content });
        earlier.push({ role: "assistant", content: reply.content });
      }
    }
    return earlier.slice(-HISTORY_TO_SEND);
  }

  function api(path, options) {
    options = options || {};
    options.headers = Object.assign({
      "Content-Type": "application/json",
      "Authorization": "Bearer " + state.token
    }, options.headers || {});
    return fetch(API + path, options);
  }

  // The chat is saved like in the main app, so it appears in "Your chats"
  function ensureConversation(question) {
    if (state.conversationId) return Promise.resolve(state.conversationId);
    return api("/conversations", { method: "POST", body: JSON.stringify({ title: question.slice(0, 80) }) })
      .then(function (response) { return response.ok ? response.json() : {}; })
      .then(function (data) { state.conversationId = data.id || null; return state.conversationId; })
      .catch(function () { return null; });   // not saved, but the chat still works
  }

  function ask(text) {
    var question = (text || "").trim();
    if (!question || busy) return;

    var history = recentHistory();
    state.messages.push({ role: "user", content: question });
    save();
    var chips = body.querySelector(".chips");
    if (chips) chips.remove();
    body.appendChild(renderMessage(state.messages[state.messages.length - 1]));
    input.value = "";
    setBusy(true);

    var answerNode = el("div", "msg bot");
    answerNode.appendChild(el("span", "typing", "Searching the policies..."));
    body.appendChild(answerNode);
    scrollDown();

    var answer = "";

    ensureConversation(question)
      .then(function (conversationId) {
        return api("/chat/stream", {
          method: "POST",
          body: JSON.stringify({ question: question, history: history, conversation_id: conversationId })
        });
      })
      .then(function (response) {
        if (response.status === 401) {
          throw { expired: true };
        }
        if (!response.ok) {
          return response.json().catch(function () { return {}; }).then(function (data) {
            throw new Error(errorText(data, "Unable to process your question."));
          });
        }
        return readStream(response, function (piece) {
          answer += piece;
          answerNode.innerHTML = formatAnswer(answer + " ▌");
          scrollDown();
        });
      })
      .then(function (done) {
        var message = {
          role: "assistant",
          content: done.answer || answer || NOT_FOUND,
          sources: done.sources || []
        };
        state.messages.push(message);
        answerNode.replaceWith(renderMessage(message));
      })
      .catch(function (err) {
        if (err && err.expired) {
          logout("Your session has expired. Please log in again.");
          return;
        }
        var detail = err && err.message === "Failed to fetch"
          ? "Cannot reach the Policy Assistant server."
          : (err && err.message) || "Unable to process your question.";
        var message = { role: "assistant", content: detail, error: true };
        state.messages.push(message);
        answerNode.replaceWith(renderMessage(message));
      })
      .then(function () {
        save();
        setBusy(false);
        scrollDown();
        if (input && panel.contains(input)) input.focus();
      });
  }

  // The answer arrives as one JSON object per line (see /chat/stream)
  function readStream(response, onToken) {
    var reader = response.body.getReader();
    var decoder = new TextDecoder();
    var buffer = "";
    var done = null;

    function handle(line) {
      if (!line.trim()) return;
      var event = JSON.parse(line);
      if (event.type === "token") onToken(event.text);
      else if (event.type === "done") done = event;
      else throw new Error(event.detail || "Unable to process your question.");
    }

    function pump() {
      return reader.read().then(function (part) {
        if (part.done) {
          handle(buffer);
          if (!done) throw new Error("The answer was interrupted. Please try again.");
          return done;
        }
        buffer += decoder.decode(part.value, { stream: true });
        var lines = buffer.split("\n");
        buffer = lines.pop();
        lines.forEach(handle);
        return pump();
      });
    }

    return pump();
  }
})();
