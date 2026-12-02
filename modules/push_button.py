import streamlit.components.v1 as components
from pathlib import Path

COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent
    / "components"
    / "push_to_talk"
)

COMPONENT_DIR.mkdir(parents=True, exist_ok=True)

push_to_talk_component = components.declare_component(
    "nihongo_push_to_talk",
    path=str(COMPONENT_DIR)
)

def render_push_button():

    result = push_to_talk_component(
        key="nihongo_push_to_talk",
        default=None
    )

    return result