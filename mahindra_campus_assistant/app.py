      
import os
import streamlit as st

from database import (
    init_db,
    add_document,
    search_chunks,
    list_items,
    list_documents,
    delete_document,
    get_stats,
)

from processor import (
    extract_pdf_text,
    fetch_official_page,
    clean_text,
    extract_announcements,
)


# ==============================
# PAGE CONFIGURATION
# ==============================

st.set_page_config(
    page_title="Campus Assistant",
    page_icon="🎓",
    layout="wide",
)

init_db()

st.markdown("""
<style>
.block-container {
    padding-top: 1.4rem;
    max-width: 1150px;
}
.main-title {
    font-size: 2rem;
    font-weight: 750;
    color: #8d1238;
}
.sub-title {
    color: #666;
    margin-top: -12px;
}
div[data-testid="stMetric"] {
    background: #faf7f8;
    padding: 14px;
    border-radius: 12px;
}
</style>
""", unsafe_allow_html=True)

st.markdown(
    "<div class='main-title'>🎓 Campus Assistant</div>",
    unsafe_allow_html=True,
)

st.markdown(
    "<div class='sub-title'>Your University, One Place</div>",
    unsafe_allow_html=True,
)


# ==============================
# SIDEBAR NAVIGATION
# ==============================

with st.sidebar:

    st.header("Campus Assistant")

    page = st.radio(
        "Navigate",
        [
            "Home",
            "Events",
            "Club Activities",
            "Assignments & Projects",
            "Other Deadlines",
            "Admin / Upload",
        ],
    )

    st.divider()

    st.caption(
        "Information is shown only when supported by uploaded "
        "documents or approved official webpages."
    )

    st.caption(
        "Prototype database is stored locally on the computer "
        "running this app."
    )


# ==============================
# SEARCH FUNCTION
# ==============================

def show_search_results(query):

    results = search_chunks(query, limit=8)

    st.subheader("What I searched")

    if not results:

        st.info(
            "No matching information was found in the available university sources."
        )
        return

    for result in results:

        st.markdown(
            f"**{result['title']}** · "
            f"{result['source_type']} · {result['category']}"
        )

    st.subheader("Assistant's answer")

    st.write(
        "I found the following information in the available sources. "
        "Please use the supporting excerpts below to verify the details."
    )

    for i, result in enumerate(results[:4], start=1):

        st.markdown(f"**{i}. {result['title']}**")

        st.write(result["excerpt"])

        st.caption(
            f"Source: {result['title']} | "
            f"Professor: {result['professor'] or 'Not identified'} | "
            f"Announcement date: "
            f"{result['announcement_date'] or 'Not provided'}"
        )

        if result["url"]:

            st.link_button(
                "Open official webpage",
                result["url"],
            )

        st.divider()


def search_box():

    query = st.text_input(
        "Ask your university question",
        placeholder=(
            "e.g. When is the registration deadline for the next event?"
        ),
        key="main_search",
    )

    if st.button(
        "Search",
        type="primary",
        key="search_button",
    ):

        if query.strip():

            show_search_results(query)

        else:

            st.warning("Please enter a question.")


# ==============================
# CATEGORY DISPLAY
# ==============================

def show_category(category):

    st.title(category)

    st.caption(
        "Browse information extracted from uploaded university "
        "documents and approved official webpages."
    )

    items = list_items(category=category)

    if not items:

        st.info(
            "Information not received yet. "
            "No verified entries are available in this category."
        )
        return

    for item in items:

        with st.container(border=True):

            st.subheader(item["title"])

            cols = st.columns(2)

            cols[0].write(
                f"**Event / activity date:** "
                f"{item['event_date'] or 'Not provided'}"
            )

            cols[1].write(
                f"**Registration / submission deadline:** "
                f"{item['deadline'] or 'Not provided'}"
            )

            st.write(
                f"**Branch:** {item['branch'] or 'Not specified'}"
            )

            st.write(
                f"**Professor / faculty contact:** "
                f"{item['professor'] or 'Not identified'}"
            )

            st.write(
                item["summary"] or "No additional summary is available."
            )

            st.caption(
                f"Source: {item['source_title']} · {item['source_type']}"
            )

            if item["url"]:

                st.link_button(
                    "View source webpage",
                    item["url"],
                )


# ==============================
# PDF UPLOAD AND PROCESSING
# ==============================

