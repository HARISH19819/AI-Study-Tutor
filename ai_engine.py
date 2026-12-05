from google.genai import types
from google import genai
from pydantic import BaseModel
from pypdf import PdfReader

class Topic(BaseModel):
    title:str
    summary:str

class StudyPlan(BaseModel):
    topics:list[Topic]

class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_answer: str
    explanation: str

class Quiz(BaseModel):
    questions: list[QuizQuestion]



def create_study_plan(api_key,pages):
    combined_text="\n".join(p["text"] for p in pages)

    client=genai.Client(api_key=api_key)
    response=client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=f"break this study notes into ordered learning topics: {combined_text}",
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=StudyPlan.model_json_schema(),
        ),
    )

    return StudyPlan.model_validate_json(response.text)


def read_pdf(uploaded_file):
    reader=PdfReader(uploaded_file)
    pages=[]

    for page_number, page in enumerate(reader.pages):
       pages.append({"page":page_number+1,"text":page.extract_text()})

    return pages


def find_relevant_pages(pages, query, top_n=3):
    query_words = set(query.lower().split())
    scored_pages = []

    for p in pages:
        page_words = set(p["text"].lower().split())
        score = len(query_words.intersection(page_words))
        scored_pages.append((score, p))

    scored_pages.sort(key=lambda x: x[0], reverse=True)
    best_pages = [p for score, p in scored_pages[:top_n]]
    return "\n\n".join([f"[Page {p['page']}]: {p['text']}" for p in best_pages])

def ask_tutor(api_key, topic, user_message, pages, chat_history):
    context = find_relevant_pages(pages, f"{topic} {user_message}")

    system_rules = f"""
    You are a friendly, patient AI Tutor teaching the topic: '{topic}'.
    Rules:
    1. Teach and answer strictly using ONLY the Study Notes provided below.
    2. Cite page numbers (e.g., 'On Page 2...') when explaining concepts.
    3. Keep explanations simple, clear, and broken into short paragraphs.
    4. End every reply with ONE short question to test if the student understood.
    5. If the answer is not in the notes, politely say it is not covered in the uploaded material.

    Study Notes:
    {context}
    """

    recent_chat = "\n".join([f"{m['role']}: {m['content']}" for m in chat_history[-6:]])
    prompt = f"Chat History:\n{recent_chat}\n\nStudent: {user_message}"

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_rules,
            temperature=0.3
        )
    )
    return response.text

def create_quiz(api_key, topic, pages):
    context = find_relevant_pages(pages, topic, top_n=4)
    prompt = f"""
    Create a 5-question multiple-choice quiz on the topic '{topic}'.
    Rules:
    1. Base all questions strictly on the Study Notes below.
    2. Give exactly 4 options per question.
    3. Make sure 'correct_answer' matches one of the 4 options word-for-word.
    4. Write a clear 'explanation' referencing the notes.

    Study Notes:
    {context}
    """

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Quiz,
            temperature=0.2
        )
    )
    return Quiz.model_validate_json(response.text)


