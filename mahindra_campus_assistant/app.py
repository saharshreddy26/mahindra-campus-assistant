import os
import streamlit as st
from datetime import date
from database import (
    init_db, add_document, search_chunks, list_items, list_documents,
    delete_document, get_stats
)
from processor import extract_pdf_text, fetch_official_page, clean_text

st.set_page_config(
    page_title="Mahindra University Campus Assistant",
    page_icon="🎓",
    layout="wide"
)

init_db()

st.markdown("""
<style>
.block-container {padding-top: 1.4rem; max-width: 1150px;}
.main-title {font-size: 2rem; font-weight: 750; color: #8d1238;}
.sub-title {color: #666; margin-top: -12px;}
div[data-testid="stMetric"] {background: #faf7f8; padding: 14px; border-radius: 12px;}
</style>
""", unsafe_allow_html=True)

st.markdown("<div class='main-title'>🎓 Mahindra University</div>", unsafe_allow_html=True)
st.markdown("<div class='sub-title'>Intelligent Campus Assistant</div>", unsafe_allow_html=True)

with st.sidebar:
    st.header("Campus Assistant")
    page = st.radio(
        "Navigate",
        ["Home", "Events", "Club Activities", "Assignments & Projects",
         "Other Deadlines", "Admin / Upload"]
    )
    st.divider()
    st.caption("Information is shown only when supported by uploaded documents or approved official webpages.")
    st.caption("Prototype database is stored locally on the computer running this app.")

def show_search_results(query):
    results = search_chunks(query, limit=8)
    st.subheader("What I searched")
    if not results:
        st.info("No matching information was found in the available university sources.")
        return
    for result in results:
        st.markdown(f"**{result['title']}** · {result['source_type']} · {result['category']}")
    st.subheader("Assistant's answer")
    if not results:
        st.write("Information not available in the uploaded or approved sources.")
    else:
        st.write("I found the following information in the available sources. Please use the supporting excerpts below to verify the details.")
        for i, result in enumerate(results[:4], start=1):
            st.markdown(f"**{i}. {result['title']}**")
            st.write(result["excerpt"])
            st.caption(
                f"Source: {result['title']} | Professor: {result['professor'] or 'Not identified'} "
                f"| Announcement date: {result['announcement_date'] or 'Not provided'}"
            )
            if result["url"]:
                st.link_button("Open official webpage", result["url"])
            st.divider()

def search_box():
    query = st.text_input(
        "Ask your university question",
        placeholder="e.g. When is the registration deadline for the next event?",
        key="main_search"
    )
    if st.button("Search", type="primary", key="search_button"):
        if query.strip():
            show_search_results(query)
        else:
            st.warning("Please enter a question.")

def show_category(category):
    st.title(category)
    st.caption("Browse information extracted from uploaded university documents and approved official webpages.")
    items = list_items(category=category)
    if not items:
        st.info("Information not received yet. No verified entries are available in this category.")
        return
    for item in items:
        with st.container(border=True):
            st.subheader(item["title"])
            cols = st.columns(2)
            cols[0].write(f"**Event / activity date:** {item['event_date'] or 'Not provided'}")
            cols[1].write(f"**Registration / submission deadline:** {item['deadline'] or 'Not provided'}")
            st.write(f"**Branch:** {item['branch'] or 'Not specified'}")
            st.write(f"**Professor / faculty contact:** {item['professor'] or 'Not identified'}")
            st.write(item["summary"] or "No additional summary is available.")
            st.caption(f"Source: {item['source_title']} · {item['source_type']}")
            if item["url"]:
                st.link_button("View source webpage", item["url"])

if page == "Home":
    st.title("Campus Assistant")
    st.write("Find university announcements, events and deadlines in one place.")
    search_box()

    st.subheader("Explore campus information")
    cards = [
        ("Events", "University events, fests, workshops and seminars", "📅"),
        ("Club Activities", "Club meetings, recruitment and competitions", "👥"),
        ("Assignments & Projects", "Assignments, project work and submission dates", "📚"),
        ("Other Deadlines", "Registrations, applications and other deadlines", "📋")
    ]
    cols = st.columns(2)
    for i, (name, description, icon) in enumerate(cards):
        with cols[i % 2]:
            with st.container(border=True):
                st.markdown(f"### {icon} {name}")
                st.write(description)
                if st.button(f"Open {name}", key=f"open_{i}", use_container_width=True):
                    st.session_state["selected_category"] = name
                    st.rerun()

    selected = st.session_state.get("selected_category")
    if selected:
        st.divider()
        show_category(selected)

    st.subheader("Upcoming deadlines and activities")
    upcoming = list_items(upcoming_only=True, limit=10)
    if not upcoming:
        st.info("No upcoming dates are currently available in the database.")
    else:
        for item in upcoming:
            when = item["deadline"] or item["event_date"] or "Date not provided"
            st.markdown(f"- **{item['title']}** — {when} · {item['category']}")