def show_pdf_upload():

    st.subheader("Upload compiled university announcements")

    st.write(
        "Upload a PDF containing the university emails and announcements "
        "received during your latest collection period. "
        "The system will attempt to separate them into individual drafts."
    )

    st.warning(
        "Only upload documents you are authorized to share. "
        "Review every announcement for private student information "
        "and confidential content before saving. "
        "The privacy filter is not guaranteed to remove all personal information."
    )

    uploaded = st.file_uploader(
        "Choose compiled university PDF",
        type=["pdf"],
        key="compiled_pdf",
    )

    if uploaded is None:
        return

    if st.button(
        "Analyze PDF and prepare review",
        type="primary",
        key="analyze_pdf",
    ):

        try:

            raw_text = extract_pdf_text(uploaded.getvalue())

            if len(raw_text.strip()) < 30:

                st.error(
                    "Very little text was extracted. "
                    "The PDF may be scanned. OCR is not included."
                )
                return

            drafts = extract_announcements(
                raw_text,
                source_name=uploaded.name,
            )

            if not drafts:

                st.error("No announcement drafts could be prepared.")
                return

            st.session_state["announcement_drafts"] = drafts

            st.session_state["draft_source_name"] = uploaded.name

            st.success(
                f"Prepared {len(drafts)} announcement draft(s). "
                "Review them below."
            )

        except Exception as error:

            st.error(f"Could not analyze PDF: {error}")

    drafts = st.session_state.get("announcement_drafts", [])

    if not drafts:
        return

    st.divider()

    st.subheader("Review extracted announcements")

    st.caption(
        "Correct any mistakes. Fields that could not be identified "
        "are left blank. Only approved announcements will be saved."
    )

    approved_indices = []

    for index, draft in enumerate(drafts):

        with st.expander(
            f"Announcement {index + 1}: {draft['title']}",
            expanded=True,
        ):

            if draft.get("segmentation_note"):

                st.info(draft["segmentation_note"])

            for flag in draft.get("review_flags", []):

                st.warning(flag)

            st.text_input(
                "Title",
                value=draft["title"],
                key=f"title_{index}",
            )

            categories = [
                "Events",
                "Club Activities",
                "Assignments & Projects",
                "Other Deadlines",
                "General University Information",
            ]

            category_index = (
                categories.index(draft["category"])
                if draft["category"] in categories
                else 4
            )

            st.selectbox(
                "Category",
                categories,
                index=category_index,
                key=f"category_{index}",
            )

            st.text_input(
                "Year / branch (only if confirmed by source)",
                value=draft["branch"],
                key=f"branch_{index}",
                placeholder="Not identified",
            )

            st.text_input(
                "Professor / faculty name",
                value=draft["professor"],
                key=f"professor_{index}",
                placeholder="Not identified",
            )

            st.text_input(
                "Announcement date (YYYY-MM-DD)",
                value=draft["announcement_date"],
                key=f"announcement_date_{index}",
            )

            st.text_input(
                "Event / activity date (YYYY-MM-DD)",
                value=draft["event_date"],
                key=f"event_date_{index}",
            )

            st.text_input(
                "Registration / submission deadline (YYYY-MM-DD)",
                value=draft["deadline"],
                key=f"deadline_{index}",
            )

            st.text_area(
                "Extracted announcement content",
                value=draft["content"],
                height=180,
                key=f"content_{index}",
            )

            approved = st.checkbox(
                "I reviewed this announcement and approve it for saving.",
                key=f"approve_{index}",
            )

            if approved:

                approved_indices.append(index)

    st.write(
        f"Approved announcements: {len(approved_indices)} "
        f"out of {len(drafts)}"
    )

    if st.button(
        "Save approved announcements",
        type="primary",
        key="save_approved",
    ):

        if not approved_indices:

            st.warning(
                "Approve at least one announcement before saving."
            )
            return

        saved = 0
        errors = []

        for index in approved_indices:

            title = st.session_state.get(
                f"title_{index}", ""
            ).strip()

            content = clean_text(
                st.session_state.get(
                    f"content_{index}", ""
                )
            )

            if not title or len(content) < 30:

                errors.append(
                    f"Announcement {index + 1}: "
                    "title or content is incomplete."
                )

                continue

            try:

                add_document(
                    title=title,
                    source_type="Uploaded PDF",

                    category=st.session_state.get(
                        f"category_{index}",
                        "General University Information",
                    ),

                    branch=st.session_state.get(
                        f"branch_{index}", ""
                    ).strip(),

                    professor=st.session_state.get(
                        f"professor_{index}", ""
                    ).strip(),

                    announcement_date=st.session_state.get(
                        f"announcement_date_{index}", ""
                    ).strip(),

                    event_date=st.session_state.get(
                        f"event_date_{index}", ""
                    ).strip(),

                    deadline=st.session_state.get(
                        f"deadline_{index}", ""
                    ).strip(),

                    text=content,
                    url="",
                )

                saved += 1

            except Exception as error:

                errors.append(
                    f"Announcement {index + 1}: {error}"
                )

        if saved:

            st.success(
                f"Processed {saved} approved announcement(s). "
                "Duplicate content is not stored twice."
            )

        if errors:

            for error in errors:

                st.error(error)

        if not errors:

            st.session_state.pop(
                "announcement_drafts",
                None,
            )

            st.session_state.pop(
                "draft_source_name",
                None,
            )

            st.info(
                "Review completed. You can upload the next compiled PDF."
            )


# ==============================
# HOME PAGE
# ==============================

