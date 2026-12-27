"""Knowledge-base grounded project chat."""
import re

FAQS = [
    {"question": "What does this pilot do?", "keywords": ["pilot", "purpose", "routing system"]},
    {"question": "What data does the system use?", "keywords": ["data", "synthetic", "inputs", "tables"]},
    {"question": "What does each agent do?", "keywords": ["agents", "agent roles", "workflow"]},
    {"question": "How are passenger allocations optimized?", "keywords": ["optimization", "solver", "allocation", "cp-sat"]},
    {"question": "How does the demand multiplier work?", "keywords": ["demand multiplier", "demand factor", "passenger count"]},
    {"question": "What do the predictive models do?", "keywords": ["predictive", "prediction", "risk model", "cost model"]},
    {"question": "How do I convert scenario text to JSON?", "keywords": ["scenario text", "scenario json", "convert text", "json"]},
    {"question": "How does partial-service recovery work?", "keywords": ["partial service", "recovery", "unserved", "disruption"]},
    {"question": "Where are my results saved?", "keywords": ["saved", "outputs", "results", "scenario snapshot"]},
    {"question": "What is saved in each run folder?", "keywords": ["run folder", "outputs runs", "plot folders", "run files"]},
]


def _normalize(text):
    return " ".join(re.findall(r"[a-z0-9/]+", str(text).lower()))


def find_faq(question):
    """Find an exact or phrase-keyword FAQ match; return None for other questions."""
    query = _normalize(question)
    for item in FAQS:
        if query == _normalize(item["question"]):
            return item
    matches = [item for item in FAQS
               if any(_normalize(keyword) in query for keyword in item["keywords"])]
    return max(matches, key=lambda item: sum(_normalize(keyword) in query for keyword in item["keywords"]),
               default=None)


def chat_answer(question, history, provider):
    """Retrieve current Data/Docs passages and answer only from those sources."""
    from LLMs.llm_factory import answer_system_question
    from Helpers.knowledge_base import format_knowledge, retrieve_knowledge
    from Frontend.settings import allowed_providers

    messages = list(history or [])
    question = str(question or "").strip()
    if not question:
        return messages
    configured = [item for item in allowed_providers() if item != "none"]
    if not provider and len(configured) == 1:
        provider = configured[0]
    if provider in ("ollama", "openai"):
        try:
            previous_questions = [
                str(item.get("content", "")).strip()
                for item in messages[-6:]
                if item.get("role") == "user" and str(item.get("content", "")).strip()
            ][-2:]
            retrieval_query = question
            if previous_questions and re.search(r"^\s*(it|that|this|those|they|them|these|why|how|what about)\b", question.lower()):
                retrieval_query = "Prior questions: " + " | ".join(previous_questions) + "\nCurrent question: " + question
            passages = retrieve_knowledge(retrieval_query, limit=8)
            answer = answer_system_question(
                question, format_knowledge(passages), provider,
                conversation_history=messages[-6:],
            )
        except ValueError as exc:
            answer = f"I couldn't answer that just now: {exc}"
        except Exception as exc:
            answer = f"I couldn't search the project knowledge base just now: {exc}"
    else:
        answer = "I don’t know yet. Select a configured Ollama or OpenAI provider so I can answer from the project knowledge base."
    messages.extend([
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ])
    return messages


def submit_chat_question(question, history, provider):
    return "", chat_answer(question, history, provider)
