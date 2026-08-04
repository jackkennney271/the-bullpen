import streamlit as st

st.set_page_config(
    page_title="The Bullpen",
    page_icon="⚾",
    layout="wide",
)

st.title("⚾ The Bullpen")

st.markdown("## Welcome!")

st.write(
    """
    This is the beginning of your baseball analytics platform.

    Over time this dashboard will:
    - Predict MLB games
    - Download MLB data
    - Train machine learning models
    - Show player analytics
    - Track model performance
    """
)

col1, col2, col3 = st.columns(3)

col1.metric("Games Loaded", "0")
col2.metric("Model Accuracy", "--")
col3.metric("Today's Games", "0")