if page == "Home":

    st.title("Campus Assistant")

    st.write(
        "Find university announcements, events and deadlines in one place."
    )

    search_box()

    st.subheader("Explore campus information")

    cards = [
        (
            "Events",
            "University events, fests, workshops and seminars",
            "📅",
        ),
        (
            "Club Activities",
            "Club meetings, recruitment and competitions",
            "👥",
        ),
        (
            "Assignments & Projects",
            "Assignments, project work and submission dates",
            "📚",
        ),
        (
            "Other Deadlines",
            "Registrations, applications and other deadlines",
            "📋",
        ),
    ]

    cols = st.columns(2)

    for i, (name, description, icon) in enumerate(cards):

        with cols[i % 2]:

            with st.container(border=True):

                st.markdown(f"### {icon} {name}")

                st.write(description)

                if st.button(
                    f"Open {name}",
                    key=f"open_{i}",
                    use_container_width=True,
                ):

                    st.session_state["selected_category"] = name

                    st.rerun()

    selected = st.session_state.get("selected_category")

    if selected:

        st.divider()

        show_category(selected)

    st.subheader("Upcoming deadlines and activities")

    upcoming = list_items(
        upcoming_only=True,
        limit=10,
    )

    if not upcoming:

        st.info(
            "No upcoming dates are currently available in the database."
        )

    else:

        for item in upcoming:

            when = (
                item["deadline"]
                or item["event_date"]
                or "Date not provided"
            )

            st.markdown(
                f"- **{item['title']}** — "
                f"{when} · {item['category']}"
            )


# ==============================
# OTHER PAGES
# ==============================

elif page == "Events":

    show_category("Events")


elif page == "Club Activities":

    show_category("Club Activities")


elif page == "Assignments & Projects":

    show_category("Assignments & Projects")


elif page == "Other Deadlines":

    show_category("Other Deadlines")


# ==============================
# ADMIN / UPLOAD CENTRE
# ==============================

elif page == "Admin / Upload":

    st.title("Admin / Upload Centre")

    expected_password = st.secrets.get(
        "CAMPUS_ADMIN_PASSWORD",
        os.getenv("CAMPUS_ADMIN_PASSWORD", ""),
    )

    if not expected_password:

        st.error(
            "Admin upload is locked. "
            "Set CAMPUS_ADMIN_PASSWORD in Streamlit Secrets."
        )

        st.stop()

    password = st.text_input(
        "Admin password",
        type="password",
    )

    if password != expected_password:

        st.info(
            "Enter the admin password to manage the knowledge database."
        )

        st.stop()

    st.success("Admin access enabled.")

    tab1, tab2, tab3 = st.tabs(
        [
            "Upload compiled PDF",
            "Add official webpage",
            "Database",
        ]
    )

    # PDF UPLOAD TAB

    with tab1:

        show_pdf_upload()

    # OFFICIAL WEBPAGE TAB

    with tab2:

        st.write(
            "Add a public university webpage. "
            "Only the official Mahindra University domain is accepted."
        )

        url = st.text_input("Official webpage URL")

        web_title = st.text_input("Page title")

        web_category = st.selectbox(
            "Page category",
            [
                "Events",
                "Club Activities",
                "Assignments & Projects",
                "Other Deadlines",
                "General University Information",
            ],
            key="webcat",
        )

        web_branch = st.text_input(
            "Branch / school (optional)",
            key="webbranch",
        )

        if st.button("Fetch and add webpage"):

            try:

                page_title, page_text = fetch_official_page(url)

                cleaned = clean_text(page_text)

                if len(cleaned.strip()) < 30:

                    st.error(
                        "The webpage did not provide enough readable text."
                    )

                else:

                    doc_id = add_document(
                        title=web_title.strip() or page_title or url,
                        source_type="Official webpage",
                        category=web_category,
                        branch=web_branch,
                        professor="",
                        announcement_date="",
                        event_date="",
                        deadline="",
                        text=cleaned,
                        url=url,
                    )

                    st.success(
                        f"Official webpage added. Document ID: {doc_id}"
                    )

            except Exception as error:

                st.error(str(error))

    # DATABASE TAB

    with tab3:

        stats = get_stats()

        col1, col2 = st.columns(2)

        col1.metric(
            "Documents in database",
            stats["documents"],
        )

        col2.metric(
            "Searchable text sections",
            stats["chunks"],
        )

        st.subheader("Download database backup")

        if os.path.exists("campus_assistant.db"):

            with open("campus_assistant.db", "rb") as database_file:

                st.download_button(
                    "Download database backup",
                    data=database_file.read(),
                    file_name="campus_assistant_backup.db",
                    mime="application/octet-stream",
                )

        else:

            st.info(
                "Database file is not available at the current path."
            )

        st.subheader("Stored sources")

        for doc in list_documents():

            with st.container(border=True):

                st.write(f"**{doc['title']}**")

                st.caption(
                    f"{doc['source_type']} · "
                    f"{doc['category']} · "
                    f"Added {doc['created_at']}"
                )

                st.write(
                    f"Professor: "
                    f"{doc['professor'] or 'Not identified'}"
                )

                if st.button(
                    "Delete this source",
                    key=f"delete_{doc['id']}",
                ):

                    delete_document(doc["id"])

                    st.rerun()


# ==============================
# FOOTER
# ==============================

st.sidebar.divider()

st.sidebar.caption(
    "Prototype · Verify every deadline against its supporting source."
)
