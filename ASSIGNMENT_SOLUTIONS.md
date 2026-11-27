# Module 9 — Improving AI Applications (Assignment Solutions)

**Application:** Vortex AI Chatbot (`FastAPI` + `Google Gemini 3.8 Flash` + `Stitch Tailwind UI`)  
**Live URL:** `http://localhost:8001`

---

## Q1 — Identify Problems in AI Responses

Tested the AI application with the 4 required problem prompt types:

| Prompt Type | Prompt | Generated Response (Summary) | Identified Problem | Observation |
|---|---|---|---|---|
| **Very general question** | `"Tell me everything."` | *"That topic is very broad. What specific subject would you like to learn about today?"* | **Relevance / Scope** | Without a specific topic, the AI cannot give a useful answer and must ask a clarifying question. |
| **Unclear expected response** | `"Tell me about Python."` | Gives a broad overview of Python's creator, year (1991), and general features. | **Accuracy / Clarity** | Because no audience level or focus (syntax, web dev, data science) was given, the answer is generic. |
| **Requests large amount of info** | `"Explain all programming languages, their history, use cases, syntax, pros and cons."` | States there are thousands of languages and only summarizes foundational ones (starting with C). | **Response Length / Completeness** | Asking for too much in one prompt exceeds practical response length and forces truncation/omission. |
| **No structure specified** | `"What is machine learning?"` | Explains ML definition and types. | **Formatting** | Without explicit formatting rules (or system prompt constraints), raw AI output tends to be dense paragraphs instead of scannable sections. |

---

## Q2 — Improve Response Formatting

**Topic:** How HTTP and REST APIs work for a beginner (`topic="education"`)

### Original Response (Unstructured)
> HTTP stands for Hypertext Transfer Protocol and it is used by web browsers and servers to communicate by sending requests and receiving responses over the internet, while REST APIs use HTTP methods like GET and POST to exchange data usually in JSON format between a client and a server.

### Improved Response (Vortex `prompt_builder.py` Output)
> ## What is HTTP?
> **HTTP** stands for *Hypertext Transfer Protocol*. It is the set of rules used by computers to communicate and transfer data across the World Wide Web.
>
> Think of HTTP like a messenger:
> * **The Client (You):** Your web browser or mobile app asks for information (sends a **Request**).
> * **The Server:** A computer storing the website's data receives the request and sends the data back (**Response**).

### Comparison
The **improved response** provides a much better user experience because it uses clear `##` headings, bold key terms, a beginner-friendly analogy (*messenger*), and bullet points. Beginners can scan and understand the core concept in seconds rather than reading a dense wall of text.

---

## Q3 — Improve the Quality of a Prompt

| # | Original Prompt | Improved Prompt | Result / Observation |
|---|---|---|---|
| **A** | `"Tell me about Java."` | `"Explain Java programming language for a beginner. Include: what it is, where it is used, key features, and a simple Hello World code example."` | Produced a focused beginner guide covering WORA/JVM, real-world uses (Android, enterprise), and a clean Java code block. |
| **B** | `"Write an email."` | `"Write a professional email to a client apologizing for a delayed project delivery. Keep it polite, under 150 words, and include a proposed new deadline of 2 weeks."` | Generated a ready-to-send client apology email with a clear subject line, polite tone, word limit compliance, and 2-week deadline placeholder. |
| **C** | `"Explain AI."` | `"Explain Artificial Intelligence to a 10th grade student in simple terms. Cover what AI is, 3 real-world examples of AI we use daily, and how it differs from normal software. Use bullet points."` | Returned a concise, age-appropriate explanation with bullet points, 3 relatable daily examples, and a clear comparison to traditional software. |

---

## Q4 — Handle Unexpected User Input

Tested against `app/services/gemini_service.py` and the Vortex UI (`http://localhost:8001`):

| Test | Input / Situation | Application Behavior |
|---|---|---|
| **1** | **Normal input** (`"Explain Python loops for a beginner"`) | Returns `status: "success"` with a formatted markdown response including headings, bullet points, and code blocks. |
| **2** | **Empty input** (`""` or whitespace) | Caught before calling Gemini API (`error_type: "empty_input"`). Displays `⚠️ Please enter a message. I need some input to help you!` and stays usable. |
| **3** | **Invalid / unexpected input** (`"a"` — < 3 chars) | Caught by length validation (`error_type: "invalid_input"`). Displays `⚠️ Your message is too short. Could you please provide more details?` without crashing. |
| **4** | **API-related failure** (Missing key / Rate limit / Network error) | Caught in `try/except` (`error_type: "api_config_error"` / `"rate_limit"` / `"network_error"`). Displays a friendly error banner in the chat UI and keeps the input composer active. |

---

## Q5 — Improve the Existing AI Application

### Improvements Made
1. **Structured System Prompts (`app/utils/prompt_builder.py`):** Enforces headings (`##`), bullet/numbered lists, concise answers, code blocks, single clarifying questions, and topic-specific focus (`general`, `coding`, `education`, `science`, `business`).
2. **Graceful Error Handling (`app/services/gemini_service.py`):** Validates empty/short inputs locally before making API calls (avoiding unnecessary requests) and handles missing keys, rate limits, and network failures cleanly.
3. **Interactive Dashboard (`static/index.html` + `app/__init__.py`):** Connected the Stitch UI to `/api/chat` and `/api/health` with live API status indicator, topic selector, markdown rendering, copy/bookmark actions, and preloaded Module 9 test history.

### Five Test Inputs & Results

| # | Test Input | Topic | Generated Result (Summary) |
|---|---|---|---|
| **1** | `"Explain Python functions for a beginner with a short example."` | `coding` | Structured explanation of `def`, parameters, and a working Python `greet()` code block. |
| **2** | `"Explain how HTTP and REST APIs work for a beginner."` | `education` | Step-by-step messenger analogy explaining Client Requests and Server Responses. |
| **3** | `"Explain Java programming language for a beginner..."` | `coding` | Overview of Java, JVM/WORA, use cases, and `Hello World` code block. |
| **4** | `"Write a professional email to a client apologizing for a delayed project delivery..."` | `business` | Polite, under-150-word client email with subject line and 2-week revised timeline. |
| **5** | `""` (Empty input) | `general` | Blocked unnecessary API call and returned `⚠️ Please enter a message. I need some input to help you!`. |