elif page == "Events":
    show_category("Events")
elif page == "Club Activities":
    show_category("Club Activities")
elif page == "Assignments & Projects":
    show_category("Assignments & Projects")
elif page == "Other Deadlines":
    show_category("Other Deadlines")

elif page == "Admin / Upload":
    st.title("Admin / Upload Centre")
    st.warning("Only upload documents you are authorized to share. Review PDFs for private student information before uploading. The app removes common email header lines and email addresses, but automated filtering cannot guarantee removal of every personal detail.")

    expected_password = st.secrets.get(
    "CAMPUS_ADMIN_PASSWORD",
    os.getenv("CAMPUS_ADMIN_PASSWORD", "")
)
    if not expected_password:
        st.error("Admin upload is locked. Set the CAMPUS_ADMIN_PASSWORD environment variable before starting the app.")
        st.stop()

    password = st.text_input("Admin password", type="password")
    if password != expected_password:
        st.info("Enter the admin password to manage the knowledge database.")
        st.stop()

    st.success("Admin access enabled.")
    tab1, tab2, tab3 = st.tabs(["Upload PDF", "Add official webpage", "Database"])

    with tab1:
        uploaded = st.file_uploader("Choose a university email PDF or notice", type=["pdf"])
        if uploaded:
            title = st.text_input("Document title", value=uploaded.name)
            category = st.selectbox(
                "Category",
                ["Events", "Club Activities", "Assignments & Projects", "Other Deadlines", "General University Information"]
            )
            branch = st.text_input("Branch / school (optional)")
            professor = st.text_input("Professor name (only if clearly stated in the source)")
            announcement_date = st.text_input("Announcement date (optional, as written in source)")
            event_date = st.text_input("Event / assignment date (optional)")
            deadline = st.text_input("Registration / submission deadline (optional)")
            approved = st.checkbox("I have permission to upload this document and have reviewed it for personal or confidential information.")
            if st.button("Process and add PDF", type="primary"):
                if not approved:
                    st.error("Please confirm that you are authorized to upload this document and have reviewed it.")
                else:
                    try:
                        raw_text = extract_pdf_text(uploaded.getvalue())
                        safe_text = clean_text(raw_text)
                        if len(safe_text.strip()) < 30:
                            st.error("Very little text was extracted. This may be a scanned PDF. OCR is not included in this prototype.")
                        else:
                            doc_id = add_document(
                                title=title, source_type="Uploaded PDF", category=category,
                                branch=branch, professor=professor,
                                announcement_date=announcement_date, event_date=event_date,
                                deadline=deadline, text=safe_text, url=""
                            )
                            st.success(f"Document processed. Document ID: {doc_id}")
                            st.info("The original PDF is not retained by this prototype; extracted, cleaned text and source details are stored locally.")
                    except Exception as e:
                        st.error(f"Could not process this PDF: {e}")

    with tab2:
        st.write("Add a public university webpage. Only the official Mahindra University domain is accepted by default.")
        url = st.text_input("Official webpage URL")
        web_title = st.text_input("Page title")
        web_category = st.selectbox(
            "Page category",
            ["Events", "Club Activities", "Assignments & Projects", "Other Deadlines", "General University Information"],
            key="webcat"
        )
        web_branch = st.text_input("Branch / school (optional)", key="webbranch")
        if st.button("Fetch and add webpage"):
            try:
                page_title, page_text = fetch_official_page(url)
                cleaned = clean_text(page_text)
                if len(cleaned.strip()) < 30:
                    st.error("The webpage did not provide enough readable text.")
                else:
                    doc_id = add_document(
                        title=web_title.strip() or page_title or url,
                        source_type="Official webpage", category=web_category,
                        branch=web_branch, professor="", announcement_date="",
                        event_date="", deadline="", text=cleaned, url=url
                    )
                    st.success(f"Official webpage added. Document ID: {doc_id}")
            except Exception as e:
                st.error(str(e))

    with tab3:
        stats = get_stats()
        a, b = st.columns(2)
        a.metric("Documents in database", stats["documents"])
        b.metric("Searchable text sections", stats["chunks"])
        st.subheader("Stored sources")
        for doc in list_documents():
            with st.container(border=True):
                st.write(f"**{doc['title']}**")
                st.caption(f"{doc['source_type']} · {doc['category']} · Added {doc['created_at']}")
                st.write(f"Professor: {doc['professor'] or 'Not identified'}")
                if st.button("Delete this source", key=f"delete_{doc['id']}"):
                    delete_document(doc["id"])
                    st.rerun()

st.sidebar.divider()
st.sidebar.caption("Prototype · Verify every deadline against its supporting source.")
