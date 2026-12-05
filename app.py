import os
import streamlit as st
from dotenv import load_dotenv
from ai_engine import read_pdf, create_study_plan, ask_tutor, create_quiz

load_dotenv()

# Safely read API key from local .env OR Streamlit Cloud Secrets
default_api_key = os.getenv("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY", "")

st.set_page_config(page_title="AI Study Tutor", page_icon="🎓", layout="wide")
st.title("🎓 AI Study Tutor")

# 1. Private Browser Memory (Session State)
if "pages" not in st.session_state:
    st.session_state.pages = []
if "topics" not in st.session_state:
    st.session_state.topics = []
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "current_quiz" not in st.session_state:
    st.session_state.current_quiz = None
if "quiz_submitted" not in st.session_state:
    st.session_state.quiz_submitted = None
if "scores" not in st.session_state:
    st.session_state.scores = {}

# 2. Sidebar: API Fallback, Upload & Progress Tracker
with st.sidebar:
    st.header("📚 Study Material")
    uploaded_file = st.file_uploader("Upload PDF Notes", type=["pdf"])

    # Optional backup API key for classmates during heavy exam traffic
    with st.expander("⚙️ API Key Settings (Optional)"):
        custom_key = st.text_input("Use your own Gemini API Key:", type="password")
    
    active_api_key = custom_key.strip() if custom_key else default_api_key

    if uploaded_file and st.button("Process Notes"):
        if not active_api_key:
            st.error("Missing API Key! Add one in settings.")
        else:
            with st.spinner("Reading PDF & creating study plan..."):
                try:
                    st.session_state.pages = read_pdf(uploaded_file)
                    plan = create_study_plan(active_api_key, st.session_state.pages)
                    st.session_state.topics = plan.topics
                    st.session_state.chat_history = []
                    st.session_state.current_quiz = None
                    st.session_state.quiz_submitted = None
                    st.session_state.scores = {}
                    st.success("Study plan ready!")
                except Exception as e:
                    st.error(f"Error processing notes (check API quota): {e}")

    # Progress Tracker Section
    if st.session_state.topics:
        st.divider()
        st.subheader("📈 Your Study Tracker")
        total = len(st.session_state.topics)
        completed = sum(1 for t in st.session_state.topics if st.session_state.scores.get(t.title, 0) >= 3)
        
        st.progress(completed / total)
        st.caption(f"Completed: {completed} / {total} Topics (Pass mark: 3/5)")

        for t in st.session_state.topics:
            best = st.session_state.scores.get(t.title, None)
            if best is not None and best >= 3:
                st.markdown(f"✅ **{t.title}** (Best: {best}/5)")
            elif best is not None:
                st.markdown(f"🔄 **{t.title}** (Best: {best}/5)")
            else:
                st.markdown(f"⏳ {t.title}")

# 3. Main Learning Workspace
if st.session_state.topics:
    topic_titles = [t.title for t in st.session_state.topics]
    selected_topic = st.selectbox("Choose a Topic to Study:", topic_titles)

    current_topic_obj = next(t for t in st.session_state.topics if t.title == selected_topic)
    st.caption(current_topic_obj.summary)

    tab_learn, tab_quiz = st.tabs(["💬 Interactive Tutor", "📝 Topic Quiz"])

    # --- TAB 1: CHATBOT TUTOR ---
    with tab_learn:
        if st.button("Start / Reset Lesson"):
            st.session_state.chat_history = []
            with st.spinner("Tutor is preparing your lesson..."):
                first_lesson = ask_tutor(
                    active_api_key, selected_topic,
                    "Introduce this topic and teach me the first core concept.",
                    st.session_state.pages, []
                )
                st.session_state.chat_history.append({"role": "assistant", "content": first_lesson})

        for msg in st.session_state.chat_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        if user_msg := st.chat_input("Ask a question or answer the tutor..."):
            st.session_state.chat_history.append({"role": "user", "content": user_msg})
            with st.chat_message("user"):
                st.markdown(user_msg)

            with st.chat_message("assistant"):
                with st.spinner("Checking your notes..."):
                    reply = ask_tutor(
                        active_api_key, selected_topic, user_msg,
                        st.session_state.pages, st.session_state.chat_history
                    )
                    st.markdown(reply)
            st.session_state.chat_history.append({"role": "assistant", "content": reply})

    # --- TAB 2: MCQ QUIZ & EXPLANATIONS ---
    with tab_quiz:
        if st.button("Generate 5-Question Quiz"):
            with st.spinner("Creating MCQs from your notes..."):
                st.session_state.current_quiz = create_quiz(
                    active_api_key, selected_topic, st.session_state.pages
                )
                st.session_state.quiz_submitted = None

        if st.session_state.current_quiz:
            quiz = st.session_state.current_quiz
            with st.form("quiz_form"):
                user_answers = {}
                for idx, q in enumerate(quiz.questions):
                    st.markdown(f"**Q{idx + 1}. {q.question}**")
                    user_answers[idx] = st.radio(
                        "Select your answer:", q.options, key=f"q_{idx}", index=None
                    )
                    st.write("---")

                if st.form_submit_button("Submit Quiz"):
                    score = sum(1 for idx, q in enumerate(quiz.questions) if user_answers[idx] == q.correct_answer)
                    st.session_state.quiz_submitted = {"answers": user_answers, "score": score}
                    prev_best = st.session_state.scores.get(selected_topic, 0)
                    st.session_state.scores[selected_topic] = max(prev_best, score)
                    st.rerun()

            # Display results & explanations persistently after submit
            if st.session_state.quiz_submitted:
                res = st.session_state.quiz_submitted
                st.subheader(f"🎯 Your Score: {res['score']} / {len(quiz.questions)}")
                for idx, q in enumerate(quiz.questions):
                    chosen = res["answers"][idx]
                    if chosen == q.correct_answer:
                        st.success(f"Q{idx + 1}: Correct! ({chosen})")
                    else:
                        st.error(f"Q{idx + 1}: Incorrect. You picked '{chosen}'. Correct answer: '{q.correct_answer}'")
                    st.info(f"**Explanation:** {q.explanation}")
else:
    st.info("👈 Upload a PDF in the sidebar and click 'Process Notes' to begin!")
