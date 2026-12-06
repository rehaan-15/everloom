/* ==========================================================================
   EVERLOOM ASSISTANT — Rule-Based Customer & Artisan Support Chatbot
   ========================================================================== */

(function () {
  const WELCOME_MESSAGE =
    "Hello! Welcome to EVERLOOM. I'm your virtual assistant. How can I help you today?";
  const FALLBACK_MESSAGE =
    "I'm sorry, I couldn't understand that question. Please try asking about registration, products, orders or artisan services.";
  const STORAGE_KEY = "everloom_chatbot_history_v1";

  const SUGGESTED_QUESTIONS = [
    "What is Everloom?",
    "How can I register?",
    "How can I become an artisan?",
    "How do I add products to my cart?",
    "How can I track my order?",
  ];

  const KNOWLEDGE_BASE = [
    {
      patterns: [
        /\bwhat\s+is\s+everloom\b/,
        /\babout\s+everloom\b/,
        /\btell\s+me\s+about\s+everloom\b/,
        /\bwho\s+are\s+you\b/,
      ],
      response:
        "EVERLOOM is an online marketplace connecting customers with local artisans and traditional handmade products.",
    },
    {
      patterns: [
        /\bpurpose\b/,
        /\bwhy\s+everloom\b/,
        /\bmission\b/,
        /\bgoal\b/,
        /\bfair\s*trade\b/,
        /\bsocial\s*responsibility\b/,
      ],
      response:
        "EVERLOOM empowers local Indian artisans, preserves traditional craft heritage, reduces dependency on middlemen, and helps craftspeople reach customers directly with fair visibility.",
    },
    {
      patterns: [
        /\bbecome\s+an\s+artisan\b/,
        /\bjoin\s+as\s+(an\s+)?artisan\b/,
        /\bartisan\s+registr/,
        /\bapply\s+as\s+(an\s+)?artisan\b/,
        /\bregister\s+as\s+(an\s+)?artisan\b/,
      ],
      response:
        "Click on Become an Artisan, register with your details and submit your application. An administrator will review your registration.",
    },
    {
      patterns: [
        /\bupload\s+(my\s+)?products\b/,
        /\bsell\s+(my\s+)?products\b/,
        /\bsell\s+crafts\b/,
        /\badd\s+my\s+products\b/,
        /\blist\s+products\b/,
        /\bhow\s+can\s+i\s+sell\b/,
      ],
      response:
        "Register as an artisan, get your account approved and use your artisan dashboard to upload and manage your handmade products.",
    },
    {
      patterns: [
        /\bhow\s+can\s+i\s+register\b/,
        /\bhow\s+do\s+i\s+register\b/,
        /\bsign\s*up\b/,
        /\bcreate\s+(an\s+)?account\b/,
        /\bregister\b/,
      ],
      response:
        "Click Register in the top navigation bar, choose either Customer or Artisan, fill in your contact and profile details, and submit the form.",
    },
    {
      patterns: [
        /\bfind\s+products\b/,
        /\bsearch\s+products\b/,
        /\bbrowse\s+products\b/,
        /\bcategories\b/,
        /\bmarketplace\b/,
        /\bfilter\b/,
      ],
      response:
        "Visit the Marketplace page where you can search crafts by keyword, filter by categories like Pottery, Handloom, Wooden Crafts, or Bamboo Crafts, and sort by price.",
    },
    {
      patterns: [
        /\badd\s+(products\s+|items\s+)?to\s+(my\s+)?cart\b/,
        /\bshopping\s+cart\b/,
        /\bcart\b/,
      ],
      response:
        "Open any craft in the Marketplace or Product Details page, choose your desired quantity within available stock, and click Add to Cart.",
    },
    {
      patterns: [
        /\bplace\s+(an\s+)?order\b/,
        /\bcheckout\b/,
        /\bbuy\s+now\b/,
        /\bhow\s+to\s+buy\b/,
        /\bpurchase\b/,
      ],
      response:
        "Log in to your customer account, review items in your Cart, click Proceed to Checkout, confirm your delivery address, and submit your order.",
    },
    {
      patterns: [
        /\btrack\s+(my\s+)?order\b/,
        /\border\s+status\b/,
        /\bmy\s+orders\b/,
        /\bwhere\s+is\s+my\s+order\b/,
      ],
      response:
        "Log in to your customer account and visit the My Orders section to check your order status.",
    },
    {
      patterns: [
        /\bcontact\s+(an\s+)?artisan\b/,
        /\bknow\s+your\s+artisan\b/,
        /\bwho\s+made\b/,
        /\bartisan\s+story\b/,
        /\bartisan\s+profile\b/,
      ],
      response:
        "Visit the Explore Artisans page or click an artisan's name on any Product Details page to view their biography, craft region, contact info, and handmade collection.",
    },
    {
      patterns: [/^(hi|hello|hey|namaste)\b/],
      response:
        "Namaste! Ask me anything about registering, exploring Indian handicrafts, becoming an artisan, managing your cart, or tracking orders on EVERLOOM.",
    },
    {
      patterns: [/\bthank(s|\s+you)\b/],
      response:
        "You're very welcome! Thank you for supporting traditional artisans on EVERLOOM.",
    },
  ];

  function getBotReply(rawText) {
    const text = (rawText || "").toLowerCase().trim();
    if (!text) return FALLBACK_MESSAGE;

    for (const rule of KNOWLEDGE_BASE) {
      for (const regex of rule.patterns) {
        if (regex.test(text)) {
          return rule.response;
        }
      }
    }
    return FALLBACK_MESSAGE;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const launcher = document.getElementById("everloomChatLauncher");
    const chatWindow = document.getElementById("everloomChatWindow");
    const closeBtn = document.getElementById("everloomChatClose");
    const messagesBox = document.getElementById("everloomChatMessages");
    const suggestionsBox = document.getElementById("everloomChatSuggestions");
    const chatForm = document.getElementById("everloomChatForm");
    const chatInput = document.getElementById("everloomChatInput");

    if (!launcher || !chatWindow || !messagesBox || !chatForm || !chatInput) {
      return;
    }

    function loadHistory() {
      try {
        const raw = sessionStorage.getItem(STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length > 0) return parsed;
        }
      } catch (e) {
        // Ignore storage errors
      }
      return [{ sender: "bot", text: WELCOME_MESSAGE }];
    }

    function saveHistory(history) {
      try {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(history));
      } catch (e) {
        // Ignore storage errors
      }
    }

    let history = loadHistory();

    function renderMessages() {
      messagesBox.innerHTML = "";
      history.forEach((msg) => {
        const bubble = document.createElement("div");
        bubble.className = `chat-bubble ${msg.sender === "user" ? "user" : "bot"}`;
        bubble.textContent = msg.text;
        messagesBox.appendChild(bubble);
      });
      messagesBox.scrollTop = messagesBox.scrollHeight;
    }

    function sendUserMessage(text) {
      const trimmed = (text || "").trim();
      if (!trimmed) return;
      history.push({ sender: "user", text: trimmed });
      const reply = getBotReply(trimmed);
      history.push({ sender: "bot", text: reply });
      saveHistory(history);
      renderMessages();
      chatInput.value = "";
      chatInput.focus();
    }

    if (suggestionsBox) {
      suggestionsBox.innerHTML = "";
      SUGGESTED_QUESTIONS.forEach((q) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chat-chip";
        chip.textContent = q;
        chip.addEventListener("click", () => sendUserMessage(q));
        suggestionsBox.appendChild(chip);
      });
    }

    renderMessages();

    launcher.addEventListener("click", () => {
      const willOpen = !chatWindow.classList.contains("open");
      chatWindow.classList.toggle("open", willOpen);
      launcher.setAttribute("aria-expanded", String(willOpen));
      if (willOpen) {
        messagesBox.scrollTop = messagesBox.scrollHeight;
        chatInput.focus();
      }
    });

    if (closeBtn) {
      closeBtn.addEventListener("click", () => {
        chatWindow.classList.remove("open");
        launcher.setAttribute("aria-expanded", "false");
      });
    }

    chatForm.addEventListener("submit", (e) => {
      e.preventDefault();
      sendUserMessage(chatInput.value);
    });
  });
})();
