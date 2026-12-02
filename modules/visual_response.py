
import streamlit as st


def render_visual_response():

    visual = st.session_state.get("pingo_visual_payload")

    st.subheader("🎨 Pingo's Visual Lesson")

    if not visual:

        st.info(
            "When Pingo prepares a visual lesson, "
            "it will appear here."
        )

        return

    kind = visual.get("kind", "text")

    st.markdown(f"### {visual.get('title', 'Visual Lesson')}")

    if visual.get("description"):
        st.write(visual["description"])

    if kind == "text":

        st.write(visual.get("content", ""))

    elif kind == "image":

        if visual.get("image_url"):
            st.image(
                visual["image_url"],
                use_container_width=True
            )

    elif kind == "table":

        st.table(visual.get("rows", []))

    elif kind == "diagram":

        if visual.get("diagram"):
            st.graphviz_chart(visual["diagram"])

    elif kind == "stroke_order":

        st.markdown(
            f"# {visual.get('character', '')}"
        )

        st.write(
            "Reading:",
            visual.get("reading", "")
        )

        st.write(
            "Meaning:",
            visual.get("meaning", "")
        )

        for number, step in enumerate(
            visual.get("steps", []),
            start=1
        ):

            st.write(f"{number}. {step}")
