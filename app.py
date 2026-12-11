"""FundFit Streamlit app (wizard added in milestone M3)."""

import streamlit as st

st.set_page_config(page_title="FundFit", page_icon=None)

st.warning(
    "Demo data only. Free AI providers may use inputs to improve their models. "
    "Do not enter personal data."
)
st.title("FundFit")
st.write(
    "Check whether a funding call fits your startup, with exact quotes as evidence, "
    "then draft answers from your own facts. You decide at every checkpoint."
)
st.info("The step-by-step wizard is under construction.")
