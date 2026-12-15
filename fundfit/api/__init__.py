"""Web API around the FundFit graph. It calls the same functions as the Streamlit app."""

from .app import create_app

__all__ = ["create_app"]
